# Thư viện Standards & Checks

`gmap init` giữ `goat/docs/stds/` tối giản bằng cách chỉ tạo `_template.md`, không gắn link cứng từ `RULES.md` hay `PROCESS.md`. Chỉ kéo về các chuẩn và script kiểm tra mà dự án thực sự cần từ `catalog/` trong repository GoatMap.

## Standards tùy chọn (`catalog/stds/` -> `goat/docs/stds/`)

Mỗi file là tài liệu lá không link ra ngoài (`<= 30` dòng), gồm `## When to Use`, `## Standard` và `## Verification`. Bạn có thể thả vào, sửa hoặc xóa tự do trong `goat/docs/stds/` mà không vỡ `markdown-dag`.

| File | Nhóm | Mục đích |
| :--- | :---: | :--- |
| `commit.md` | Chung | Conventional Commits, commit tách gọn, duyệt diff trước khi commit |
| `testing.md` | Chung | Test hành vi hai phép thử, expected độc lập, Prove It Fails, ưu tiên code thật thay mock, exit `0`/`1`/`2` |
| `review.md` | Chung | Kiểm checkout sạch, finding bỏ biện minh kèm severity, mutation probe, thang blast-radius, re-review theo fix diff, giữ mở thread human bị bác bỏ |
| `architecture.md` | Chung | Phác 2 phương án, 6 tính chất trạng thái, giảm reader load, idempotency, xóa trước khi thêm, hợp đồng `Consumes:`/`Produces:` |
| `writing.md` | Chung | Vòng đời luật thành check, chọn dạng câu theo loại lỗi, `## When to Use` chỉ ghi trigger, một tên chuẩn, ASCII đúng budget |
| `decisions.md` | Chung | Mẫu hỏi quyết định rõ ràng kèm đánh đổi, khả năng đảo ngược và khuyến nghị |
| `swarm.md` | Chung | Tách trạng thái trước khi khóa, điều phối phẳng (`<= 1`), bàn giao qua đường dẫn file, fan-out vs tranh biện, reviewer bỏ biện minh |
| `definition-of-done.md` | Chung | Thanh chất lượng cố định toàn dự án tách biệt với acceptance criteria từng task |
| `security.md` | Chung | Validate tại biên, `shell=False`, containment đường dẫn, xem dữ liệu ngoài là untrusted |
| `citations.md` | `lab` | Citekey chuẩn `author2024keyword` đồng bộ `goat/refs/{sources.bib,papers/,pdfs/}` |
| `experiments.md` | `lab` | `data/raw/` bất biến, manifest checksum, một chiều `scripts/` & `notebooks/ -> src/`, lọc số benchmark, `>= 5` lượt xen kẽ báo median và biên độ |
| `notebooks.md` | `lab` | Xóa output `.ipynb` trước commit, notebook mỏng, xuất hình sang `artifacts/` |

Ví dụ sao chép:

```powershell
Copy-Item path\to\gmap\catalog\stds\testing.md gmap\docs\stds\
Copy-Item path\to\gmap\catalog\stds\commit.md gmap\docs\stds\
```

## Checks tùy chọn (`catalog/checks/` -> `goat/tools/checks/`)

Mọi script trong kho chỉ dùng thư viện chuẩn Python `>= 3.11`, chạy với `shell=False` và tuân thủ exit code `0` (pass), `1` (vi phạm chặn), `2` (lỗi tool/parse). Sao chép vào `goat/tools/checks/` để `gmap check` đầy đủ tự động chạy.

| Script | Phạm vi | Phát hiện gì |
| :--- | :---: | :--- |
| `floor_guard.py` | Diff | Chặn dòng mới thêm `# noqa`, `# type: ignore`, `@ts-ignore`, `@ts-expect-error`, `eslint-disable`, hoặc `except: pass` (không in dòng mã nguồn) |
| `bib_citekey_parity.py` | `lab` | Ghi chú paper trong `goat/refs/papers/<citekey>.md` chưa có trong `goat/refs/sources.bib` |
| `ipynb_clean.py` | `lab` | File `.ipynb` tracked/non-ignored còn giữ output cell hoặc execution count |
| `one_way_src_boundary.py` | `lab` | Module trong `src/` import ngược từ `scripts` hoặc `notebooks` |

Ví dụ sao chép và chạy thử:

```powershell
Copy-Item path\to\gmap\catalog\checks\floor_guard.py gmap\tools\checks\
gmap check --only tools-checks
```
