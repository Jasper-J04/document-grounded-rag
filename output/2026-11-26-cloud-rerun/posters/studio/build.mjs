import { build } from 'esbuild'
import { copyFile, cp, mkdir, readFile, writeFile } from 'node:fs/promises'
import { basename, dirname, join, resolve } from 'node:path'
import { fileURLToPath } from 'node:url'
import { designs, imageSpecs } from './src/designs.mjs'

const here = dirname(fileURLToPath(import.meta.url))
const batch = resolve(process.env.RAG_POSTER_BATCH ?? join(here, '../..'))
const evidence = join(batch, 'data')
const site = join(here, '.site')
const assets = join(site, 'assets')
await mkdir(join(assets, 'fonts'), { recursive: true })
await mkdir(join(site, 'boards'), { recursive: true })
for (const directory of ['fonts', 'icons', 'translations', 'embed-icons']) {
  await cp(join(here, 'node_modules/@tldraw/assets', directory),
    join(site, 'tldraw-assets', directory), { recursive: true })
}
for (const spec of Object.values(imageSpecs)) {
  await copyFile(join(evidence, 'browser', spec.file), join(assets, spec.file))
}
const data = {}
for (const [name, file] of [
  ['overview', 'metrics/overview.json'],
  ['review', 'review/review-configs.json'],
  ['indexAudit', 'index-audit.json'],
  ['manifest', 'runs/formal/manifest.json'],
]) {
  data[name] = JSON.parse(await readFile(join(evidence, file), 'utf8'))
}
const [budgetHeader, ...budgetLines] = (await readFile(join(evidence, 'metrics/context-budget.csv'), 'utf8'))
  .trim().split(/\r?\n/).map(line => line.split(','))
data.budget = budgetLines.map(line => Object.fromEntries(budgetHeader.map((key, i) => [key, line[i]])))
  .filter(row => row.method === 'bm25' && row.top_k === '8')
if (data.overview.paired_runs !== 318 || data.overview.retrieval_runs !== 702 ||
    data.review.filter(row => row.cohort === 'formal24').length !== 8 || data.budget.length !== 4) {
  throw new Error('Expected the completed cloud rerun at commit 9cd9378.')
}
await writeFile(join(assets, 'qualification.json'), JSON.stringify(data))
await writeFile(join(site, 'designs.json'), JSON.stringify(designs.map(({ id, name, format }) => ({ id, name, format }))))
for (const spec of designs) {
  const file = `${spec.id}.tldr`
  await copyFile(join(batch, 'posters/tldraw', file), join(site, 'boards', file)).catch(error => {
    if (error.code !== 'ENOENT') throw error
  })
}
const fonts = new Set([
  'ibm-plex-mono:400',
  ...designs.flatMap(({ display, body }) => [
    `${body[0]}:400`, `${body[0]}:700`,
    ...(display[0] === 'tldraw-hand' ? [] : [`${display[0]}:${display[2]}`]),
  ]),
])
for (const key of fonts) {
  const [slug, weight] = key.split(':')
  const file = `${slug}-latin-${weight}-normal.woff2`
  const source = join(here, 'node_modules/@fontsource', slug, 'files', file)
  await copyFile(source, join(assets, 'fonts', basename(source)))
}
await build({
  entryPoints: [join(here, 'src/studio.jsx')], outfile: join(site, 'studio.js'),
  bundle: true, format: 'esm', minify: true,
  define: { 'process.env.NODE_ENV': '"production"' },
  loader: { '.woff2': 'dataurl', '.svg': 'dataurl' },
})
await writeFile(join(site, 'index.html'), `<!doctype html>
<html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width">
<title>AIMS 5701 poster studio</title><link rel="icon" href="data:,"><link rel="stylesheet" href="/studio.css">
<style>
*{box-sizing:border-box}html,body,#root{margin:0;width:100%;height:100%;overflow:hidden}
#root{display:flex;flex-direction:column}.editor{position:relative;flex:1;min-height:0}
.toolbar{display:flex;gap:.7rem;align-items:center;padding:.55rem 1rem;color:#212d36;background:#f9fafc;font:14px system-ui}
.toolbar strong{margin-right:.5rem}.toolbar button,.toolbar select{font:inherit;padding:.43rem .6rem;background:white;border:1px solid #b8c2cc;border-radius:5px}
</style>
<div id="root"></div><script type="module" src="/studio.js"></script></html>`)
console.log(`Built the tldraw studio in ${site}`)
