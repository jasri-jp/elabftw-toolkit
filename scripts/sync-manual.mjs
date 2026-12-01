import { cpSync, existsSync, mkdirSync, readdirSync, readFileSync, rmSync, writeFileSync } from 'node:fs'
import { dirname, join, resolve } from 'node:path'
import { fileURLToPath } from 'node:url'

// 利用者ガイドの原稿（docs/ja・docs/en）を、サイトの URL（/manual/NN・/en/manual/NN）に写す
const siteRoot = resolve(dirname(fileURLToPath(import.meta.url)), '..')
const toolkitRoot = siteRoot
const toolkitDocs = join(toolkitRoot, 'docs')

const targets = {
  ja: { src: join(toolkitDocs, 'ja'), dest: join(siteRoot, 'docs', 'manual'), base: '/manual/' },
  en: { src: join(toolkitDocs, 'en'), dest: join(siteRoot, 'docs', 'en', 'manual'), base: '/en/manual/' },
}

// 日本語と英語でページの URL をそろえる（言語の切り替えで同じ章に移れるように）
const slugOf = (name) => name.match(/^(\d+)_/)?.[1] ?? 'changes'

// 章の一覧は mkdocs.yml の目次を正とする（docs/en にはサイトの英語ページ index.md・guide/ も同居している）
const nav = { ja: [], en: [] }
const chapters = { ja: [], en: [] }
const mkdocs = readFileSync(join(toolkitRoot, 'mkdocs.yml'), 'utf8')
for (const line of mkdocs.split(/\r?\n/)) {
  const m = line.match(/^\s*-\s+(.+?):\s+(ja|en)\/(.+)\.md\s*$/)
  if (!m) continue
  nav[m[2]].push({ text: m[1].trim(), link: targets[m[2]].base + slugOf(m[3]) })
  chapters[m[2]].push(m[3])
}

for (const [lang, { src, dest }] of Object.entries(targets)) {
  mkdirSync(dest, { recursive: true })
  for (const old of readdirSync(dest)) {
    rmSync(join(dest, old), { recursive: true, force: true, maxRetries: 5, retryDelay: 200 })
  }

  const pages = chapters[lang]
  const first = slugOf([...pages].sort()[0])

  for (const page of pages) {
    const name = `${page}.md`
    const from = join(src, name)
    if (!existsSync(from)) {
      console.error(`[sync-manual] mkdocs.yml にある ${lang}/${name} がありません`)
      process.exit(1)
    }
    let text = readFileSync(from, 'utf8')
      .replaceAll('](../README.md)', `](./${first}.md)`)
      // VitePress は知らない拡張子のリンクに .html を付けるので、見本へのリンクは download 属性つきの HTML にする
      .replace(/\[([^\]]+)\]\(\.\.\/\.\.\/examples\/([^)\s]+)\)/g, '<a href="/examples/$2" download>$1</a>')
    for (const page of pages) text = text.replaceAll(`](${page}.md`, `](./${slugOf(page)}.md`)
    writeFileSync(join(dest, `${slugOf(page)}.md`), text)
  }
  console.log(`[sync-manual] ${lang}: ${pages.length} ページを ${dest} に取り込みました`)
}

// ガイドからダウンロードできるように、見本のファイル（examples/）を public に置く
const examples = join(toolkitRoot, 'examples')
const examplesDest = join(siteRoot, 'docs', 'public', 'examples')
if (existsSync(examples)) {
  mkdirSync(examplesDest, { recursive: true })
  for (const old of readdirSync(examplesDest)) {
    rmSync(join(examplesDest, old), { recursive: true, force: true, maxRetries: 5, retryDelay: 200 })
  }
  cpSync(examples, examplesDest, { recursive: true })
  console.log(`[sync-manual] 見本のファイルを ${examplesDest} に取り込みました`)
}

writeFileSync(join(siteRoot, 'docs', '.vitepress', 'manual-nav.json'), JSON.stringify(nav, null, 2))
