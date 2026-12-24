---
layout: home

hero:
  name: Vibe
  text: Markdown Context OS + CLI kiểm tra 3 lệnh
  tagline: Quản trị AI coding agent bằng cấu trúc Markdown dưới vibe/ và kiểm tra tất định qua init, status, check. Zero runtime dependencies.
  image:
    src: /logo.svg
    alt: Vibe Logo
  actions:
    - theme: brand
      text: Bắt đầu nhanh
      link: /vi/guide/quickstart
    - theme: alt
      text: Tham chiếu CLI
      link: /vi/reference/cli
    - theme: alt
      text: Xem trên GitHub
      link: https://github.com/dieps13/vibe

features:
  - icon:
      src: /icons/context.svg
      alt: Markdown Context OS
    title: Markdown Context OS trong vibe/
    details: Giữ luật, quy trình, thuật ngữ, chuẩn, spec, ADR và RFC trong một cấu trúc có ngân sách dòng/byte với khối quản lý trong AGENTS.md.
    link: /vi/guide/concepts
  - icon:
      src: /icons/converge.svg
      alt: DAG Markdown 5 tầng một chiều
    title: DAG Markdown 5 tầng một chiều
    details: Ép hướng liên kết hợp lệ, tài liệu lá, cách ly rfcs/open/, chặn link trỏ vào vibe/works/, kiểm tra DFS 0 vòng lặp và ADR cùng ngày phi chu trình.
    link: /vi/guide/concepts
  - icon:
      src: /icons/swarm.svg
      alt: vibe/works/ chỉ ghi nối
    title: vibe/works/ chỉ ghi nối, 0 xung đột
    details: Theo dõi plan build và issue debug qua runs/ và notes/ chỉ ghi nối để dev và agent chạy song song, suy diễn trạng thái không merge conflict.
    link: /vi/guide/concepts
  - icon:
      src: /icons/memory.svg
      alt: Whitelist vibe/tmp/
    title: Whitelist vibe/tmp/ an toàn
    details: Giới hạn thư mục tạm do CLI sở hữu ở logs/*.log và cache/*.json, cảnh báo file lạ ngay lập tức và dọn dẹp theo TTL.
    link: /vi/reference/gates
  - icon:
      src: /icons/gates.svg
      alt: CLI 3 lệnh và 5 core check
    title: CLI 3 lệnh & 5 core check
    details: Chạy markdown-dag, tmp-guard, safety, protected-files và tools-checks cùng [commands] của dự án với exit code nghiêm ngặt 0, 1, 2.
    link: /vi/reference/cli
  - icon:
      src: /icons/zero-deps.svg
      alt: Zero Dependencies và Tự chủ theo đợt 2 cổng
    title: Zero Dependencies & Tự chủ 2 cổng
    details: Core Python >= 3.11 thuần stdlib kết hợp Cổng 1 thống nhất theo đợt, thực thi song song tự chủ và Cổng 2 rà soát cuối.
    link: /vi/recipes/
---

<div class="vibe-showcase">

<div class="vibe-metrics">
  <div class="vibe-metric">
    <strong>0</strong>
    <span>Runtime dependencies</span>
  </div>
  <div class="vibe-metric">
    <strong>3</strong>
    <span>Lệnh CLI</span>
  </div>
  <div class="vibe-metric">
    <strong>5</strong>
    <span>Core check</span>
  </div>
  <div class="vibe-metric">
    <strong>0 / 1 / 2</strong>
    <span>Exit code</span>
  </div>
</div>

## Gắn vào repo trong 60 giây

<div class="vibe-grid">
  <div class="vibe-card">
    <span class="vibe-step-badge">BƯỚC 01</span>
    <h3>Cài đặt từ GitHub</h3>
    <p>Cài dạng editable trên Python &gt;= 3.11 mà không kéo thêm runtime dependency.</p>
  </div>
  <div class="vibe-card">
    <span class="vibe-step-badge">BƯỚC 02</span>
    <h3>Khởi tạo vibe/</h3>
    <p>Chạy <code>vibe init</code> cho cấu hình đầy đủ hoặc <code>vibe init --local</code> để chỉ tạo trong <code>vibe/</code>.</p>
  </div>
  <div class="vibe-card">
    <span class="vibe-step-badge">BƯỚC 03</span>
    <h3>Kiểm tra &amp; ép luật</h3>
    <p>Khai báo tool gốc dưới <code>[commands]</code> trong <code>vibe/config.toml</code> và chạy <code>vibe check</code>.</p>
  </div>
</div>

```powershell
# 1. Clone và cài dạng editable
git clone https://github.com/dieps13/vibe.git
python -m pip install -e ./vibe

# 2. Khởi tạo trong Git repository mục tiêu
cd path/to/your-repo
vibe init

# 3. Kiểm tra trạng thái và chạy check
vibe status
vibe status --map
vibe check --fast
vibe check
```

## Luồng hoạt động (Harness Flow)

```text
Session Start:
  README.md -> AGENTS.md (static router, <= 80 lines)
            -> vibe/RULES.md (hard laws, <= 100 lines)
            -> vibe/PROCESS.md (2-gate workflow, <= 120 lines)
            -> vibe/TERMS.md (vocabulary leaf, <= 100 lines)
            -> vibe/docs/{stds,specs,adrs}/ (on demand)
            -x vibe/docs/rfcs/open/, vibe/works/, vibe/tmp/ (do not preload)

2-Gate Batch Loop:
  Gate 1 (Batch Alignment) -> Autonomous Parallel Waves (vibe/works/ append-only)
                           -> vibe check --fast (.githooks/pre-commit)
                           -> vibe check (5 core checks + [commands])
                           -> Gate 2 (Final Review & Commit Approval)
```

## Khi không có Vibe vs Khi có Vibe

| Hạng mục | Không có Vibe | Có Vibe |
| :--- | :--- | :--- |
| Ngữ cảnh cho agent | File prompt khổng lồ, lỗi thời, tràn context | Khối quản lý `AGENTS.md` và Markdown Context OS trong `vibe/` |
| Kiến trúc tài liệu | Link chéo rối rắm, vòng lặp, làm theo RFC chưa duyệt | DAG Markdown 5 tầng một chiều và cách ly `rfcs/open/` |
| Tiến độ song song | Sửa tay file trạng thái gây xung đột merge | `vibe/works/` chỉ ghi nối, trạng thái tự suy diễn qua `vibe status` |
| Không gian tạm | Ghi chú quan trọng lạc trong thư mục ignored tùy tiện | Whitelist `vibe/tmp/` (`logs/*.log`, `cache/*.json`) kèm kiểm tra TTL |
| Kiểm chứng | Script rời rạc hoặc bỏ qua check âm thầm | CLI 3 lệnh và 5 core check với exit code nghiêm ngặt `0` / `1` / `2` |

## Bước tiếp theo

- Làm theo [Bắt đầu nhanh](./guide/quickstart.md) để cài Vibe và cấu hình `vibe/config.toml`.
- Đọc [Khái niệm cốt lõi](./guide/concepts.md) về DAG 5 tầng, `vibe/works/` chỉ ghi nối và tự chủ 2 cổng.
- Tra cứu [Tham chiếu CLI](./reference/cli.md), [Cấu hình & Checks](./reference/gates.md) và [Công thức Ngôn ngữ & Custom Checks](./recipes/index.md).

</div>
