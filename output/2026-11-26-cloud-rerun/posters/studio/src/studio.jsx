import React from 'react'
import { createRoot } from 'react-dom/client'
import {
  Box, DEFAULT_THEME, GeoShapeUtil, TextShapeUtil, Tldraw, loadSnapshot,
  parseTldrawJsonFile, serializeTldrawJson,
} from 'tldraw'
import { getAssetUrls } from '@tldraw/assets/selfHosted.js'
import 'tldraw/tldraw.css'
import { designs } from './designs.mjs'
import { drawPoster, roles } from './layout.mjs'

const params = new URLSearchParams(location.search)
const chosen = designs.find(d => d.id === params.get('id')) ?? designs[0]
const exporting = params.has('export')
let current = chosen
let editor

function face(slug, family, weight) {
  const file = slug === 'tldraw-hand'
    ? `/tldraw-assets/fonts/${weight}`
    : `/assets/fonts/${slug}-latin-${weight}-normal.woff2`
  return {
    fontFamily: `"${family}"`,
    faces: [{
      family,
      weight: 'normal',
      style: 'normal',
      src: { url: file, format: 'woff2' },
    }],
  }
}

function themeOf(spec) {
  const [title, titleName, weight] = spec.display
  const [body, bodyName] = spec.body
  const light = { ...DEFAULT_THEME.colors.light, text: spec.colors.ink, background: '#DDE2E6' }
  for (const [role, token] of Object.entries(roles)) {
    const hex = spec.colors[role]
    light[token] = {
      ...light[token],
      solid: hex, fill: hex, semi: hex, pattern: hex, linedFill: hex,
      frameStroke: hex, noteFill: hex, highlightSrgb: hex,
    }
  }
  return {
    ...DEFAULT_THEME, id: spec.id, fontSize: 16, lineHeight: 1.16, strokeWidth: 1.35,
    colors: { light, dark: light },
    fonts: {
      serif: face(title, `${titleName} Poster Title`, weight),
      sans: face(body, `${bodyName} Poster Text`, 400),
      draw: face(body, `${bodyName} Poster Label`, 700),
      mono: face('ibm-plex-mono', 'IBM Plex Mono Poster Data', 400),
    },
  }
}

const themes = Object.fromEntries(designs.map(spec => [spec.id, themeOf(spec)]))
const assetUrls = getAssetUrls({ baseUrl: '/tldraw-assets' })
// Stylesheet declarations let tldraw embed the custom typography in SVG exports.
const faceRules = new Map()
for (const theme of Object.values(themes)) {
  for (const font of Object.values(theme.fonts)) {
    for (const { family, src } of font.faces) {
      faceRules.set(family, `@font-face { font-family: "${family}"; src: url("${src.url}") format("woff2"); }`)
    }
  }
}
const fontStyle = document.createElement('style')
fontStyle.textContent = [...faceRules.values()].join('\n')
document.head.append(fontStyle)
const shapeUtils = [
  TextShapeUtil.configure({ showTextOutline: false }),
  GeoShapeUtil.configure({
    getCustomDisplayValues(_editor, shape) {
      return shape.meta.posterFill ? { strokeWidth: 0, strokeRoundness: 0, strokeColor: 'transparent' } : {}
    },
  }),
]
const qualification = fetch('/assets/qualification.json').then(response => {
  if (!response.ok) throw Error('The experiment files were not staged.')
  return response.json()
})

function validateDocument(json) {
  const parsed = parseTldrawJsonFile({ json, schema: editor.store.schema })
  if (!parsed.ok) throw Error(`tldraw could not read this board: ${JSON.stringify(parsed.error)}`)
  return parsed.value
}

async function openBoard(json) {
  const store = validateDocument(json)
  const page = store.allRecords().find(r => r.typeName === 'page')
  current = designs.find(design => design.id === page?.meta.posterTheme) ?? chosen
  editor.setCurrentTheme(current.id)
  loadSnapshot(editor.store, store.getStoreSnapshot())
  await editor.fonts.loadRequiredFontsForCurrentPage()
  editor.zoomToFit({ inset: 32 })
}

async function launch(e) {
  editor = e
  try {
    editor.setCurrentTheme(chosen.id)
    await Promise.all(Object.values(themes[chosen.id].fonts).flatMap(font =>
      font.faces.map(fontFace => editor.fonts.ensureFontIsLoaded(fontFace))))
    const snapshot = !exporting && await fetch(`/boards/${chosen.id}.tldr`)
    if (snapshot && snapshot.ok) {
      await openBoard(await snapshot.text())
    } else {
      const { ids, frame } = await drawPoster(editor, chosen, await qualification)
      if (exporting) {
        await editor.fonts.loadRequiredFontsForCurrentPage()
        const bounds = new Box(frame.x, frame.y, frame.w, frame.h)
        const out = await editor.getSvgString(ids, {
          bounds, padding: 0, background: false, darkMode: false,
        })
        if (!out?.svg) throw Error('tldraw produced no SVG export.')
        const tldr = await serializeTldrawJson(editor)
        const restored = validateDocument(tldr)
        const records = restored.allRecords()
        if (records.filter(r => r.typeName === 'shape').length !== ids.length ||
            !records.some(r => r.typeName === 'asset' && r.props.src.startsWith('data:image/'))) {
          throw Error('The exported board did not round-trip with all shapes and its screenshot.')
        }
        const text = ids.flatMap(id => {
          const shape = editor.getShape(id)
          if (shape?.type !== 'text') return []
          const bounds = editor.getShapePageBounds(id)
          return [{
            x: bounds.x, y: bounds.y, w: bounds.w, h: bounds.h,
            size: shape.meta.authoredSize, role: shape.meta.posterRole,
            value: editor.getShapeUtil(shape).getText(shape),
          }]
        })
        window.poster = { svg: out.svg, tldr, id: chosen.id, frame, text, shapes: ids.length, font: chosen.display[1] }
      }
    }
    window.posterReady = true
  } catch (error) {
    console.error(error)
    window.posterError = error.stack || String(error)
  }
}

function saveFile(text) {
  const href = URL.createObjectURL(new Blob([text], { type: 'application/json' }))
  const link = document.createElement('a')
  link.href = href
  link.download = `${current.id}.tldr`
  link.click()
  setTimeout(() => URL.revokeObjectURL(href), 500)
}

function StudioBar() {
  const file = React.useRef(null)
  const [error, setError] = React.useState('')
  return <header className="toolbar">
    <strong>AIMS 5701 posters</strong>
    <select aria-label="Poster design" defaultValue={chosen.id}
      onChange={event => location.assign(`?id=${event.target.value}`)}>
      {designs.map(spec => <option key={spec.id} value={spec.id}>{spec.name}</option>)}
    </select>
    <button type="button" onClick={() => file.current?.click()}>Open .tldr</button>
    <button type="button" onClick={async () => editor && saveFile(await serializeTldrawJson(editor))}>Download .tldr</button>
    <input hidden type="file" accept=".tldr,application/json" ref={file}
      onChange={async event => {
        const uploaded = event.target.files?.[0]
        if (!uploaded || !editor) return
        try { await openBoard(await uploaded.text()); setError('') }
        catch (error) { setError(error.message) }
      }} />
    {error && <span role="alert">{error}</span>}
  </header>
}

createRoot(document.getElementById('root')).render(<>
  {!exporting && <StudioBar />}
  <main className="editor">
    <Tldraw
      onMount={launch}
      hideUi={exporting}
      colorScheme="light"
      themes={themes}
      initialTheme={chosen.id}
      shapeUtils={shapeUtils}
      assetUrls={assetUrls}
    />
  </main>
</>)
