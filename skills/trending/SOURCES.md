# Trending skills — sources & attribution

> 🇻🇳 Vietnamese version: [`SOURCES.vi.md`](SOURCES.vi.md).

4 real skills, fetched 2026-06-28 to run through skillbench (`--inject system`). The original frontmatter/content is kept verbatim; all credit belongs to the original authors.

| File | Skill | Source | License | Type |
|---|---|---|---|---|
| `caveman.md` | caveman | [JuliusBrussee/caveman](https://github.com/JuliusBrussee/caveman) `skills/caveman/SKILL.md` | see repo | Token-cutting ("caveman" speak), self-claims ~65-75% token reduction |
| `ponytail.md` | ponytail | [DietrichGebert/ponytail](https://github.com/DietrichGebert/ponytail) `skills/ponytail/SKILL.md` | see repo | Minimalist code / YAGNI ("laziest senior dev") |
| `karpathy-guidelines.md` | karpathy-guidelines | [multica-ai/andrej-karpathy-skills](https://github.com/multica-ai/andrej-karpathy-skills) `skills/karpathy-guidelines/SKILL.md` | MIT (frontmatter)¹ | General behavioral (surface assumptions, surgical changes) |
| `systematic-debugging.md` | systematic-debugging | [obra/superpowers](https://github.com/obra/superpowers) `skills/systematic-debugging/SKILL.md` | see repo | 4-phase debugging process |

¹ The source repo had **no LICENSE file** at fetch time (2026-06-28); the SKILL.md frontmatter itself self-declares `license: MIT`. Kept with attribution; if the author clarifies otherwise, this will be updated/removed.

## Measurement notes (honest)

- Measured with `--inject system` (the full SKILL.md text injected into `--append-system-prompt`) for a clear signal and a uniform comparison — this is **not** the real progressive-disclosure mechanism.
- `systematic-debugging.md` **references subfiles** (`root-cause-tracing.md`, `defense-in-depth.md`, `condition-based-waiting.md`) that are not loaded under inject=system → the skill runs in a "missing supporting material" form. This is both a measurement limitation and a finding: a multi-file skill whose whole SKILL.md is stuffed into the system prompt is mostly an **input tax**.
- Task set: `tasks-agentic.json` (10 tasks, incl. 3 Exercism), objective oracle.
