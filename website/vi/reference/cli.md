# Tham chiếu CLI

Vibe v2 (`0.2.0`) chỉ có đúng **3 lệnh**: `init`, `status` và `check`.

## Cờ toàn cục

Dùng được trước hoặc sau tên lệnh:

| Cờ | Mô tả |
| :--- | :--- |
| `-C`, `--directory <dir>` | Chạy như thể bắt đầu bên trong `<dir>` |
| `--json` | Xuất một đối tượng JSON ASCII duy nhất (`ensure_ascii=True`) |
| `--debug` | In traceback Python khi gặp lỗi |
| `--version` | In phiên bản CLI (`0.2.0`) và thoát |

## Exit Code

| Exit Code | Ý nghĩa | Ví dụ thường gặp |
| :---: | :--- | :--- |
| `0` | Pass | Mọi check đều pass, `vibe status` sạch, xem trước `--dry-run` thành công |
| `1` | Vi phạm chặn | Link hỏng, chu trình DAG, vượt ngân sách dòng/byte, secret, file lạ trong `vibe/tmp/`, sửa file bảo vệ, lệnh exit `1` |
| `2` | Lỗi tool, config, an toàn hoặc cú pháp | Thiếu hoặc sai `vibe/config.toml`, thiếu binary, timeout, từ chối symlink, cờ không hợp lệ |

Trạng thái lỗi không bao giờ bị hạ từ `2` xuống `0`.

## `vibe init`

Khởi tạo `README.md`, khối quản lý `AGENTS.md`, Markdown Context OS trong `vibe/`, `vibe/config.toml` và `.githooks/pre-commit`.

```text
vibe init [--local] [--dry-run] [--force]
```

- `--local`: Chỉ tạo bên trong `vibe/`, thêm `vibe/` vào `.git/info/exclude`, giữ nguyên `README.md`, `AGENTS.md` và git hooks.
- `--dry-run`: Xem trước mọi thao tác mà không ghi file hay thay đổi git config.
- `--force`: Ghi đè file đã có và cập nhật `git config core.hooksPath` hoặc `hooks/pre-commit` đang xung đột.

## `vibe status`

Chụp trạng thái chỉ đọc gồm sức khỏe repo, trạng thái suy diễn `vibe/works/`, thông tin git và symbol map tùy chọn. Không bao giờ xóa file trong `vibe/tmp/`.

```text
vibe status [--all] [--map]
```

- Mặc định: Chạy kiểm tra chỉ đọc (`config`, `core-docs`, `hooks`, `tmp-guard`, `works`), báo branch hiện tại, số file dirty, tối đa 3 commit gần nhất và liệt kê work item đang mở (khác `DONE`).
- `--all`: Hiển thị cả các mục `DONE` trong `vibe/works/`.
- `--map`: Đính kèm symbol map tất định gọn nhẹ bọc trong content-hash nonce fence (`<<<VIBE_MAP:<nonce>>>>` ... `<<<END_VIBE_MAP:<nonce>>>>`, ngân sách mặc định `2048` byte UTF-8).

## `vibe check`

Chạy 5 core check và các lệnh cấu hình dưới `[commands]` trong `vibe/config.toml`.

```text
vibe check [--fast] [--only <id>] [--allow-protected]
```

- Mặc định (full): Chạy đủ 5 core check (`markdown-dag`, `tmp-guard`, `safety`, `protected-files`, `tools-checks`) cộng `[commands].fast` và `[commands].full`.
- `--fast`: Chế độ nhanh dùng cho `.githooks/pre-commit`. Chạy `markdown-dag`, `tmp-guard`, `safety`, `protected-files` và `[commands].fast` (bỏ qua `tools-checks` và `[commands].full`).
- `--only <id>`: Chỉ chạy một core check ID hoặc một command ID trong `[commands]`.
- `--allow-protected`: Cho phép thay đổi file khớp `[protected].files`.

## Biến môi trường ghi đè

| Biến | Tác dụng |
| :--- | :--- |
| `VIBE_ALLOW_PROTECTED=1` | Tương đương truyền `--allow-protected` vào `vibe check` (được `.githooks/pre-commit` hỗ trợ). Chỉ đặt khi con người đã phê duyệt. |

## Định dạng đầu ra

Đầu ra văn bản mặc định dùng thẻ ASCII (`[PASS]`, `[FAIL]`, `[ERR]`, `[SKIP]`):

```text
[FAIL] markdown-dag vibe/RULES.md:14 | dag-forbidden-link (DAG forbids RULES -> ADR link) | fix: Follow one-way layer order or mention the path in backticks
[PASS] tmp-guard (0 issues, 0.01s)
SUMMARY: FAIL (1 passed, 1 failed, 0 errors)
```

Với `--json`, `vibe init` và `vibe check` xuất một đối tượng JSON ASCII duy nhất (`schema_version: 2`):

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

Với `--json`, `vibe status` xuất `schema_version: 2`, `stage: "status"`, `health`, `works`, `repo` và trường tùy chọn `map` (khi có `--map`).

## Xem thêm

- [Cấu hình & Checks](./gates.md)
- [Ngôn ngữ & Custom Checks](../recipes/index.md)
