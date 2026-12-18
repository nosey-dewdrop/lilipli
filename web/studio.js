import { Space, weights } from './space.js'
const $ = (id) => document.getElementById(id),
  num = (id) => Number($(id).value),
  copy = structuredClone
const uid = () => 'p' + crypto.randomUUID().replaceAll('-', '').slice(0, 12)
const dist = (a, b) => Math.hypot(a[0] - b[0], a[1] - b[1]),
  mid = (a, b, t = 0.5) => a.map((x, i) => x + t * (b[i] - x))
const len = (ls) => ls.slice(1).reduce((s, x, i) => s + dist(ls[i], x), 0)
const space = new Space($('scene')),
  svg = $('map')
let detached = null,
  probe = null
let proposal = [],
  previous = null
function reports() {
  if (proposal.length) return proposal.filter((p) => p.report.failed)
  return D.panels
    .map((p) => ({ ...p, report: M.measurements[p.id].report }))
    .filter((p) => p.report && (p.id === pid || p.report.comparison))
}
function summary() {
  const out = $('dev'),
    ps = reports()
  out.hidden = !ps.length
  if (!ps.length) return
  const comp = ps.find((p) => p.report.comparison)?.report.comparison
  const signed = (v) => v.map((n, i) => n.toFixed(2) + (i === 2 ? '°' : '%')).join(' / ')
  const top =
    !proposal.length && M.measurements[pid]?.report
      ? M.measurements[pid].report
      : ps.map((p) => p.report).sort((a, b) => score(b) - score(a))[0]
  out.classList.toggle('error', !!proposal.length || top.failed)
  out.textContent =
    (top.method || 'arap').toLowerCase() +
    ' · ' +
    (proposal.length
      ? 'draft · limit exceeded'
      : top.failed
        ? 'current · limit exceeded'
        : M.measurements[pid]?.status === 'partial'
          ? 'partial measurement'
          : 'current') +
    ' · triangle ' +
    (top.worst + 1) +
    '\nwarp / weft / shear / area\n' +
    signed(top.local) +
    '\npeak absolute deviation in panel\n' +
    signed([top.warp, top.weft, top.shear, top.area]) +
    '\nease +' +
    top.ease + '%' +
    (comp ? '\nblue point · before → after\n' + signed(comp.before) + '\n→ ' + signed(comp.after) : '')
}
function score(r) {
  return Math.max(r.warp / r.limit, r.weft / r.limit, r.shear / r.shearLimit)
}
let D,
  M,
  doc = {},
  actor,
  versions = [],
  pid,
  eid,
  dirty = false,
  busy = false,
  running = false,
  epoch = 0
let mode = 'poly',
  tool = 'orbit',
  active = new Set(),
  A,
  B,
  mergeId,
  undo = [],
  redo = [],
  view = [0, 0, 800],
  grab
const panel = (d = D) => d.panels.find((p) => p.id === pid)
const edge = (p) => p.edges.find((e) => e.id === eid)
const next = (p, e) => p.edges[(p.edges.indexOf(e) + 1) % p.edges.length]
const mesh = (id) => M.parts.find((p) => p.id === id)
const line = (id, key) => {
  const p = mesh(id)
  return p?.edges[key]?.map((i) => p.xy[i])
}
const current = () => ({ version: doc.version, checksum: doc.checksum })
function say(text, error = false) {
  const el = $($('gallery').open ? 'feedback' : 'status')
  el.textContent = text
  el.classList.toggle('error', error)
}
async function api(path, data = {}, binary = false) {
  const r = await fetch('/' + path, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: typeof data === 'string' ? data : JSON.stringify(data),
  })
  if (!r.ok) throw Error((await r.json()).error)
  if (binary) return r.blob()
  const result = await r.json()
  if (path === 'studio') {
    $('portable').hidden = !result.wasm && !result.nedo
    for (const option of $('backend').options) {
      if (option.value !== 'native')
        option.disabled = option.hidden = !(option.value.startsWith('nedo') ? result.nedo : result.wasm)
    }
  }
  if (['studio', 'commit', 'remix', 'convert'].includes(path)) {
    versions = result.versions
    actor = result.actor
  }
  return result.document
}
function release(g) {
  const v = M.nodes[g.held]
  v.splice(3, 3, ...v.slice(0, 3))
  v[6] = g.base[6]
  if (!v[6]) {
    v.splice(0, 6, ...g.base.slice(0, 6))
    space.frame()
  }
}
function stop() {
  if (grab?.released) {
    release(grab)
    grab = null
  }
  running = false
  epoch++
  $('run').textContent = '▷ start'
}
async function locked(fn) {
  if (busy) return
  busy = true
  document.body.dataset.busy = 'yes'
  try {
    await fn()
  } catch (err) {
    say(err.message, true)
    const worst = /boyundan (\d+) mm/.exec(err.message)
    space.warning = worst ? Number(worst[1]) : null
    if (D) draw()
  } finally {
    busy = false
    document.body.dataset.busy = 'no'
  }
}
function click(id, fn) {
  $(id).onclick = () => locked(fn)
}
// Resample temporary positions in material space. A cut can change vertex count,
// panel IDs and seam constraints while the surface stays folded under the pen.
function carry(result, op) {
  if (op?.kind === 'extend') return
  const same = (a, b) => JSON.stringify(a) === JSON.stringify(b)
  for (const target of result.mesh.parts) {
    const q = result.design.panels.find((o) => o.id === target.id)
    let src = mesh(q.id)
    if (src) {
      const old = D.panels.find((t) => t.id === q.id)
      if (
        !same(q.pose, old.pose) ||
        !same(
          q.edges.map((e) => [e.a, e.c, e.knots]),
          old.edges.map((e) => [e.a, e.c, e.knots]),
        )
      )
        continue
    } else if (op?.kind === 'cut') src = mesh(op.panel)
    if (!src) continue
    const byXY = new Map(src.xy.map((q, i) => [q.join(), i]))
    for (const [j, point] of target.xy.entries()) {
      const i = byXY.get(point.join())
      const map = i === undefined ? weights(point, src) : [[i], [1]]
      if (!map) continue
      const [face, bary] = map,
        v = result.mesh.nodes[target.offset + j]
      for (let k = 0; k < 6; k++) v[k] = face.reduce((s, n, a) => s + bary[a] * M.nodes[src.offset + n][k], 0)
    }
  }
}
let journal = null,
  lastBatch = null
const batch = () => (dirty ? journal : lastBatch)
let extension = null,
  loadCell = null
async function rebuild(d, op = null, history = true, prepared = null) {
  stop()
  $('delta').hidden = true
  const result = prepared || (await api('build', { design: d, op }))
  extension = loadCell = null
  proposal = result.proposal || []
  if (proposal.length) {
    previous = proposal.map((p) => p.report).sort((a, b) => score(b) - score(a))[0]
    draw()
    fit()
    say('orange marks areas over the limit. adjust the point or split and flatten again.', true)
    return
  }
  if (op?.kind === 'flatten' || !result.design.regions.length) previous = null
  if (history) {
    carry(result, op)
    undo.push([D, pid, eid, journal])
    if (journal) {
      const withoutTrace = ({ trace, ...rest }) => JSON.stringify(rest)
      if (withoutTrace(d) !== withoutTrace(D) || (!op && !d.trace)) journal = null
      else if (op) journal = { ...journal, operations: [...journal.operations, copy(op)] }
    }
    if (undo.length > 80) undo.shift()
    redo = []
    dirty = true
  }
  space.warning = null
  D = result.design
  M = result.mesh
  steps = 0
  if (op?.kind === 'sew') probe = D.seams.at(-1)
  else if (history && op?.kind !== 'unsew') probe = null
  if (!panel()) {
    pid = D.panels.at(-1)?.id
    eid = null
  }
  if (panel() && !edge(panel())) eid = panel().edges[0].id
  if (!D.panels.length) {
    pid = eid = null
    if (mode === 'edit') mode = 'poly'
  }
  for (const x of active) if (!D.regions.some((r) => r.id === x)) active.delete(x)
  if (op?.kind === 'split') D.regions.slice(-2).forEach((r) => active.add(r.id))
  if (op?.kind === 'cut' || op?.kind === 'join' || op?.kind === 'flatten') {
    pid = D.panels.at(-1).id
    eid = panel().edges[0].id
    mode = 'edit'
    tool = 'pick'
  }
  if (A && !line(A[0], A[1])) A = null
  if (B && !line(B[0], B[1])) B = null
  say(
    M.issues[0] || D.migrationWarning || 'measurements and mesh updated',
    M.issues.some((t) => t.startsWith('seam')),
  )
  draw()
}
async function edit(fn, op = null) {
  const d = copy(D)
  fn(d, panel(d), panel(d) && edge(panel(d)))
  await rebuild(d, op)
}
async function load(data) {
  if (!data.design) data = await api('studio', { version: data.version })
  previous = null
  detached = probe = null
  doc = data
  lastBatch = null
  journal = data.version ? { source: data.checksum, operations: [] } : null
  dirty = !data.version
  undo = []
  redo = []
  pid = eid = A = B = mergeId = null
  active = new Set(data.design.regions.map((r) => r.id))
  $('correct').checked = false
  $('method').value = 'arap'
  mode = data.design.panels.length ? 'edit' : 'poly'
  tool = 'orbit'
  view = [0, 0, 800]
  space.pitch = 0
  space.angle = 0
  space.zoom = 1
  space.target = 400
  await rebuild(data.design, null, false)
  if (M.body && M.nodes.length) {
    const [x, z] = M.nodes.reduce(([u, v], q) => [u + q[0], v + q[2]], [0, 0])
    if (Math.hypot(x, z) > 25 * M.nodes.length) space.angle = Math.atan2(x, z)
    space.render()
  }
  if (D.panels.length) fit()
  say(
    D.migrationWarning ||
      (doc.legacy
        ? 'legacy v' + doc.legacy + ' • save as a new version'
        : doc.version
          ? 'v' + doc.version + ' opened'
          : D.panels.length
            ? 'legacy pattern opened · save as a separate version'
            : 'empty workspace · draw on the table or add a dress form'),
  )
}
const allowLoad = () =>
  !dirty ||
  (!D.panels.length && !D.draft.length && !D.avatar) ||
  confirm('discard unsaved changes?')
click(
  'new',
  () =>
    allowLoad() &&
    load({ design: { unit: 'mm', avatar: null, panels: [], seams: [], regions: [], draft: [] } }),
)
$('versions').onchange = () =>
  locked(async () => {
    if (allowLoad()) await load(await api('studio', { version: num('versions') }))
    else draw()
  })
click('save', async () => {
  doc = await api('commit', { design: D, parent: doc.version || doc.legacy || null, checksum: doc.checksum })
  lastBatch =
    journal?.operations.length && !D.trace
      ? { ...journal, version: doc.version, checksum: doc.checksum }
      : null
  journal = { source: doc.checksum, operations: [] }
  dirty = false
  draw()
  say('v' + doc.version + ' saved · ' + doc.checksum.slice(0, 10))
})
click('journal', () => {
  const a = document.createElement('a')
  a.href = URL.createObjectURL(new Blob([JSON.stringify(batch())], { type: 'application/json' }))
  a.download = 'operations.json'
  a.click()
  setTimeout(() => URL.revokeObjectURL(a.href), 30000)
  say('edits · ' + batch().operations.length)
})
click('open', () => $('upload').click())
$('upload').onchange = () =>
  locked(async () => {
    const f = $('upload').files[0]
    $('upload').value = ''
    if (f?.name.toLowerCase().endsWith('.zip')) return inspect(f)
    if (f && allowLoad()) await load(await api('convert', '{"packet":' + (await f.text()) + '}'))
  })
for (const [id, ext] of [
  ['file', 'lilipli.json'],
  ['export', 'zip'],
])
  click(id, async () => {
    const blob = await api(id, current(), true),
      a = document.createElement('a')
    a.href = URL.createObjectURL(blob)
    a.download = 'lilipli-v' + doc.version + '.' + ext
    a.click()
    setTimeout(() => URL.revokeObjectURL(a.href), 30000)
    say('v' + doc.version + ' · ' + a.download)
  })
for (const id of ['undo', 'redo'])
  click(id, async () => {
    const [src, dest] = id === 'undo' ? [undo, redo] : [redo, undo],
      [d, p, e, j] = src.at(-1)
    dest.push([D, pid, eid, journal])
    journal = j?.source === doc.checksum ? j : null
    src.pop()
    pid = p
    eid = e
    dirty = true
    A = B = null
    probe = detached = null
    active = new Set(d.regions.map((r) => r.id))
    await rebuild(d, null, false)
  })
function options(id, rows, selected) {
  $(id).replaceChildren(...rows.map(([key, title]) => new Option(title, key, false, key === selected)))
}
function select(id, key) {
  pid = id
  eid = key || panel()?.edges[0].id
  draw()
}
const tips = {
  poly: 'tap the corners. return to the start or choose close · fabric.',
  curve: 'mark the corners and close. drag the orange curve handle.',
  edit: 'select an edge and drag a corner or curve handle. drag inside the panel to move it.',
  free: 'draw freehand, then close the boundary.',
  rect: 'tap two opposite corners.',
  oval: 'tap twice to set the oval bounds.',
  pen: 'tap the form, rotate with the angle buttons and close the region. nearby corners snap together.',
  style: 'tap at least two points on the fabric. the cut extends to the boundary.',
  slash: 'mark the cut line on the pattern.',
  pin: 'tap fabric to add or remove a pin.',
  pull: 'drag and release the fabric. pattern dimensions stay fixed.',
  move: 'drag the fabric to change its starting position.',
  pan: 'drag the table.',
}
function draw() {
  if (!D) return
  const p = panel(),
    e = p && edge(p)
  if (loadCell?.strain[pid]) {
    loadCell.id = pid
    loadCell.face = loadCell.strain[pid].face
    showProbe(loadCell.strain[pid])
  } else loadCell = null
  $('hotspot').hidden = !loadCell || loadCell.peak === pid
  $('strain').hidden = !p
  $('loaded').hidden = !loadCell
  space.loadCell = loadCell
  $('who').textContent = 'studio' + (actor ? ' / ' + actor : '')
  $('meta').textContent =
    (doc.credit ? '↳ ' + doc.credit.author + ' v' + doc.credit.version + ' · ' : '') +
    (dirty ? 'draft' : 'v' + doc.version) +
    ' · ' +
    countLabel(D.panels.length, 'panel') + ' · ' + countLabel(D.seams.length, 'seam')
  options(
    'versions',
    [['', 'versions'], ...versions.toReversed().map((n) => [n, 'v' + n])],
    doc.version || doc.legacy || '',
  )
  $('journal').disabled = !batch()?.operations.length || !!D.trace
  for (const id of ['file', 'export', 'publish']) $(id).disabled = dirty || !doc.version
  $('undo').disabled = !undo.length
  $('redo').disabled = !redo.length
  $('focus3').hidden = !M.nodes.length && !D.regions.length
  $('quality').hidden = !M.body
  $('method').options[1].disabled = !M.lscm
  $('method').options[1].textContent = M.lscm ? 'lscm · libigl' : 'lscm · unavailable'
  $('contact').hidden = !!M.profile.length
  summary()
  $('avatar').value =
    D.form === 'anny-1'
      ? 'anny-1'
      : D.avatar && !D.form
        ? 'classic'
        : D.avatar === 0.88
          ? '.88'
          : String(D.avatar || 0)
  $('start2').hidden = !!proposal.length || !!D.panels.length || !!D.draft.length
  $('start3').hidden = !!D.avatar || !!D.panels.length
  $('props').hidden = !p
  $('pieceTitle').textContent = p ? p.name : 'workspace'
  $('regionBox').hidden = !D.avatar || !(tool === 'pen' || D.regions.length || D.pen?.length)
  $('styleBox').hidden = tool !== 'style' && mode !== 'slash' && !D.trace
  $('regions').replaceChildren(
    ...D.regions.map((r, i) => {
      const label = document.createElement('label'),
        b = document.createElement('input')
      b.type = 'checkbox'
      b.checked = active.has(r.id)
      b.onchange = () => {
        if (b.checked) active.add(r.id)
        else active.delete(r.id)
        draw()
      }
      label.append('region ' + (i + 1), b)
      return label
    }),
  )
  $('help').textContent = tips[tool] || tips[mode] || ''
  $('finish').disabled = D.draft.length < 3
  $('stats').textContent = '100 mm · ' + countLabel(D.draft.length, 'draft point')
  if (!steps) $('live').textContent = countLabel(M.nodes.length, 'node') + ' · ' + countLabel(M.joins.length, 'link')
  for (const b of document.querySelectorAll('[data-mode]'))
    b.classList.toggle('on', [tool, mode].includes(b.dataset.mode))
  $('pan').classList.toggle('on', mode === 'pan')
  if (p) {
    options(
      'panel',
      D.panels.map((q) => [q.id, q.name]),
      pid,
    )
    options(
      'edge',
      p.edges.map((q, i) => [
        q.id,
        'e' + (i + 1) + (q.id === p.fold ? ' fold' : '') + (q.marks?.length ? ' ˅' : ''),
      ]),
      eid,
    )
    const mm = len(line(pid, eid))
    $('mm').value = mm.toFixed(2)
    $('stats').textContent = 'e' + (p.edges.indexOf(e) + 1) + ' · ' + mm.toFixed(2) + ' mm'
    for (const key of props) $(key).value = p[key]
    $('print').checked = p.print
    for (const [i, key] of ['depth', 'yaw', 'roll'].entries())
      $(key).value = (p.pose[i + 2] * (i ? 180 / Math.PI : 1)).toFixed(1)
    const dart = p.darts?.find((a) => a.edge === eid)
    if (dart) {
      $('intake').value = dart.width
      $('dartDepth').value = dart.depth
    }
    const now = M.measurements[pid]
    if (extension?.op.panel !== pid) extension = null
    $('extend').hidden = now.status !== 'partial' || !!extension
    $('extension').hidden = !extension
    const extra = now.extension
    $('metrics').textContent =
      'perimeter ' +
      now.perimeter_mm.toFixed(2) +
      ' mm · ' +
      now.area_mm2.toFixed(1) +
      ' mm²' +
      (now.status === 'partial'
        ? ' · ' + now.outside_mm2.toFixed(2) + ' mm² outside the map. adjust the boundary and measure again.'
        : now.reason
          ? ' · ' + now.reason
          : '')
    if (extra)
      $('metrics').textContent +=
        ' · mapped ' +
        extra.area_mm2.toFixed(2) +
        ' mm² · ' +
        extra.count +
        ' triangles · warp ' +
        extra.warp.toFixed(2) + '%' +
        ' · weft ' +
        extra.weft.toFixed(2) + '%' +
        ' · shear ' +
        extra.shear.toFixed(2) +
        '°'
    $('metrics').classList.toggle('error', ['partial', 'unmapped'].includes(now.status))
  }
  pairs()
  table()
  space.build(
    D,
    M,
    pid,
    eid,
    active,
    extension ? [{ report: extension.result.mesh.measurements[pid].report }] : reports(),
  )
}
function pairs() {
  const partLength = (r) => len(line(r[0], r[1])) * Math.abs(r[2] - r[3])
  $('pairInfo').textContent =
    A && B
      ? 'Δ ' + Math.abs(partLength(A) - partLength(B)).toFixed(2) + ' mm'
      : A
        ? 'pick edge b'
        : B
          ? 'pick edge a'
          : ''
  $('sew').disabled = !A || !B
  $('pairs').replaceChildren(
    ...D.seams.map((s, i) => {
      const row = document.createElement('div'),
        b = document.createElement('button'),
        show = document.createElement('button')
      row.className = 'row'
      show.textContent =
        's' +
        (i + 1) +
        ' · ' +
        M.lengths[i].map((x) => x.toFixed(2)).join(' / ') +
        ' Δ ' +
        Math.abs(M.lengths[i][0] - M.lengths[i][1]).toFixed(2) +
        ' mm' +
        (s.ease ? ' ~' : '')
      show.onclick = () => {
        A = s.a
        B = s.b
        $('reverse').checked = false
        select(...A)
      }
      b.textContent = 'unpick'
      b.onclick = () =>
        locked(async () => {
          A = B = null
          const samples = M.bindings[s.id].length
          await rebuild(D, { kind: 'unsew', id: s.id })
          probe = samples > 1 ? { ...s, samples } : null
          A = s.a
          B = s.b
          $('reverse').checked = false
          $('gather').checked = s.ease
          detached = s
          draw()
        })
      row.append(show, b)
      if (M.decisions.some((q) => q.id === s.id)) {
        const accept = document.createElement('button')
        accept.textContent = 'ease'
        accept.onclick = () => locked(() => rebuild(D, { kind: 'ease', id: s.id, ease: true }))
        row.append(accept)
      }
      return row
    }),
  )
}
const props = ['name', 'allowance', 'count', 'grain', 'color', 'mass', 'stretch', 'bend']
const properties = (values) => rebuild(D, { kind: 'properties', panel: pid, values })
for (const key of [...props, 'print'])
  $(key).onchange = () =>
    locked(() =>
      properties({
        [key]: key === 'print' ? $(key).checked : ['color', 'name'].includes(key) ? $(key).value : num(key),
      }),
    )
for (const [i, key] of ['depth', 'yaw', 'roll'].entries())
  $(key).onchange = () =>
    locked(() =>
      rebuild(D, {
        kind: 'place',
        panel: pid,
        pose: panel().pose.map((v, k) => (k === i + 2 ? num(key) * (i ? Math.PI / 180 : 1) : v)),
      }),
    )
$('panel').onchange = () => select($('panel').value)
$('edge').onchange = () => select(pid, $('edge').value)
for (const b of document.querySelectorAll('[data-mode]'))
  b.onclick = () => {
    if (b.closest('#twoTools')) {
      mode = b.dataset.mode
      if (tool !== 'orbit') tool = 'pick'
    } else {
      tool = b.dataset.mode
      if (tool === 'style') mode = 'slash'
      else if (mode === 'slash') mode = 'edit'
    }
    draw()
  }
function checkFree(d, p, e) {
  if (d.seams.some((s) => [s.a, s.b].some((r) => r[0] === p.id && r[1] === e.id)))
    throw Error('unpick the seam on this edge first.')
}
click('delete', () => pid && rebuild(D, { kind: 'delete', panel: pid }))
for (const [id, kind] of [
  ['bendEdge', 'bend'],
  ['straight', 'straight'],
])
  click(id, () => rebuild(D, { kind, panel: pid, edge: eid }))
for (const id of ['dart', 'removeDart'])
  click(id, () =>
    rebuild(D, {
      kind: 'dart',
      panel: pid,
      edge: eid,
      width: num('intake'),
      depth: num('dartDepth'),
      remove: id === 'removeDart',
    }),
  )
click('notch', () =>
  rebuild(D, { kind: 'notch', panel: pid, edge: eid, marks: edge(panel()).marks?.length ? [] : [0.5] }),
)
click('onFold', () => properties({ fold: panel().fold === eid ? null : eid }))
click('resize', () => rebuild(D, { kind: 'resize', panel: pid, edge: eid, mm: num('mm') }))
click('add', () =>
  edit((d, p, e) => {
    checkFree(d, p, e)
    const b = next(p, e).a,
      t = { id: uid(), a: mid(e.a, b) }
    if (e.knots) {
      const pts = line(pid, eid),
        half = along(pts, 0.5)
      let k = 1
      while (k < pts.length - 1 && len(pts.slice(0, k + 1)) < len(pts) / 2) k++
      t.a = half
      function knots(seq, a, b) {
        const x = b[0] - a[0],
          y = b[1] - a[1],
          l = x * x + y * y
        return seq
          .filter((q) => dist(q, a) > 1e-5 && dist(q, b) > 1e-5)
          .map((q) => {
            const u = q[0] - a[0],
              v = q[1] - a[1]
            return [(x * u + y * v) / l, (x * v - y * u) / l]
          })
      }
      e.knots = knots(pts.slice(1, k), e.a, half)
      t.knots = knots(pts.slice(k, -1), half, b)
      delete e.surface
    }
    if (e.c) {
      delete e.weights
      t.c = mid(e.c, b)
      e.c = mid(e.a, e.c)
      t.a = mid(e.c, t.c)
    }
    if (e.marks?.length) throw Error('remove the notch first.')
    p.edges.splice(p.edges.indexOf(e) + 1, 0, t)
  }),
)
click('drop', () =>
  edit((d, p, e) => {
    const i = p.edges.indexOf(e)
    checkFree(d, p, e)
    checkFree(d, p, p.edges.at(i - 1))
    p.edges.splice(i, 1)
  }),
)
function transform(p, fn) {
  for (const e of p.edges) {
    e.a = fn(e.a)
    if (e.c) e.c = fn(e.c)
    delete e.surface
  }
  if (p.patch) {
    p.patch.flat = p.patch.flat.map(fn)
    p.report.marker = fn(p.report.marker)
    p.report.cell = p.report.cell.map(fn)
    if (p.report.comparison) p.report.comparison.marker = fn(p.report.comparison.marker)
  }
  p.guides = p.guides.map((l) => l.map(fn))
  p.pins = p.pins.map(fn)
}
click('copy', async () => {
  await edit((d, p) => {
    const q = copy(p)
    q.id = uid()
    q.name = q.name.slice(0, 34) + ' copy'
    transform(q, ([x, y]) => [x + 45, y + 45])
    q.edges.forEach((e) => {
      const key = uid()
      if (e.id === q.fold) q.fold = key
      for (const dart of q.darts || []) if (dart.edge === e.id) dart.edge = key
      e.id = key
    })
    if (q.wrap) {
      q.wrap[0] += 45
      q.wrap[1] += 45
    }
    if (q.chart) {
      q.chart.dx += 45
      q.chart.dy += 45
    }
    q.pose[0] += 45
    d.panels.push(q)
  })
  select(D.panels.at(-1).id)
})
click('origin', () => rebuild(D, { kind: 'place', panel: pid, pose: [0, 0, 0, 0, 0] }))
click('mirror', () =>
  edit((d, p) => {
    const x = p.edges.reduce((a, e) => a + e.a[0], 0) / p.edges.length
    transform(p, ([u, v]) => [2 * x - u, v])
    for (const e of p.edges) if (e.knots) e.knots = e.knots.map(([a, b]) => [a, -b])
    if (p.patch) p.patch.faces = p.patch.faces.map(([i, j, k]) => [i, k, j])
    p.grain = -p.grain
  }),
)
click('union', async () => {
  if (!mergeId) {
    mergeId = pid
    say('select a second panel and choose join again.')
    return
  }
  const ids = [pid, mergeId]
  mergeId = null
  await rebuild(copy(D), { kind: 'join', ids })
})
for (const id of ['first', 'second'])
  click(id, () => {
    const side = [pid, eid, num('from') / 100, num('to') / 100]
    if (Math.min(...side.slice(2)) < 0 || Math.max(...side.slice(2)) > 1 || side[2] === side[3])
      throw Error('enter two different percentages.')
    if (id === 'first') A = side
    else B = side
    draw()
  })
const reverse = ([p, e, a, b]) => [p, e, b, a]
$('reverse').onchange = () => table()
click('sew', async () => {
  const op = { kind: 'sew', a: A, b: B, reverse: $('reverse').checked, ease: $('gather').checked }
  if (detached && A === detached.a && B === detached.b && !D.seams.some((s) => s.id === detached.id))
    op.id = detached.id
  await rebuild(D, op)
  A = B = detached = null
  draw()
})
// Table coordinates and seam intervals stay in the material frame.
function along(pts, t) {
  let remain = t * len(pts)
  for (let i = 1; i < pts.length; i++) {
    const n = dist(pts[i - 1], pts[i])
    if (n && remain <= n) return mid(pts[i - 1], pts[i], remain / n)
    remain -= n
  }
  return pts.at(-1)
}
function nearest(q, p) {
  let min = Infinity,
    id
  for (const [key, ix] of Object.entries(p.edges))
    for (let j = 1; j < ix.length; j++) {
      const a = p.xy[ix[j - 1]],
        b = p.xy[ix[j]],
        v = b.map((x, i) => x - a[i])
      const t = v.reduce((s, x, i) => s + x * (q[i] - a[i]), 0) / (dist(a, b) ** 2 || 1)
      const n = dist(q, mid(a, b, Math.max(0, Math.min(1, t))))
      if (n < min) {
        min = n
        id = key
      }
    }
  return id
}
function table(preview = D) {
  const [x, y, w] = view,
    u = w / 800
  svg.setAttribute('viewBox', [x, y, w, w].join(' '))
  let out =
    '<defs><pattern id="grid" width="25" height="25" patternUnits="userSpaceOnUse"><path d="M25 0H0V25" fill="none" stroke="#dce5df" stroke-width="' +
    u +
    '"/></pattern><marker id="arrow" markerWidth="4" markerHeight="4" refX="3" refY="2" orient="auto"><path fill="#ac4a1f" d="M0 0L4 2L0 4Z"/></marker></defs><rect x="-10000" y="-10000" width="20000" height="20000" fill="url(#grid)"/>'
  const dot = (a, color, r = 6, attr = '') =>
    '<circle cx="' +
    a[0] +
    '" cy="' +
    a[1] +
    '" r="' +
    r * u +
    '" stroke="' +
    color +
    '" stroke-width="' +
    3 * u +
    '" fill="white" ' +
    attr +
    '/>'
  const path = (p, c, size, attr = '') =>
    '<polyline points="' +
    p.join(' ') +
    '" fill="none" stroke="' +
    c +
    '" stroke-width="' +
    size * u +
    '" ' +
    attr +
    '/>'
  const label = (q, t, c = '#194940') =>
    '<text x="' +
    q[0] +
    '" y="' +
    q[1] +
    '" fill="' +
    c +
    '" font-size="' +
    20 * u +
    '" pointer-events="none">' +
    t +
    '</text>'
  function segment(p, e) {
    const a = e.a,
      b = next(p, e).a,
      dx = b[0] - a[0],
      dy = b[1] - a[1]
    return (
      (e.knots || []).map(([m, n]) => 'L' + [a[0] + m * dx - n * dy, a[1] + m * dy + n * dx] + ' ').join('') +
      (e.c ? 'Q' + e.c : 'L') +
      ' ' +
      b +
      ' '
    )
  }
  let handles = ''
  for (const p of preview.panels) {
    const seg = (e) => segment(p, e)
    out +=
      '<g data-id="' +
      p.id +
      '"><path data-area="1" d="M' +
      p.edges[0].a +
      ' ' +
      p.edges.map(seg).join('') +
      'Z" fill="' +
      p.color +
      '" fill-opacity="' +
      (p.id === pid ? 0.27 : 0.12) +
      '"/>'
    for (const e of p.edges) {
      const selected = p.id === pid && e.id === eid
      const sewn = D.seams.some((s) => [s.a, s.b].some((r) => r[0] === p.id && r[1] === e.id))
      const stroke = '<path data-key="' + e.id + '" d="M' + e.a + ' ' + seg(e) + '" fill="none" stroke="'
      out +=
        stroke +
        (selected ? '#de652b' : sewn ? '#2660ad' : '#286657') +
        '" stroke-width="' +
        (selected ? 5 : 3) * u +
        '"/>' +
        stroke +
        'transparent" stroke-width="' +
        18 * u +
        '"/>'
      for (const t of e.marks || []) out += dot(along(line(p.id, e.id), t), '#aa4211', 4)
      if (p.id === pid) {
        handles += dot(e.a, '#156452', 7, 'data-node="' + e.id + '"')
        if (e.c)
          handles +=
            path([e.a, e.c, next(p, e).a], '#cf8153', 1.8, 'stroke-dasharray="5 4" pointer-events="none"') +
            dot(e.c, '#e76a32', 9, 'data-control="' + e.id + '"')
      }
    }
    for (const g of mesh(p.id).darts)
      out += path(g, '#ae4520', 3, 'stroke-dasharray="6 3" pointer-events="none"')
    for (const g of p.guides) out += path(g, '#ae6321', 3, 'pointer-events="none"')
    out += '</g>'
  }
  if (D.draft.length > 1 && mode === 'curve') {
    const shape = D.draft
    for (let i = 1; i < shape.length; i++) {
      const a = shape[i - 1],
        b = shape[i],
        c = mid(a, b)
      c[0] += (b[1] - a[1]) * 0.16
      c[1] -= (b[0] - a[0]) * 0.16
      out +=
        '<path d="M' +
        a +
        ' Q' +
        c +
        ' ' +
        b +
        '" stroke="#d76529" fill="none" stroke-width="' +
        2 * u +
        '"/>'
    }
  }
  if (mode === 'edit') out += handles
  if (D.trace)
    out += path(D.trace.points, '#d05a20', 4) + D.trace.points.map((a) => dot(a, '#d05a20')).join('')
  if (preview.draft.length)
    out += path(preview.draft, '#246958', 3) + preview.draft.map((a) => dot(a, '#145b4e')).join('')
  for (const [r, txt] of [
    [A, 'a'],
    [B && $('reverse').checked ? reverse(B) : B, 'b'],
  ]) {
    if (!r) continue
    const pts = line(r[0], r[1])
    if (!pts) continue
    const arr = Array.from({ length: 31 }, (_, i) => along(pts, r[2] + ((r[3] - r[2]) * i) / 30))
    out += path(arr, '#ac4a1f', 5, 'marker-end="url(#arrow)" pointer-events="none"') + label(arr[0], txt)
  }
  out +=
    path(
      [
        [x + 25 * u, y + 35 * u],
        [x + 25 * u, y + 45 * u],
        [x + 25 * u + 100, y + 45 * u],
        [x + 25 * u + 100, y + 35 * u],
      ],
      '#53665e',
      2,
    ) + label([x + 25 * u, y + 29 * u], '100 mm')
  out += '<g pointer-events="none">'
  if (!proposal.length && preview === D) {
    if (loadCell) {
      const pts = mesh(pid).faces[loadCell.face].map((i) => mesh(pid).xy[i])
      out +=
        '<polygon data-load="1" points="' +
        pts.join(' ') +
        '" fill="#a82974" stroke="#a82974" fill-opacity=".72" stroke-width="' +
        2 * u +
        '"/>'
      out += dot(pts[0], '#a82974', 6)
    }
    const info = M.measurements[pid]
    for (const ring of info?.uncovered || [])
      out +=
        '<polygon data-gap="1" points="' +
        ring.join(' ') +
        '" fill="#e4772d" fill-opacity=".72" stroke="#ad481d"/>'
    const r = extension?.result.mesh.measurements[pid]?.report || info?.report
    for (const ring of r?.zones || [])
      out +=
        '<polygon data-extension="1" points="' +
        ring.join(' ') +
        '" fill="#1a75b5" fill-opacity=".34" stroke="#1b669b"/>'
  }
  for (const p of proposal.length ? proposal : reports()) {
    const r = p.report
    if (proposal.length)
      out +=
        '<path d="M' +
        p.edges[0].a +
        ' ' +
        p.edges.map((e) => segment(p, e)).join('') +
        'Z" fill="#eadfce" stroke="#705a4c"/>'
    const tri = r.cell
    out += path(tri, '#ce5421', 2) + dot(r.marker, '#ce5421', 8)
    if (r.comparison) out += dot(r.comparison.marker, '#1671b1', 5)
  }
  out += '</g>'
  svg.innerHTML = out
}
function fit() {
  const pts = M.parts.flatMap((p) => p.xy).concat(proposal.flatMap((p) => p.patch.flat)),
    xs = pts.map((q) => q[0]),
    ys = pts.map((q) => q[1])
  if (pts.length) {
    const x = Math.min(...xs),
      y = Math.min(...ys),
      w = Math.max(...xs) - x,
      h = Math.max(...ys) - y,
      n = Math.max(200, w * 1.22, h * 1.4)
    view = [x + (w - n) / 2, y + (h - n) / 2, n]
  } else view = [0, 0, 800]
  table()
}
function zoom(k) {
  const [x, y, w] = view,
    n = Math.max(100, Math.min(6000, w * k))
  view = [x + (w - n) / 2, y + (w - n) / 2, n]
  table()
}
click('fit', fit)
click('plus', () => zoom(0.75))
click('minus', () => zoom(4 / 3))
click('pan', () => {
  mode = mode === 'pan' ? 'edit' : 'pan'
  draw()
})
svg.onwheel = (e) => {
  e.preventDefault()
  zoom(e.deltaY > 0 ? 1.1 : 1 / 1.1)
}
function xy(e) {
  const q = new DOMPoint(e.clientX, e.clientY).matrixTransform(svg.getScreenCTM().inverse())
  return [q.x, q.y].map((n) => Math.round(n * 10) / 10)
}
async function close(points = D.draft, shape = mode) {
  const pts = points.slice()
  if (pts.length > 2 && dist(pts[0], pts.at(-1)) < 0.5) pts.pop()
  const edges = pts.map((a) => ({ a }))
  if (shape === 'curve' || shape === 'oval')
    for (let i = 0; i < edges.length; i++) {
      const e = edges[i],
        b = edges[(i + 1) % edges.length].a
      if (shape === 'oval') e.c = i % 2 ? [e.a[0], b[1]] : [b[0], e.a[1]]
      else {
        e.c = mid(e.a, b)
        e.c[0] += (b[1] - e.a[1]) * 0.16
        e.c[1] -= (b[0] - e.a[0]) * 0.16
      }
    }
  await rebuild(D, { kind: 'create', edges })
  mode = 'edit'
  select(D.panels.at(-1).id)
}
click('finish', () => close())
click('cancel', () =>
  edit((d) => {
    d.draft = []
    delete d.trace
    delete d.pen
  }),
)
function trace(id, q) {
  return edit((d) => {
    if (d.trace && d.trace.id !== id) throw Error('continue on the same fabric.')
    d.trace ??= { id, points: [] }
    d.trace.points.push(q)
  })
}
let drag,
  previewing = false
async function previewDrag(g) {
  if (previewing) return
  previewing = true
  try {
    while (g === drag && g.d) {
      const request = g.d
      const result = await api('build', { design: request })
      if (g !== drag) return
      space.build(result.design, result.mesh, pid, eid, active)
      const part = result.mesh.parts.find((p) => p.id === pid)
      $('stats').textContent = len(part.edges[eid].map((i) => part.xy[i])).toFixed(2) + ' mm'
      if (request === g.d) break
    }
  } catch (err) {
    if (g === drag) say(err.message, true)
  } finally {
    previewing = false
  }
}
svg.onpointerdown = (e) => {
  if (busy || drag) return
  const q = xy(e),
    el = e.target,
    attr = el.dataset,
    id = el.closest('[data-id]')?.dataset.id
  svg.setPointerCapture(e.pointerId)
  if (mode === 'pan') {
    drag = { q, view }
    return
  }
  if (mode === 'free') {
    drag = { q, pts: [q] }
    return
  }
  if (mode === 'slash') {
    if (id) {
      select(id)
      locked(() => trace(id, q))
    } else if (pid) locked(() => trace(pid, q))
    return
  }
  if (mode !== 'edit') {
    locked(() => {
      if (['rect', 'oval'].includes(mode) && D.draft.length) {
        const [x, y] = D.draft[0],
          [a, b] = q
        return close(
          mode === 'rect'
            ? [
                [x, y],
                [a, y],
                [a, b],
                [x, b],
              ]
            : [
                [(x + a) / 2, y],
                [a, (y + b) / 2],
                [(x + a) / 2, b],
                [x, (y + b) / 2],
              ],
        )
      }
      if (D.draft.length >= 3 && dist(q, D.draft[0]) < view[2] * 0.025) return close()
      return edit((d) => d.draft.push(q))
    })
    return
  }
  if (attr.node || attr.control) {
    select(pid, attr.node || attr.control)
    drag = { q, type: attr.node ? 'a' : 'c' }
  } else if (id) {
    select(id, attr.key || nearest(q, mesh(id)))
    if (attr.area) drag = { q, type: 'move' }
  }
}
svg.onpointermove = (e) => {
  if (!drag) return
  const q = xy(e),
    { type, pts } = drag,
    delta = q.map((x, i) => x - drag.q[i])
  if (drag.view) {
    view = drag.view.map((x, i) => x - (delta[i] || 0))
    table()
    return
  }
  if (pts) {
    if (dist(q, pts.at(-1)) > view[2] * 0.017) pts.push(q)
    table({ ...D, draft: pts })
    return
  }
  if (dist(q, drag.q) < 1) return
  const d = copy(D),
    p = panel(d)
  if (type === 'move') {
    transform(p, (a) => a.map((x, i) => x + delta[i]))
    if (p.wrap) {
      p.wrap[0] += delta[0]
      p.wrap[1] += delta[1]
    }
    if (p.chart) {
      p.chart.dx += delta[0]
      p.chart.dy += delta[1]
    }
    if (d.trace?.id === pid) d.trace.points = d.trace.points.map((a) => a.map((x, i) => x + delta[i]))
  } else {
    edge(p)[type] = q
    delete edge(p).surface
    delete p.edges.at(p.edges.indexOf(edge(p)) - 1).surface
  }
  if (running) stop()
  drag.d = d
  table(d)
  previewDrag(drag)
}
svg.onpointerup = () => {
  const g = drag
  drag = null
  if (g?.d) locked(() => rebuild(g.d))
  if (g?.pts) locked(() => edit((d) => d.draft.push(...g.pts)))
}
svg.onpointercancel = () => {
  drag = null
  draw()
}
$('avatar').onchange = () =>
  locked(async () => {
    await edit((d) => {
      const legacy = $('avatar').value === 'classic',
        measured = $('avatar').value === 'anny-1'
      if ((d.regions.length || d.pen?.length) && d.avatar && !!d.form === legacy && $('avatar').value !== '0')
        throw Error('finish drawing first.')
      d.avatar = legacy || measured ? 1 : num('avatar') || null
      if (d.avatar && !legacy) d.form = measured ? 'anny-1' : 'tailor-1'
      else {
        delete d.form
        delete d.penAnchors
      }
      previous = null
      if (!d.avatar) {
        d.regions = []
        delete d.pen
      }
    })
    tool = D.avatar ? 'pen' : 'orbit'
    draw()
  })
function pen(q) {
  if (!q) throw Error('tap the dress form.')
  return edit((d) => {
    d.pen ??= []
    const ref = d.pen.at(-1)
    const period = M.body ? M.body.cols * M.body.step : 2 * Math.PI,
      unwrap = (t) => (ref ? t + Math.round((ref[0] - t) / period) * period : t)
    q = [unwrap(q[0]), q[1]]
    for (const r of d.regions)
      for (const a of r.points) {
        const b = [unwrap(a[0]), a[1]]
        if (space.at(q).distanceTo(space.at(b)) < 20) q = b
      }
    d.pen.push(q)
  })
}
click('arc3', () =>
  edit((d) => {
    const pts = d.pen || []
    if (pts.length < 2) throw Error('place two points first.')
    const a = pts.at(-2),
      b = pts.at(-1),
      v = mid(a, b),
      k = num('arcAmount') / 100
    v[0] += ((b[1] - a[1]) * k) / (M.body ? 1 : 165)
    v[1] -= (b[0] - a[0]) * k * (M.body ? 1 : 165)
    pts.splice(pts.length - 1, 0, ...[0.25, 0.5, 0.75].map((t) => mid(mid(a, v, t), mid(v, b, t), t)))
  }),
)
click('close3', async () => {
  const id = uid()
  await edit((d) => {
    if (!d.pen || d.pen.length < 3) throw Error('draw at least three points.')
    if (dist(d.pen.at(-1), d.pen[0]) < 0.001) d.pen.pop()
    d.regions.push({ id, points: d.pen })
    d.pen = []
  })
  active.add(id)
  draw()
})
click('flatten', async () => {
  $('correct').checked = false
  await rebuild(copy(D), {
    kind: 'flatten',
    ids: [...active],
    auto: $('auto').checked,
    offset: num('offset'),
    ease: num('ease'),
    grain: num('fiber'),
    limit: num('limit'),
    shear: num('shear'),
    method: $('method').value,
    previous,
  })
  fit()
})
click('split', () => {
  if (!active.size) throw Error('select a region to split.')
  return rebuild(D, {
    kind: 'split',
    id: active.has(previous?.region) ? previous.region : [...active][0],
    angle: num('direction'),
    position: num('position'),
  })
})
click('removeRegion', () => edit((d) => (d.regions = d.regions.filter((r) => !active.has(r.id)))))
click('guide', () =>
  edit((d) => {
    if (!d.trace?.points.length) throw Error('draw a line first.')
    d.panels.find((p) => p.id === d.trace.id).guides.push(d.trace.points)
    delete d.trace
  }),
)
click('useGuide', () =>
  edit((d, p) => {
    if (!p?.guides.length) throw Error('no guide found.')
    d.trace = { id: pid, points: p.guides.pop() }
  }),
)
for (const id of ['cut', 'cutsew'])
  click(id, async () => {
    if (!D.trace) throw Error('draw the cut line.')
    const d = copy(D)
    delete d.trace
    await rebuild(d, { kind: 'cut', panel: D.trace.id, points: D.trace.points, sew: id === 'cutsew' })
  })

// Only topology changes require the Python compiler. A cached step runs
// entirely in a worker, with the current Verlet state and pin overrides.
let worker,
  cached,
  counter = 0
const waiting = new Map()
function closeWorker() {
  worker?.terminate()
  worker = cached = null
  for (const entry of waiting.values()) entry.reject(Error('wasm stopped.'))
  waiting.clear()
}
async function portable(q, token) {
  const { mesh, probe, mode } = q
  const nodes = Float64Array.from(mesh.nodes.flat())
  let send = null
  if (!cached || cached.mesh !== mesh || cached.probe !== probe || cached.mode !== mode) {
    const { data, samples } = await api('prepare', q)
    if (token !== epoch) throw Error('outdated frame')
    send = Uint8Array.from(atob(data), (c) => c.charCodeAt(0))
    cached = { mesh, probe, mode, samples }
  }
  if (!worker) {
    worker = new Worker('/frame-worker.js', { type: 'module' })
    worker.onerror = closeWorker
    worker.onmessage = ({ data }) => {
      const entry = waiting.get(data.id)
      if (!entry) return
      waiting.delete(data.id)
      if (data.error) entry.reject(Error(data.error))
      else entry.resolve(data)
    }
  }
  const { samples } = cached
  const { result: arr, ms } = await new Promise((resolve, reject) => {
    const id = ++counter
    const end = setTimeout(closeWorker, 12000)
    waiting.set(id, {
      resolve: (x) => {
        clearTimeout(end)
        resolve(x)
      },
      reject: (e) => {
        clearTimeout(end)
        reject(e)
      },
    })
    worker.postMessage({ id, frame: send, nodes }, send ? [send.buffer, nodes.buffer] : [nodes.buffer])
  })
  const read = ([a, b, t], axis) => arr[a * 8 + axis] * (1 - t) + arr[b * 8 + axis] * t
  const measured = samples.length
    ? samples[0].reduce(
        (total, ref, i) => total + Math.hypot(...[0, 1, 2].map((j) => read(ref, j) - read(samples[1][i], j))),
        0,
      ) / samples[0].length
    : null
  return { arr, measured, ms }
}
async function native(q) {
  const r = await fetch('/step', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(q),
  })
  if (!r.ok) throw Error((await r.json()).error)
  return { arr: new Float64Array(await r.arrayBuffer()), measured: r.headers.get('Lilipli-Gap-MM') }
}
$('backend').onchange = () => {
  stop()
  $('delta').hidden = true
}
async function frame(q, token) {
  const selected = $('backend').value
  if (selected === 'native') return native(q)
  if (selected.startsWith('nedo')) {
    const start = performance.now()
    const result = await native({ ...q, solver: selected })
    if (token === epoch) {
      $('delta').hidden = false
      $('delta').textContent =
        'nedo ' +
        (selected === 'nedo' ? '113 574' : '76 518') +
        ' · cpu · 8 steps · ' +
        (performance.now() - start).toFixed(0) +
        ' ms · no contact'
    }
    return result
  }
  if (selected === 'wasm') {
    const response = await portable(q, token)
    if (token === epoch) {
      $('delta').hidden = false
      $('delta').textContent = 'wasm · 8 steps · ' + response.ms.toFixed(2) + ' ms'
    }
    return response
  }
  const [a, b] = await Promise.all([native(q), portable(q, token)])
  if (token !== epoch) throw Error('outdated frame')
  const delta = a.arr.reduce((max, x, i) => (i % 8 < 3 ? Math.max(max, Math.abs(x - b.arr[i])) : max), 0)
  const gap = Math.abs(Number(a.measured) - Number(b.measured))
  $('delta').hidden = false
  $('delta').textContent = 'rust / wasm · max coordinate difference ' + delta.toFixed(7) + ' mm'
  if (a.arr.length !== b.arr.length || !Number.isFinite(delta + gap) || delta > 1e-6 || gap > 1e-6)
    throw Error('the engines disagree. reset the pose.')
  return b
}

function clearLoad() {
  if (loadCell) {
    loadCell = null
    draw()
  }
}
click('strain', async () => {
  stop()
  clearLoad()
  const part = mesh(pid)
  if (!part) return
  const token = epoch
  const report = await api('strain', { parts: M.parts, xyz: M.nodes.map((n) => n.slice(0, 3)) })
  if (token !== epoch || part !== mesh(pid)) return
  loadCell = report
  draw()
})
click('hotspot', () => {
  if (loadCell) select(loadCell.peak)
})
function showProbe(r) {
  $('loaded').textContent =
    (pid === loadCell.peak ? 'peak · ' : 'selected · ') +
    panel().name +
    ' · triangle ' +
    (r.face + 1) +
    (r.collapsed
      ? ' collapsed. reset the pose.'
      : ' · warp ' +
        r.warp_pct.toFixed(2) + '%' +
        ' · weft ' +
        r.weft_pct.toFixed(2) + '%' +
        ' · shear ' +
        r.shear_deg.toFixed(2) +
        '° · area ' +
        r.area_pct.toFixed(2) + '%' +
        ' · mean absolute edge error ' +
        r.mean_abs_edge_pct.toFixed(2) + '%')
}
let steps = 0
async function simulate(once = false) {
  if (!M.nodes.length || running) return
  clearLoad()
  const token = ++epoch
  running = true
  $('run').textContent = 'Ⅱ pause'
  try {
    while (token === epoch) {
      const finish = grab?.released
      const held = grab?.held
      const prior = held != null ? M.nodes[held].slice(0, 3) : null
      const { arr, measured } = await frame(
        { mesh: M, probe, ticks: 8, mode: $('self').checked && !M.profile.length ? 'continuous' : 'off' },
        token,
      )
      if (token !== epoch) return
      if (arr.length !== M.nodes.length * 8) throw Error('incomplete physics output.')
      M.nodes.forEach((v, i) => {
        if (grab?.held !== i && v[6]) for (let j = 0; j < 6; j++) v[j] = arr[i * 8 + j]
      })
      if (held != null && grab?.held === held) M.nodes[held].splice(3, 3, ...prior)
      if (finish && grab?.held === held) {
        release(grab)
        grab = null
      }
      steps += 8
      const gap = M.joins.reduce(
        (s, [a, b]) => s + Math.hypot(...M.nodes[a].slice(0, 3).map((x, i) => x - M.nodes[b][i])),
        0,
      )
      $('live').textContent =
        steps +
        ' steps · ' +
        countLabel(M.joins.length, 'link') +
        (measured != null && probe
          ? ' · ' + (M.bindings[probe.id] ? 'sewn' : 'open') + ' ' + Number(measured).toFixed(2) + ' mm'
          : M.joins.length
            ? ' · gap ' + (gap / M.joins.length).toFixed(1) + ' mm'
            : '')
      space.frame()
      if (once) {
        stop()
        return
      }
      await new Promise(requestAnimationFrame)
    }
  } catch (err) {
    if (token === epoch) {
      stop()
      say(err.message, true)
    }
  }
}
click('extend', async () => {
  stop()
  const op = { kind: 'extend', panel: pid }
  const result = await api('build', { design: D, op })
  if (pid !== op.panel) return
  const now = result.mesh.measurements[pid],
    extra = now.extension
  extension = { op, result }
  $('prediction').textContent =
    extra.area_mm2.toFixed(2) +
    ' mm² · ' +
    extra.count +
    ' new triangles. warp ' +
    extra.warp.toFixed(2) + '%' +
    ' · weft ' +
    extra.weft.toFixed(2) + '%' +
    ' · shear ' +
    extra.shear.toFixed(2) +
    '°' +
    (now.report.failed ? ' · limit exceeded' : '')
  draw()
  say('the blue area is a preview. the flat pattern and seams will stay fixed.', now.report.failed)
})
click('cancelExt', () => {
  extension = null
  draw()
  say('preview closed.')
})
click('confirmExt', async () => {
  if (!extension || extension.op.panel !== pid) return
  await rebuild(D, extension.op, true, extension.result)
  say($('metrics').textContent, M.measurements[pid].report.failed)
})
click('remeasure', async () => {
  const fresh = await api('build', { design: D })
  M.measurements = fresh.mesh.measurements
  draw()
  say($('metrics').textContent)
})
click('tick', () => simulate(true))
$('run').onclick = () => (running ? stop() : simulate())
click('reset', () => rebuild(D, null, false))
click('clearPins', () => pid && rebuild(D, { kind: 'pin', panel: pid, points: [] }))
click('fold', () => {
  clearLoad()
  if (!pid) return
  stop()
  const p = mesh(pid),
    xs = p.xy.map((v) => v[0]),
    cx = (Math.max(...xs) + Math.min(...xs)) / 2
  p.xy.forEach(([x], i) => {
    const v = M.nodes[p.offset + i]
    if (v[6] && x > cx) {
      v[0] -= 1.86 * (x - cx)
      v[2] += 0.51 * (x - cx)
      v.splice(3, 3, ...v.slice(0, 3))
    }
  })
  space.frame()
})
for (const [id, k] of [
  ['left', -1],
  ['right', 1],
])
  click(id, () => {
    space.angle += (k * Math.PI) / 9
    space.render()
  })
function zoom3(k) {
  space.zoom = Math.max(0.35, Math.min(5, space.zoom * k))
  space.render()
}
click('more', () => zoom3(1.25))
click('less', () => zoom3(0.8))
click('focus3', () => {
  const points = M.nodes.length
    ? M.nodes
    : D.regions.flatMap((r) =>
        r.points.map((a) => {
          const v = space.at(a)
          return [v.x, -v.y, v.z]
        }),
      )
  if (!points.length) throw Error('close a region or draw a panel first.')
  const ys = points.map((a) => a[1])
  space.target = (Math.max(...ys) + Math.min(...ys)) / 2
  const extent = Math.max(
    310,
    Math.max(...ys) - Math.min(...ys),
    2 *
      Math.max(...points.map(([x, _, z]) => Math.abs(x * Math.cos(space.angle) - z * Math.sin(space.angle)))),
  )
  space.zoom = Math.min(2.4, 560 / extent)
  space.pitch = 0
  space.render()
})
click('shoulder', () => {
  space.pitch = Math.PI / 3
  space.target = 140
  space.zoom = 1.48
  space.render()
})
click('rear', () => {
  space.pitch = 0
  space.angle = Math.PI
  space.target = 400
  space.zoom = 1
  space.render()
})
click('home', () => {
  space.pitch = 0
  space.angle = 0
  space.zoom = 1
  space.target = 400
  space.render()
})
const canvas = $('scene')
canvas.onwheel = (e) => {
  e.preventDefault()
  zoom3(e.deltaY > 0 ? 0.9 : 1 / 0.9)
}
canvas.onpointerdown = (e) => {
  if (grab || busy) return
  canvas.setPointerCapture(e.pointerId)
  const start = {
    x: e.clientX,
    y: e.clientY,
    angle: space.angle,
    pitch: space.pitch,
    target: space.target,
    tool,
  }
  if (tool === 'orbit') {
    grab = start
    return
  }
  if (tool === 'pen') {
    const q = space.hit(e, true)
    if (q && $('correct').checked) {
      let best = 32,
        found
      for (const r of [...D.regions, { points: D.pen || [] }])
        for (const a of r.points) {
          const distance = space.at(q).distanceTo(space.at(a))
          if (distance < best) {
            best = distance
            found = a
          }
        }
      if (!found) {
        say('tap a surface point to move it.', true)
        return
      }
      grab = { ...start, found }
      return
    }
    locked(() => pen(q))
    return
  }
  const hit = space.hit(e)
  if (!hit) {
    say('tap the fabric.', true)
    return
  }
  const { p, i, uv } = hit
  select(p.id, nearest(uv, p))
  if (tool === 'style') {
    locked(() => trace(p.id, uv))
    return
  }
  if (tool === 'pin') {
    locked(() => rebuild(D, { kind: 'pin', panel: p.id, point: p.xy[i] }))
    return
  }
  if (tool === 'pull' || tool === 'move') {
    clearLoad()
    const pos = p.offset + i,
      v = M.nodes[pos]
    grab = { ...start, p, base: v.slice(), delta: [0, 0, 0] }
    if (tool === 'pull') {
      v.splice(3, 3, ...v.slice(0, 3))
      grab.held = pos
      v[6] = 0
      simulate()
    } else {
      stop()
      grab.all = p.xy.map((_, j) => M.nodes[p.offset + j].slice())
    }
  }
}
canvas.onpointermove = (e) => {
  if (!grab || grab.released) return
  const dx = e.clientX - grab.x,
    dy = e.clientY - grab.y
  if (grab.found) {
    const q = space.hit(e, true)
    if (!q) return
    const d = copy(D),
      [x, y] = grab.found
    const period = M.body ? M.body.cols * M.body.step : 2 * Math.PI,
      dt = q[0] - x - Math.round((q[0] - x) / period) * period
    for (const r of [...d.regions, { points: d.pen || [] }])
      for (const a of r.points) {
        if (Math.abs(Math.sin((Math.PI * (x - a[0])) / period)) < 1e-6 && Math.abs(y - a[1]) < 0.001) {
          a[0] += dt
          a[1] = q[1]
        }
      }
    grab.updated = d
    space.build(d, M, pid, eid, active)
    return
  }
  if (grab.tool === 'orbit') {
    space.angle = grab.angle - dx * 0.009
    if (M.body) space.pitch = Math.max(-1.48, Math.min(1.48, grab.pitch + dy * 0.008))
    else space.target = grab.target - dy * space.scale
    space.render()
    return
  }
  const delta = (grab.delta = [
    space.scale * (dx * Math.cos(space.angle) + dy * Math.sin(space.pitch) * Math.sin(space.angle)),
    dy * space.scale * Math.cos(space.pitch),
    space.scale * (-dx * Math.sin(space.angle) + dy * Math.sin(space.pitch) * Math.cos(space.angle)),
  ])
  const move = (v, base) => {
    for (let j = 0; j < 3; j++) v[j + 3] = v[j] = base[j] + delta[j]
  }
  if (grab.all) grab.all.forEach((base, i) => move(M.nodes[grab.p.offset + i], base))
  else for (let j = 0; j < 3; j++) M.nodes[grab.held][j] = grab.base[j] + delta[j]
  space.frame()
}
canvas.onpointerup = canvas.onpointercancel = () => {
  const g = grab
  grab = null
  if (!g || g.tool === 'orbit') return
  if (g.found) {
    if (g.updated) locked(() => rebuild(g.updated))
    return
  }
  if (g.all)
    locked(() =>
      rebuild(D, { kind: 'place', panel: pid, pose: panel().pose.map((v, i) => v + (g.delta[i] || 0)) }),
    )
  else {
    // Send the final kinematic sweep even if pointer-up beat the previous reply.
    if (running && $('self').checked && !M.profile.length) grab = { ...g, released: true }
    else release(g)
  }
}
function button(text, fn) {
  const b = document.createElement('button')
  b.textContent = text
  b.onclick = () => locked(fn)
  return b
}
async function discover(filter = {}) {
  const cards = await api('discover', { q: $('query').value, ...filter })
  $('cards').replaceChildren(
    ...cards.map((c) => {
      const card = document.createElement('article')
      const polys = c.format === 'lilipli-workshop-2' ? c.outline : [{ points: c.outline, color: '#288573' }]
      const pts = polys.flatMap((p) => p.points),
        xs = pts.map((q) => q[0]),
        ys = pts.map((q) => q[1])
      if (pts.length) {
        const x = Math.min(...xs) - 10,
          y = Math.min(...ys) - 10
        const pattern =
          '<defs><pattern id="stripe' +
          c.id +
          '" width="32" height="32" patternUnits="userSpaceOnUse"><rect width="6" height="32" fill="#04342e" opacity=".42"/></pattern></defs>'
        card.innerHTML =
          '<svg viewBox="' +
          [x, y, Math.max(...xs) - x + 10, Math.max(...ys) - y + 10].join(' ') +
          '">' +
          pattern +
          polys
            .map(
              (p) =>
                '<polygon points="' +
                p.points.join(' ') +
                '" fill="' +
                p.color +
                '" stroke="#17534c"/>' +
                (p.print
                  ? '<polygon points="' + p.points.join(' ') + '" fill="url(#stripe' + c.id + ')"/>'
                  : ''),
            )
            .join('') +
          '</svg>'
      }
      const title = document.createElement('p')
      title.textContent =
        c.title +
        ' · ' +
        c.author +
        ' v' +
        c.version +
        (c.visibility === 'private' ? ' · private' : '') +
        (c.credit ? ' ↳ ' + c.credit.author + ' v' + c.credit.version : '')
      card.append(
        title,
        button('save', async () => {
          await api('collect', { id: c.id })
          say('in wardrobe')
        }),
        button('follow', async () => {
          await api('follow', { author: c.author })
          say('following')
        }),
      )
      if (c.remix)
        card.append(
          button('open my copy', async () => {
            if (!allowLoad()) return
            const result = await api('remix', { id: c.id })
            $('gallery').close()
            await load(result)
          }),
        )
      else card.append(' remix disabled')
      return card
    }),
  )
  say(cards.length + ' designs')
}
click('social', () => {
  $('gallery').showModal()
  return discover()
})
click('back', () => $('gallery').close())
click('search', () => discover())
click('saved', () => discover({ collection: 'wardrobe' }))
click('following', () => discover({ following: true }))
click('publish', async () => {
  await api('publish', {
    ...current(),
    title: $('title').value,
    visibility: $('visibility').value,
    remix: $('allow').checked,
  })
  await discover()
  say('shared locally · v' + doc.version)
})
locked(async () => load(await api('studio')))

async function inspect(file) {
  if (!doc.version || dirty) throw Error('open the saved version for this package.')
  const res = await fetch('/measure', {
    method: 'POST',
    headers: { 'Content-Type': 'application/octet-stream', 'Lilipli-Version': String(doc.version) },
    body: file,
  })
  const result = await res.json()
  if (!res.ok) throw Error(result.error)
  // Nesting sorts by piece dimensions. The inspector follows stable design IDs.
  const order = new Map(D.panels.map((p, i) => [p.id, i]))
  result.pieces.sort((a, b) => order.get(a.id) - order.get(b.id))
  $('source').textContent =
    'v' + result.version + ' · ' + result.checksum.slice(0, 10) + ' · ' + result.seams.length + ' seams'
  options(
    'checkPanel',
    result.pieces.map((p) => [p.id, p.name]),
    pid,
  )
  function show() {
    const p = result.pieces.find((p) => p.id === $('checkPanel').value)
    options(
      'checkEdge',
      p.edges.map((q, i) => [q.id, 'edge ' + (i + 1)]),
      eid,
    )
    function read() {
      const e = p.edges.find((q) => q.id === $('checkEdge').value)
      const xs = p.cut.map((q) => q[0]),
        ys = p.cut.map((q) => q[1]),
        x = Math.min(...xs) - 10,
        y = Math.min(...ys) - 10
      const target = $('printView')
      target.setAttribute('viewBox', [x, y, Math.max(...xs) - x + 10, Math.max(...ys) - y + 10].join(' '))
      const path = (pts, c, w) =>
        '<polyline points="' +
        pts.join(' ') +
        '" fill="none" stroke="' +
        c +
        '" stroke-width="' +
        w +
        '" vector-effect="non-scaling-stroke"/>'
      target.innerHTML =
        path(p.cut, '#192e29', 2) +
        path(p.sew, '#137860', 2) +
        path(p.grain, '#acacac', 1) +
        (p.darts || []).map((t) => path(t, '#ae4520', 2)).join('') +
        path(e.measured, '#e86d2a', 5) +
        p.marks.map(([x, y]) => '<circle cx="' + x + '" cy="' + y + '" r="1.5" fill="#345"/>').join('')
      $('readout').textContent = 'svg measurement · ' + e.mm.toFixed(3) + ' mm'
      $('audit').textContent =
        'difference from saved version ' +
        Math.abs(e.mm - e.length_mm).toFixed(5) +
        ' mm · allowance ' +
        p.allowance +
        ' mm · cut ×' +
        p.count
    }
    $('checkEdge').onchange = read
    read()
  }
  $('checkPanel').onchange = show
  show()
  $('check').showModal()
}
$('leave').onclick = () => $('check').close()

function countLabel(n, name) {
  return n + ' ' + name + (n === 1 ? '' : 's')
}
