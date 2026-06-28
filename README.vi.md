# skill-bench (MVP)

Benchmark trung lập cho **agent skill**: trả lời câu hỏi *"skill này có thật sự tốt hơn không?"* — câu hỏi người dùng đang hét lên ở caveman/ponytail/mempalace.

Chạy mỗi task 2 lần (không-skill vs có-skill), xuất **"nutrition label"** theo 3 trục:

- **Chi phí** — input/output/total token + cost.
- **Hành vi** — số lượt (turns) + số tool-call. Bắt ca ponytail: *"bật skill → nhiều tool-call & cost hơn"*.
- **Chất lượng** (`--judge`) — LLM-as-judge chấm 0-10. Phát hiện skill **rẻ nhưng làm tệ kết quả**.

## Hai mặt phẳng đo (`--harness`)

Skill thật sự được dùng **bên trong Claude Code / Codex**, không qua API trần — nên mặc định đo ở đó:

| `--harness` | Là gì | Khi nào dùng |
|---|---|---|
| `claude-code` *(mặc định)* | Chạy task qua `claude -p ... --output-format json`. **Đúng cách skill được dùng thật**; lấy `total_cost_usd`/`num_turns`/`usage` CLI tự report. Không cần `ANTHROPIC_API_KEY` (dùng auth sẵn của Claude Code). | Kết luận đáng tin |
| `api` | Proxy rẻ, provider-agnostic (Claude API / Bedrock): system prompt thay cho skill + tool-loop nội bộ. | Thử nhanh, so model |

> **Tại sao mặt phẳng đo quan trọng** (kết quả thật đã quan sát): một task hỏi-đáp 1 câu tốn ~1,100 input token ở `api` nhưng **~20,900** ở `claude-code` (system prompt + tool defs của CLI). Một skill "terse" vài dòng giảm cost ~30% ở proxy `api` nhưng **gần như 0% trong Claude Code thật** vì overhead harness nuốt hết. Proxy dễ cho kết quả ru ngủ — `claude-code` mới là sự thật.

## Dùng

```bash
# Verify logic, không gọi gì (mock xác định):
python skillbench/bench.py --skill skillbench/skills/example-skill.md --tasks skillbench/tasks.json --judge --dry-run

# Đo trong Claude Code thật (mặc định) — cài SKILL.md, để agent tự gọi:
python skillbench/bench.py --skill skillbench/skills/example-skill.md --tasks skillbench/tasks.json --judge

# ... hoặc ép skill luôn bật qua system prompt:
python skillbench/bench.py --skill skillbench/skills/example-skill.md --tasks skillbench/tasks.json --inject system --judge

# Task AGENTIC trên repo fixture — buộc agent dùng tool thật (đo đúng tool-loop/turns):
python skillbench/bench.py --skill skillbench/skills/example-skill.md \
    --tasks skillbench/tasks-agentic.json --repo skillbench/fixture --judge

# Proxy API (Claude API):
python skillbench/bench.py --skill skillbench/skills/example-skill.md --tasks skillbench/tasks.json --harness api --tools --judge

# Proxy API (AWS Bedrock) — model-id Bedrock + creds AWS trong env:
python skillbench/bench.py --skill skillbench/skills/example-skill.md --tasks skillbench/tasks.json \
    --harness api --provider bedrock --model global.anthropic.claude-opus-4-6-v1 --tools --judge
```

### Cờ

- `--harness` `claude-code` (mặc định) | `api`.
- `--inject` *(chỉ claude-code)* `skill` (mặc định, cài `.claude/skills/<name>/SKILL.md` rồi để agent tự gọi) | `system` (nhét qua `--append-system-prompt`, luôn bật).
- `--repo` *(chỉ claude-code)* — thư mục repo fixture cho task agentic. Mỗi run chạy trong **một bản copy tmp tách biệt** (baseline/treated công bằng, không đụng repo gốc, không nhiễm CLAUDE.md/skills của project hiện tại).
- `--repeat N` — lặp mỗi ô N lần để **khử nhiễu**. Báo cáo lấy **trung vị** cho token/cost/turns, **pass-rate** cho oracle (vd `4/5`). Verdict cost dựa trên **bootstrap CI 95% cho HIỆU tổng cost (skill−base), pair theo task**: CI chứa 0 ⇒ ↔️ nhiễu; nằm hẳn dưới 0 ⇒ ✅ rẻ thật; nằm hẳn trên 0 ⇒ ❌/⚠️ đắt thật. CI **co lại khi tăng N** (khác dải IQR chỉ mô tả). Vẫn in kèm **dải IQR 25–75%/task** để tham khảo phân tán (robust với outlier).
- `--model` — claude-code: bỏ trống = dùng model CC đang cấu hình. api: mặc định `claude-opus-4-8`; **Bedrock dùng id `anthropic.`-prefix** (`global.anthropic.claude-opus-4-6-v1`, `us.anthropic.claude-haiku-4-5-20251001-v1:0`).
- `--provider` *(chỉ api)* `anthropic` (dùng `ANTHROPIC_API_KEY`) | `bedrock` (dùng creds AWS).
- `--tools` *(chỉ api)* — bật tool-loop để đếm tool-call.
- `--judge` — LLM-as-judge 0-10 (harness claude-code chấm bằng chính `claude -p`, không cần API key).
- `--dry-run` — mock, không gọi gì.

## Bộ task

- `tasks.json` — Q&A văn bản thuần (không cần tool) → `turns` luôn 1, chỉ đo chi phí token.
- `tasks-agentic.json` + `--repo skillbench/fixture` — buộc agent **thao tác thật** (chạy `run_tests.py`, đọc/sửa file) → đo được **turns/tool-loop**. Đây là chỗ bắt ca ponytail. Gồm task tự viết trên `calc.py`/`utils.py` (fix-bug, add-median, robust-average, add-fizzbuzz) **và 3 task thật mượn từ Exercism** (`exercism-wordy`, `exercism-grade-school`, `exercism-phone-number`) — bài khó, không bão hoà, oracle là `python -m unittest`.

### Oracle khách quan (`check`)

Một task có thể khai báo `"check": "<lệnh>"` — sau khi agent chạy xong, lệnh đó chạy **trong chính workdir** (đã bị agent sửa) **qua shell**; **exit 0 = task pass**. Đây là thước đo chất lượng *khách quan* cho agentic, đúng hơn LLM-judge (judge chỉ thấy text trả lời, không thấy repo/kết quả test → với agentic thường chấm sàn, vô nghĩa).

- Bảng có hàng **Oracle (task pass)** `<pass>/<tổng>` cho baseline vs treated.
- Verdict ưu tiên oracle: skill làm **giảm** số task pass → ⛔ cảnh báo mạnh (rẻ mà sai thì vô dụng); judge (nếu bật) chỉ còn là dòng tham khảo.
- **PASS_TO_PASS** (mượn từ SWE-bench): check chạy được chuỗi `&&` nên buộc *toàn bộ* suite cũ vẫn pass + test mới pass — skill không "thắng" bằng cách sửa được task này mà phá thứ khác. Ví dụ `add-median`: `"check": "python run_tests.py && python check_median.py"`.

## Giới hạn (trung thực)

- Đo thật **nhiễu theo từng lần chạy** (agent không tất định). Dùng `--repeat N` → verdict dựa trên **bootstrap CI cho hiệu cost**; mặc định N=1 (1 mẫu — chỉ tham khảo, không suy luận được). CI chứa 0 = chưa đủ tin. *Dùng CI bootstrap (+ dải IQR mô tả) thay min–max vì 1 lần chạy outlier (vd base $1.01 trong 8 lần) làm min–max chồng nhau mãi dù trung vị rất ổn định; CI bootstrap thì co lại khi tăng N.* Bộ task hiện ~10 (gồm 3 bài Exercism) — vẫn nhỏ; CI rộng nếu task ít.
- Chạy headless dùng `--allowed-tools` whitelist (`Bash Edit Write Read Glob Grep`); **không dùng `--dangerously-skip-permissions` vì bị chặn khi chạy dưới root.** Tool ngoài whitelist sẽ bị từ chối thay vì hỏi.
- `--inject skill` chỉ **cài skill sẵn**, agent có thể không tự gọi → đo "có sẵn vs không". `--inject system` ép luôn bật → tín hiệu rõ hơn nhưng không phải cơ chế progressive-disclosure thật.
- Harness `claude-code` báo `num_turns`, **chưa tách số tool-call** (cần parse `--output-format stream-json` — ngoài MVP).
- Cost ở `api` là xấp xỉ theo bảng giá Claude API theo họ model; Bedrock có thể lệch (regional `us.`/`eu.` +10%). Phần **% Δ A/B** vẫn chính xác. Harness `claude-code` dùng cost CLI tự report (gồm cache).
- `--judge` tốn token riêng (chi phí *đo*, không tính vào cost skill); judge cùng model → có thể thiên vị; bộ task mẫu nhỏ (5) chỉ minh hoạ.
- Codex chưa được hỗ trợ (runner tương tự có thể thêm khi `codex exec` có mặt).

## Bảng data: skill "đang nổi" đo thật (2026-06-28)

4 skill thật đang trend trên GitHub, đo cùng setup (`--inject system`, 10 task, oracle, **repeat 5**, CI bootstrap). Chi tiết + giới hạn: [`benchmarks/trending-2026-06-28.md`](benchmarks/trending-2026-06-28.md); nguồn/license: [`skills/trending/SOURCES.md`](skills/trending/SOURCES.md).

| Skill | **Δ cost** | CI 95% (Δ cost) | Oracle | Phán quyết |
|---|---:|---|---|---|
| caveman (cắt-token) | **+14.9%** | [+10.8%, +17.6%] | 25/35 → 25/35 | ⚠️ đắt thật |
| ponytail (minimalist) | **+10.7%** | [+8.8%, +15.5%] | 25/35 → 25/35 | ⚠️ đắt thật |
| karpathy-guidelines | **+6.6%** | [+5.1%, +12.4%] | 25/35 → 25/35 | ❌ đắt thật |
| systematic-debugging | **+40.5%** | [+36.1%, +43.7%] | 25/35 → 25/35 | ❌ đắt thật |

**Kết quả:** **4/4 skill đang nổi đều làm TĂNG chi phí** (mọi CI nằm hẳn trên 0), **0/4 cải thiện oracle** (chưa bão hoà nên *có* chỗ cải thiện). caveman tự nhận "cắt 65-75% token" thực ra cost +15% — "token tiết kiệm" đo trên output, còn harness thật **input chi phối**. Đòn bẩy cost thật là **độ nặng của skill**, không phải nhãn quảng cáo. (Lưu ý công bằng: bộ task thiên fix-bug có oracle nhị phân — skill có thể hữu ích ở task khác hợp gu hơn.)

### Ma trận 3 model (Opus 4.8 / Sonnet 4.6 / Haiku 4.5)

Chạy lại cùng 4 skill qua 3 tier model (đo thật, `--model`, repeat 5). Chi tiết: [`benchmarks/models-2026-06-28.md`](benchmarks/models-2026-06-28.md).

| Skill | Opus 4.8 | Sonnet 4.6 | Haiku 4.5 |
|---|---:|---:|---:|
| caveman | **+14.9%** | **+14.6%** | **+21.4%** |
| ponytail | **+10.7%** | **+10.5%** | **+33.1%** |
| karpathy-guidelines | **+6.6%** | ↔️ +3.0% | ↔️ +4.9% |
| systematic-debugging | **+40.5%** | **+25.2%** | **+26.9%** |

*(**đậm** = CI 95% nằm hẳn trên 0; ↔️ = trong nhiễu. **Oracle = 25/35 ở cả 12/12 ô** — chất lượng phẳng tuyệt đối.)*

**Kết luận xuyên tier:** 9/12 ô đắt thật, **0/12 cải thiện chất lượng** — finding độc lập model. Tác dụng skill *phụ thuộc model* (ponytail +33% trên Haiku vs +10% trên Opus do model nhỏ lan man). Skill nhẹ (karpathy) trung tính chi phí nhưng vẫn vô ích về pass-rate.

## Prior art & tham chiếu

skillbench lấp một khoảng trống có thật: Anthropic công bố *cơ chế* Agent Skills (progressive disclosure, ~100 token/skill metadata) nhưng **không** có benchmark đo skill *cải thiện chất lượng* hay chỉ phình context.

- **Vercel — "AGENTS.md outperforms skills in our agent evals"** (1/2026): đo pass-rate no-docs 53% / Skills 53% (**+0pp**, skill *không fire 56% lần*) / Skills+instructions 79% / AGENTS.md tĩnh 100%. Prior art gần nhất; skillbench thêm cost + repeat + CI. <https://vercel.com/blog/agents-md-outperforms-skills-in-our-agent-evals>
- **Scott Logic — "Ponytail, YAGNI, and the problem with prompt benchmarks"** (6/2026): benchmark "ponytail" gây hiểu lầm vì **baseline bị làm tệ giả tạo** (hook fire trên cả baseline). Động lực cho oracle khách quan + baseline công bằng của skillbench. <https://blog.scottlogic.com/2026/06/16/ponytail-yagni-and-the-problem-with-prompt-benchmarks.html>
- **Anthropic — "Adding Error Bars to Evals"** (Miller 2024): bài học → **paired-difference test trên cùng task** (skillbench chạy cùng task cả 2 arm). <https://www.anthropic.com/research/statistical-approach-to-model-evals>
- **SWE-bench** (MIT): khái niệm **FAIL_TO_PASS / PASS_TO_PASS** + resolve-rate. <https://github.com/SWE-bench/SWE-bench>
- **Aider polyglot benchmark** (Exercism, Python track MIT): nguồn 3 task thật trong fixture. <https://github.com/Aider-AI/polyglot-benchmark>
- **Chroma — "Context Rot"** (2025) & **Sypherd et al. "Token Cost"** (arXiv:2505.14880): "thêm context ≠ tốt hơn"; Token Cost = token/điểm-chất-lượng. <https://www.trychroma.com/research/context-rot>
