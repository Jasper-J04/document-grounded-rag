import { AssetRecordType, createShapeId, toRichText } from 'tldraw'
import { PROJECT, REPOSITORY, imageSpecs } from './designs.mjs'

export const roles = {
  ink: 'black', muted: 'grey', rule: 'light-violet', accent: 'violet',
  bm25: 'blue', dense: 'orange',
  rrf: 'green', soft: 'light-green', tint: 'light-red', danger: 'red', paper: 'white',
}

export function pageSize(format) {
  return format === 'portrait' ? [1188, 1680] : [1680, 1188]
}

const methods = [
  ['bm25', 'BM25'], ['dense', 'Dense'], ['rrf', 'Hybrid RRF'],
]
const settings = [3, 5, 8]

export function assembleData(overview, review, indexAudit, budget, chunking) {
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
    ret, byView, budget, chunking, correctBySetting, formalReviews,
    collections: indexAudit.collections, passages: indexAudit.passages,
    retrievalRuns: overview.retrieval_runs, qaPairs: overview.paired_runs,
    auditViews: review.filter(r => r.cohort === 'formal24').reduce((s, r) => s + r.n, 0)
      + 2 * overview.supplement_pairs,
    widths: [Math.round(Math.min(...deltas)), Math.round(Math.max(...deltas))],
    corpusCount: Object.values(indexAudit.collections).reduce((sum, c) => sum + c.documents, 0),
    chunks: Object.values(indexAudit.passages).reduce((sum, n) => sum + n, 0),
  }
}

const pct = (part, all) => `${(part / all * 100).toFixed(1)}%`
const commas = amount => amount.toLocaleString('en-US')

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

  function line(points, color = 'rule', opacity = 1, dash = 'solid', size = 's') {
    const [x, y] = points[0]
    const nodes = Object.fromEntries(points.map(([px, py], index) => {
      const order = `a${index + 1}`
      return [order, { id: order, index: order, x: px - x, y: py - y }]
    }))
    return add('line', x, y, { points: nodes, color: roles[color], size, dash, spline: 'line' }, {}, opacity)
  }

  function arrow(x1, y1, x2, y2, color = 'accent', dash = 'solid') {
    const angle = Math.atan2(y2 - y1, x2 - x1)
    const ends = [-0.62, 0.62].map(offset => [
      x2 - 8 * Math.cos(angle + offset), y2 - 8 * Math.sin(angle + offset),
    ])
    line([[x1, y1], [x2, y2]], color, 1, dash)
    line([ends[0], [x2, y2], ends[1]], color, 1, dash)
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

const isHand = spec => ['notebook', 'whiteboard'].includes(spec.treatment)

function pageFurniture(b, spec, w, h) {
  b.rect(0, 0, w, h, 'paper', 1, 'rectangle', true)
  const [x, y, width, size, lines] = spec.header
  const centered = spec.treatment === 'proceedings'
  const align = centered ? 'middle' : 'start'
  if (spec.treatment === 'notebook') {
    for (let yy = 276; yy < h - 54; yy += 31) b.line([[42, yy], [w - 39, yy]], 'rule', .30)
    b.line([[46, 38], [46, h - 48]], 'danger', .60)
  } else if (spec.treatment === 'folio') {
    b.rect(0, 0, 13, h, 'soft')
  } else if (spec.treatment === 'ledger') {
    b.rect(44, 33, 4, 209, 'accent')
  } else if (spec.treatment === 'proceedings') {
    b.line([[44, 27], [w - 44, 27]], 'accent')
    b.line([[44, 273], [w - 44, 273]], 'accent')
  } else if (spec.treatment === 'plate') {
    b.line([[1090, 32], [1090, 203]], 'rule')
  } else if (spec.treatment === 'chartbook') {
    b.line([[817, 43], [817, 258]], 'rule')
  } else {
    b.line([[x, y - 5], [x + Math.min(width, 152), y - 5]], 'accent', 1, isHand(spec) ? 'draw' : 'solid', 'm')
  }
  const inset = spec.treatment === 'ledger' ? 17 : 0
  b.text(x + inset, y + 5, width - inset, 'AIMS 5701  /  LZ08', {
    size: 16.5, font: 'mono', color: 'accent', align, role: 'course',
  })
  let yy = y + 36
  for (const line of lines) {
    b.text(x + inset, yy, width - inset, line, {
      size, min: size * .79, font: 'serif', align, single: true, role: 'headline',
    })
    yy += size * 1.02
  }
  b.text(x + inset, yy + (lines.length > 1 ? 13 : 12), width - inset, PROJECT, {
    size: spec.treatment === 'chartbook' ? 19 : 21, color: 'muted', align, maxH: 54, role: 'project title',
  })
  const footY = h - 54
  b.line([[44, footY], [w - 44, footY]], 'rule')
  b.text(44, footY + 11, w - 88, REPOSITORY, { size: 15, font: 'mono', color: 'muted', single: true })
  b.text(44, footY + 11, w - 88, 'Cloud rerun  /  26 November 2026  /  9cd9378', {
    size: 15, color: 'muted', align: 'end', single: true,
  })
}

function section(b, box, title, spec, subtitle = '') {
  const [x, y, w, h] = box
  const hand = isHand(spec)
  const size = hand ? 28 : spec.treatment === 'journal' ? 30 : 27
  const font = hand || spec.treatment === 'journal' || spec.treatment === 'proceedings' ? 'serif' : 'draw'
  const sideAccent = ['plate', 'foldout', 'chartbook'].includes(spec.treatment)
  if (sideAccent) b.rect(x, y + 5, 3, size * 1.13, 'accent')
  const inset = sideAccent ? 12 : 0
  const headerH = b.text(x + inset, y, w - inset, title, {
    size, font, color: 'accent', maxH: 45, role: 'section name',
  })
  if (spec.treatment === 'ledger' || spec.treatment === 'columns') {
    b.line([[x, y + headerH + 2], [x + w, y + headerH + 2]], 'rule')
  }
  const subY = y + headerH + 9
  const subH = subtitle ? b.text(x, subY, w, subtitle, {
    size: 16.5, color: 'muted', maxH: 44, role: 'section subtitle',
  }) : 0
  const top = subY + subH + (subtitle ? 9 : 2)
  return [x, top, w, h - (top - y)]
}

const stages = [
  ['Index manuals', 'Split frozen documents into cited passages. Build SQLite FTS5 and Nomic vectors.'],
  ['Rank passages', 'Choose BM25, Nomic cosine or RRF. RRF fuses ranks from both retrievers.'],
  ['Select excerpts', 'Keep k=3, 5 or 8 passages. Cap each excerpt at about 650 characters.'],
  ['Draft with citations', 'Qwen3-4B Q4_K_M on CPU via llama.cpp writes claims and citation IDs.'],
  ['Check and display', 'Validate IDs, optionally check cited lines, then show the answer, flags and links.'],
]

function architecture(b, box, spec, mode) {
  const [x, y, w, h] = section(b, box, 'System architecture', spec,
    mode === 'spine' ? 'FastAPI serves Ask, Compare and Debug.'
      : 'FastAPI handles Ask, Compare and the live Debug trace. Generate and check on the same local model.')
  if (mode === 'flow' || mode === 'fold') {
    const rows = mode === 'flow' ? [stages] : [stages.slice(0, 3), stages.slice(3)]
    const gapY = 17
    const blockH = Math.min(121, (h - (rows.length - 1) * gapY) / rows.length)
    rows.forEach((nodes, row) => {
      const gap = 17
      const blockW = (w - gap * (nodes.length - 1)) / nodes.length
      nodes.forEach(([name, text], col) => {
        const xx = x + col * (blockW + gap)
        const yy = y + row * (blockH + gapY)
        b.rect(xx, yy, blockW, blockH, 'soft')
        b.line([[xx, yy], [xx + blockW, yy]], 'accent')
        b.text(xx + 10, yy + 7, blockW - 20, name, { font: 'draw', size: 19.5, single: true, min: 15.5 })
        b.text(xx + 10, yy + 34, blockW - 20, text, { size: 16.5, maxH: blockH - 37, min: 13.5 })
        if (col < nodes.length - 1) b.arrow(xx + blockW + 2, yy + blockH / 2, xx + blockW + gap - 2, yy + blockH / 2)
      })
    })
    if (mode === 'fold') {
      const yy = y + blockH + gapY / 2
      b.line([[x + w - 20, y + blockH], [x + w - 20, yy], [x + 30, yy]], 'accent')
      b.arrow(x + 30, yy, x + 30, y + blockH + gapY - 1)
    }
    return
  }
  if (mode === 'spine') {
    const lead = 25
    const step = (h - 4) / stages.length
    const hand = isHand(spec)
    b.line([[x + 4, y + 6], [x + 4, y + h - step + 18]], 'accent', .86, hand ? 'draw' : 'solid')
    for (const [i, [title, body]] of stages.entries()) {
      const yy = y + i * step
      b.rect(x, yy + 6, 8, 8, 'accent', 1, 'ellipse')
      b.text(x + lead, yy, w - lead, title, {
        size: hand ? 22 : 20, font: hand ? 'serif' : 'draw', maxH: 28,
      })
      b.text(x + lead, yy + 31, w - lead, body, { size: 17, maxH: step - 37, min: 14 })
      if (i !== stages.length - 1) {
        b.line([[x + lead, yy + step - 7], [x + w, yy + step - 7]], 'rule', .86, hand ? 'draw' : 'solid')
      }
    }
    return
  }
  const step = h / stages.length
  const labelW = Math.min(w * .33, 198)
  for (const [i, [title, body]] of stages.entries()) {
    const yy = y + i * step
    if (i % 2 === 0 && spec.treatment === 'ledger') b.rect(x, yy, w, step - 2, 'soft')
    b.line([[x, yy], [x + w, yy]], 'rule')
    b.text(x + 5, yy + 5, labelW - 10, title, {
      font: 'draw', size: 18, maxH: step - 6, min: 14,
    })
    b.text(x + labelW + 4, yy + 5, w - labelW - 10, body, {
      size: 16.5, maxH: step - 6, min: 13.5,
    })
  }
}

function corpus(b, box, data, spec, mode) {
  const [x, y, w, h] = section(b, box, 'Corpus and index', spec)
  const sets = [
    ['Django', data.collections.django, data.passages.django],
    ['Flask', data.collections.flask, data.passages.flask],
  ]
  if (mode === 'rows') {
    const a = w * .48, c = w * .22
    b.line([[x, y + 24], [x + w, y + 24]], 'rule')
    b.text(x, y, a, 'Official manual', { size: 15, font: 'draw', color: 'muted' })
    b.text(x + a, y, c, 'Chapters', { size: 15, font: 'draw', color: 'muted', align: 'middle' })
    b.text(x + a + c, y, w - a - c, 'Passages', { size: 15, font: 'draw', color: 'muted', align: 'end' })
    for (const [i, [name, cset, count]] of sets.entries()) {
      const yy = y + 30 + i * 27
      b.text(x, yy, a, `${name} ${cset.version}`, { size: 17.5, font: 'draw', single: true, min: 14 })
      b.text(x + a, yy, c, String(cset.documents), { size: 17.5, font: 'mono', align: 'middle' })
      b.text(x + a + c, yy, w - a - c, commas(count), { size: 17.5, font: 'mono', align: 'end' })
    }
    b.line([[x, y + 83], [x + w, y + 83]], 'rule')
    const used = b.text(x, y + 90, w, `${data.corpusCount} chapters · ${commas(data.chunks)} passages · pinned source lines`, {
      size: 16.5, color: 'muted', maxH: h - 90, min: 14,
    })
    if (h - 99 - used >= 40) {
      const { target_tokens: target, overlap_tokens: overlap } = data.chunking
      b.text(x, y + 99 + used, w,
        `The index targets ${target} tokens per chunk with roughly ${overlap} tokens of overlap.`,
        { size: 16.5, color: 'muted', maxH: h - 99 - used, min: 14 })
    }
    return
  }
  if (mode === 'stack') {
    for (const [i, [name, cset, count]] of sets.entries()) {
      const yy = y + i * 52
      b.text(x, yy, w, `${name} ${cset.version}`, { size: 19, font: 'draw', single: true })
      b.text(x, yy + 25, w, `${cset.documents} chapters and ${commas(count)} passages`, { size: 16.5, color: 'muted', single: true, min: 14 })
    }
    b.text(x, y + 106, w, `${data.corpusCount} chapters · ${commas(data.chunks)} passages`, {
      size: 16, color: 'accent', maxH: h - 106, min: 13.5,
    })
    return
  }
  const value = `${data.corpusCount} chapters and ${commas(data.chunks)} passages`
  b.text(x, y, w, value, { size: 23, font: 'draw', single: true, min: 17.5 })
  b.text(x, y + 38, w, 'Django 5.2.19 and Flask 3.1.3 official manuals. Indexed excerpts retain original file, version and line range.', {
    size: 17, maxH: h - 41, color: 'muted', min: 14.5,
  })
}

function protocol(b, box, data, spec, mode) {
  const [x, y, w, h] = section(b, box, 'Experiment design', spec)
  const entries = [
    [data.retrievalRuns, 'retrieval runs', '78 questions across three methods and three passage budgets.'],
    [data.qaPairs, 'paired drafts', '246 formal, 12 pilot and 60 additional pairs. Checking off and on share one draft.'],
    [data.auditViews, 'reviewed views', 'One blinded Codex reviewer scored correctness and citation support from source text.'],
  ]
  if (mode === 'inline') {
    const gap = 20, step = (w - gap * 2) / 3
    for (const [i, [count, label, body]] of entries.entries()) {
      const xx = x + i * (step + gap)
      if (i) b.line([[xx - gap / 2, y + 1], [xx - gap / 2, y + h - 4]], 'rule')
      b.text(xx, y, step, String(count), { size: 35, font: 'serif', color: 'accent', single: true })
      b.text(xx, y + 43, step, label, { size: 18, font: 'draw', single: true })
      b.text(xx, y + 69, step, body, { size: 16, maxH: h - 69, min: 13.5, color: 'muted' })
    }
    return
  }
  const step = h / 3, labelW = Math.min(86, w * .23)
  for (const [i, [count, label, body]] of entries.entries()) {
    const yy = y + i * step
    if (i) b.line([[x, yy - 5], [x + w, yy - 5]], 'rule')
    b.text(x, yy, labelW - 7, String(count), {
      font: 'serif', size: step > 82 ? 37 : 30, color: 'accent', single: true, min: 23,
    })
    b.text(x + labelW, yy, w - labelW, label, { size: 19.5, font: 'draw', single: true })
    b.text(x + labelW, yy + 25, w - labelW, body, {
      size: step > 82 ? 17.5 : 15.5, maxH: step - 29, min: 13.5, color: 'muted',
    })
  }
}

function matrix(b, x, y, w, h, records) {
  const labelW = Math.min(w * .29, 212)
  const cellW = (w - labelW) / 3
  const step = Math.min((h - 27) / 3, 49)
  b.text(x, y, labelW - 7, 'Ranker', { size: 15.5, color: 'muted' })
  for (const [i, k] of settings.entries()) {
    b.text(x + labelW + i * cellW, y, cellW - 4, `k=${k}`, { size: 16, font: 'mono', align: 'middle' })
  }
  for (const [i, [method, title]] of methods.entries()) {
    const yy = y + 27 + i * step
    if (i % 2 === 0) b.rect(x, yy, w, step, 'soft', .66)
    b.line([[x, yy], [x + w, yy]], 'rule')
    b.text(x + 5, yy + 7, labelW - 9, title, { size: 18, font: 'draw', color: method, single: true, min: 14 })
    for (const [j, k] of settings.entries()) {
      const score = records[`${method}-${k}`]
      b.text(x + labelW + j * cellW, yy + 7, cellW - 6, pct(score.retrieved_spans, score.gold_spans), {
        size: 17.5, font: 'mono', align: 'middle', single: true, min: 15,
      })
    }
  }
  b.line([[x, y + 27 + 3 * step], [x + w, y + 27 + 3 * step]], 'rule')
}

function plot(b, x, y, w, h, records, bars) {
  const left = 54
  const axisW = w - left - 15
  const bottom = y + h - 53
  const top = y + 6
  const toY = score => bottom - score * (bottom - top)
  for (const tick of [0, 25, 50, 75, 100]) {
    const yy = toY(tick / 100)
    b.line([[x + left, yy], [x + w - 1, yy]], 'rule', tick ? .7 : 1)
    b.text(x, yy - 9, left - 8, `${tick}%`, { size: 14, font: 'mono', color: 'muted', align: 'end' })
  }
  const ticks = settings.map((_, i) => x + left + axisW * (i + .5) / 3)
  ticks.forEach((xx, i) => b.text(xx - 33, bottom + 6, 66, `k=${settings[i]}`, {
    size: 15.5, font: 'mono', color: 'muted', align: 'middle',
  }))
  for (const [i, [key, label]] of methods.entries()) {
    const pts = ticks.map((xx, j) => [xx, toY(records[`${key}-${settings[j]}`].retrieval_recall)])
    if (bars) {
      const bw = Math.min(33, axisW / 13)
      pts.forEach(([xx, yy]) => b.rect(xx + (i - 1.48) * (bw + 2), yy, bw, bottom - yy, key))
    } else {
      b.line(pts, key, 1, 'solid', 'm')
      pts.forEach(([xx, yy]) => b.rect(xx - 4, yy - 4, 8, 8, key, 1, 'ellipse'))
    }
    const pitch = w / 3
    b.rect(x + i * pitch, bottom + 36, 13, 8, key)
    b.text(x + 19 + i * pitch, bottom + 30, pitch - 21, label, {
      size: 15, font: 'draw', color: 'muted', single: true, min: 13,
    })
  }
}

function dotRows(b, x, y, w, h, records, mode) {
  const labelW = Math.min(w * .26, 152)
  const axisX = x + labelW
  const axisW = w - labelW - 30
  const range = mode === 'dots' ? [0.45, 1] : [0.40, 1]
  const toX = frac => axisX + (frac - range[0]) / (range[1] - range[0]) * axisW
  const ks = mode === 'dots' ? settings : [3, 8]
  const step = Math.min((h - 69) / 2, 111)
  b.text(x, y, w, mode === 'dots' ? 'Values at k=3, k=5 and k=8' : 'Endpoints at k=3 and k=8', {
    size: 15.5, color: 'muted', font: 'mono',
  })
  for (const [i, [method, name]] of methods.entries()) {
    const yy = y + 37 + i * step
    const scores = ks.map(k => records[`${method}-${k}`].retrieval_recall)
    b.text(x, yy - 8, labelW - 5, name, { size: 16.5, font: 'draw', color: method, single: true, min: 14 })
    b.line([[axisX, yy], [x + w, yy]], 'rule')
    b.line([[toX(scores[0]), yy], [toX(scores.at(-1)), yy]], method, 1, 'solid', 'm')
    for (const [j, score] of scores.entries()) {
      const xx = toX(score)
      b.rect(xx - 4, yy - 4, 8, 8, method, 1, 'ellipse')
      b.text(xx - 27, yy + (j === 1 && scores.length === 3 ? -25 : 8), 54, pct(score, 1), {
        size: 13.5, font: 'mono', align: 'middle', single: true,
      })
    }
  }
}

function retrieval(b, box, data, spec, mode) {
  const [x, y, w, h] = section(b, box, 'Retrieval results', spec,
    'Full-span recall on 60 single-framework questions and 69 reference spans.')
  const chartH = Math.min(mode === 'matrix' ? 174 : mode === 'slope' ? 232 : 292, h - 105)
  if (mode === 'matrix') matrix(b, x, y + 2, w, chartH, data.ret)
  else if (mode === 'slope' || mode === 'dots') dotRows(b, x, y + 2, w, chartH, data.ret, mode)
  else plot(b, x, y + 2, w, chartH, data.ret, mode === 'bars')
  const lineY = y + chartH + 8
  b.line([[x, lineY], [x + w, lineY]])
  const lead = b.text(x, lineY + 7, w, 'RRF leads at k=3. BM25 leads at k=5 and k=8.', {
    font: 'draw', size: 17.5, maxH: 33, min: 15,
  })
  const { retrieved_spans: found, context_spans: context, gold_spans: gold } = data.ret['bm25-8']
  const rowY = lineY + lead + 13
  const body = b.text(x, rowY, w, `BM25 k=8 retrieves ${found}/${gold} full spans and passes ${context}/${gold} as excerpts.`, {
    size: 17, color: 'muted', maxH: 40, min: 14.5,
  })
  const correct = data.correctBySetting
  const detailY = rowY + body + 6
  const detail = b.text(x, detailY, w,
    `Fully correct at k=3 → k=8. BM25 ${correct['bm25-3']} → ${correct['bm25-8']}. RRF ${correct['rrf-3']} → ${correct['rrf-8']}.`,
    { size: 16.5, maxH: Math.min(47, y + h - detailY), min: 13.5 })
  const latencyY = detailY + detail + 13
  if (y + h - latencyY >= 43) {
    const times = methods.map(([key, name]) => `${name} ${data.ret[`${key}-8`].p50_ms.toFixed(2)} ms`)
    b.text(x, latencyY, w, `Median search time at k=8. ${times.join(' · ')}`, {
      size: 15.5, color: 'muted', maxH: y + h - latencyY, min: 14,
    })
  }
}

function review(b, box, data, spec, mode) {
  const [x, y, w, h] = section(b, box, 'Evidence checking', spec,
    'Citation support on 96 draft pairs, scored by one blinded reviewer.')
  const views = [data.byView.unchecked, data.byView.checked]
  const rates = views.map(row => row.supporting_citations / row.citation_pairs)
  const supportedRemoved = views[0].supported_claims - views[1].supported_claims
  const unsupportedRemoved = views[0].shown_claims - views[1].shown_claims - supportedRemoved
  let yy = y
  const ratio = (item, numerator, denominator) => `${item[numerator]}/${item[denominator]}`
  if (mode === 'table') {
    const labelW = w * .42, cellW = (w - labelW) / 2
    for (const [i, title] of ['CHECK OFF', 'CHECK ON'].entries()) {
      b.text(x + labelW + i * cellW, y, cellW, title, { size: 15, font: 'mono', color: i ? 'accent' : 'muted' })
    }
    const rows = [
      ['Citations providing support', ...views.map(row => `${pct(row.supporting_citations, row.citation_pairs)}  (${ratio(row, 'supporting_citations', 'citation_pairs')})`)],
      ['Fully supported claims', ...views.map(row => ratio(row, 'supported_claims', 'shown_claims'))],
      ['Fully correct responses', ...views.map(row => ratio(row, 'correct', 'n'))],
    ]
    for (const [i, [label, ...values]] of rows.entries()) {
      const rowY = y + 26 + i * 35
      b.line([[x, rowY - 1], [x + w, rowY - 1]], 'rule')
      b.text(x, rowY + 5, labelW - 7, label, { size: 16.5, font: 'draw', single: true, min: 13 })
      for (const [j, value] of values.entries()) {
        b.text(x + labelW + j * cellW, rowY + 5, cellW - 7, value, {
          size: 17, font: 'mono', color: j ? 'accent' : 'ink', single: true, min: 13,
        })
      }
    }
    yy = y + 137
  } else if (mode === 'columns') {
    const stem = 80, tail = 141
    const barW = w - stem - tail - 15
    for (const [i, row] of views.entries()) {
      const rowY = y + i * 38
      b.text(x, rowY + 2, stem - 4, i ? 'Check on' : 'Check off', { size: 16, font: 'draw', single: true })
      b.rect(x + stem, rowY + 6, barW, 19, 'soft')
      b.rect(x + stem, rowY + 6, barW * rates[i], 19, i ? 'accent' : 'muted', i ? .92 : .56)
      b.text(x + stem + barW + 10, rowY, tail, pct(rates[i], 1), { size: 22, font: 'serif', color: 'accent', single: true })
      b.text(x + stem + barW + 89, rowY + 5, 73, ratio(row, 'supporting_citations', 'citation_pairs'), {
        size: 13.5, font: 'mono', color: 'muted', single: true, min: 12.5,
      })
    }
    b.text(x, y + 83, w, 'Share of cited claim-source pairs that support a claim.', { size: 16, color: 'muted', maxH: 39 })
    yy = y + 114
  } else {
    const each = (w - 19) / 2
    for (const [i, item] of views.entries()) {
      const xx = x + i * (each + 19)
      b.text(xx, y, each, i ? 'CHECK ON' : 'CHECK OFF', { size: 14.5, font: 'mono', color: i ? 'accent' : 'muted' })
      b.text(xx, y + 21, each, pct(rates[i], 1), {
        size: mode === 'compact' ? 37 : 49, min: 29, font: 'serif', color: i ? 'accent' : 'ink', single: true,
      })
      b.text(xx, y + (mode === 'compact' ? 65 : 80), each, `${ratio(item, 'supporting_citations', 'citation_pairs')} pairs`, {
        size: 16, color: 'muted', single: true, min: 13.5,
      })
    }
    if (mode === 'paired') b.line([[x + each + 6, y + 3], [x + each + 6, y + 110]], 'rule')
    yy = y + (mode === 'compact' ? 89 : 110)
  }
  if (mode !== 'table') {
    yy += b.text(x, yy, w, `${views[0].correct}/${views[0].n} fully correct in each view`, {
      font: 'draw', size: 19.5, maxH: 39, min: 15.5,
    }) + 5
  }
  yy += b.text(x, yy, w,
    `${unsupportedRemoved} unsupported and ${supportedRemoved} supported claims filtered. The median end-to-end delay rose ${data.widths[0]} to ${data.widths[1]} s.`,
    { size: 16.5, color: 'muted', maxH: Math.min(53, y + h - yy), min: 13.5 }) + 10
  if (y + h - yy >= 59) {
    const remaining = views[1].shown_claims - views[1].supported_claims
    b.text(x, yy, w, `${remaining} displayed claims still lacked sufficient evidence with checking on.`, {
      size: 16, maxH: 49, color: 'muted', min: 14,
    })
  }
}

function proof(b, box, spec, mode, asset) {
  const info = imageSpecs[spec.image]
  const [x, y, w, h] = section(b, box, 'Browser evidence', spec)
  const hand = isHand(spec)
  if (mode === 'aside') {
    const paneW = w * .62
    const imgH = Math.min(h - 3, paneW / ((info.crop[2] - info.crop[0]) / (info.crop[3] - info.crop[1])))
    b.picture(x, y + 4, paneW, imgH, asset, info.crop, info.focus)
    if (h - imgH >= 49) {
      b.text(x, y + 13 + imgH, paneW, info.detail, { size: 15.5, color: 'muted', maxH: h - imgH - 13, min: 14 })
    }
    const xx = x + paneW + 20, tw = w - paneW - 20
    let yy = y + 4
    yy += b.text(xx, yy, tw, info.label, { size: 22.5, font: 'draw', maxH: 56 }) + 8
    yy += b.text(xx, yy, tw, info.context, { size: 16.5, color: 'accent', maxH: 45, min: 14 }) + 10
    yy += b.text(xx, yy, tw, info.caption, {
      size: 18.5, maxH: Math.min(115, y + h - yy - 43), min: 15.5,
    }) + 9
    yy += b.text(xx, yy, tw, info.numbers.replace('   |   ', '\n'), {
      size: 15.5, font: 'mono', maxH: y + h - yy, min: 13,
    }) + 12
    if (y + h - yy >= 66) {
      b.line([[xx, yy - 4], [xx + tw, yy - 4]], 'rule')
      b.text(xx, yy, tw, info.observation, { size: 15.5, color: 'muted', maxH: y + h - yy, min: 13.5 })
    }
    return
  }
  let yy = y
  yy += b.text(x, yy, w, info.label, { size: hand ? 26 : 22, font: hand ? 'serif' : 'draw', maxH: 48 }) + 5
  yy += b.text(x, yy, w, info.context, { size: 16.5, color: 'muted', maxH: 40 }) + 11
  const room = mode === 'tall' ? 239 : mode === 'hand' ? 94 : 132
  const ratio = (info.crop[2] - info.crop[0]) / (info.crop[3] - info.crop[1])
  const imgH = Math.min(w / ratio + (mode === 'hand' ? 5 : 0), y + h - yy - room)
  b.picture(x, yy, w, imgH, asset, info.crop, mode === 'hand' ? [info.focus[0], .92] : info.focus)
  yy += imgH + 12
  if (mode === 'hand') {
    const markW = Math.min(w, 560)
    b.rect(x - 3, yy + 2, markW, 20, 'tint', .72)
    b.line([[x + 2, yy + 22], [x + markW * .57, yy + 19], [x + markW - 4, yy + 23]], 'accent', .7, 'draw')
  }
  yy += b.text(x, yy, w, info.numbers, { size: 15.5, font: 'mono', color: 'accent', maxH: 40, min: 13 }) + 8
  yy += b.text(x, yy, w, info.caption, {
    size: mode === 'tall' ? 20 : 17.5, maxH: Math.min(93, y + h - yy), min: 15,
  }) + 12
  if (mode === 'tall') {
    b.line([[x, yy], [x + w, yy]], 'rule')
    yy += 9
    yy += b.text(x, yy, w, info.detail, { size: 16.5, color: 'muted', maxH: 58 }) + 8
    b.text(x, yy, w, info.observation, { size: 16.5, color: 'muted', maxH: y + h - yy, min: 14 })
  } else if (mode === 'caption' && y + h - yy >= 41) {
    b.text(x, yy, w, info.detail, { size: 15.5, color: 'muted', maxH: y + h - yy, min: 13 })
  }
}

function notes(b, box, data, spec, mode) {
  const budget = mode === 'budget'
  const title = { budget: 'Excerpt budget replay', setting: 'One exception', question: 'Study question' }[mode]
  const [x, y, w, h] = section(b, box, title, spec)
  if (mode === 'setting') {
    const [off, on] = ['unchecked', 'checked'].map(view =>
      data.formalReviews.find(row => row.method === 'rrf' && row.top_k === 3 && row.view === view))
    b.text(x, y, w,
      `For RRF k=3, supported citations fell from ${off.supporting_citations}/${off.citation_pairs} to ${on.supporting_citations}/${on.citation_pairs} of all pairs. Three supported claims were removed.`,
      { size: 17.5, maxH: h, min: 15 })
    return
  }
  if (!budget) {
    b.text(x, y, w, 'How do passage rankings and evidence checking change answer quality and citation support?', {
      size: 18, maxH: h, min: 15,
    })
    return
  }
  const step = Math.min(30, (h - 25) / data.budget.length)
  for (const [i, row] of data.budget.entries()) {
    const yy = y + i * step
    b.text(x, yy, 88, row.characters_per_excerpt, { size: 15, font: 'mono' })
    b.rect(x + 81, yy + 5, w - 159, 12, 'soft')
    b.rect(x + 81, yy + 5, (w - 159) * row.context_recall, 12, 'accent', .72)
    b.text(x + w - 67, yy, 67, `${row.context_spans}/${row.gold_spans}`, { size: 15, font: 'mono', align: 'end' })
  }
  b.text(x, y + data.budget.length * step + 5, w, 'BM25 k=8 · characters per excerpt · full reference spans retained', {
    size: 14.5, color: 'muted', maxH: h - data.budget.length * step, min: 13,
  })
}

async function makeAsset(editor, spec) {
  const image = imageSpecs[spec.image]
  const url = `/assets/${image.file}`
  const response = await fetch(url)
  if (!response.ok) throw Error(`Missing original browser capture ${image.file}`)
  const blob = await response.blob()
  const bitmap = await createImageBitmap(blob)
  const asset = {
    id: AssetRecordType.createId(spec.image),
    type: 'image', typeName: 'asset',
    props: {
      name: image.label, src: url, w: bitmap.width, h: bitmap.height,
      mimeType: 'image/png', isAnimated: false, fileSize: blob.size,
    },
    meta: { source: `data/browser/${image.file}` },
  }
  bitmap.close()
  editor.createAssets([asset])
  return asset
}

export async function drawPoster(editor, spec, qualification) {
  const data = assembleData(qualification.overview, qualification.review, qualification.indexAudit,
    qualification.budget, qualification.manifest.chunking)
  const [w, h] = pageSize(spec.format)
  const b = primitives(editor, spec)
  const asset = await makeAsset(editor, spec)
  pageFurniture(b, spec, w, h)
  for (const [type, x, y, width, height, mode] of spec.sections) {
    const box = [x, y, width, height]
    if (type === 'architecture') architecture(b, box, spec, mode)
    if (type === 'data') corpus(b, box, data, spec, mode)
    if (type === 'protocol') protocol(b, box, data, spec, mode)
    if (type === 'retrieval') retrieval(b, box, data, spec, mode)
    if (type === 'review') review(b, box, data, spec, mode)
    if (type === 'proof') proof(b, box, spec, mode, asset)
    if (type === 'note') notes(b, box, data, spec, mode)
  }
  editor.updatePage({ id: editor.getCurrentPageId(), name: spec.name, meta: {
    posterTheme: spec.id, widthMm: w / 4, heightMm: h / 4,
    evidence: '9cd9378', project: PROJECT, layout: spec.treatment,
  } })
  editor.createShapes(b.items)
  editor.zoomToFit({ inset: 22 })
  return { ids: b.ids, frame: { x: 0, y: 0, w, h } }
}
