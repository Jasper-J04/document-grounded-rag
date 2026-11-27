import { AssetRecordType, createShapeId, toRichText } from 'tldraw'
import { PROJECT, REPOSITORY, imageSpecs } from './designs.mjs'

export const roles = {
  ink: 'black', muted: 'grey', rule: 'light-violet', accent: 'violet',
  bm25: 'blue', panel: 'light-blue', inverse: 'yellow', dense: 'orange',
  rrf: 'green', soft: 'light-green', tint: 'light-red', danger: 'red', paper: 'white',
}

export function pageSize(format) {
  return format === 'portrait' ? [1188, 1680] : [1680, 1188]
}

const methods = [
  ['bm25', 'BM25'], ['dense', 'Dense'], ['rrf', 'Hybrid RRF'],
]
const settings = [3, 5, 8]

export function assembleData(overview, review, indexAudit) {
  const ret = Object.fromEntries(overview.formal_retrieval.map(r => [`${r.method}-${r.top_k}`, r]))
  const formalReviews = review.filter(r => r.cohort === 'formal24')
  const byView = Object.fromEntries(['unchecked', 'checked'].map(view => {
    const rows = formalReviews.filter(r => r.view === view)
    const fields = ['n', 'correct', 'shown_claims', 'supported_claims', 'citation_pairs', 'supporting_citations']
    return [view, Object.fromEntries(fields.map(field => [field, rows.reduce((sum, r) => sum + r[field], 0)]))]
  }))
  const correctBySetting = Object.fromEntries(formalReviews.filter(r => r.view === 'unchecked')
    .map(r => [`${r.method}-${r.top_k}`, `${r.correct}/${r.n}`]))
  const deltas = overview.formal_qa.filter(r => r.view === 'checked').map(row => {
    const baseline = overview.formal_qa.find(r => r.view === 'unchecked' && r.method === row.method && r.top_k === row.top_k)
    return (row.e2e_p50_ms - baseline.e2e_p50_ms) / 1000
  })
  return {
    ret, byView, correctBySetting, retrievalRuns: overview.retrieval_runs, qaPairs: overview.paired_runs,
    auditViews: review.filter(r => r.cohort === 'formal24').reduce((s, r) => s + r.n, 0)
      + 2 * overview.supplement_pairs,
    widths: [Math.round(Math.min(...deltas)), Math.round(Math.max(...deltas))],
    corpusCount: Object.values(indexAudit.collections).reduce((sum, c) => sum + c.documents, 0),
    chunks: Object.values(indexAudit.passages).reduce((sum, n) => sum + n, 0),
  }
}

const pct = (part, all) => `${(part / all * 100).toFixed(1)}%`
const commas = amount => amount.toLocaleString('en-US')
const inset = ([x, y, w, h], p) => [x + p, y + p, w - p * 2, h - p * 2]

function primitives(editor, spec) {
  const ids = []
  const items = []
  const canvas = document.createElement('canvas').getContext('2d')
  const theme = editor.getCurrentTheme()

  function add(type, x, y, props, meta = {}, opacity = 1, isLocked = false) {
    const id = createShapeId(`${spec.id}-${ids.length + 1}`)
    ids.push(id)
    items.push({ id, type, x, y, props, opacity, isLocked, meta })
    return id
  }

  function width(value, size, font) {
    canvas.font = `${size}px ${theme.fonts[font].fontFamily}`
    return canvas.measureText(value).width
  }

  function wrap(value, size, w, font) {
    return value.split('\n').flatMap(paragraph => {
      const words = paragraph.split(/\s+/)
      const lines = []
      let line = ''
      for (const word of words) {
        const next = line ? `${line} ${word}` : word
        if (line && width(next, size, font) > w - 7) {
          lines.push(line)
          line = word
        } else {
          line = next
        }
      }
      lines.push(line)
      return lines
    })
  }

  function text(x, y, w, value, {
    size = 21, font = 'sans', color = 'ink', align = 'start',
    single = false, maxH = Infinity, min = 13, role = 'copy',
  } = {}) {
    let lines
    const startingSize = size
    while (true) {
      lines = single ? [value] : wrap(value, size, w, font)
      const lineFits = lines.every(line => width(line, size, font) <= w - 4)
      const heightFits = lines.length * size * theme.lineHeight <= maxH
      if (lineFits && heightFits) break
      size -= 0.5
      if (size < min) {
        throw Error(`${spec.id} ${role} at ${x},${y}: "${value}" cannot fit ${w} by ${maxH} at ${startingSize}px`)
      }
    }
    const scale = size / 24
    add('text', x, y, {
      richText: toRichText(lines.join('\n')), font, color: roles[color], size: 'm',
      autoSize: false, w: w / scale, textAlign: align, scale,
    }, { posterRole: role, authoredSize: size })
    return lines.length * size * theme.lineHeight
  }

  function rect(x, y, w, h, color, opacity = 1, geo = 'rectangle', isLocked = false) {
    return add('geo', x, y, { geo, color: roles[color], dash: 'solid', fill: 'solid', w, h, size: 's' },
      { posterFill: true }, opacity, isLocked)
  }

  function line(points, color = 'rule', opacity = 1) {
    const [x, y] = points[0]
    const nodes = Object.fromEntries(points.map(([px, py], index) => {
      const order = `a${index + 1}`
      return [order, { id: order, index: order, x: px - x, y: py - y }]
    }))
    return add('line', x, y, { points: nodes, color: roles[color], size: 's', dash: 'solid', spline: 'line' }, {}, opacity)
  }

  function arrow(x1, y1, x2, y2, color = 'accent') {
    const angle = Math.atan2(y2 - y1, x2 - x1)
    const ends = [-0.62, 0.62].map(offset => [
      x2 - 8 * Math.cos(angle + offset), y2 - 8 * Math.sin(angle + offset),
    ])
    line([[x1, y1], [x2, y2]], color)
    line([ends[0], [x2, y2], ends[1]], color)
  }

  function picture(x, y, w, h, asset, region, focus) {
    let [left, top, right, bottom] = region
    const sourceW = right - left
    const sourceH = bottom - top
    const targetAspect = w / h
    if (sourceW / sourceH > targetAspect) {
      const keep = sourceH * targetAspect
      left += (sourceW - keep) * focus[0]
      right = left + keep
    } else {
      const keep = sourceW / targetAspect
      top += (sourceH - keep) * focus[1]
      bottom = top + keep
    }
    add('image', x, y, {
      assetId: asset.id, w, h,
      crop: {
        topLeft: { x: left / asset.props.w, y: top / asset.props.h },
        bottomRight: { x: right / asset.props.w, y: bottom / asset.props.h },
      },
      altText: asset.props.name,
    }, { posterRole: 'cloud screenshot' })
  }

  return { ids, items, text, rect, line, arrow, picture }
}

function decorate(b, spec, w, h) {
  b.rect(0, 0, w, h, 'paper', 1, 'rectangle', true)
  const presets = {
    grid() {
      b.rect(58, 39, 148, 5, 'accent')
      for (const i of [0, 1, 2]) b.rect(996 + 46 * i, 54, 34, 4, 'rule')
    },
    terminal() {
      b.rect(38, 37, 492, 1076, 'soft')
      b.rect(38, 37, 7, 1076, 'accent')
    },
    editorial() {
      b.line([[58, 45], [1130, 45]], 'accent')
      b.rect(1075, 67, 55, 247, 'soft')
    },
    blueprint() {
      for (let x = 24; x < w; x += 56) b.line([[x, 22], [x, h - 23]], 'rule', 0.32)
      for (let y = 22; y < h; y += 56) b.line([[24, y], [w - 24, y]], 'rule', 0.32)
    },
    swiss() { b.rect(0, 0, w, 19, 'accent'); b.rect(58, 275, 1072, 5, 'ink') },
    studio() {
      b.rect(1368, 42, 172, 172, 'soft', 1, 'ellipse')
      b.rect(1506, 75, 89, 89, 'tint', 1, 'ellipse')
    },
    atlas() { b.rect(0, 0, 19, h, 'accent'); b.rect(58, 240, 1072, 2, 'rule') },
    signal() {
      b.rect(58, 222, 1564, 5, 'accent')
      b.rect(568, 230, 503, 881, 'soft', 0.53)
    },
    journal() {
      b.line([[58, 40], [1130, 40]], 'accent')
      b.line([[58, 47], [1130, 47]], 'rule')
      b.line([[58, 329], [1130, 329]], 'accent')
    },
    spotlight() { b.rect(58, 52, 216, 7, 'accent'); b.rect(842, 63, 7, 275, 'rule') },
  }
  presets[spec.decoration]()
}

function header(b, spec) {
  const { x, y, w, size, lines, align = 'start' } = spec.header
  b.text(x, y, w, 'AIMS 5701  /  LZ08', {
    size: 17, font: 'mono', color: 'accent', align, role: 'course',
  })
  const multiline = lines.length > 1
  const step = size * (spec.decoration === 'terminal' ? 0.98 : 1.01)
  lines.forEach((line, i) => b.text(x, y + 35 + step * i, w, line, {
    size, font: 'serif', align, single: true, min: size * 0.71, role: 'headline',
  }))
  const bottom = y + 35 + step * (lines.length - 1) + size * 1.21
  b.text(x, bottom + (multiline ? 10 : 7), w - (spec.decoration === 'editorial' ? 70 : 0), PROJECT, {
    size: spec.decoration === 'terminal' ? 18 : 22,
    color: 'muted', align, maxH: spec.decoration === 'terminal' ? 61 : 54, role: 'project title',
  })
}

function panel(b, box, heading, subheading, { fill = 'panel', pad = 21, size = 27 } = {}) {
  b.rect(...box, fill)
  const [x, y, w, h] = inset(box, pad)
  const headerH = b.text(x, y, w, heading, { size, font: 'draw', maxH: 46, role: 'section title' })
  const subH = subheading ? b.text(x, y + headerH + 5, w, subheading, {
    size: 16.5, color: 'muted', maxH: 52, role: 'section description',
  }) : 0
  const offset = headerH + (subH ? subH + 12 : 6)
  return [x, y + offset, w, h - offset]
}

function architecture(b, box, data, spec) {
  const [x, y, w, h] = panel(b, box, 'System architecture', 'FastAPI serves Ask, Compare and the live Debug trace.')
  const nodes = [
    ['Index', `Django + Flask manuals\n${data.corpusCount} chapters, ${commas(data.chunks)} chunks`],
    ['Retrieve', 'SQLite FTS5 BM25 and Nomic cosine\nRRF fuses both ranks'],
    ['Excerpt', 'Top-k of 3, 5 or 8\nAbout 650 chars per excerpt'],
    ['Generate', 'Qwen3-4B Q4_K_M via llama.cpp\nClaims + citation IDs'],
    ['Check', 'Optional Qwen check of cited lines\nShow, flag or abstain'],
  ]
  if (w >= 750 && h < 250) {
    const gap = 17
    const each = (w - gap * 4) / 5
    const height = Math.min(h - 7, 143)
    for (const [i, [name, description]] of nodes.entries()) {
      const xx = x + i * (each + gap)
      b.rect(xx, y, each, height, 'soft')
      b.rect(xx, y, each, 3, 'accent')
      b.text(xx + 9, y + 11, each - 18, name, { size: 21, font: 'draw', single: true })
      b.text(xx + 9, y + 38, each - 18, description, { size: 16.5, maxH: height - 40 })
      if (i < nodes.length - 1) b.arrow(xx + each + 1, y + height / 2, xx + each + gap - 2, y + height / 2)
    }
    return
  }
  const gap = 13
  const height = Math.min((h - gap * 4) / 5, 137)
  for (const [i, [name, description]] of nodes.entries()) {
    const yy = y + i * (height + gap)
    b.rect(x, yy, w, height, 'soft')
    b.rect(x, yy, 4, height, 'accent')
    const font = w < 360 ? 18 : 20
    b.text(x + 13, yy + 8, w - 24, name, { size: font, font: 'draw' })
    b.text(x + 13, yy + font + 12, w - 24, description, { size: 16.5, maxH: height - font - 12 })
    if (i < nodes.length - 1) b.arrow(x + w / 2, yy + height + 1, x + w / 2, yy + height + gap - 1)
  }
}

function protocol(b, box, data) {
  const [x, y, w, h] = panel(b, box, 'Experiment design', 'The corpus and CPU model stay fixed.')
  const steps = [
    [data.retrievalRuns, 'retrieval runs', '78 questions across BM25, Dense and RRF at k=3, 5 and 8.'],
    [data.qaPairs, 'paired drafts', '246 formal runs, 12 pilot runs and 60 supplemental runs. Each draft is shown with checking off and on.'],
    [data.auditViews, 'reviewed answers', 'One blinded Codex reviewer scored correctness and citation support from the source excerpts.'],
  ]
  const unit = h / 3
  for (const [i, [count, label, explanation]] of steps.entries()) {
    const yy = y + unit * i
    if (i) b.line([[x, yy - 5], [x + w, yy - 5]])
    const tall = unit >= 103
    const nw = w >= 500 ? 108 : 86
    b.text(x, yy, nw, `${count}`, { size: tall ? 45 : 34, font: 'serif', color: 'accent', single: true })
    b.text(x + nw + 6, yy + (tall ? 6 : 0), w - nw - 6, label, {
      size: 21, font: 'draw', min: 16, maxH: 25,
    })
    b.text(x + nw + 6, yy + (tall ? 35 : 25), w - nw - 6, explanation, {
      size: tall ? 17.5 : 16.5, min: 13.5, maxH: unit - (tall ? 40 : 29),
    })
  }
}

function matrix(b, x, y, w, h, records) {
  const labelWidth = w < 360 ? 87 : 103
  const cell = (w - labelWidth) / 3
  const step = Math.min(Math.max(29, (h - 25) / 3), 45)
  for (const [i, k] of settings.entries()) {
    b.text(x + labelWidth + i * cell, y, cell - 4, `k=${k}`, { size: 16, font: 'mono', align: 'middle' })
  }
  for (const [i, [method, label]] of methods.entries()) {
    const yy = y + 25 + i * step
    b.text(x, yy + 4, labelWidth - 4, label, { size: 16, font: 'draw', color: method, single: true })
    for (const [j, k] of settings.entries()) {
      const value = records[`${method}-${k}`].retrieval_recall
      b.rect(x + labelWidth + j * cell, yy, cell - 4, step - 4, 'soft', 0.48 + value * 0.5)
      b.text(x + labelWidth + j * cell, yy + 4, cell - 4, pct(value, 1), {
        size: 16, font: 'mono', align: 'middle', single: true,
      })
    }
  }
}

function plot(b, x, y, w, h, records, drawBars) {
  const padLeft = 42
  const span = w - padLeft - 14
  const bottom = y + h - 58
  const top = y + 7
  const limits = drawBars ? [0, 100] : [50, 100]
  const toY = value => bottom - (value * 100 - limits[0]) * (bottom - top) / (limits[1] - limits[0])
  const ticks = drawBars ? [0, 50, 100] : [50, 75, 100]
  for (const t of ticks) {
    const yy = toY(t / 100)
    b.line([[x + padLeft, yy], [x + w - 1, yy]])
    b.text(x, yy - 9, padLeft - 5, `${t}`, { size: 14, font: 'mono', color: 'muted', align: 'end' })
  }
  const xs = settings.map((_, i) => x + padLeft + span * (i + 0.5) / 3)
  for (const [j, k] of settings.entries()) {
    b.text(xs[j] - 31, bottom + 7, 62, `k=${k}`, {
      size: 15, font: 'mono', color: 'muted', single: true, align: 'middle',
    })
  }
  for (const [i, [method, label]] of methods.entries()) {
    const points = xs.map((xx, j) => [xx, toY(records[`${method}-${settings[j]}`].retrieval_recall)])
    if (drawBars) {
      const bw = Math.min(24, span / 13)
      for (const [xx, yy] of points) b.rect(xx + (i - 1.5) * (bw + 2), yy, bw, bottom - yy, method)
    } else {
      b.line(points, method)
      for (const [xx, yy] of points) b.rect(xx - 4, yy - 4, 8, 8, method, 1, 'ellipse')
    }
    const legendWidth = w / 3
    b.rect(x + i * legendWidth, bottom + 38, 13, 8, method)
    b.text(x + 18 + i * legendWidth, bottom + 32, legendWidth - 20, label, {
      size: 14.5, color: 'muted', single: true,
    })
  }
}

function endpoints(b, x, y, w, h, records) {
  const label = w < 430 ? 96 : 115
  const mark = w - label - 45
  const rowHeight = Math.min(47, (h - 27) / 3)
  b.text(x + label, y, mark, 'k=3  to  k=8', { size: 16, font: 'mono', color: 'muted' })
  for (const [i, [method, title]] of methods.entries()) {
    const yy = y + 34 + rowHeight * i
    const start = records[`${method}-3`].retrieval_recall
    const end = records[`${method}-8`].retrieval_recall
    const lowX = x + label + mark * (start - 0.40) / 0.60
    const highX = x + label + mark * (end - 0.40) / 0.60
    b.text(x, yy - 9, label - 7, title, { size: 16, font: 'draw', color: method, single: true })
    b.line([[x + label, yy], [x + w - 8, yy]], 'rule')
    b.line([[lowX, yy], [highX, yy]], method)
    for (const [xx, n] of [[lowX, start], [highX, end]]) {
      b.rect(xx - 4, yy - 4, 8, 8, method, 1, 'ellipse')
      b.text(xx - 27, yy + 8, 54, pct(n, 1), { size: 13, font: 'mono', align: 'middle', single: true })
    }
  }
}

function retrieval(b, box, data, spec) {
  const [x, y, w, h] = panel(b, box, 'Retrieval results', 'Full-span recall (%) on 69 gold ranges from 60 single-framework questions.')
  const showExcerpts = !spec.blocks.takeaway && h >= 246
  const chartMax = { matrix: 167, dumbbell: 177, line: 221, bars: 221 }[spec.chart]
  const chartH = Math.min(chartMax, h - (showExcerpts ? 111 : 76))
  if (spec.chart === 'matrix') matrix(b, x, y + 2, w, chartH, data.ret)
  else if (spec.chart === 'dumbbell') endpoints(b, x, y + 2, w, chartH, data.ret)
  else plot(b, x, y + 2, w, chartH, data.ret, spec.chart === 'bars')
  const yy = y + chartH + 7
  b.line([[x, yy], [x + w, yy]])
  const gain = b.text(x, yy + 6, w, 'RRF leads at k=3. BM25 leads at 5 and 8.', {
    size: 17, font: 'draw', maxH: 38,
  })
  const scores = data.correctBySetting
  const qualityY = yy + gain + 10
  const qualityH = b.text(x, qualityY, w,
    `At k=3 and k=8, BM25 scores ${scores['bm25-3']} and ${scores['bm25-8']} fully correct. RRF scores ${scores['rrf-3']} and ${scores['rrf-8']}.`,
    { size: 15.5, color: 'muted', maxH: Math.min(56, y + h - qualityY), min: 13.5 })
  const excerptY = qualityY + qualityH + 6
  if (showExcerpts && y + h - excerptY >= 34) {
    const { retrieved_spans, context_spans, gold_spans } = data.ret['bm25-8']
    b.text(x, excerptY, w, `BM25 k=8 passes ${context_spans}/${gold_spans} full spans to Qwen after retrieving ${retrieved_spans}.`, {
      size: 15.5, color: 'muted', maxH: y + h - excerptY,
    })
  }
}

function review(b, box, data, spec) {
  const [x, y, w, h] = panel(b, box, 'Evidence checking', 'Citation support on the same 96 reviewed draft pairs.', {
    fill: spec.decoration === 'spotlight' || spec.decoration === 'swiss' ? 'soft' : 'panel',
  })
  const views = [data.byView.unchecked, data.byView.checked]
  const tileGap = 14
  const wide = w > 700
  const tall = h > 300
  const tileHeight = tall ? 138 : (h < 210 ? 88 : 101)
  const col = (w - tileGap) / 2
  for (const [i, item] of views.entries()) {
    const xx = x + i * (col + tileGap)
    b.rect(xx, y, col, tileHeight, i ? 'accent' : 'paper')
    const color = i ? 'inverse' : 'ink'
    const caption = i ? 'CHECK ON' : 'CHECK OFF'
    b.text(xx + 12, y + 8, col - 24, caption, { size: 14, font: 'mono', color, single: true })
    b.text(xx + 12, y + 23, col - 24, pct(item.supporting_citations, item.citation_pairs), {
      size: tall ? 59 : Math.min(wide ? 49 : 44, (tileHeight - 50) / 1.16), font: 'serif', color, single: true, min: 29,
    })
    b.text(xx + 12, y + tileHeight - 24, col - 24, `${item.supporting_citations}/${item.citation_pairs} pairs`, {
      size: 15, color, single: true, min: 12.5,
    })
  }
  let yy = y + tileHeight + 11
  const score = views[0]
  const supportedRemoved = score.supported_claims - views[1].supported_claims
  const unsupportedRemoved = score.shown_claims - views[1].shown_claims - supportedRemoved
  const cues = [
    [`${score.correct}/${score.n} fully correct with either setting`, 'draw', 'ink'],
    [`${unsupportedRemoved} unsupported claims removed. ${supportedRemoved} supported claims also removed.`, 'sans', 'ink'],
    [`Median end-to-end latency rose ${data.widths[0]}-${data.widths[1]} s across four settings.`, 'sans', 'muted'],
  ]
  for (const [value, font, color] of cues) {
    const used = b.text(x, yy, w, value, {
      size: font === 'draw' ? (tall ? 27 : 20) : (tall ? 21 : 16.5), font, color,
      maxH: Math.min(tall ? 59 : 46, y + h - yy), min: 13.5,
    })
    yy += used + (tall ? 11 : 4)
  }
  if (y + h - yy >= 51) {
    b.line([[x, yy], [x + w, yy]])
    b.text(x, yy + 8, w,
      `Fully supported claims rose from ${pct(views[0].supported_claims, views[0].shown_claims)} to ${pct(views[1].supported_claims, views[1].shown_claims)}.`,
      { size: 17.5, color: 'accent', font: 'draw', maxH: Math.min(39, y + h - yy - 8) })
  }
}

function proof(b, box, spec, asset) {
  const notes = imageSpecs[spec.image]
  const short = box[3] < 260
  const [x, y, w, h] = panel(b, box, 'Live prototype', '', { pad: short ? 15 : 21, size: short ? 23 : 27 })
  if (w >= 650 && h < 390) {
    const area = w * (box[3] < 205 ? 0.50 : 0.57)
    b.picture(x, y + 3, area, h - 4, asset, notes.crop, notes.focus)
    const tx = x + area + 16
    const tw = w - area - 16
    const titleH = b.text(tx, y + 4, tw, notes.label, { size: short ? 19 : 24, font: 'draw', maxH: 55 })
    b.text(tx, y + titleH + 12, tw, notes.caption, {
      size: short ? 15.5 : 20, color: 'muted', maxH: h - titleH - 13,
    })
    return
  }
  const labelH = b.text(x, y + 1, w, notes.label, {
    size: short ? 17 : 20, font: 'draw', single: true, min: 14,
  })
  const textH = short ? 34 : 61
  const imageY = y + labelH + 9
  const imageH = h - labelH - textH - 16
  b.picture(x, imageY, w, imageH, asset, notes.crop, notes.focus)
  b.text(x, imageY + imageH + 7, w, notes.caption, {
    size: short ? 14 : 17.5, color: 'muted', maxH: textH, min: 12.5,
  })
}

function takeaway(b, box, data) {
  const [x, y, w, h] = panel(b, box, 'What reaches the model?', 'BM25 at k=8 on the formal questions.', { fill: 'soft' })
  const { retrieved_spans, context_spans, gold_spans } = data.ret['bm25-8']
  const each = w / 2
  for (const [i, [count, label]] of [[retrieved_spans, 'retrieved'], [context_spans, 'in excerpts']].entries()) {
    b.text(x + i * each, y + 15, each - 8, `${count}/${gold_spans}`, {
      size: 52, font: 'serif', color: i ? 'accent' : 'ink', single: true,
    })
    b.text(x + i * each, y + 76, each - 8, label, { size: 19, font: 'draw' })
  }
  b.line([[x, y + 114], [x + w, y + 114]])
  b.text(x, y + 128, w, 'Inspect both the rank and the excerpt. A document can be found while the supporting lines are lost to the passage budget.', {
    size: 22, maxH: h - 128, min: 16,
  })
}

async function makeAsset(editor, spec) {
  const image = imageSpecs[spec.image]
  const url = `/assets/${image.file}`
  const response = await fetch(url)
  if (!response.ok) throw Error(`Missing original browser capture ${image.file}`)
  const blob = await response.blob()
  const bitmap = await createImageBitmap(blob)
  const id = AssetRecordType.createId(spec.image)
  const asset = {
    id, type: 'image', typeName: 'asset',
    props: {
      name: image.label, src: url, w: bitmap.width, h: bitmap.height,
      mimeType: 'image/png', isAnimated: false, fileSize: blob.size,
    },
    meta: { source: `output/browser/${image.file}` },
  }
  bitmap.close()
  editor.createAssets([asset])
  return asset
}

export async function drawPoster(editor, spec, qualification) {
  const data = assembleData(qualification.overview, qualification.review, qualification.indexAudit)
  const b = primitives(editor, spec)
  const [w, h] = pageSize(spec.format)
  const asset = await makeAsset(editor, spec)
  decorate(b, spec, w, h)
  header(b, spec)
  for (const [name, box] of Object.entries(spec.blocks)) {
    if (name === 'architecture') architecture(b, box, data, spec)
    if (name === 'protocol') protocol(b, box, data)
    if (name === 'retrieval') retrieval(b, box, data, spec)
    if (name === 'review') review(b, box, data, spec)
    if (name === 'proof') proof(b, box, spec, asset)
    if (name === 'takeaway') takeaway(b, box, data)
  }
  const footerY = h - (spec.format === 'portrait' ? 99 : 61)
  b.line([[58, footerY], [w - 58, footerY]], 'rule')
  b.text(58, footerY + 11, w - 116, REPOSITORY, { font: 'mono', color: 'muted', size: 15, single: true })
  b.text(58, footerY + 11, w - 116, 'Django 5.2.19 and Flask 3.1.3  /  Cloud CPU study', {
    color: 'muted', size: 15, align: 'end', single: true,
  })
  editor.updatePage({ id: editor.getCurrentPageId(), name: spec.name, meta: {
    posterTheme: spec.id, widthMm: w / 4, heightMm: h / 4,
    evidence: '9cd9378', project: PROJECT,
  } })
  editor.createShapes(b.items)
  editor.zoomToFit({ inset: 22 })
  return { ids: b.ids, frame: { x: 0, y: 0, w, h } }
}
