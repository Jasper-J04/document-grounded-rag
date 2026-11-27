const palette = (paper, panel, ink, muted, accent, rule, bm25, dense, rrf, soft, danger, tint, inverse) =>
  ({ paper, panel, ink, muted, accent, rule, bm25, dense, rrf, soft, danger, tint, inverse })

export const PROJECT = 'Document-Grounded Answer Generation with Evidence Checking'
export const REPOSITORY = 'github.com/Jasper-J04/document-grounded-rag'

export const designs = [
  {
    id: '01-research-grid', name: 'Research Grid', format: 'portrait',
    display: ['space-grotesk', 'Space Grotesk', 700], body: ['inter', 'Inter'],
    tone: 'Sage and white. A full-width pipeline above a two-column study grid.',
    colors: palette('#EFF4EC','#FFFFFF','#15302C','#425C57','#176857','#CCDCD1','#216C56','#A35320','#3B5898','#D9EBDF','#A23041','#F8E6E6','#F5FFF7'),
    header: { x: 58, y: 61, w: 1072, size: 72, lines: ['From technical manuals', 'to cited answers'] },
    blocks: {
      architecture: [58, 335, 1072, 228], protocol: [58, 585, 512, 382],
      retrieval: [592, 585, 538, 382], proof: [58, 990, 512, 526], review: [592, 990, 538, 526],
    },
    chart: 'line', image: 'checking', decoration: 'grid',
  },
  {
    id: '02-proof-lab', name: 'Proof Lab', format: 'landscape',
    display: ['ibm-plex-mono', 'IBM Plex Mono', 600], body: ['ibm-plex-sans', 'IBM Plex Sans'],
    tone: 'Dark terminal palette. A vertical systems rail next to a numeric dashboard.',
    colors: palette('#0C1524','#15243B','#F0F7FF','#B5CBDD','#64E4BE','#344C69','#8BB9FA','#FFC180','#6DE5B1','#203D42','#FF9D9C','#492C3B','#102233'),
    header: { x: 65, y: 57, w: 448, size: 60, lines: ['A cited', 'answer,', 'checked.'] },
    blocks: {
      architecture: [65, 382, 448, 707], review: [550, 58, 1071, 315],
      retrieval: [550, 395, 535, 360], protocol: [1108, 395, 513, 360],
      proof: [550, 777, 1071, 312],
    },
    chart: 'matrix', image: 'debug', decoration: 'terminal',
  },
  {
    id: '03-editorial-brief', name: 'Editorial Brief', format: 'portrait',
    display: ['dm-serif-display', 'DM Serif Display', 400], body: ['source-sans-3', 'Source Sans 3'],
    tone: 'Cream and crimson. An editorial masthead and an asymmetric methods rail.',
    colors: palette('#FAEFE4','#FFF8EE','#2E231F','#624D45','#922842','#E4C7BD','#216B59','#A85529','#74356B','#F0DDD3','#9E2A3A','#F7DEDE','#FFF9F0'),
    header: { x: 58, y: 61, w: 1072, size: 85, lines: ['Evidence', 'before answers.'] },
    blocks: {
      architecture: [58, 350, 1072, 230], retrieval: [58, 602, 642, 397],
      protocol: [724, 602, 406, 397], review: [58, 1021, 480, 500],
      proof: [562, 1021, 568, 500],
    },
    chart: 'bars', image: 'method', decoration: 'editorial',
  },
  {
    id: '04-systems-blueprint', name: 'Systems Blueprint', format: 'landscape',
    display: ['barlow-condensed', 'Barlow Condensed', 700], body: ['barlow', 'Barlow'],
    tone: 'Blueprint blue. A panoramic architecture schematic above three study panels.',
    colors: palette('#102943','#173855','#F3F9FD','#BCDBEA','#7BE1F3','#40617D','#8BE3FE','#FFB784','#BAE682','#214B63','#FFACA5','#583C50','#122A41'),
    header: { x: 58, y: 51, w: 1564, size: 82, lines: ['Designing an evidence-aware RAG pipeline'] },
    blocks: {
      architecture: [58, 250, 1564, 238], protocol: [58, 510, 460, 394],
      retrieval: [540, 510, 528, 394], review: [1090, 510, 532, 394],
      proof: [58, 926, 1564, 176],
    },
    chart: 'dumbbell', image: 'debug', decoration: 'blueprint',
  },
  {
    id: '05-swiss-evidence', name: 'Swiss Evidence', format: 'portrait',
    display: ['archivo-black', 'Archivo Black', 400], body: ['work-sans', 'Work Sans'],
    tone: 'Black, white and red. Results lead, followed by an offset systems grid.',
    colors: palette('#FFFFFF','#F5F5F3','#161613','#484A49','#B92332','#DADAD5','#405B97','#A6411C','#167364','#F4DEDF','#A5192A','#F7E5E7','#FFFFFF'),
    header: { x: 58, y: 51, w: 1072, size: 65, lines: ['What does evidence', 'checking change?'] },
    blocks: {
      review: [58, 305, 1072, 296], architecture: [58, 623, 523, 517],
      protocol: [603, 623, 527, 517], retrieval: [58, 1162, 523, 383],
      proof: [603, 1162, 527, 383],
    },
    chart: 'matrix', image: 'checking', decoration: 'swiss',
  },
  {
    id: '06-citation-studio', name: 'Citation Studio', format: 'landscape',
    display: ['manrope', 'Manrope', 800], body: ['dm-sans', 'DM Sans'],
    tone: 'Soft violet. Rounded result cards and an implementation column on the right.',
    colors: palette('#F1EDF7','#FEFCFF','#29243D','#544B6B','#6248A5','#DBD2E8','#4A5EA4','#A05231','#29766E','#E7DFF5','#9C315A','#F8DDE8','#FFFFFF'),
    header: { x: 58, y: 56, w: 1564, size: 80, lines: ['Citations under review'] },
    blocks: {
      protocol: [58, 239, 484, 340], retrieval: [565, 239, 512, 340],
      architecture: [1100, 239, 522, 609], review: [58, 601, 1019, 496],
      proof: [1100, 870, 522, 227],
    },
    chart: 'line', image: 'ask', decoration: 'studio',
  },
  {
    id: '07-source-atlas', name: 'Source Atlas', format: 'portrait',
    display: ['instrument-serif', 'Instrument Serif', 400], body: ['instrument-sans', 'Instrument Sans'],
    tone: 'Olive and ink. A vertical evidence spine linked to a wide retrieval study.',
    colors: palette('#F2F0DA','#FFFDF0','#2A3327','#505A43','#48613D','#CFD1B1','#3A6952','#9C5725','#4E588B','#E0E5C8','#963B3B','#F2E0D7','#FCFFEC'),
    header: { x: 58, y: 62, w: 1072, size: 91, lines: ['What reaches the model?'] },
    blocks: {
      architecture: [58, 277, 349, 744], retrieval: [430, 277, 700, 388],
      protocol: [430, 688, 700, 333], proof: [58, 1044, 620, 495],
      review: [701, 1044, 429, 495],
    },
    chart: 'dumbbell', image: 'top-k', decoration: 'atlas',
  },
  {
    id: '08-signal-path', name: 'Signal Path', format: 'landscape',
    display: ['chivo', 'Chivo', 900], body: ['atkinson-hyperlegible', 'Atkinson Hyperlegible'],
    tone: 'Charcoal and amber. An architecture spine between experiment and result columns.',
    colors: palette('#191B27','#262837','#FBF6E9','#C5C4D0','#FFCC69','#464959','#8ACEF0','#F6B271','#A6DD97','#414134','#FFAAA7','#503843','#22212B'),
    header: { x: 58, y: 54, w: 1564, size: 76, lines: ['Trace the evidence, then check the answer'] },
    blocks: {
      protocol: [58, 244, 505, 371], proof: [58, 638, 505, 458],
      architecture: [586, 244, 468, 852], retrieval: [1077, 244, 545, 393],
      review: [1077, 660, 545, 436],
    },
    chart: 'bars', image: 'top-k', decoration: 'signal',
  },
  {
    id: '09-review-journal', name: 'Review Journal', format: 'portrait',
    display: ['cormorant-garamond', 'Cormorant Garamond', 700], body: ['public-sans', 'Public Sans'],
    tone: 'Warm paper and plum. A centered title, a case-study image, then a journal grid.',
    colors: palette('#F6EBDA','#FFF8ED','#392639','#614D60','#74395E','#DBC2D0','#386A68','#9A522A','#635394','#F0DFE8','#9A394D','#F8E2E6','#FFF7F5'),
    header: { x: 58, y: 56, w: 1072, size: 87, lines: ['Can the sources', 'support the answer?'], align: 'middle' },
    blocks: {
      proof: [58, 353, 1072, 421], architecture: [58, 797, 1072, 231],
      protocol: [58, 1051, 328, 494], retrieval: [407, 1051, 365, 494],
      review: [793, 1051, 337, 494],
    },
    chart: 'matrix', image: 'checking', decoration: 'journal',
  },
  {
    id: '10-classroom-spotlight', name: 'Classroom Spotlight', format: 'landscape',
    display: ['bricolage-grotesque', 'Bricolage Grotesque', 800], body: ['geist', 'Geist'],
    tone: 'Lilac and deep teal. High-contrast citation metrics opposite a large headline.',
    colors: palette('#F1EBF4','#FFFDFE','#271D35','#554760','#284D55','#DACADC','#3F6B7E','#A04C34','#6A4D95','#DDEBE7','#A63352','#F6DEEA','#FEF4FF'),
    header: { x: 58, y: 70, w: 804, size: 87, lines: ['When citations', 'earn trust'] },
    blocks: {
      review: [890, 57, 732, 315], architecture: [58, 394, 809, 304],
      proof: [890, 394, 732, 304], protocol: [58, 721, 480, 381],
      retrieval: [561, 721, 543, 381], takeaway: [1127, 721, 495, 381],
    },
    chart: 'line', image: 'method', decoration: 'spotlight',
  },
]

export const imageSpecs = {
  checking: {
    file: 'compare-checking.png',
    label: 'Checking the same Django caching draft',
    caption: 'The checker flags the claim that varying on User-Agent is equivalent to varying on Cookie. The middleware order remains missing.',
    crop: [134, 765, 1306, 1461], focus: [0.62, 0.57],
  },
  method: {
    file: 'compare-method.png',
    label: 'Changing the retrieval method',
    caption: 'At k=3, Hybrid RRF finds the template-variable passage that BM25 misses and answers both parts of the question.',
    crop: [134, 767, 1306, 1440], focus: [0.56, 0.38],
  },
  'top-k': {
    file: 'compare-top-k.png',
    label: 'Changing the passage budget',
    caption: 'Dense k=8 includes the rank-four passage and corrects where the Flask logging handler writes outside a request.',
    crop: [134, 765, 1306, 1468], focus: [0.54, 0.46],
  },
  debug: {
    file: 'debug.png',
    label: 'Opening the live Debug trace',
    caption: 'The application records retrieval, the structured model draft and the evidence-check response as separate stages.',
    crop: [124, 189, 1321, 910], focus: [0.26, 0.40],
  },
  ask: {
    file: 'ask.png',
    label: 'Inspecting a cited answer',
    caption: 'A routing answer identifies the first matching pattern and links its claim to the original Django manual lines.',
    crop: [133, 354, 1310, 993], focus: [0.64, 0.58],
  },
}
