---
layout: home

hero:
  name: GoatMap
  text: Context OS linh hoạt + CLI kiểm tra 3 lệnh
  tagline: Như chú dê núi băng qua vách đá hiểm trở và để lại đường mòn rõ ràng, GoatMap quản trị AI agent với hồ sơ prod/lab, chế độ cruise/guided/strict và CLI 3 lệnh init/status/check. Zero runtime dependencies.
  image:
    src: /mascot.jpg
    alt: GoatMap Mascot
  actions:
    - theme: brand
      text: Bắt đầu nhanh
      link: /vi/guide/quickstart
    - theme: alt
      text: Tham chiếu CLI
      link: /vi/reference/cli
    - theme: alt
      text: Xem trên GitHub
      link: https://github.com/dieps13/goat-map

features:
  - icon:
      src: /icons/context.svg
      alt: Hai hồ sơ miền
    title: Hồ sơ prod & lab
    details: Dùng prod để giao phần mềm (specs, build, debug) hoặc lab cho nghiên cứu và R&D (briefs, literature/{surveys,findings,sources.bib,archive/}, survey/lab/deliver).
    link: /vi/guide/concepts
  - icon:
      src: /icons/swarm.svg
      alt: Trục mode và reviewer độc lập
    title: Trục mode & reviewer trực giao
    details: Điều chỉnh mức giám sát với mode cruise, guided, strict và reviewer human, agent, both trên bất kỳ hồ sơ nào mà không sửa tay tài liệu quản trị.
    link: /vi/guide/concepts
  - icon:
      src: /icons/converge.svg
      alt: DAG Markdown theo hồ sơ
    title: DAG Markdown một chiều theo hồ sơ
    details: Ép hướng liên kết hợp lệ, tài liệu lá, cách ly rfcs/open/, chặn link trỏ vào goat/tracks/, kiểm tra DFS 0 vòng lặp và cấm link trực tiếp vào archive/.
    link: /vi/guide/concepts
  - icon:
      src: /icons/memory.svg
      alt: Whitelist goat/camp/
    title: Whitelist goat/camp/ an toàn
    details: Giới hạn thư mục tạm do CLI sở hữu ở logs/*.log và cache/*.json, cảnh báo file lạ ngay lập tức và dọn dẹp theo TTL.
    link: /vi/reference/gates
  - icon:
      src: /icons/gates.svg
      alt: CLI 3 lệnh và 5 core check
    title: CLI 3 lệnh & 5 core check
    details: Chạy markdown-dag, camp-guard, safety, protected-files và gear-checks cùng [commands] của dự án với exit code nghiêm ngặt 0, 1, 2.
    link: /vi/reference/cli
  - icon:
      src: /icons/zero-deps.svg
      alt: Zero Dependencies và kết quả lab đã kiểm chứng
    title: Zero Dependencies & Kết quả lab đã kiểm chứng
    details: Core Python >= 3.11 thuần stdlib với work track chỉ ghi nối và kết quả lab (confirmed, disproved, inconclusive) lưu giữ nhánh cụt.
    link: /vi/recipes/
---

<div class="gmap-showcase">

<div class="gmap-metrics">
  <div class="gmap-metric">
    <strong>2 x 3</strong>
    <span>Hồ sơ &amp; chế độ kiểm soát</span>
  </div>
  <div class="gmap-metric">
    <strong>3</strong>
    <span>Lệnh CLI</span>
  </div>
  <div class="gmap-metric">
    <strong>5</strong>
    <span>Core check</span>
  </div>
  <div class="gmap-metric">
    <strong>0 / 1 / 2</strong>
    <span>Exit code</span>
  </div>
</div>

## Gắn vào repo trong 60 giây

<div class="gmap-grid">
  <div class="gmap-card">
    <span class="gmap-step-badge">BƯỚC 01</span>
    <h3>Cài đặt từ GitHub</h3>
    <p>Cài dạng editable trên Python &gt;= 3.11 mà không kéo thêm runtime dependency.</p>
  </div>
  <div class="gmap-card">
    <span class="gmap-step-badge">BƯỚC 02</span>
    <h3>Chọn Profile &amp; Mode</h3>
    <p>Chạy <code>gmap init</code> cho <code>prod</code>/<code>guided</code> hoặc <code>gmap init --profile lab --mode guided</code> cho nghiên cứu và R&amp;D.</p>
  </div>
  <div class="gmap-card">
    <span class="gmap-step-badge">BƯỚC 03</span>
    <h3>Kiểm tra &amp; ép luật</h3>
    <p>Khai báo tool gốc dưới <code>[commands]</code> trong <code>goat/config.toml</code> và chạy <code>gmap check</code>.</p>
  </div>
</div>

```powershell
# 1. Clone và cài dạng editable
git clone https://github.com/dieps13/goat-map.git
python -m pip install -e ./goat-map

# 2. Khởi tạo trong Git repository mục tiêu (mặc định prod, hoặc lab nghiên cứu)
cd path/to/your-repo
gmap init
gmap init --profile lab --mode guided --reviewer both

# 3. Kiểm tra trạng thái và chạy check
gmap status
gmap status --map
gmap check --fast
gmap check
```

## Mô hình kết hợp 2 trục

```text
Axis 1 - Domain Profile (cấu trúc & DAG):
  prod (mặc định) : goat/map/specs/{releases,features}, goat/craft/, goat/tracks/{build,debug}
  lab             : goat/map/{briefs,adrs,rfcs}/, goat/craft/, literature/{surveys,findings,sources.bib,archive/},
                    goat/tracks/{survey,lab,deliver}

Axis 2 - Control Policy (mức độ giám sát agent):
  mode     : cruise (safety floor, duyệt commit tay) | guided (2-Gate) | strict (khóa mở rộng)
  reviewer : human | agent (verifier độc lập) | both (agent trước, người duyệt)
```

## Khi không có GoatMap vs Khi có GoatMap

| Hạng mục | Không có GoatMap | Có GoatMap |
| :--- | :--- | :--- |
| Ngữ cảnh cho agent | File prompt khổng lồ, lỗi thời, tràn context | Khối quản lý `AGENTS.md` và Context OS ghép linh hoạt trong `goat/` |
| Loại hình dự án | Ép một layout giao phần mềm cho cả nghiên cứu | Phân tách rõ `prod` vs `lab` kèm `sources.bib` và PDF gitignore |
| Độ linh hoạt giám sát | Một quy trình cố định phải viết tay lại cho từng repo | Cờ `mode` và `reviewer` trực giao ghép từ snippet tái sử dụng |
| Tiến độ song song | Sửa tay file trạng thái gây xung đột merge | `goat/tracks/` chỉ ghi nối kèm trạng thái suy diễn và kết quả `lab` |
| Kiểm chứng | Script rời rạc hoặc bỏ qua check âm thầm | CLI 3 lệnh và 5 core check với exit code nghiêm ngặt `0` / `1` / `2` |

## Bước tiếp theo

- Làm theo [Bắt đầu nhanh](./guide/quickstart.md) để cài GoatMap và chọn profile cùng mode.
- Đọc [Khái niệm cốt lõi](./guide/concepts.md) về mô hình 2 trục, DAG `prod`/`lab` và `goat/tracks/` chỉ ghi nối.
- Tra cứu [Tham chiếu CLI](./reference/cli.md), [Cấu hình & Checks](./reference/gates.md) và [Công thức Ngôn ngữ & Custom Checks](./recipes/index.md).

</div>
