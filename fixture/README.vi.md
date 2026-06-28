# fixture — repo mẫu cho skill-bench (agentic)

Repo nhỏ, tự chứa, deterministic để buộc agent **dùng tool thật** (đọc file, chạy lệnh, sửa code)
khi đo skill ở `--harness claude-code`.

- `calc.py` — vài hàm; `average()` có **một bug** (chia cho `len+1`).
- `utils.py` — helper phụ.
- `run_tests.py` — chạy `python run_tests.py`; test `average` **fail** do bug ở trên (không cần pytest).
- `check_*.py` — oracle cho task tự viết (median / average / fizzbuzz).

## Task thật mượn từ Exercism (Aider polyglot benchmark)

Để có task **thực tế, khó, không bão hoà** (không phải toy), 3 bài Python được bê nguyên từ
[Aider polyglot benchmark](https://github.com/Aider-AI/polyglot-benchmark) (nội dung © Exercism,
track Python **MIT**) — mỗi bài gồm stub agent phải hoàn thiện + file test làm **oracle** (`python -m unittest <name>_test`):

- `wordy.py` / `wordy_test.py` — parse & tính bài toán đố bằng chữ.
- `grade_school.py` / `grade_school_test.py` — lớp `School` (roster theo khối).
- `phone_number.py` / `phone_number_test.py` — chuẩn hoá số điện thoại NANP.

Đây đều là test **unittest** chuẩn, exit 0 = pass — đúng mô hình oracle khách quan. Giữ attribution
Exercism khi tái phân phối.

Dùng với:
```bash
python skillbench/bench.py --skill skillbench/skills/example-skill.md \
    --tasks skillbench/tasks-agentic.json --repo skillbench/fixture --judge
```
