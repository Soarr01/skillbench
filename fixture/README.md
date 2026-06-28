# fixture — sample repo for skillbench (agentic)

> 🇻🇳 Vietnamese version: [`README.vi.md`](README.vi.md).

A small, self-contained, deterministic repo that forces the agent to **use real tools** (read files, run commands, edit code) when measuring skills under `--harness claude-code`.

- `calc.py` — a few functions; `average()` has **one bug** (divides by `len+1`).
- `utils.py` — auxiliary helpers.
- `run_tests.py` — run `python run_tests.py`; the `average` test **fails** because of the bug above (no pytest needed).
- `check_*.py` — oracles for the hand-written tasks (median / average / fizzbuzz).

## Real tasks borrowed from Exercism (Aider polyglot benchmark)

To get **realistic, hard, unsaturated** tasks (not toys), 3 Python exercises are taken verbatim from the
[Aider polyglot benchmark](https://github.com/Aider-AI/polyglot-benchmark) (content © Exercism,
Python track **MIT**) — each one has a stub the agent must complete + a test file as the **oracle** (`python -m unittest <name>_test`):

- `wordy.py` / `wordy_test.py` — parse & evaluate a word-problem.
- `grade_school.py` / `grade_school_test.py` — a `School` class (roster by grade).
- `phone_number.py` / `phone_number_test.py` — normalize a NANP phone number.

These are all standard **unittest** tests, exit 0 = pass — exactly the objective-oracle model. Keep the Exercism attribution when redistributing.

Use with:
```bash
python skillbench/bench.py --skill skillbench/skills/example-skill.md \
    --tasks skillbench/tasks-agentic.json --repo skillbench/fixture --judge
```
