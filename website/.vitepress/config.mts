import { defineConfig } from 'vitepress'

const base = process.env.VITEPRESS_BASE || '/'

export default defineConfig({
  title: 'GoatMap',
  description: 'Composable prod/lab profiles, cruise/guided/strict control modes, and minimal 3-command enforcer CLI with zero runtime dependencies.',
  base,
  cleanUrls: true,
  lastUpdated: false,
  head: [
    ['link', { rel: 'icon', type: 'image/svg+xml', href: `${base}logo.svg` }],
  ],
  themeConfig: {
    logo: '/logo.svg',
    search: {
      provider: 'local',
    },
    socialLinks: [
      { icon: 'github', link: 'https://github.com/dieps13/goat-map' },
    ],
  },
  locales: {
    root: {
      label: 'English',
      lang: 'en-US',
      themeConfig: {
        nav: [
          { text: 'Guide', link: '/guide/quickstart' },
          { text: 'CLI', link: '/reference/cli' },
          { text: 'Checks', link: '/reference/gates' },
          { text: 'Recipes', link: '/recipes/' },
        ],
        sidebar: [
          {
            text: 'Guide',
            items: [
              { text: 'Quickstart', link: '/guide/quickstart' },
              { text: 'Core Concepts', link: '/guide/concepts' },
            ],
          },
          {
            text: 'Reference',
            items: [
              { text: 'CLI Reference', link: '/reference/cli' },
              { text: 'Config & Checks', link: '/reference/gates' },
            ],
          },
          {
            text: 'Recipes',
            items: [
              { text: 'Languages & Custom Checks', link: '/recipes/' },
              { text: 'Craft & Checks Catalog', link: '/recipes/catalog' },
            ],
          },
        ],
        footer: {
          message: 'Python >= 3.11 stdlib-only core. Zero runtime dependencies.',
          copyright: 'MIT License | GoatMap',
        },
      },
    },
    vi: {
      label: 'Tiếng Việt',
      lang: 'vi-VN',
      link: '/vi/',
      title: 'GoatMap',
      description: 'Hồ sơ prod/lab linh hoạt, chế độ cruise/guided/strict và CLI kiểm tra 3 lệnh tối giản, zero runtime dependencies.',
      themeConfig: {
        nav: [
          { text: 'Hướng dẫn', link: '/vi/guide/quickstart' },
          { text: 'CLI', link: '/vi/reference/cli' },
          { text: 'Kiểm tra', link: '/vi/reference/gates' },
          { text: 'Công thức', link: '/vi/recipes/' },
        ],
        sidebar: [
          {
            text: 'Hướng dẫn',
            items: [
              { text: 'Bắt đầu nhanh', link: '/vi/guide/quickstart' },
              { text: 'Khái niệm cốt lõi', link: '/vi/guide/concepts' },
            ],
          },
          {
            text: 'Tham chiếu',
            items: [
              { text: 'Tham chiếu CLI', link: '/vi/reference/cli' },
              { text: 'Cấu hình & Checks', link: '/vi/reference/gates' },
            ],
          },
          {
            text: 'Công thức',
            items: [
              { text: 'Ngôn ngữ & Custom Checks', link: '/vi/recipes/' },
              { text: 'Thư viện Craft & Checks', link: '/vi/recipes/catalog' },
            ],
          },
        ],
        outline: {
          label: 'Trên trang này',
        },
        docFooter: {
          prev: 'Trang trước',
          next: 'Trang tiếp',
        },
        lastUpdatedText: 'Cập nhật lần cuối',
        returnToTopLabel: 'Lên đầu trang',
        sidebarMenuLabel: 'Danh mục',
        darkModeSwitchLabel: 'Giao diện',
        lightModeSwitchTitle: 'Chuyển sang nền sáng',
        darkModeSwitchTitle: 'Chuyển sang nền tối',
        langMenuLabel: 'Ngôn ngữ',
        footer: {
          message: 'Core Python >= 3.11 thuần stdlib. Zero runtime dependencies.',
          copyright: 'MIT License | GoatMap',
        },
      },
    },
  },
})
