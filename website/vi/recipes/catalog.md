# Thư viện Standards & Checks

`gmap init` giữ `goat/craft/` tối giản bằng cách chỉ tạo `_template.md`, không gắn link cứng từ `LAWS.md` hay `TRAIL.md`. Chỉ kéo về các chuẩn và script kiểm tra mà dự án thực sự cần từ `catalog/` trong repository GoatMap.

## Craft Playbooks tùy chọn (`catalog/craft/` -> `goat/craft/`)

Mỗi file là tài liệu lá không link ra ngoài (`<= 30` dòng), gồm `## When to Use`, `## Standard` và `## Verification`. Bạn có thể thả vào, sửa hoặc xóa tự do trong `goat/craft/` mà không vỡ `markdown-dag`.

| File | Nhóm | Mục đích |
| :--- | :---: | :--- |
| `text-style.md` | Chung | Cấm emoji/icon, dùng tag ASCII (`[PASS]`/`[FAIL]`/`[WARN]`), code/docs tiếng Anh, UTF-8/LF |
| `naming.md` | Chung | Tên file ASCII không dấu/khoảng trắng, `YYYY-MM-DD-<slug>.md`, tùy chỉnh casing theo stack, cấm tên rác |
| `debugging.md` | Chung | Tái hiện lỗi trước, đọc lỗi thật, grep caller, sửa gốc, dọn log tạm, regression test |
| `env-and-config.md` | Chung | Cấm hardcode secret/đường dẫn máy cá nhân, `.env.example`, fail-fast khi thiếu biến |
| `commit.md` | Chung | Conventional Commits, commit tách gọn, duyệt diff trước khi commit |
| `testing.md` | Chung | Test hành vi hai phép thử, expected độc lập, Prove It Fails, ưu tiên code thật thay mock, exit `0`/`1`/`2` |
| `review.md` | Chung | Kiểm checkout sạch, finding bỏ biện minh kèm severity, mutation probe, thang blast-radius, re-review theo fix diff, giữ mở thread human bị bác bỏ |
| `architecture.md` | Chung | Phác 2 phương án, 6 tính chất trạng thái, giảm reader load, idempotency, xóa trước khi thêm, hợp đồng `Consumes:`/`Produces:` |
| `writing.md` | Chung | Vòng đời luật thành check, chọn dạng câu theo loại lỗi, `## When to Use` chỉ ghi trigger, một tên chuẩn, ASCII đúng budget |
| `decisions.md` | Chung | Mẫu hỏi quyết định rõ ràng kèm đánh đổi, khả năng đảo ngược và khuyến nghị |
| `swarm.md` | Chung | Brief giao worker (`Goal`, `Owns:` tách biệt, `Read-only:`, lệnh verify), worktree cách ly, phẳng `depth <= 1`, cấm worker commit, reviewer bỏ biện minh |
| `definition-of-done.md` | Chung | Thanh chất lượng cố định toàn dự án tách biệt với acceptance criteria từng task |
| `security.md` | Chung | Validate tại biên, `shell=False`, containment đường dẫn, xem dữ liệu ngoài là untrusted |
| `citations.md` | `lab` | Đặt tên PDF nguyên văn `YYYY_FirstAuthor_ShortTitle.pdf` nối qua `- **Archive:**`, citekey `author2024keyword` trong `sources.bib` và `findings/` |
| `survey.md` | `lab` | Ưu tiên Q1 rồi hội nghị đầu ngành, ưu tiên 2-3 năm gần nhất (cũ hơn khi nền tảng kèm lý do), lưu tiêu chí, bảng so sánh đồng nhất |
| `data-hygiene.md` | `lab` | Khóa split chống leakage, `data/raw/` bất biến, kiểm tra schema/NaN/trùng lặp, tracked `data/processed/manifest.json` |
| `experiments.md` | `lab` | `data/raw/` bất biến, manifest checksum, một chiều `scripts/` & `notebooks/ -> src/`, lọc số benchmark, `>= 5` lượt xen kẽ báo median và biên độ |
| `stats-and-eval.md` | `lab` | `p`/effect size/CI đầy đủ, hiệu chỉnh nhiều kiểm định, quét ngụy biện thống kê, khóa test split, ngưỡng tái lập `0%`/`5%`/`10%` |
| `notebooks.md` | `lab` | Xóa output `.ipynb` trước commit, notebook mỏng, xuất hình sang `artifacts/` |
| `academic-writing.md` | `lab` | Thang mức khẳng định, bảo vệ từ rào đón, thuật ngữ nhất quán, bỏ từ sáo/xoay vòng từ đồng nghĩa, định nghĩa acronym |

Ví dụ sao chép:

```powershell
Copy-Item path\to\goat-map\catalog\craft\testing.md goat\craft\
Copy-Item path\to\goat-map\catalog\craft\commit.md goat\craft\
```

## Checks tùy chọn (`catalog/checks/` -> `goat/gear/`)

Mọi script trong kho chỉ dùng thư viện chuẩn Python `>= 3.11`, chạy với `shell=False` và tuân thủ exit code `0` (pass), `1` (vi phạm chặn), `2` (lỗi tool/parse). Sao chép vào `goat/gear/` để `gmap check` đầy đủ tự động chạy.

| Script | Phạm vi | Phát hiện gì |
| :--- | :---: | :--- |
| `floor_guard.py` | Diff | Chặn dòng mới thêm `# noqa`, `# type: ignore`, `@ts-ignore`, `@ts-expect-error`, `eslint-disable`, hoặc `except: pass` (không in dòng mã nguồn) |
| `no_emoji_ascii.py` | Chung | Chặn emoji hoặc byte non-ASCII ngoài thư mục bản địa hóa (`website/vi/`, `docs/vi/`, `i18n/`, `locales/`) |
| `no_local_paths.py` | Chung | Chặn hardcode đường dẫn máy cá nhân (`C:\Users\...`, `/Users/...`, `/home/...`, `/mnt/*/Users/...`) trong code/config (không in username) |
| `bib_citekey_parity.py` | `lab` | Ghi chú paper trong `literature/findings/<citekey>.md` chưa có trong `literature/sources.bib` |
| `archive_naming.py` | `lab` | File PDF trong `literature/archive/` sai mẫu `YYYY_FirstAuthor_ShortTitle.pdf`, hoặc finding note thiếu/sai dòng `- **Archive:**` |
| `ipynb_clean.py` | `lab` | File `.ipynb` tracked/non-ignored còn giữ output cell hoặc execution count |
| `one_way_src_boundary.py` | `lab` | Module trong `src/` import ngược từ `scripts` hoặc `notebooks` |

Ví dụ sao chép và chạy thử:

```powershell
Copy-Item path\to\goat-map\catalog\checks\floor_guard.py goat\gear\
gmap check --only gear-checks
```
