import { existsSync, readFileSync } from 'node:fs'

const navFile = new URL('./manual-nav.json', import.meta.url)
const manual = existsSync(navFile)
  ? JSON.parse(readFileSync(navFile, 'utf8'))
  : { ja: [], en: [] }

// GitHub Pages では https://jasri-jp.github.io/elabftw-toolkit/ に置くので、ビルドのときに DOCS_BASE=/elabftw-toolkit/ を渡す（手元では /）
const base = process.env.DOCS_BASE ?? '/'

const githubSlugify = (s: string) =>
  s.trim().toLowerCase().replace(/[^\p{L}\p{N}\p{M}\s_-]/gu, '').replace(/\s/g, '-')

const jaManualBasic  = manual.ja.filter((p: {link: string}) => {
  const n = parseInt(p.link.split('/').pop() ?? '0')
  return isNaN(n) || n <= 11
})
const jaManualAdv = manual.ja.filter((p: {link: string}) => {
  const n = parseInt(p.link.split('/').pop() ?? '0')
  return !isNaN(n) && n >= 12
})
const jaManualExtra = manual.ja.filter((p: {link: string}) => isNaN(parseInt(p.link.split('/').pop() ?? '0')))

const jaSidebar = [
  {
    text: 'はじめに',
    items: [
      { text: 'elabftw-toolkit とは', link: '/' },
      { text: 'はじめての方へ', link: '/guide/first-steps' },
      { text: '関数の呼び方 (チートシート)', link: '/guide/cheatsheet' },
    ],
  },
  {
    text: 'データの扱い',
    items: [
      { text: 'metadata の全体像', link: '/guide/metadata' },
      { text: 'structured_metadata の読み書き', link: '/guide/structured-metadata' },
      { text: 'BENTEN のメタデータとスキーマ', link: '/guide/benten-metadata' },
      { text: 'MaiML 連携のしくみ', link: '/guide/maiml' },
    ],
  },
  {
    text: 'レシピ集',
    items: [
      { text: '測定ごとに実験ノートを作る', link: '/recipes/create-per-measurement' },
      { text: 'データファイルをまとめて添付', link: '/recipes/attach-data-files' },
      { text: '試料と実験ノートをつなぐ', link: '/recipes/link-sample' },
      { text: '検索してまとめて保存', link: '/recipes/search-and-backup' },
    ],
  },
  {
    text: '利用者ガイド（基礎）',
    items: jaManualBasic,
  },
  {
    text: '利用者ガイド（応用・AI 連携）',
    items: [...jaManualAdv, ...jaManualExtra],
  },
]

const enManualBasic = manual.en.filter((p: {link: string}) => {
  const n = parseInt(p.link.split('/').pop() ?? '0')
  return isNaN(n) || n <= 11
})
const enManualAdv = manual.en.filter((p: {link: string}) => {
  const n = parseInt(p.link.split('/').pop() ?? '0')
  return !isNaN(n) && n >= 12
})
const enManualExtra = manual.en.filter((p: {link: string}) => isNaN(parseInt(p.link.split('/').pop() ?? '0')))

const enSidebar = [
  {
    text: 'Getting started',
    items: [
      { text: 'What is elabftw-toolkit', link: '/en/' },
      { text: 'First steps', link: '/en/guide/first-steps' },
    ],
  },
  {
    text: 'Working with data',
    items: [
      { text: 'Understanding metadata', link: '/en/guide/metadata' },
      { text: 'Reading and writing structured_metadata', link: '/en/guide/structured-metadata' },
      { text: 'BENTEN metadata and schema', link: '/en/guide/benten-metadata' },
      { text: 'How MaiML export works', link: '/en/guide/maiml' },
    ],
  },
  {
    text: 'User guide',
    items: enManualBasic,
  },
  {
    text: 'Advanced & AI integration',
    items: [...enManualAdv, ...enManualExtra],
  },
]

export default {
  title: 'elabftw-toolkit',
  base,

  // docs/ja・docs/en の原稿は scripts/sync-manual.mjs が /manual/NN・/en/manual/NN に写すので、そのままは出さない
  srcExclude: ['README.md', 'ja/**', 'en/[0-9]*.md'],

  markdown: {
    anchor: { slugify: githubSlugify },
    // 見本のダウンロードは HTML の <a href="/examples/…" download> で書いているので、base を付ける（Markdown のリンクは VitePress が付ける）
    config: (md: any) => {
      const fix = (t: any) => {
        if (t.type === 'html_inline' || t.type === 'html_block') {
          t.content = t.content.replaceAll('href="/examples/', `href="${base}examples/`)
        }
        t.children?.forEach(fix)
      }
      md.core.ruler.push('base_for_examples', (state: any) => { state.tokens.forEach(fix) })
    },
  },

  locales: {
    root: {
      label: '日本語',
      lang: 'ja',
      description: 'eLabFTW API ワークフロー自動化のための Python toolkit',
      themeConfig: {
        nav: [
          { text: 'はじめての方へ', link: '/guide/first-steps' },
          { text: 'レシピ集', link: '/recipes/create-per-measurement' },
          { text: 'チートシート', link: '/guide/cheatsheet' },
          { text: '利用者ガイド', link: '/manual/01' },
          { text: 'API 一覧', link: '/manual/14' },
          { text: 'MCP サーバー', link: '/manual/16' },
          { text: 'PyPI', link: 'https://pypi.org/project/elabftw-toolkit/' },
        ],
        sidebar: jaSidebar,
        outline: { label: 'このページの内容' },
        docFooter: { prev: '前のページ', next: '次のページ' },
        langMenuLabel: '言語',
        returnToTopLabel: 'ページの先頭へ',
        sidebarMenuLabel: 'メニュー',
        darkModeSwitchLabel: '表示モード',
      },
    },
    en: {
      label: 'English',
      lang: 'en',
      link: '/en/',
      description: 'A Python toolkit for automating eLabFTW API workflows',
      themeConfig: {
        nav: [
          { text: 'First steps', link: '/en/guide/first-steps' },
          { text: 'User guide', link: '/en/manual/01' },
          { text: 'API reference', link: '/en/manual/14' },
          { text: 'MCP server', link: '/en/manual/16' },
          { text: 'PyPI', link: 'https://pypi.org/project/elabftw-toolkit/' },
        ],
        sidebar: enSidebar,
      },
    },
  },

  themeConfig: {
    socialLinks: [
      { icon: 'github', link: 'https://github.com/jasri-jp/elabftw-toolkit' },
    ],

    search: {
      provider: 'local',
    },

    footer: {
      message: 'Apache License 2.0',
      copyright: 'Copyright © 2026 Japan Synchrotron Radiation Research Institute (JASRI) and Takahiro Matsumoto',
    },
  },
}
