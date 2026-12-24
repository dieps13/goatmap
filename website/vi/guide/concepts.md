# Khái niệm cốt lõi

Vibe (`0.3.0`) kết hợp **Markdown Context OS linh hoạt 2 trục** dưới `vibe/` với **CLI kiểm tra 3 lệnh** tối giản (`init`, `status`, `check`).

## Nguyên lý thiết kế

- **Zero runtime dependencies:** Core chỉ dùng thư viện chuẩn Python `>= 3.11`.
- **Bề mặt CLI tối giản:** Đúng 3 lệnh: `init`, `status` và `check`.
- **Hai trục trực giao:** Chọn cấu trúc miền (`profile`) độc lập với mức độ giám sát (`mode` và `reviewer`).
- **Exit code nghiêm ngặt:** `0` pass, `1` vi phạm chặn, `2` lỗi tool, cấu hình, an toàn hoặc cú pháp lệnh.

## Mô hình kết hợp 2 trục

### Trục 1: Hồ sơ miền (`prod` vs `lab`)

- **`prod` (mặc định):** Giao phần mềm với `vibe/docs/specs/{releases,features}/` và `vibe/works/{build,debug}/`.
- **`lab`:** Nghiên cứu học thuật và R&D ứng dụng gồm:
  - `vibe/docs/briefs/` cho research briefs (1 file `<slug>.md`, tách nhiều file đầy đủ tên như `problem-statement.md`, `research-questions.md`, `hypotheses.md`, `methodology.md`, hoặc chia thư mục con theo từng đề tài `vibe/docs/briefs/<study>/`).
  - `vibe/refs/surveys/` cho bảng tổng hợp so sánh các bài báo.
  - `vibe/refs/papers/` cho ghi chú nguyên tử dạng lá (`<citekey>.md`, không link ra ngoài, khuyến nghị `<= 80` dòng).
  - `vibe/refs/sources.bib` (registry BibTeX nguồn duy nhất, tracked) và `vibe/refs/pdfs/<citekey>.pdf` (PDF toàn văn, gitignore).
  - `vibe/works/{survey,lab,deliver}/` cho sàng lọc tài liệu, thí nghiệm giả thuyết và sản phẩm đầu ra.

Cấu trúc `lab` khuyến nghị bên ngoài `vibe/` (không ép ML framework):

- `src/<pkg>/`: core tái sử dụng được bảo vệ bằng smoke test trong `tests/`.
- `scripts/`: script Python thuần chạy trực tiếp cho pipeline và thí nghiệm (một chiều `scripts/ -> src/`).
- `notebooks/`: notebook `.ipynb` tương tác để khám phá dữ liệu và vẽ biểu đồ (xóa output trước khi commit; một chiều `notebooks/ -> src/`).
- `configs/`: cấu hình thí nghiệm, không hardcode tham số.
- `data/{raw,processed}/`: `raw/` chỉ đọc bất biến (dữ liệu nặng gitignore kèm checksum `data/manifest.json` tracked).
- `artifacts/`: trọng số mô hình và output sinh ra (gitignore).
- `paper/` (tùy chọn): bản thảo, hình và bảng cho dự án học thuật.

Khi repo `lab` trưởng thành sang giai đoạn duy trì sản phẩm ổn định, chỉ cần đổi `profile = "prod"` trong `vibe/config.toml` vì `RULES.md`, `adrs/`, `rfcs/` và `stds/` dùng chung cùng khung xương.

### Trục 2: Chính sách kiểm soát (`mode` + `reviewer`)

| Khóa | Giá trị | Hành vi |
| :--- | :--- | :--- |
| `mode` | `cruise` | Không có cổng duyệt giữa chừng. Giữ safety floor bắt buộc (`safety`, `tmp-guard`, cấm git phá hủy, cấm giả pass) và mặc định vẫn cần người duyệt commit (không auto-commit). |
| `mode` | `guided` (mặc định) | Tự chủ theo đợt 2 cổng: Cổng 1 thống nhất theo đợt, thực thi song song tự chủ tới xanh, Cổng 2 rà soát cuối và duyệt commit. |
| `mode` | `strict` | Khóa chặt quản trị, mở rộng `[protected].files` (thêm `vibe/PROCESS.md` và specs/briefs đã duyệt), yêu cầu bằng chứng kiểm chứng rõ ràng trước khi đóng. |
| `reviewer` | `human` | Con người trực tiếp rà soát đầu ra. |
| `reviewer` | `agent` (mặc định trong `cruise`) | Verifier agent độc lập với context mới kiểm tra hợp đồng, diff, caller và kết quả tool tươi trước khi bàn giao. |
| `reviewer` | `both` (mặc định trong `guided`/`strict`) | Verifier agent kiểm tra kỹ thuật và an toàn trước; con người duyệt định hướng, mức phù hợp hoặc kết luận nghiên cứu. |

`vibe init` ghép `vibe/RULES.md` và `vibe/PROCESS.md` từ các snippet `mode_*` và `reviewer_*` tái sử dụng thay vì nhân bản ma trận 3x3.

## 5 file Markdown cốt lõi

Giữ các file đầu vào ngắn gọn để agent luôn hoạt động trong ngân sách dòng và byte cố định:

| File | Ngân sách mặc định | Vai trò |
| :--- | :---: | :--- |
| `README.md` | Không giới hạn | Điểm vào cho người: tổng quan, cài đặt, chạy dự án và link tới `AGENTS.md` |
| `AGENTS.md` | `80` dòng / `20000` byte | Router tĩnh cho agent bọc trong `<!-- vibe:start -->` / `<!-- vibe:end -->` |
| `vibe/RULES.md` | `100` dòng / `20000` byte | Luật cứng được bảo vệ và các bất biến chính sách đã ghép |
| `vibe/PROCESS.md` | `120` dòng / `20000` byte | Quy trình người-agent, cổng theo mode và hợp đồng reviewer |
| `vibe/TERMS.md` | `100` dòng / `20000` byte | Từ vựng chung (tài liệu lá không link ra ngoài) |

Không ghi trạng thái task đang làm vào `AGENTS.md`. Trạng thái luôn được suy diễn từ `vibe/works/` và git.

## DAG Markdown một chiều theo hồ sơ

Check `markdown-dag` phân tích link `.md` tương đối (bỏ qua code block, comment HTML và inline code) và ép đồ thị một chiều với kiểm tra chu trình DFS 3 màu tất định (bắt buộc `0` chu trình).

Quy tắc dùng chung cho cả hai hồ sơ:

- `README` -> `AGENTS`, `OTHER`
- `AGENTS` -> `PROCESS`, `RULES`, `TERMS`
- `PROCESS` -> `RULES`, `TERMS`, `STDS`; `RULES` -> `TERMS`, `STDS`
- Tài liệu lá (`TERMS`, `STDS`, `RFC_PROMOTED`, `RFC_REJECTED`) -> không link ra ngoài
- `RFC_OPEN` -> chỉ `RFC_OPEN` (cách ly; cấm link từ bên ngoài vào)
- `OTHER` -> `OTHER`, `README`, `AGENTS`
- Cấm link từ bên ngoài trỏ vào `vibe/works/` và cấm link chéo giữa các work item

| Hồ sơ | Nhóm nguồn | Đích liên kết hợp lệ |
| :--- | :--- | :--- |
| `prod` | `SPEC_RELEASE` (`vibe/docs/specs/releases/`) | `SPEC_FEATURE`, `ADR` |
| `prod` | `SPEC_FEATURE` (`vibe/docs/specs/features/`) | `SPEC_FEATURE`, `ADR`, `STDS` |
| `prod` | `ADR` (`vibe/docs/adrs/`) | `ADR` (cũ hơn hoặc cùng ngày phi chu trình), `RFC_PROMOTED` |
| `prod` | `WORKS` (`vibe/works/`) | `SPEC_RELEASE`, `SPEC_FEATURE`, `ADR`, `STDS`, cùng work item |
| `lab` | `WORKS` (`vibe/works/`) | `BRIEF`, `ADR`, `REF_SURVEY`, `REF_PAPER`, `STDS`, cùng work item |
| `lab` | `BRIEF` (`vibe/docs/briefs/`) | `BRIEF`, `ADR`, `REF_SURVEY`, `REF_PAPER`, `STDS` |
| `lab` | `ADR` (`vibe/docs/adrs/`) | `ADR` (cũ hơn hoặc cùng ngày phi chu trình), `REF_SURVEY`, `REF_PAPER`, `RFC_PROMOTED` |
| `lab` | `REF_SURVEY` (`vibe/refs/surveys/`) | `REF_SURVEY`, `REF_PAPER` |
| `lab` | `REF_PAPER` (`vibe/refs/papers/`) | Không (lá; trích dẫn bài báo bằng backtick citekey) |

Ở chế độ `lab`, `vibe/refs/pdfs/` được loại khỏi phạm vi quét của `markdown-dag`, và mọi link Markdown tương đối trỏ vào `vibe/refs/pdfs/` sẽ báo lỗi `dag-refs-pdf-link`. Hãy trích dẫn bằng backtick citekey khớp `vibe/refs/sources.bib`.

## Engine work tổng quát & kết quả `lab`

`vibe/works/` thay bảng trạng thái sửa tay bằng các track chỉ ghi nối khai báo dưới `[works]` (`plan_tracks`, `log_tracks`, `lab_tracks`):

- **Track theo plan (`build`, `deliver`):** `plan.md` + `runs/*.md` chỉ ghi nối (`Plan-SHA`, `Result` thuộc `pass`/`fail`/`partial`, `Actor`, `Commit` tùy chọn).
- **Track `lab`:** `plan.md` + `runs/*.md` chỉ ghi nối (`Outcome` thuộc `confirmed`, `disproved`, `inconclusive`). Cả `confirmed` lẫn `disproved` đều đóng ở `DONE` khi có bằng chứng/commit để không lặp lại hướng cụt đã kiểm chứng; `inconclusive` giữ trạng thái đang mở.
- **Track theo log (`debug`, `survey`):**
  - `debug`: `issue.md` + `notes/*.md` chỉ ghi nối (`Type` thuộc `repro`, `hypothesis`, `fix`, `verified`, `wontfix`).
  - `survey`: `topic.md` + `notes/*.md` chỉ ghi nối (`Type` thuộc `search`, `screen`, `extract`, `complete`).

Không ghi dòng `Status:` trong `plan.md`, `issue.md` hoặc `topic.md`. `vibe status` tự suy diễn trạng thái (`READY`, `BLOCKED`, `IN_PROGRESS`, `STALE`, `OPEN`, `INVESTIGATING`, `DONE`, `ERROR`) và ẩn `DONE` trừ khi truyền `--all`.

## Whitelist an toàn cho `vibe/tmp/`

`vibe/tmp/` nằm trong gitignore và hoàn toàn do CLI sở hữu. `tmp-guard` ép đúng whitelist `vibe/tmp/logs/*.log` và `vibe/tmp/cache/*.json`. File lạ, thư mục không mong đợi hoặc hardlink báo `tmp-foreign-file` (exit `1`). Khi chạy `vibe check`, file hợp lệ quá hạn `[tmp].ttl_days` (mặc định `7`; đặt `0` để tắt dọn dẹp) sẽ bị xóa an toàn. `vibe status` không bao giờ xóa file.

## Bước tiếp theo

- Tra cứu đầy đủ lệnh và cờ tại [Tham chiếu CLI](../reference/cli.md).
- Xem schema `vibe/config.toml` và 5 core check tại [Cấu hình & Checks](../reference/gates.md).
- Sao chép cấu hình công cụ và `lab` từ [Ngôn ngữ & Custom Checks](../recipes/index.md).
