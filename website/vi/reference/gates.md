# Tham chiếu Cấu hình & Checks

Toàn bộ cấu hình nằm trong `vibe/config.toml` theo schema `version = 2` (mở rộng ở `0.3.0` với `profile`, `mode`, `reviewer` và `[works]` tùy chọn). TOML sai cú pháp, sai version, sai giá trị enum, sai kiểu dữ liệu, trùng command ID hoặc trùng tên core check đều fail closed với exit `2`.

## Schema `vibe/config.toml` (`version = 2`)

```toml
version = 2
profile = "prod"
mode = "guided"
reviewer = "both"

[budgets]
agents_max_lines = 80
rules_max_lines = 100
process_max_lines = 120
terms_max_lines = 100
max_bytes = 20000

[dag]
enforce = true

[protected]
files = ["vibe/config.toml", "vibe/RULES.md", ".githooks/*"]

[tmp]
ttl_days = 7

# Ghi đè track tùy chọn (mặc định theo profile)
[works]
plan_tracks = ["build"]
log_tracks = ["debug"]
lab_tracks = []

[commands]
fast = [
  { id = "lint", cmd = ["ruff", "check", "."], timeout = 60 },
]
full = [
  { id = "tests", cmd = ["pytest", "-q"], timeout = 600 },
]
```

## Các khóa cấu hình

| Mục / Khóa | Kiểu | Mặc định | Mô tả |
| :--- | :---: | :---: | :--- |
| `version` | `int` | `2` | Phiên bản schema bắt buộc (đúng số `2`) |
| `profile` | `str` | `"prod"` | Hồ sơ miền: `"prod"` hoặc `"lab"` |
| `mode` | `str` | `"guided"` | Chế độ kiểm soát: `"cruise"`, `"guided"` hoặc `"strict"` |
| `reviewer` | `str` | `"both"` (`"agent"` ở `cruise`) | Chính sách reviewer: `"human"`, `"agent"` hoặc `"both"` |
| `budgets.agents_max_lines` | `int` dương | `80` | Số dòng tối đa cho `AGENTS.md` |
| `budgets.rules_max_lines` | `int` dương | `100` | Số dòng tối đa cho `vibe/RULES.md` |
| `budgets.process_max_lines` | `int` dương | `120` | Số dòng tối đa cho `vibe/PROCESS.md` |
| `budgets.terms_max_lines` | `int` dương | `100` | Số dòng tối đa cho `vibe/TERMS.md` |
| `budgets.max_bytes` | `int` dương | `20000` | Dung lượng byte UTF-8 tối đa cho mỗi file cốt lõi |
| `dag.enforce` | `bool` | `true` | Bật kiểm tra DAG Markdown một chiều theo hồ sơ và DFS chu trình |
| `protected.files` | `list[str]` | `["vibe/config.toml", "vibe/RULES.md", ".githooks/*"]` | Mẫu glob không phân biệt hoa thường do `protected-files` bảo vệ (`strict` thêm `vibe/PROCESS.md`) |
| `tmp.ttl_days` | `int` không âm | `7` | Số ngày lưu file trong `vibe/tmp/` (`0` tắt dọn dẹp) |
| `works.plan_tracks` | `list[str]` | `prod`: `["build"]`; `lab`: `["lab", "deliver"]` | Các track theo plan (`plan.md` + `runs/*.md`) |
| `works.log_tracks` | `list[str]` | `prod`: `["debug"]`; `lab`: `["survey"]` | Các track theo log (`issue.md` hoặc `topic.md` + `notes/*.md`) |
| `works.lab_tracks` | `list[str]` | `prod`: `[]`; `lab`: `["lab"]` | Tập con của `plan_tracks` nhận `confirmed`/`disproved`/`inconclusive` |
| `commands.fast` | `list[table]` | `[]` | Các lệnh chạy trong cả `vibe check --fast` và `vibe check` |
| `commands.full` | `list[table]` | `[]` | Các lệnh chỉ chạy trong `vibe check` đầy đủ (hoặc qua `--only <id>`) |
| `commands.*[].id` | `str` khác rỗng | bắt buộc | ID duy nhất, không được trùng với 5 core check ID |
| `commands.*[].cmd` | `list[str]` | bắt buộc | Mảng executable và tham số, chạy với `shell=False` |
| `commands.*[].timeout` | `int`/`float` dương | `300.0` | Timeout riêng từng lệnh theo giây (kill cả process tree khi quá hạn) |

## 5 Core Checks

| Check ID | Chạy trong `--fast` | Chạy trong Full | Mục đích |
| :--- | :---: | :---: | :--- |
| `markdown-dag` | Có | Có | Kiểm tra link `.md` tương đối, anchor, code fence đóng đủ, sơ đồ DAG `prod`/`lab`, DFS chu trình, ngân sách, cấm `Status:` trong RFC, `## Decision` trong ADR, `## Acceptance Criteria` trong feature spec, `protocol-missing-section` (theo từng thư mục protocol), `lit-missing-section` và `dag-refs-pdf-link` (loại trừ `vibe/tmp/` và `vibe/refs/pdfs/`) |
| `tmp-guard` | Có | Có | Ép whitelist `vibe/tmp/logs/*.log` và `vibe/tmp/cache/*.json`, báo lỗi file/thư mục lạ hoặc hardlink (`tmp-foreign-file`), và dọn file hợp lệ quá hạn `tmp.ttl_days` |
| `safety` | Có | Có | Quét file tracked, non-ignored và `vibe/` (trừ `vibe/tmp/`; bỏ qua quét nội dung toàn bộ `vibe/refs/pdfs/` và chỉ kiểm tra header prefix) tìm file nhạy cảm, secret và Unicode ẩn/bidi mà không in giá trị secret |
| `protected-files` | Có | Có | Fail khi git có thay đổi `M`, `D`, `R`, `T` khớp `protected.files` trừ khi truyền `--allow-protected` hoặc đặt `VIBE_ALLOW_PROTECTED=1` |
| `tools-checks` | Không | Có | Tự động tìm và chạy tuần tự các script `vibe/tools/checks/*.py` của repo với `shell=False`, kiểm tra containment và timeout mặc định 30 giây |

## Bảng DAG cho hồ sơ `lab`

Các cạnh dùng chung (`README`, `AGENTS`, `PROCESS`, `RULES`, `TERMS`, `STDS`, `RFC_OPEN`, `RFC_PROMOTED`, `RFC_REJECTED`, `OTHER`) giống hệt `prod`. Các cạnh miền trong chế độ `lab`:

| Nhóm nguồn | Đường dẫn | Đích liên kết hợp lệ |
| :--- | :--- | :--- |
| `WORKS` | `vibe/works/` | `PROTOCOL`, `ADR`, `LIT_SURVEY`, `LIT_PAPER`, `STDS`, cùng work item |
| `PROTOCOL` | `vibe/docs/protocol/` | `PROTOCOL`, `ADR`, `LIT_SURVEY`, `LIT_PAPER`, `STDS` |
| `ADR` | `vibe/docs/adrs/` | `ADR` (cũ hơn hoặc cùng ngày phi chu trình), `LIT_SURVEY`, `LIT_PAPER`, `RFC_PROMOTED` |
| `LIT_SURVEY` | `vibe/docs/lit/surveys/` | `LIT_SURVEY`, `LIT_PAPER` |
| `LIT_PAPER` | `vibe/docs/lit/papers/` | Không (tài liệu lá) |

## Lệnh cấu hình trong `[commands]`

Sau khi chạy core check, `vibe check` chạy tuần tự các lệnh trong cấu hình:

- `vibe check --fast` chạy `commands.fast`.
- `vibe check` chạy `commands.fast` rồi đến `commands.full`.
- `vibe check --only <id>` chạy riêng một core check hoặc một command bất kể thuộc nhóm nào.

Chuẩn hóa kết quả:

- Exit `0`: `pass`
- Exit `1`: `fail` (vi phạm chặn, hiển thị dòng đầu tiên đã lọc ký tự điều khiển)
- Thiếu executable, timeout hoặc exit code khác: `error` (exit `2`)

## Xem thêm

- [Ngôn ngữ & Custom Checks](../recipes/index.md)
