# Skill "đang nổi" — nguồn & attribution

4 skill thật, lấy về 2026-06-28 để chạy qua skillbench (`--inject system`). Giữ nguyên frontmatter/nội dung gốc; mọi credit thuộc tác giả gốc.

| File | Skill | Nguồn | License | Loại |
|---|---|---|---|---|
| `caveman.md` | caveman | [JuliusBrussee/caveman](https://github.com/JuliusBrussee/caveman) `skills/caveman/SKILL.md` | xem repo | Cắt token (nói kiểu "caveman"), tự nhận giảm ~65-75% token |
| `ponytail.md` | ponytail | [DietrichGebert/ponytail](https://github.com/DietrichGebert/ponytail) `skills/ponytail/SKILL.md` | xem repo | Minimalist code / YAGNI ("laziest senior dev") |
| `karpathy-guidelines.md` | karpathy-guidelines | [multica-ai/andrej-karpathy-skills](https://github.com/multica-ai/andrej-karpathy-skills) `skills/karpathy-guidelines/SKILL.md` | MIT (frontmatter)¹ | Behavioral chung (surface assumptions, surgical changes) |

¹ Repo gốc **không có file LICENSE** tại thời điểm lấy (2026-06-28); frontmatter của chính SKILL.md tự khai `license: MIT`. Giữ kèm attribution; nếu tác giả làm rõ khác đi, sẽ cập nhật/gỡ.
| `systematic-debugging.md` | systematic-debugging | [obra/superpowers](https://github.com/obra/superpowers) `skills/systematic-debugging/SKILL.md` | xem repo | Quy trình debug 4 pha |

## Lưu ý đo (trung thực)

- Đo bằng `--inject system` (nhồi toàn văn SKILL.md vào `--append-system-prompt`) để có tín hiệu rõ và so sánh đồng nhất — **không phải** cơ chế progressive-disclosure thật.
- `systematic-debugging.md` **tham chiếu file con** (`root-cause-tracing.md`, `defense-in-depth.md`, `condition-based-waiting.md`) không được nạp khi inject=system → skill chạy ở dạng "thiếu phần bổ trợ". Đây vừa là giới hạn của phép đo, vừa là một phát hiện: skill đa-file nhồi nguyên SKILL.md vào system chủ yếu là **tax input**.
- Bộ task: `tasks-agentic.json` (10 task, gồm 3 bài Exercism), oracle khách quan.
