import { existsSync, readFileSync } from 'node:fs'

const navFile = new URL('./manual-nav.json', import.meta.url)
const manual = existsSync(navFile)
  ? JSON.parse(readFileSync(navFile, 'utf8'))
  : { ja: [], en: [] }

// GitHub Pages では https://user-pages.jasri.jp/elabftw-toolkit/ に置くので、ビルドのときに DOCS_BASE=/elabftw-toolkit/ を渡す（手元では /）
const base = process.env.DOCS_BASE ?? '/'

// 検索エンジンに伝える公開アドレス（canonical・sitemap.xml に使う。公開するアドレスを変えるときは合わせる）
const siteUrl = 'https://user-pages.jasri.jp/elabftw-toolkit/'
const docsDir = new URL('../', import.meta.url)
const pageUrl = (path: string) =>
  siteUrl + path.replace(/(^|\/)index\.md$/, '$1').replace(/\.md$/, '.html')

// ページの最初の段落を、検索結果に出る説明文にする（見出し・表・図・コードは飛ばす）
const firstParagraph = (path: string) => {
  const text = readFileSync(new URL(path, docsDir), 'utf8').replace(/\r\n/g, '\n')
    .replace(/^---\n[\s\S]*?\n---\n/, '').replace(/^```[\s\S]*?^```/gm, '')
  const block = text.split(/\n\s*\n/).map((b) => b.replace(/^#.*\n?/gm, '').trim()).find((b) => b && !/^[|!<:>]/.test(b))
  if (!block) return ''
  const plain = block.replace(/!?\[([^\]]*)\]\([^)]*\)/g, '$1').replace(/<[^>]+>/g, '').replace(/[*`]/g, '')
    .replace(/([^\x00-\x7f])\n\s*(?=[^\x00-\x7f])/g, '$1').replace(/\s+/g, ' ').trim()
  if (plain.length <= 160) return plain
  const cut = plain.slice(0, 160)
  const end = Math.max(cut.lastIndexOf('。') + 1, cut.lastIndexOf('. ') + 1)
  return end > 40 ? cut.slice(0, end) : cut.replace(/\s+\S*$/, '') + '…'
}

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

  // 検索エンジン向け: ページの一覧（sitemap.xml）と、ページごとの説明文・正規のアドレス・日英の対応
  sitemap: { hostname: siteUrl },
  transformPageData(pageData: any) {
    const path: string = pageData.relativePath
    if (!existsSync(new URL(path, docsDir))) return
    pageData.description = pageData.frontmatter.description || firstParagraph(path) || pageData.description
    const ja = path.replace(/^en\//, '')
    const en = `en/${ja}`
    const head = (pageData.frontmatter.head ??= [])
    head.push(['link', { rel: 'canonical', href: pageUrl(path) }])
    if (existsSync(new URL(ja, docsDir)) && existsSync(new URL(en, docsDir))) {
      head.push(['link', { rel: 'alternate', hreflang: 'ja', href: pageUrl(ja) }])
      head.push(['link', { rel: 'alternate', hreflang: 'en', href: pageUrl(en) }])
    }
  },

  // docs/ja・docs/en の原稿は scripts/sync-manual.mjs が /manual/NN・/en/manual/NN に写すので、そのままは出さない
  // docs/public/examples は sync-manual.mjs が写す見本のファイル。中の .md もページにしない（ファイルとしてはそのまま配る）
  srcExclude: ['README.md', 'ja/**', 'en/[0-9]*.md', 'public/**'],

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
      copyright: 'Copyright © 2026 Japan Synchrotron Radiation Research Institute (JASRI) / Takahiro Matsumoto',
    },
  },
}
