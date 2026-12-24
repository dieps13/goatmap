# Bắt đầu nhanh

Gắn Vibe v2 (`0.2.0`) vào bất kỳ Git repository nào chỉ trong vài phút mà không thêm dependency vào dự án.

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

Chạy bên trong Git repository mục tiêu:

```powershell
# Mặc định: README.md, khối quản lý AGENTS.md, vibe/ và .githooks/pre-commit
vibe init

# Chỉ cục bộ: chỉ tạo trong vibe/ và thêm vibe/ vào .git/info/exclude
vibe init --local

# Xem trước mọi thao tác dự kiến mà không ghi disk hay sửa git config
vibe init --dry-run

# Ghi đè file sẵn có hoặc thay thế git core.hooksPath đang xung đột
vibe init --force
```

Ở chế độ mặc định, `vibe init` chỉ cập nhật khối `<!-- vibe:start -->` / `<!-- vibe:end -->` trong `AGENTS.md` và cấu hình `git config core.hooksPath .githooks` nếu chưa có hook xung đột. Dùng `--local` khi muốn giữ 0 thay đổi file tracked trong repo dùng chung.

## 3. Cấu trúc thư mục `vibe/`

```text
.
|-- README.md                       # Điểm vào cho người (bỏ qua khi dùng --local)
|-- AGENTS.md                       # Router tĩnh cho agent (bỏ qua khi dùng --local)
|-- .githooks/pre-commit            # Chạy vibe check --fast (bỏ qua ở chế độ local)
`-- vibe/
    |-- .gitignore                  # Bỏ qua tmp/
    |-- config.toml                 # Cấu hình version = 2
    |-- RULES.md                    # Luật cứng được bảo vệ
    |-- PROCESS.md                  # Quy trình làm việc và các cổng
    |-- TERMS.md                    # Từ vựng chung (tài liệu lá)
    |-- docs/
    |   |-- stds/                   # Playbook mở khi cần (tài liệu lá)
    |   |-- specs/
    |   |   |-- releases/           # Danh mục phạm vi release
    |   |   `-- features/           # Hợp đồng tính năng chuẩn tắc
    |   |-- adrs/                   # Quyết định kiến trúc chỉ ghi nối
    |   `-- rfcs/
    |       |-- open/               # Đề xuất đang cách ly
    |       |-- promoted/           # RFC đã duyệt (tài liệu lá)
    |       `-- rejected/           # RFC bị từ chối (tài liệu lá)
    |-- works/
    |   |-- build/                  # plan.md + runs/*.md chỉ ghi nối
    |   `-- debug/                  # issue.md + notes/*.md chỉ ghi nối
    |-- tools/
    |   `-- checks/                 # Script *.py kiểm tra riêng của repo
    `-- tmp/
        |-- logs/                   # Chỉ *.log do CLI sở hữu
        `-- cache/                  # Chỉ *.json do CLI sở hữu
```

## 4. Cấu hình `[commands]` trong `vibe/config.toml`

Khai báo công cụ gốc của repo dưới `[commands]` với `timeout` tùy chọn tính bằng giây (mặc định `300`):

```toml
version = 2

[commands]
fast = [
  { id = "lint", cmd = ["ruff", "check", "."], timeout = 60 },
]
full = [
  { id = "typecheck", cmd = ["pyright"], timeout = 120 },
  { id = "tests", cmd = ["pytest", "-q"], timeout = 600 },
]
```

Vibe chạy mọi lệnh với `shell=False` và ánh xạ exit `0` là pass, exit `1` là fail, timeout hoặc exit khác là error. Xem mẫu copy-paste cho Python, TypeScript, Go và Rust tại [Ngôn ngữ & Custom Checks](../recipes/index.md).

## 5. Xem trạng thái và chạy kiểm tra

```powershell
# Kiểm tra config, core docs, hooks, tmp-guard, trạng thái works và git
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

- Tìm hiểu DAG Markdown và tự chủ 2 cổng tại [Khái niệm cốt lõi](./concepts.md).
- Tra cứu từng lệnh và cờ tại [Tham chiếu CLI](../reference/cli.md).
- Đọc toàn bộ schema `vibe/config.toml` và 5 core check tại [Cấu hình & Checks](../reference/gates.md).
