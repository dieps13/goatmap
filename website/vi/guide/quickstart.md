# Bắt đầu nhanh

Gắn Vibe (`0.3.0`) vào bất kỳ Git repository nào chỉ trong vài phút mà không thêm runtime dependency vào dự án.

## Yêu cầu

- Python `>= 3.11`
- Git có sẵn trên `PATH`
- Windows PowerShell 5.1, macOS hoặc Linux

## 1. Cài đặt Vibe

Clone từ GitHub và cài dạng editable:

```powershell
git clone https://github.com/dieps13/vibe.git
python -m pip install -e ./vibe
vibe --version
```

Tên package phân phối là `vibe-harness`, lệnh CLI là `vibe`. Runtime dependencies: `0` (chỉ dùng stdlib).

## 2. Khởi tạo trong repository

Chọn hồ sơ miền (`prod` hoặc `lab`), chế độ kiểm soát (`cruise`, `guided`, hoặc `strict`) và người rà soát (`human`, `agent`, hoặc `both`):

```powershell
# Mặc định: hồ sơ prod, chế độ guided (2-Gate), reviewer both
vibe init

# Repository nghiên cứu hoặc R&D ứng dụng
vibe init --profile lab --mode guided --reviewer both

# Ưu tiên kết quả nhanh (giữ safety floor và duyệt commit tay)
vibe init --mode cruise --reviewer agent

# Khóa quản trị nghiêm ngặt kèm mở rộng file được bảo vệ
vibe init --mode strict --reviewer both

# Chỉ cục bộ: chỉ tạo trong vibe/ và thêm vibe/ vào .git/info/exclude
vibe init --local

# Xem trước mọi thao tác dự kiến mà không ghi disk hay sửa git config
vibe init --dry-run

# Ghi đè file sẵn có hoặc thay thế git core.hooksPath đang xung đột
vibe init --force
```

Ở chế độ mặc định, `vibe init` chỉ cập nhật khối `<!-- vibe:start -->` / `<!-- vibe:end -->` trong `AGENTS.md` và cấu hình `git config core.hooksPath .githooks` nếu chưa có hook xung đột. Dùng `--local` khi muốn giữ 0 thay đổi file tracked trong repo dùng chung.

## 3. Cấu trúc kết quả (`prod` vs `lab`)

Cả hai hồ sơ dùng chung `README.md`, `AGENTS.md`, `.githooks/pre-commit`, `vibe/{.gitignore,config.toml,RULES.md,PROCESS.md,TERMS.md}`, `vibe/docs/{stds,adrs,rfcs/{open,promoted,rejected}}/`, `vibe/tools/checks/` và `vibe/tmp/{logs,cache}/`.

```text
prod (mặc định):                    lab (nghiên cứu & R&D):
vibe/                               vibe/
|-- docs/                           |-- docs/
|   |-- specs/                      |   |-- briefs/
|   |   |-- releases/               |   `-- stds/ adrs/ rfcs/
|   |   `-- features/               |-- refs/
|   |-- stds/ adrs/ rfcs/           |   |-- sources.bib    # nguồn tracked
`-- works/                          |   |-- pdfs/          # gitignore
    |-- build/                      |   |-- surveys/
    `-- debug/                      |   `-- papers/        # ghi chú lá
                                    `-- works/
                                        |-- survey/        # topic.md + notes/
                                        |-- lab/           # plan.md + runs/
                                        `-- deliver/       # plan.md + runs/
```

Với repo `lab` bên ngoài `vibe/`, Vibe khuyến nghị tách riêng `src/<pkg>/` (core có test), `scripts/` (script Python chạy trực tiếp), `notebooks/` (`.ipynb` khám phá/vẽ hình, cả hai một chiều vào `src/`), `configs/`, `data/{raw,processed}/` (`raw/` chỉ đọc kèm `data/manifest.json`), `artifacts/` (gitignore output) và tùy chọn `paper/`.

## 4. Cấu hình `vibe/config.toml`

Khai báo `profile`, `mode`, `reviewer`, `[works]` tùy chọn và công cụ gốc dưới `[commands]` (`timeout` mặc định `300` giây):

```toml
version = 2
profile = "prod"
mode = "guided"
reviewer = "both"

[commands]
fast = [
  { id = "lint", cmd = ["ruff", "check", "."], timeout = 60 },
]
full = [
  { id = "typecheck", cmd = ["pyright"], timeout = 120 },
  { id = "tests", cmd = ["pytest", "-q"], timeout = 600 },
]
```

Vibe chạy mọi lệnh với `shell=False` và ánh xạ exit `0` là pass, exit `1` là fail, timeout hoặc exit khác là error. Xem mẫu copy-paste cho Python, TypeScript, Go, Rust và `lab` tại [Ngôn ngữ & Custom Checks](../recipes/index.md).

## 5. Xem trạng thái và chạy kiểm tra

```powershell
# Kiểm tra profile/mode/reviewer, core docs, hooks, tmp-guard, works và git
vibe status

# Kèm symbol map tất định gọn nhẹ (nonce-fenced, ngân sách mặc định 2048 byte)
vibe status --map

# Chạy check nhanh cho pre-commit (bỏ qua tools-checks và [commands].full)
vibe check --fast

# Chạy đủ 5 core check cùng [commands].fast và [commands].full
vibe check
```

Thêm `--json` để xuất một đối tượng JSON ASCII duy nhất trong CI hoặc agent harness. Exit code luôn nghiêm ngặt: `0` pass, `1` vi phạm chặn, `2` lỗi.

## Bước tiếp theo

- Tìm hiểu mô hình 2 trục, sơ đồ DAG và kết quả `lab` tại [Khái niệm cốt lõi](./concepts.md).
- Tra cứu từng lệnh và cờ tại [Tham chiếu CLI](../reference/cli.md).
- Đọc toàn bộ schema `vibe/config.toml` và 5 core check tại [Cấu hình & Checks](../reference/gates.md).
