# Khái niệm cốt lõi

Vibe v2 (`0.2.0`) kết hợp **Markdown Context OS** có cấu trúc dưới `vibe/` với **CLI kiểm tra 3 lệnh** tối giản (`init`, `status`, `check`).

## Nguyên lý thiết kế

- **Zero runtime dependencies:** Core chỉ dùng thư viện chuẩn Python `>= 3.11`.
- **Bề mặt CLI tối giản:** Đúng 3 lệnh: `init`, `status` và `check`.
- **Kiểm chứng độc lập ngôn ngữ:** Khai báo tool gốc của dự án dưới `[commands]` trong `vibe/config.toml`; Vibe không kèm plugin ngôn ngữ.
- **Exit code nghiêm ngặt:** `0` pass, `1` vi phạm chặn, `2` lỗi tool, cấu hình, an toàn hoặc cú pháp lệnh.

## 5 file Markdown cốt lõi

Giữ các file đầu vào ngắn gọn để agent luôn hoạt động trong ngân sách dòng và byte cố định:

| File | Ngân sách mặc định | Vai trò |
| :--- | :---: | :--- |
| `README.md` | Không giới hạn | Điểm vào cho người: tổng quan, cài đặt, chạy dự án và link tới `AGENTS.md` |
| `AGENTS.md` | `80` dòng / `20000` byte | Router tĩnh cho agent bọc trong `<!-- vibe:start -->` / `<!-- vibe:end -->` |
| `vibe/RULES.md` | `100` dòng / `20000` byte | Luật cứng và bất biến luôn áp dụng (được bảo vệ) |
| `vibe/PROCESS.md` | `120` dòng / `20000` byte | Quy trình người-agent, các cổng theo đợt và vòng lặp chất lượng |
| `vibe/TERMS.md` | `100` dòng / `20000` byte | Từ vựng chung (tài liệu lá không link ra ngoài) |

Không ghi trạng thái task đang làm vào `AGENTS.md`. Trạng thái luôn được suy diễn từ `vibe/works/` và git.

## Các thư mục tài liệu (`vibe/docs/`)

- `vibe/docs/stds/`: Playbook theo chủ đề mở khi cần (commit, decisions, swarm, testing). Là tài liệu lá không link ra ngoài.
- `vibe/docs/specs/`: Hợp đồng chuẩn tắc dưới `releases/` (phạm vi release) và `features/` (hành vi bắt buộc có `## Acceptance Criteria`).
- `vibe/docs/adrs/`: Hồ sơ quyết định kiến trúc chỉ ghi nối (`YYYY-MM-DD-<slug>.md`, bắt buộc có `## Decision`).
- `vibe/docs/rfcs/{open,promoted,rejected}/`: Đề xuất phi chuẩn tắc, vị trí thư mục chính là trạng thái. Không được ghi `- **Status:**`.

## DAG Markdown 5 tầng một chiều

Check `markdown-dag` phân tích các link `.md` tương đối (bỏ qua code block, comment HTML và inline code) và ép đồ thị phụ thuộc một chiều với kiểm tra chu trình DFS 3 màu tất định (bắt buộc `0` chu trình).

```text
Layer 0 (Entry):      README.md -> AGENTS.md | OTHER
Layer 1 (Governance): AGENTS.md -> RULES.md | PROCESS.md | TERMS.md
                      PROCESS.md -> RULES.md | TERMS.md | stds/
                      RULES.md -> TERMS.md | stds/
Layer 2 (Contracts):  specs/releases/ -> specs/features/ | adrs/
                      specs/features/ -> specs/features/ | adrs/ | stds/
Layer 3 (Decisions):  adrs/ -> adrs/ (older or same-day acyclic) | rfcs/promoted/
Layer 4 (Leaves):     TERMS.md, stds/, rfcs/promoted/, rfcs/rejected/ -> (no outbound links)

Quarantined / Sidecar:
  rfcs/open/ -> rfcs/open/ only (no inbound links from outside)
  works/     -> specs/releases/ | specs/features/ | adrs/ | stds/ | same work item only
                (no inbound links from outside vibe/works/; no cross-work-item links)
  OTHER      -> OTHER | README.md | AGENTS.md (e.g., website/ docs)
```

| Nhóm nguồn | Đích liên kết hợp lệ |
| :--- | :--- |
| `README` (`README.md`) | `AGENTS`, `OTHER` |
| `AGENTS` (`AGENTS.md`) | `PROCESS`, `RULES`, `TERMS` |
| `PROCESS` (`vibe/PROCESS.md`) | `RULES`, `TERMS`, `STDS` |
| `RULES` (`vibe/RULES.md`) | `TERMS`, `STDS` |
| `TERMS` (`vibe/TERMS.md`) | Không (tài liệu lá) |
| `STDS` (`vibe/docs/stds/`) | Không (tài liệu lá) |
| `SPEC_RELEASE` (`vibe/docs/specs/releases/`) | `SPEC_FEATURE`, `ADR` |
| `SPEC_FEATURE` (`vibe/docs/specs/`) | `SPEC_FEATURE`, `ADR`, `STDS` |
| `ADR` (`vibe/docs/adrs/`) | `ADR` (cũ hơn hoặc cùng ngày phi chu trình), `RFC_PROMOTED` |
| `RFC_PROMOTED` (`vibe/docs/rfcs/promoted/`) | Không (tài liệu lá) |
| `RFC_REJECTED` (`vibe/docs/rfcs/rejected/`) | Không (tài liệu lá) |
| `RFC_OPEN` (`vibe/docs/rfcs/open/`) | Chỉ `RFC_OPEN` (cách ly) |
| `WORKS` (`vibe/works/`) | `SPEC_RELEASE`, `SPEC_FEATURE`, `ADR`, `STDS`, cùng work item |
| `OTHER` (tài liệu ngoài như `website/`) | `OTHER`, `README`, `AGENTS` |

Các bất biến bổ sung của DAG:

- **Không link trỏ vào `vibe/works/`:** Tài liệu quản trị, spec, ADR và docs ngoài chỉ dùng backtick khi nhắc đến `vibe/works/`.
- **Cách ly `rfcs/open/`:** Không tài liệu nào bên ngoài được link vào `rfcs/open/`, và RFC đang mở không được link tới tài liệu chuẩn tắc.
- **ADR cùng ngày phi chu trình:** ADR có thể tham chiếu ADR cũ hơn hoặc cùng ngày miễn đồ thị liên kết không tạo chu trình khi kiểm tra bằng DFS.
- **Bỏ qua template:** File có tên bắt đầu bằng `_` (như `_template.md`) được bỏ qua khi kiểm tra link và DAG.
- **Chỉ dùng link tương đối:** Dùng link `.md` tương đối cho tham chiếu nội bộ để hoạt động nhất quán trên local và GitHub.

## Trạng thái suy diễn & `vibe/works/` chỉ ghi nối

File trạng thái dùng chung dễ xung đột merge khi nhiều dev hoặc agent chạy song song. Vibe thay bảng trạng thái sửa tay bằng thư mục chỉ ghi nối dưới `vibe/works/`:

- **Build track** (`vibe/works/build/<YYYY-MM-DD>-<slug>/`): gồm `plan.md` và các file `runs/*.md` chỉ ghi nối chứa `Plan-SHA`, `Result` (`pass`, `fail`, `partial`), `Actor` và `Commit` tùy chọn.
- **Debug track** (`vibe/works/debug/<YYYY-MM-DD>-<slug>/`): gồm `issue.md` và các file `notes/*.md` chỉ ghi nối chứa `Type` (`repro`, `hypothesis`, `fix`, `verified`, `wontfix`), `Actor` và `Commit` tùy chọn.

Không bao giờ ghi dòng `Status:` trong `plan.md` hoặc `issue.md`. `vibe status` tự suy diễn trạng thái trực tiếp từ file và lịch sử git:

- **Trạng thái Build:** `READY`, `BLOCKED` (chờ `Depends-On`), `IN_PROGRESS`, `STALE` (lệch `Plan-SHA`), `DONE` (`Result: pass` kèm commit tồn tại trong git), `ERROR`.
- **Trạng thái Debug:** `OPEN`, `INVESTIGATING`, `DONE` (`wontfix` hoặc `verified`), `ERROR`.

Mặc định `vibe status` ẩn mục `DONE`; thêm `vibe status --all` để xem toàn bộ.

## Tự chủ theo đợt 2 cổng (2-Gate Batch Autonomy)

Thay vì dừng chờ ở từng slice nhỏ, Vibe v2 hỗ trợ thực thi theo đợt thông lượng cao với hai điểm chốt rõ ràng với con người:

```text
[Gate 1: Batch Alignment] -> Autonomous Parallel Waves -> [Gate 2: Final Review & Commit]
```

1. **Gate 1 (Thống nhất theo đợt từ đầu):** Người phụ trách chốt phạm vi cả đợt, spec/ADR mục tiêu, vùng sở hữu file tách biệt (`Owns:` cho từng worker) và lệnh kiểm chứng ngay từ đầu.
2. **Các đợt chạy song song tự chủ:** Các worker độc lập triển khai đồng thời trên các đường dẫn hoặc worktree tách biệt, ghi nối `runs/` hoặc `notes/` dưới `vibe/works/` và tự chạy `vibe check --fast`, `vibe check`.
3. **Gate 2 (Rà soát cuối & duyệt commit):** Agent trình bày diff tổng hợp, kết quả kiểm tra tươi kèm exit code, phần bỏ qua và rủi ro còn lại. Chỉ commit hoặc push khi có xác nhận rõ ràng.

## Whitelist an toàn cho `vibe/tmp/`

`vibe/tmp/` nằm trong gitignore và hoàn toàn do CLI sở hữu. Check `tmp-guard` ép whitelist chính xác:

- `vibe/tmp/logs/*.log`
- `vibe/tmp/cache/*.json`

Mọi thư mục lạ, phần mở rộng sai, file ở gốc `vibe/tmp/` hoặc hardlink đều báo lỗi `tmp-foreign-file` (exit `1`) để không làm mất ghi chú quan trọng của con người. Khi chạy `vibe check`, file hợp lệ quá hạn `[tmp].ttl_days` (mặc định `7`; đặt `0` để tắt dọn dẹp) sẽ được xóa an toàn. `vibe status` chỉ đọc mà không xóa file.

## Bước tiếp theo

- Tra cứu đầy đủ lệnh và cờ tại [Tham chiếu CLI](../reference/cli.md).
- Xem schema `vibe/config.toml` và 5 core check tại [Cấu hình & Checks](../reference/gates.md).
- Sao chép cấu hình công cụ từ [Ngôn ngữ & Custom Checks](../recipes/index.md).
