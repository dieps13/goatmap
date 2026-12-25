# Ngôn ngữ & Custom Checks

Các cấu hình `goat/config.toml` (`version = 2`, GoatMap `0.3.1`) copy-paste cho ngôn ngữ giao phần mềm và repo nghiên cứu `lab`, kèm cách thêm check riêng của repository trong `goat/tools/checks/*.py`. GoatMap không kèm plugin ngôn ngữ và chạy trực tiếp mọi công cụ với `shell=False`.

Xem kho playbook tùy chọn cho `goat/docs/stds/` và các check Python copy dùng ngay tại [Thư viện Standards & Checks](./catalog.md).

## Python

```toml
version = 2
profile = "prod"
mode = "guided"
reviewer = "both"

[protected]
files = ["goat/config.toml", "goat/RULES.md", ".githooks/*", "pyproject.toml"]

[commands]
fast = [
  { id = "ruff", cmd = ["ruff", "check", "."], timeout = 60 },
]
full = [
  { id = "pyright", cmd = ["pyright"], timeout = 120 },
  { id = "pytest", cmd = ["pytest", "-q"], timeout = 600 },
]
```

## Nghiên cứu / Lab (`profile = "lab"`)

```toml
version = 2
profile = "lab"
mode = "guided"
reviewer = "both"

[protected]
files = ["goat/config.toml", "goat/RULES.md", ".githooks/*"]

[works]
plan_tracks = ["lab", "deliver"]
log_tracks = ["survey"]
lab_tracks = ["lab"]

[commands]
fast = [
  { id = "ruff", cmd = ["ruff", "check", "src", "scripts", "tests"], timeout = 60 },
]
full = [
  { id = "smoke", cmd = ["pytest", "-q", "tests"], timeout = 300 },
]
```

Lưu PDF toàn văn tại `goat/refs/pdfs/<citekey>.pdf` (gitignore), đăng ký metadata một lần trong `goat/refs/sources.bib`, và viết ghi chú nguyên tử đã chưng cất dưới `goat/refs/papers/<citekey>.md`.

## TypeScript

```toml
version = 2
profile = "prod"
mode = "guided"
reviewer = "both"

[protected]
files = ["goat/config.toml", "goat/RULES.md", ".githooks/*", "package.json", "tsconfig.json"]

[commands]
fast = [
  { id = "tsc", cmd = ["npx", "--no-install", "tsc", "--noEmit"], timeout = 120 },
  { id = "eslint", cmd = ["npx", "--no-install", "eslint", "."], timeout = 120 },
]
full = [
  { id = "vitest", cmd = ["npx", "--no-install", "vitest", "run"], timeout = 300 },
]
```

Trong CI, cài dependency với lifecycle script bị tắt: `npm ci --ignore-scripts`.

## Go

```toml
version = 2
profile = "prod"
mode = "guided"
reviewer = "both"

[protected]
files = ["goat/config.toml", "goat/RULES.md", ".githooks/*", "go.mod", "go.sum"]

[commands]
fast = [
  { id = "go-vet", cmd = ["go", "vet", "./..."], timeout = 120 },
  { id = "golangci-lint", cmd = ["golangci-lint", "run"], timeout = 180 },
]
full = [
  { id = "go-test", cmd = ["go", "test", "-race", "./..."], timeout = 600 },
]
```

## Rust

```toml
version = 2
profile = "prod"
mode = "guided"
reviewer = "both"

[protected]
files = ["goat/config.toml", "goat/RULES.md", ".githooks/*", "Cargo.toml", "Cargo.lock"]

[commands]
fast = [
  { id = "cargo-fmt", cmd = ["cargo", "fmt", "--check"], timeout = 60 },
  { id = "cargo-clippy", cmd = ["cargo", "clippy", "--all-targets", "--locked", "--", "-D", "warnings"], timeout = 300 },
]
full = [
  { id = "cargo-test", cmd = ["cargo", "test", "--locked"], timeout = 600 },
]
```

## Check riêng của repository (`goat/tools/checks/*.py`)

Biến các lỗi lặp lại khi review thành check tự động thay vì thêm văn bản dài vào `goat/RULES.md`. Đặt script Python độc lập trong `goat/tools/checks/*.py`; core check `tools-checks` sẽ tự tìm và chạy theo thứ tự tên file khi chạy `gmap check` đầy đủ (hoặc chạy riêng với `gmap check --only tools-checks`).

Hợp đồng exit code cho mọi script:

- Exit `0`: pass
- Exit `1`: vi phạm chặn (dòng đầu tiên khác rỗng trên stderr hoặc stdout được lấy làm thông điệp)
- Exit `2`, mã khác hoặc timeout (mặc định `30s`): lỗi công cụ
- Không dùng `shell=True`, luôn chỉ định UTF-8 và chỉ thao tác trong thư mục gốc repo

Ví dụ `goat/tools/checks/01_no_todo_without_issue.py`:

```python
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
TARGET_DIR = ROOT / "src"


def main() -> int:
    for path in sorted(TARGET_DIR.rglob("*.py")):
        for lineno, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
            if "TODO" in line and "#" not in line:
                rel = path.relative_to(ROOT).as_posix()
                print(f"{rel}:{lineno}: TODO must reference an issue ID (#123)")
                return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
```

Chạy kiểm tra ngay bằng:

```powershell
gmap check --only tools-checks
```

## Chạy riêng một lệnh

Kiểm thử nhanh từng mục trong `[commands]` mà không cần chạy toàn bộ bộ check:

```powershell
gmap check --only lint
gmap check --only tests --json
```
