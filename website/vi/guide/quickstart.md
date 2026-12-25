# Bắt đầu nhanh

Gắn GoatMap (`0.4.0`) vào bất kỳ Git repository nào chỉ trong vài phút mà không thêm runtime dependency vào dự án.

## Yêu cầu

- Python `>= 3.11`
- Git có sẵn trên `PATH`
- Windows PowerShell 5.1, macOS hoặc Linux

## 1. Cài đặt GoatMap

Clone từ GitHub và cài dạng editable:

```powershell
git clone https://github.com/dieps13/goat-map.git
python -m pip install -e ./goat-map
gmap --version
```

Tên package phân phối là `goat-map`, lệnh CLI là `gmap`. Runtime dependencies: `0` (chỉ dùng stdlib).

## 2. Khởi tạo trong repository

Chọn hồ sơ miền (`prod` hoặc `lab`), chế độ kiểm soát (`cruise`, `guided`, hoặc `strict`) và người rà soát (`human`, `agent`, hoặc `both`):

```powershell
# Mặc định: hồ sơ prod, chế độ guided (2-Gate), reviewer both
gmap init

# Repository nghiên cứu hoặc R&D ứng dụng
gmap init --profile lab --mode guided --reviewer both

# Ưu tiên kết quả nhanh (giữ safety floor và duyệt commit tay)
gmap init --mode cruise --reviewer agent

# Khóa quản trị nghiêm ngặt kèm mở rộng file được bảo vệ
gmap init --mode strict --reviewer both

# Chỉ cục bộ: chỉ tạo trong goat/ và thêm goat/ vào .git/info/exclude
gmap init --local

# Xem trước mọi thao tác dự kiến mà không ghi disk hay sửa git config
gmap init --dry-run

# Ghi đè file sẵn có hoặc thay thế git core.hooksPath đang xung đột
gmap init --force
```

Ở chế độ mặc định, `gmap init` chỉ cập nhật khối `<!-- goat:start -->` / `<!-- goat:end -->` trong `AGENTS.md` và cấu hình `git config core.hooksPath .githooks` nếu chưa có hook xung đột. Dùng `--local` khi muốn giữ 0 thay đổi file tracked trong repo dùng chung.

## 3. Cấu trúc kết quả (`prod` vs `lab`)

Cả hai hồ sơ dùng chung `README.md`, `AGENTS.md`, `.githooks/pre-commit`, `goat/{.gitignore,config.toml,LAWS.md,TRAIL.md,LEGEND.md}`, `goat/craft/_template.md`, `goat/map/{adrs,rfcs/{open,promoted,rejected}}/`, `goat/gear/` và `goat/camp/{logs,cache}/`.

```text
prod (mặc định):                    lab (nghiên cứu & R&D):
goat/                               goat/
|-- craft/                          |-- craft/
|-- map/                            |-- map/
|   |-- specs/                      |   |-- briefs/
|   |   |-- releases/               |   `-- adrs/ rfcs/
|   |   `-- features/               `-- tracks/
|   `-- adrs/ rfcs/                     |-- survey/        # topic.md + notes/
`-- tracks/                             |-- lab/           # plan.md + runs/
    |-- build/                          `-- deliver/       # plan.md + runs/
    `-- debug/                      literature/
                                        |-- sources.bib    # nguồn tracked
                                        |-- archive/       # bản gốc gitignore
                                        |-- surveys/
                                        `-- findings/      # ghi chú lá
```

Với repo `lab` bên ngoài `goat/`, GoatMap khuyến nghị tách riêng `src/<pkg>/` (core có test), `scripts/` (script Python chạy trực tiếp), `notebooks/` (`.ipynb` khám phá/vẽ hình, cả hai một chiều vào `src/`), `configs/`, `data/{raw,processed}/` (`raw/` chỉ đọc kèm `data/manifest.json`), `artifacts/` (gitignore output) và tùy chọn `paper/`.

## 4. Cấu hình `goat/config.toml`

Khai báo `profile`, `mode`, `reviewer`, `[tracks]` tùy chọn và công cụ gốc dưới `[commands]` (`timeout` mặc định `300` giây):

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

GoatMap chạy mọi lệnh với `shell=False` và ánh xạ exit `0` là pass, exit `1` là fail, timeout hoặc exit khác là error. Xem mẫu copy-paste cho Python, TypeScript, Go, Rust và `lab` tại [Ngôn ngữ & Custom Checks](../recipes/index.md).

## 5. Xem trạng thái và chạy kiểm tra

```powershell
# Kiểm tra profile/mode/reviewer, core docs, hooks, camp-guard, works và git
gmap status

# Kèm symbol map tất định gọn nhẹ (nonce-fenced, ngân sách mặc định 2048 byte)
gmap status --map

# Chạy check nhanh cho pre-commit (bỏ qua gear-checks và [commands].full)
gmap check --fast

# Chạy đủ 5 core check cùng [commands].fast và [commands].full
gmap check
```

Thêm `--json` để xuất một đối tượng JSON ASCII duy nhất trong CI hoặc agent harness. Exit code luôn nghiêm ngặt: `0` pass, `1` vi phạm chặn, `2` lỗi.

## 6. Dùng như Agent Skill / Plugin

Đăng ký repository này một lần để AI client tự nhận `skills/goat-map/SKILL.md` và copy thẳng playbook cùng check khởi đầu từ `catalog/`:

| Client | Config / Manifest trong repo |
| :--- | :--- |
| Claude Code | `.claude-plugin/plugin.json` và `.claude-plugin/marketplace.json` |
| Codex | `.codex-plugin/plugin.json` |
| Cursor | `.cursor-plugin/plugin.json` |
| OpenCode | `opencode.json` (`"skills": ["./skills"]`) |
| Gemini CLI / Antigravity | `gemini-extension.json` (kèm `skills/goat-map/SKILL.md`) |

Nếu môi trường chưa hỗ trợ cài plugin trực tiếp, copy thư mục `skills/goat-map/` vào thư mục skill của client (như `.agents/skills/` hoặc `.opencode/skills/`).

## Bước tiếp theo

- Tìm hiểu mô hình 2 trục, sơ đồ DAG và kết quả `lab` tại [Khái niệm cốt lõi](./concepts.md).
- Tra cứu từng lệnh và cờ tại [Tham chiếu CLI](../reference/cli.md).
- Đọc toàn bộ schema `goat/config.toml` và 5 core check tại [Cấu hình & Checks](../reference/gates.md).
