# Tham chiếu CLI

GoatMap (`0.3.1`) chỉ có đúng **3 lệnh**: `init`, `status` và `check`.

## Cờ toàn cục

Dùng được trước hoặc sau tên lệnh:

| Cờ | Mô tả |
| :--- | :--- |
| `-C`, `--directory <dir>` | Chạy như thể bắt đầu bên trong `<dir>` |
| `--json` | Xuất một đối tượng JSON ASCII duy nhất (`ensure_ascii=True`) |
| `--debug` | In traceback Python khi gặp lỗi |
| `--version` | In phiên bản CLI (`0.3.1`) và thoát |

## Exit Code

| Exit Code | Ý nghĩa | Ví dụ thường gặp |
| :---: | :--- | :--- |
| `0` | Pass | Mọi check đều pass, `gmap status` sạch, xem trước `--dry-run` thành công |
| `1` | Vi phạm chặn | Link hỏng, chu trình DAG, `dag-lit-archive-link`, thiếu section bắt buộc, vượt ngân sách dòng/byte, secret, file lạ trong `goat/camp/`, sửa file bảo vệ, lệnh exit `1` |
| `2` | Lỗi tool, config, an toàn hoặc cú pháp | Thiếu hoặc sai `goat/config.toml`, giá trị profile/mode/reviewer sai, thiếu binary, timeout, từ chối symlink, cờ không hợp lệ |

Trạng thái lỗi không bao giờ bị hạ từ `2` xuống `0`.

## `gmap init`

Khởi tạo `README.md`, khối quản lý `AGENTS.md`, Context OS theo hồ sơ trong `goat/`, `LAWS.md`/`TRAIL.md` ghép từ snippet, `goat/config.toml` và `.githooks/pre-commit`.

```text
gmap init [--profile {prod,lab}] [--mode {cruise,guided,strict}] [--reviewer {human,agent,both}] [--local] [--dry-run] [--force]
```

- `--profile {prod,lab}`: Chọn `prod` (mặc định, giao phần mềm) hoặc `lab` (nghiên cứu/R&D với `map/briefs/`, `literature/{surveys,findings,sources.bib,archive/}`, `tracks/{survey,lab,deliver}/`).
- `--mode {cruise,guided,strict}`: Chọn `cruise` (không cổng giữa chừng, giữ safety floor, duyệt commit tay), `guided` (mặc định, tự chủ 2 cổng) hoặc `strict` (mở rộng file được bảo vệ và bắt buộc bằng chứng xác minh).
- `--reviewer {human,agent,both}`: Chọn `human`, `agent` hoặc `both` (mặc định `both` cho `guided`/`strict`, `agent` cho `cruise`).
- `--local`: Chỉ tạo bên trong `goat/`, thêm `goat/` vào `.git/info/exclude`, giữ nguyên `README.md`, `AGENTS.md` và git hooks.
- `--dry-run`: Xem trước mọi thao tác mà không ghi file hay thay đổi git config.
- `--force`: Ghi đè file đã có và cập nhật `git config core.hooksPath` hoặc `hooks/pre-commit` đang xung đột.

## `gmap status`

Chụp trạng thái chỉ đọc hiển thị `profile`, `mode`, `reviewer` đang dùng, sức khỏe repo, trạng thái suy diễn `goat/tracks/`, thông tin git và symbol map tùy chọn. Không bao giờ xóa file trong `goat/camp/`.

```text
gmap status [--all] [--map]
```

- Mặc định: Chạy kiểm tra chỉ đọc (`config`, `core-docs`, `hooks`, `camp-guard`, `tracks`), hiển thị `profile`/`mode`/`reviewer` đang bật, báo branch hiện tại, số file dirty, tối đa 3 commit gần nhất và liệt kê work item đang mở (khác `DONE`).
- `--all`: Hiển thị cả các mục `DONE` trong `goat/tracks/`.
- `--map`: Đính kèm symbol map tất định gọn nhẹ bọc trong content-hash nonce fence (`<<<GOAT_MAP:<nonce>>>>` ... `<<<END_GOAT_MAP:<nonce>>>>`, ngân sách mặc định `2048` byte UTF-8).

## `gmap check`

Chạy 5 core check và các lệnh cấu hình dưới `[commands]` trong `goat/config.toml`.

```text
gmap check [--fast] [--only <id>] [--allow-protected]
```

- Mặc định (full): Chạy đủ 5 core check (`markdown-dag`, `camp-guard`, `safety`, `protected-files`, `gear-checks`) cộng `[commands].fast` và `[commands].full`.
- `--fast`: Chế độ nhanh dùng cho `.githooks/pre-commit`. Chạy `markdown-dag`, `camp-guard`, `safety`, `protected-files` và `[commands].fast` (bỏ qua `gear-checks` và `[commands].full`).
- `--only <id>`: Chỉ chạy một core check ID hoặc một command ID trong `[commands]`.
- `--allow-protected`: Cho phép thay đổi file khớp `[protected].files`.

## Biến môi trường ghi đè

| Biến | Tác dụng |
| :--- | :--- |
| `GOAT_ALLOW_PROTECTED=1` | Tương đương truyền `--allow-protected` vào `gmap check` (được `.githooks/pre-commit` hỗ trợ). Chỉ đặt khi con người đã phê duyệt. |

## Định dạng đầu ra

Đầu ra văn bản mặc định dùng thẻ ASCII (`[PASS]`, `[FAIL]`, `[ERR]`, `[SKIP]`):

```text
[FAIL] markdown-dag goat/map/briefs/methodology.md:12 | dag-lit-archive-link (Relative link into literature/archive/ forbidden) | fix: Cite the paper by backtick citekey matching literature/sources.bib
[PASS] camp-guard (0 issues, 0.01s)
SUMMARY: FAIL (1 passed, 1 failed, 0 errors)
```

Với `--json`, `gmap init` và `gmap check` xuất một đối tượng JSON ASCII duy nhất (`schema_version: 2`):

```json
{
  "schema_version": 2,
  "status": "pass",
  "exit_code": 0,
  "stage": "fast",
  "checks": [
    {
      "id": "markdown-dag",
      "status": "pass",
      "duration_ms": 18,
      "findings": []
    }
  ]
}
```

Với `--json`, `gmap status` xuất `schema_version: 2`, `stage: "status"`, `profile`, `mode`, `reviewer`, `health`, `tracks`, `repo` và trường tùy chọn `map` (khi có `--map`).

## Xem thêm

- [Cấu hình & Checks](./gates.md)
- [Ngôn ngữ & Custom Checks](../recipes/index.md)
