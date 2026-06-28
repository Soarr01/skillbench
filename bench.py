"""skill-bench — benchmark trung lập cho "agent skill".

Trả lời câu hỏi nóng nhất: *skill này có THẬT SỰ tốt hơn không?* — đo A/B
KHÔNG skill (baseline) vs CÓ skill (treated) trên cùng bộ task, theo 3 trục:
  - Chi phí : input/output/total token + cost.
  - Hành vi : số lượt (turns) + số lần gọi tool — bắt ca "skill ON → nhiều
              tool-call & cost hơn" (quan sát ở ponytail).
  - Chất lượng: LLM-as-judge chấm 0-10 — phát hiện skill rẻ nhưng làm tệ kết quả. [--judge]

Hai mặt phẳng đo (--harness):
  - claude-code : chạy task qua `claude -p ... --output-format json` — ĐÚNG cách
                  skill được dùng thật (CLI tự report total_cost_usd/num_turns/usage).
                  Không cần ANTHROPIC_API_KEY (dùng auth sẵn của Claude Code).
  - api         : proxy rẻ, provider-agnostic (Claude API / Bedrock) — system prompt
                  thay cho skill + tool-loop nội bộ. Tiện thử nhanh, kém sát thực tế hơn.

Verify logic không cần gọi gì:
    python skillbench/bench.py --skill skillbench/skills/example-skill.md \\
        --tasks skillbench/tasks.json --tools --judge --dry-run
"""

import argparse
import json
import os
import random
import re
import shutil
import subprocess
import tempfile
import time

MODEL = "claude-opus-4-8"
MAX_TURNS = 8
CC_TIMEOUT = 300  # giây cho mỗi lần gọi claude -p

PRICES = {
    "claude-opus-4-8": {"in": 5.0, "out": 25.0},
    "claude-sonnet-4-6": {"in": 3.0, "out": 15.0},
    "claude-haiku-4-5": {"in": 1.0, "out": 5.0},
}


def _price(model):
    """Khớp giá theo họ model — chịu được cả model-id Bedrock (vd 'us.anthropic.claude-haiku-...')."""
    m = (model or "").lower()
    if "haiku" in m:
        return PRICES["claude-haiku-4-5"]
    if "sonnet" in m:
        return PRICES["claude-sonnet-4-6"]
    return PRICES["claude-opus-4-8"]  # opus & mặc định


def cost_usd(model, usage):
    p = _price(model)
    return (usage["input"] * p["in"] + usage["output"] * p["out"]) / 1_000_000


def _row_cost(run, model):
    """Ưu tiên cost CLI tự report (chính xác, gồm cache); nếu không có thì tính từ token."""
    return run["cost"] if run.get("cost") is not None else cost_usd(model, run)


# ---------- harness: api ----------

TOOLS = [
    {
        "name": "calculator",
        "description": "Evaluate a basic arithmetic expression (digits and + - * / ( ) only).",
        "input_schema": {"type": "object", "properties": {"expression": {"type": "string"}}, "required": ["expression"]},
    },
    {
        "name": "string_length",
        "description": "Return the number of characters in a string.",
        "input_schema": {"type": "object", "properties": {"text": {"type": "string"}}, "required": ["text"]},
    },
]

JUDGE_SYSTEM = "You are a strict evaluator. Score the assistant's answer for correctness and completeness from 0 to 10. Reply with ONLY the integer."


def make_client(provider):
    import anthropic
    if provider == "bedrock":
        # Đọc creds AWS từ env (AWS_ACCESS_KEY_ID/SECRET/SESSION_TOKEN hoặc AWS_BEARER_TOKEN_BEDROCK);
        # region từ AWS_REGION (mặc định us-east-1).
        return anthropic.AnthropicBedrock()
    return anthropic.Anthropic()


def dispatch_tool(name, inp):
    try:
        if name == "calculator":
            expr = inp.get("expression", "")
            if not re.fullmatch(r"[\d\s+\-*/().]+", expr):
                return "error: only arithmetic allowed"
            return str(eval(expr, {"__builtins__": {}}, {}))
        if name == "string_length":
            return str(len(inp.get("text", "")))
    except Exception as e:
        return f"error: {e}"
    return "unknown tool"


def run_api(client, model, system, prompt, tools):
    """Agent loop API: lặp đến khi Claude ngừng gọi tool; cộng dồn token, đếm turns & tool-call."""
    messages = [{"role": "user", "content": prompt}]
    agg = {"input": 0, "output": 0, "turns": 0, "tool_calls": 0, "text": "", "cost": None}
    for _ in range(MAX_TURNS):
        kwargs = {"model": model, "max_tokens": 2048, "messages": messages}
        if system:
            kwargs["system"] = system
        if tools:
            kwargs["tools"] = tools
        with client.messages.stream(**kwargs) as stream:
            msg = stream.get_final_message()
        agg["turns"] += 1
        agg["input"] += msg.usage.input_tokens
        agg["output"] += msg.usage.output_tokens
        text = "".join(b.text for b in msg.content if b.type == "text")
        if text:
            agg["text"] = text
        tool_uses = [b for b in msg.content if b.type == "tool_use"]
        if not tool_uses or msg.stop_reason != "tool_use":
            break
        agg["tool_calls"] += len(tool_uses)
        messages.append({"role": "assistant", "content": msg.content})
        messages.append({"role": "user", "content": [
            {"type": "tool_result", "tool_use_id": tu.id, "content": dispatch_tool(tu.name, tu.input)}
            for tu in tool_uses
        ]})
    return agg


def judge_api(client, model, prompt, answer):
    with client.messages.stream(
        model=model, max_tokens=10, system=JUDGE_SYSTEM,
        messages=[{"role": "user", "content": f"Task:\n{prompt}\n\nAnswer:\n{answer}\n\nScore (0-10):"}],
    ) as stream:
        msg = stream.get_final_message()
    txt = "".join(b.text for b in msg.content if b.type == "text")
    m = re.search(r"\d+", txt)
    return int(m.group()) if m else None


# ---------- harness: claude-code ----------

def _ensure_frontmatter(text, name):
    if text.lstrip().startswith("---"):
        return text
    first = next((ln for ln in text.strip().splitlines() if ln.strip()), name)
    return f"---\nname: {name}\ndescription: {first[:120]}\n---\n\n{text}"


# Whitelist tool để Bash/Edit chạy headless không cần xác nhận (không dùng
# --dangerously-skip-permissions vì bị chặn khi chạy dưới root).
ALLOWED_TOOLS = ["Bash", "Edit", "Write", "Read", "Glob", "Grep"]


CC_RETRY_429 = 4          # số lần thử lại khi rate-limit tạm thời
CC_BACKOFF = [30, 60, 120]  # giây giữa các lần thử


def _claude_json(cmd_extra, prompt, model, cwd=None):
    cmd = ["claude", "-p", prompt, "--output-format", "json"]
    if model:
        cmd += ["--model", model]
    cmd += cmd_extra
    cmd += ["--allowed-tools", *ALLOWED_TOOLS]  # đặt cuối: là cờ biến thiên
    for attempt in range(CC_RETRY_429):
        out = subprocess.run(cmd, capture_output=True, text=True, cwd=cwd, timeout=CC_TIMEOUT)
        if out.returncode == 0:
            return json.loads(out.stdout)
        # exit != 0: thử nhận diện 429. CLI trả JSON kèm api_error_status ngay cả khi lỗi.
        body = out.stdout or out.stderr or ""
        try:
            obj = json.loads(body)
        except Exception:
            obj = {}
        is_429 = obj.get("api_error_status") == 429 or "429" in body[:120]
        result_txt = str(obj.get("result", "") or "")
        if is_429 and "session limit" in result_txt.lower():
            # Limit cứng theo phiên (reset theo giờ) — retry ngắn vô ích, báo rõ để dừng đúng.
            raise RuntimeError(f"SESSION_LIMIT_429: {result_txt[:160]}")
        if is_429 and attempt < CC_RETRY_429 - 1:
            time.sleep(CC_BACKOFF[min(attempt, len(CC_BACKOFF) - 1)])
            continue
        raise RuntimeError(f"claude exited {out.returncode}: {body[:300]}")


def _parse_cc(obj):
    u = obj.get("usage", {}) or {}
    return {
        "input": u.get("input_tokens", 0) + u.get("cache_read_input_tokens", 0) + u.get("cache_creation_input_tokens", 0),
        "output": u.get("output_tokens", 0),
        "turns": obj.get("num_turns", 0),
        "tool_calls": 0,  # harness báo turns; tool-call thật cần parse stream-json (ngoài MVP)
        "text": obj.get("result", ""),
        "cost": obj.get("total_cost_usd"),
    }


def _run_check(check, cwd):
    """Oracle khách quan: chạy lệnh `check` trong workdir; exit 0 = task pass.
    Chạy qua shell để hỗ trợ chuỗi PASS_TO_PASS (`suite_cũ && check_mới`) — skill
    không được 'thắng' bằng cách pass test mới mà phá test cũ."""
    try:
        r = subprocess.run(check, shell=True, cwd=cwd, capture_output=True, text=True, timeout=60)
        return r.returncode == 0
    except Exception:
        return False


def run_claude_code(prompt, skill_text, skill_name, model, treated, inject, repo, check):
    # Luôn chạy trong workdir tmp tách biệt: baseline/treated công bằng, không đụng repo gốc,
    # và không nhiễm CLAUDE.md/skills của project hiện tại.
    tmp = tempfile.mkdtemp(prefix="skillbench-")
    try:
        if repo:
            shutil.copytree(repo, tmp, dirs_exist_ok=True)
        extra = []
        if treated:
            if inject == "system":
                extra = ["--append-system-prompt", skill_text]
            else:  # cài SKILL.md thật, agent tự gọi khi liên quan
                skdir = os.path.join(tmp, ".claude", "skills", skill_name)
                os.makedirs(skdir, exist_ok=True)
                with open(os.path.join(skdir, "SKILL.md"), "w", encoding="utf-8") as f:
                    f.write(_ensure_frontmatter(skill_text, skill_name))
        run = _parse_cc(_claude_json(extra, prompt, model, cwd=tmp))
        run["oracle"] = _run_check(check, tmp) if check else None  # chấm SAU khi agent sửa, trên chính workdir
        return run
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def judge_claude_code(prompt, answer, model):
    jp = f"{JUDGE_SYSTEM}\n\nTask:\n{prompt}\n\nAnswer:\n{answer}\n\nScore (0-10):"
    txt = _claude_json([], jp, model).get("result", "")
    m = re.search(r"\d+", txt)
    return int(m.group()) if m else None


# ---------- dry-run mock ----------

def run_mock(system, prompt, idx, use_tools):
    """Mock xác định để verify logic: skill làm input ↑, output ↓, và (theo ponytail) tool-call ↑."""
    has_skill = bool(system)
    base_in = 200 + len(prompt) // 4
    sys_in = len(system) // 4 if has_skill else 0
    out = int((600 - (idx * 7) % 50) * (0.65 if has_skill else 1.0))
    tool_calls = ((idx % 3) + (2 if has_skill else 0)) if use_tools else 0
    return {
        "input": base_in + sys_in + tool_calls * 120,  # mỗi vòng tool nối lại lịch sử -> input ↑
        "output": out,
        "turns": 1 + tool_calls,
        "tool_calls": tool_calls,
        "text": "x" * (out * 4),
        "cost": None,
    }


def mock_judge(has_skill):
    return 7 if has_skill else 8  # skill "terse" hi sinh chút chi tiết.


# ---------- orchestration ----------

def _one_sample(treated, prompt, skill_text, skill_name, model, idx, dry_run, use_tools,
                use_judge, harness, inject, repo, check, client, tools):
    system = skill_text if treated else ""
    if dry_run:
        run = run_mock(system, prompt, idx, use_tools)
        if use_judge:
            run["quality"] = mock_judge(treated)
        if check:
            run["oracle"] = treated  # mock: skill giúp fix pass
    elif harness == "claude-code":
        run = run_claude_code(prompt, skill_text, skill_name, model, treated, inject, repo, check)
        if use_judge:
            run["quality"] = judge_claude_code(prompt, run["text"], model)
    else:  # api
        run = run_api(client, model, system, prompt, tools)
        if use_judge:
            run["quality"] = judge_api(client, model, prompt, run["text"])
    return run


def bench(skill_text, tasks, model, dry_run, use_tools, use_judge, provider, harness, inject, skill_name, repo, repeat):
    client = None
    if not dry_run and harness == "api":
        client = make_client(provider)
    tools = TOOLS if use_tools else None

    rows = []
    for idx, task in enumerate(tasks):
        prompt, check = task["prompt"], task.get("check")
        base_s, treat_s = [], []
        for _ in range(repeat):
            base_s.append(_one_sample(False, prompt, skill_text, skill_name, model, idx, dry_run,
                                      use_tools, use_judge, harness, inject, repo, check, client, tools))
            treat_s.append(_one_sample(True, prompt, skill_text, skill_name, model, idx, dry_run,
                                       use_tools, use_judge, harness, inject, repo, check, client, tools))
        rows.append({"name": task.get("name", f"task-{idx}"),
                     "base": aggregate(base_s, model), "treat": aggregate(treat_s, model)})
    return rows


def _sum(rows, key, field):
    return sum(r[key][field] for r in rows)


def _sum_cost(rows, key, model):
    return sum(_row_cost(r[key], model) for r in rows)


def _avg_quality(rows, key):
    vals = [r[key].get("quality") for r in rows if r[key].get("quality") is not None]
    return sum(vals) / len(vals) if vals else None


def _oracle(rows, key):
    """Trả (số sample pass, tổng sample có oracle) — gộp qua mọi task & lần lặp."""
    passes = sum(r[key].get("oracle_passes") or 0 for r in rows)
    total = sum(r[key].get("oracle_n") or 0 for r in rows)
    return passes, total


def _median(xs):
    s = sorted(xs)
    k = len(s)
    return s[k // 2] if k % 2 else (s[k // 2 - 1] + s[k // 2]) / 2


def _quantile(xs, q):
    """Phân vị q (0..1), nội suy tuyến tính. Robust hơn min/max — bỏ đuôi outlier."""
    s = sorted(xs)
    if len(s) == 1:
        return s[0]
    pos = (len(s) - 1) * q
    lo = int(pos)
    frac = pos - lo
    if lo + 1 < len(s):
        return s[lo] + (s[lo + 1] - s[lo]) * frac
    return s[lo]


def _bootstrap_cost_ci(rows, iters=2000, seed=0):
    """CI 95% bootstrap cho HIỆU tổng chi phí (skill − base), pair theo task.

    Trả lời thẳng 'khác biệt có phân biệt được với 0 không' — điều IQR band không làm:
    CI co lại khi tăng --repeat. Âm hẳn = skill rẻ hơn thật; dương hẳn = đắt hơn thật;
    chứa 0 = chưa phân biệt được với nhiễu. Resample reps từng task có hoàn lại, lấy trung bình.
    """
    rng = random.Random(seed)
    base_lists = [r["base"]["costs"] for r in rows]
    treat_lists = [r["treat"]["costs"] for r in rows]
    point = sum(sum(t) / len(t) for t in treat_lists) - sum(sum(b) / len(b) for b in base_lists)
    diffs = []
    for _ in range(iters):
        tb = sum(sum(rng.choice(b) for _ in b) / len(b) for b in base_lists)
        tt = sum(sum(rng.choice(t) for _ in t) / len(t) for t in treat_lists)
        diffs.append(tt - tb)
    diffs.sort()
    lo = diffs[int(0.025 * iters)]
    hi = diffs[int(0.975 * iters)]
    return lo, hi, point


def aggregate(samples, model):
    """Gộp N sample của một ô (baseline hoặc treated, 1 task) → trung vị + pass-rate oracle + dải cost."""
    costs = [_row_cost(s, model) for s in samples]
    ors = [s.get("oracle") for s in samples if s.get("oracle") is not None]
    qs = [s.get("quality") for s in samples if s.get("quality") is not None]
    return {
        "input": _median([s["input"] for s in samples]),
        "output": _median([s["output"] for s in samples]),
        "turns": _median([s["turns"] for s in samples]),
        "tool_calls": _median([s.get("tool_calls", 0) for s in samples]),
        "cost": _median(costs),
        "cost_lo": _quantile(costs, 0.25),
        "cost_hi": _quantile(costs, 0.75),
        "costs": costs,
        "oracle_passes": (sum(1 for x in ors if x) if ors else None),
        "oracle_n": len(ors),
        "quality": (_median(qs) if qs else None),
    }


def _pct(new, old):
    return 0.0 if old == 0 else (new - old) / old * 100


def report(rows, model, skill_name, use_tools, use_judge, harness, inject, repeat):
    b_in, t_in = _sum(rows, "base", "input"), _sum(rows, "treat", "input")
    b_out, t_out = _sum(rows, "base", "output"), _sum(rows, "treat", "output")
    b_tot, t_tot = b_in + b_out, t_in + t_out
    b_cost, t_cost = _sum_cost(rows, "base", model), _sum_cost(rows, "treat", model)

    mode = f"harness={harness}" + (f" · inject={inject}" if harness == "claude-code" else "")
    mode += f" · model={model or ('(CC default)' if harness == 'claude-code' else MODEL)}"
    agg = " (trung vị)" if repeat > 1 else ""
    lines = [
        f"# 🏷️ Skill Nutrition Label — {skill_name}",
        f"\n{mode} · Tasks: {len(rows)} · repeat={repeat} · judge={'on' if use_judge else 'off'}\n",
        f"| Chỉ số{agg} | Không skill | Có skill | Δ |",
        "| --- | ---: | ---: | ---: |",
        f"| Input tokens | {b_in:,.0f} | {t_in:,.0f} | {_pct(t_in, b_in):+.1f}% |",
        f"| Output tokens | {b_out:,.0f} | {t_out:,.0f} | {_pct(t_out, b_out):+.1f}% |",
        f"| **Total tokens** | {b_tot:,.0f} | {t_tot:,.0f} | **{_pct(t_tot, b_tot):+.1f}%** |",
        f"| **Cost (USD)** | ${b_cost:.4f} | ${t_cost:.4f} | **{_pct(t_cost, b_cost):+.1f}%** |",
    ]
    show_turns = use_tools or harness == "claude-code"
    if show_turns:
        b_tn, t_tn = _sum(rows, "base", "turns"), _sum(rows, "treat", "turns")
        lines.append(f"| Turns | {b_tn:.0f} | {t_tn:.0f} | {_pct(t_tn, b_tn):+.1f}% |")
    if use_tools and harness == "api":
        b_tc, t_tc = _sum(rows, "base", "tool_calls"), _sum(rows, "treat", "tool_calls")
        lines.append(f"| Tool calls | {b_tc:.0f} | {t_tc:.0f} | {_pct(t_tc, b_tc):+.1f}% |")

    ob_p, n_or = _oracle(rows, "base")
    ot_p, _ = _oracle(rows, "treat")
    if n_or:
        lines.append(f"| **Oracle (task pass)** | {ob_p}/{n_or} | {ot_p}/{n_or} | **{ot_p - ob_p:+d}** |")

    q_b = q_t = None
    if use_judge:
        q_b, q_t = _avg_quality(rows, "base"), _avg_quality(rows, "treat")
        if q_b is not None and q_t is not None:
            lines.append(f"| Quality judge (0-10) | {q_b:.1f} | {q_t:.1f} | {q_t - q_b:+.1f} |")

    # Suy luận: bootstrap CI 95% cho HIỆU tổng cost (skill − base), pair theo task. Căn cứ verdict chính khi repeat>1.
    ci_lo = ci_hi = ci_pt = None
    if repeat > 1:
        ci_lo, ci_hi, ci_pt = _bootstrap_cost_ci(rows)

    # Verdict: CI quyết định (chứa 0 = nhiễu, âm hẳn = rẻ thật, dương hẳn = đắt thật). Oracle (khách quan) ưu tiên hơn judge.
    cost_d, out_d = _pct(t_cost, b_cost), _pct(t_out, b_out)
    if repeat > 1:
        lo_p, hi_p = _pct(b_cost + ci_lo, b_cost), _pct(b_cost + ci_hi, b_cost)
        if ci_lo <= 0 <= ci_hi:
            v = f"↔️ Chênh lệch chi phí **nằm trong nhiễu** — CI 95% của Δ chứa 0 ([{lo_p:+.1f}%, {hi_p:+.1f}%]); chưa kết luận được, cần thêm lần lặp/task."
        elif ci_hi < 0:
            v = f"✅ Skill **giảm chi phí thật** — CI 95% của Δ nằm hẳn dưới 0 ([{lo_p:+.1f}%, {hi_p:+.1f}%]), không phải nhiễu."
        elif out_d < -1:
            v = f"⚠️ Output giảm nhưng **chi phí TĂNG thật** — CI 95% của Δ nằm hẳn trên 0 ([{lo_p:+.1f}%, {hi_p:+.1f}%]); phí context nuốt phần tiết kiệm."
        else:
            v = f"❌ Skill **làm tăng chi phí** — CI 95% của Δ nằm hẳn trên 0 ([{lo_p:+.1f}%, {hi_p:+.1f}%])."
    elif cost_d < -1:
        v = "✅ Skill giảm chi phí (1 mẫu — chỉ tham khảo, chưa khử nhiễu)."
    elif out_d < -1:
        v = "⚠️ Output giảm nhưng chi phí KHÔNG giảm (1 mẫu — chỉ tham khảo)."
    else:
        v = "❌ Skill không giảm chi phí (1 mẫu — chỉ tham khảo)."
    if n_or and ot_p < ob_p:
        v += f" ⛔ **Oracle: skill làm GIẢM số task pass ({ob_p}→{ot_p}/{n_or})** — kết quả tệ đi thật sự, đừng nhìn mỗi cost."
    elif n_or and ot_p > ob_p:
        v += f" 🟢 Oracle: skill TĂNG số task pass ({ob_p}→{ot_p}/{n_or})."
    if q_b is not None and q_t is not None and q_t - q_b <= -1:
        v += " ⚠️ Judge (tham khảo) giảm — lưu ý judge chỉ thấy text trả lời, không thấy repo."
    lines.append(f"\n**Kết luận:** {v}")

    if repeat > 1:
        bmin, bmax = _sum(rows, "base", "cost_lo"), _sum(rows, "base", "cost_hi")
        tmin, tmax = _sum(rows, "treat", "cost_lo"), _sum(rows, "treat", "cost_hi")
        lines.append(f"\n*CI 95% bootstrap cho Δ tổng cost (skill−base) qua {repeat} lần: "
                     f"[${ci_lo:+.4f}, ${ci_hi:+.4f}] (điểm ${ci_pt:+.4f}). "
                     f"Mô tả dải IQR 25–75%/task: base ${bmin:.4f}–${bmax:.4f}, skill ${tmin:.4f}–${tmax:.4f}.*")
    return "\n".join(lines)


def main():
    ap = argparse.ArgumentParser(description="skill-bench: benchmark cost/behavior/quality cho agent skill")
    ap.add_argument("--skill", required=True, help="File nội dung skill")
    ap.add_argument("--tasks", required=True, help="File JSON: [{name, prompt}, ...]")
    ap.add_argument("--harness", choices=["claude-code", "api"], default="claude-code",
                    help="claude-code: đo trong Claude Code thật (mặc định). api: proxy rẻ qua Claude API/Bedrock.")
    ap.add_argument("--inject", choices=["skill", "system"], default="skill",
                    help="[claude-code] skill: cài SKILL.md (agent tự gọi). system: --append-system-prompt (luôn bật).")
    ap.add_argument("--repo", default=None,
                    help="[claude-code] thư mục repo fixture; mỗi run chạy trong 1 bản copy tách biệt (cho task agentic).")
    ap.add_argument("--repeat", type=int, default=1, help="Số lần lặp mỗi ô để khử nhiễu; báo cáo lấy trung vị + pass-rate oracle.")
    ap.add_argument("--model", default=None,
                    help="Model. api mặc định claude-opus-4-8; Bedrock dùng id 'anthropic.'-prefix; claude-code dùng model CC nếu bỏ trống.")
    ap.add_argument("--provider", choices=["anthropic", "bedrock"], default="anthropic", help="[api] anthropic hoặc bedrock")
    ap.add_argument("--tools", action="store_true", help="[api] bật agent tool-loop để đo số tool-call")
    ap.add_argument("--judge", action="store_true", help="Bật LLM-as-judge chấm chất lượng 0-10")
    ap.add_argument("--dry-run", action="store_true", help="Mock, không gọi gì (verify logic)")
    args = ap.parse_args()

    model = args.model if args.harness == "claude-code" else (args.model or MODEL)
    skill_name = os.path.splitext(os.path.basename(args.skill))[0]
    skill_text = open(args.skill, encoding="utf-8").read()
    tasks = json.load(open(args.tasks, encoding="utf-8"))
    repo = os.path.abspath(args.repo) if args.repo else None
    rows = bench(skill_text, tasks, model, args.dry_run, args.tools, args.judge,
                 args.provider, args.harness, args.inject, skill_name, repo, max(1, args.repeat))
    print(report(rows, model, skill_name, args.tools, args.judge, args.harness, args.inject, max(1, args.repeat)))


if __name__ == "__main__":
    main()
