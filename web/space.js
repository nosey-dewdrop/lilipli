import * as T from './vendor/three.module.min.js'

const V = T.Vector3,
  vec = (q) => new V(q[0], -q[1], q[2])
export function weights(q, p) {
  const v = new V(q[0], q[1], 0),
    a = new V(),
    b = new V(),
    c = new V(),
    w = new V()
  for (const f of p.faces) {
    const [i, j, k] = f
    if (
      T.Triangle.getBarycoord(v, a.set(...p.xy[i], 0), b.set(...p.xy[j], 0), c.set(...p.xy[k], 0), w) &&
      Math.min(...w.toArray()) >= -1e-5
    )
      return [f, w.toArray()]
  }
  return null
}
function stripe() {
  const c = document.createElement('canvas')
  c.width = c.height = 64
  const ctx = c.getContext('2d')
  ctx.fillStyle = 'white'
  ctx.fillRect(0, 0, 64, 64)
  ctx.fillStyle = '#809697'
  ctx.fillRect(0, 0, 11, 64)
  const t = new T.CanvasTexture(c)
  t.wrapS = t.wrapT = T.RepeatWrapping
  return t
}
export class Space {
  constructor(canvas) {
    this.canvas = canvas
    this.scene = new T.Scene()
    this.renderer = new T.WebGLRenderer({ canvas, antialias: true, alpha: true })
    this.renderer.setPixelRatio(Math.min(2, devicePixelRatio))
    this.camera = new T.OrthographicCamera(-1, 1, 1, -1, 1, 6000)
    this.content = new T.Group()
    const key = new T.DirectionalLight(0xfff9f0, 2.1)
    key.position.set(1, 1, 1)
    this.scene.add(new T.HemisphereLight(0xfffef9, 0xcacac5, 1.55), key, this.content)
    this.angle = 0
    this.pitch = 0
    this.zoom = 1
    this.target = 400
    this.ray = new T.Raycaster()
    this.texture = stripe()
    new ResizeObserver(() => this.render()).observe(canvas)
  }
  render() {
    const { width: w, height: h } = this.canvas.getBoundingClientRect()
    if (!w || !h) return
    const c = this.camera
    this.scale = Math.max(970 / h, 650 / w) / this.zoom
    this.renderer.setSize(w, h, false)
    c.right = (w * this.scale) / 2
    c.left = -c.right
    c.top = (h * this.scale) / 2
    c.bottom = -c.top
    const radius = 2400 * Math.cos(this.pitch)
    c.position.set(
      radius * Math.sin(this.angle),
      -this.target + 2400 * Math.sin(this.pitch),
      radius * Math.cos(this.angle),
    )
    c.lookAt(0, -this.target, 0)
    c.updateProjectionMatrix()
    this.renderer.render(this.scene, c)
  }
  at(q) {
    const m = this.m.body
    if (m) {
      const x = q[0] / m.step,
        y = q[1] / m.step,
        i = Math.floor(x),
        j = Math.min(m.rows - 2, Math.floor(y))
      const a = x - i,
        b = y - j,
        f = 2 * (j * m.cols + (((i % m.cols) + m.cols) % m.cols))
      const w = a >= b ? [1 - a, a - b, b] : [1 - b, a, b - a]
      return m.faces[f + Number(a < b)].reduce(
        (v, k, h) =>
          v.addScaledVector(vec(m.vertices[k]), w[h]).addScaledVector(vec(m.normals[k]), w[h] * 1.6),
        new V(),
      )
    }
    const [t, y] = q,
      rows = this.m.profile
    const i = Math.max(
        1,
        rows.findIndex(([v]) => v >= y),
      ),
      [a, r] = rows[i - 1],
      [b, s] = rows[i]
    const radius = r + ((s - r) * (y - a)) / (b - a) + 2
    return new V(Math.sin(t) * radius, -y, Math.cos(t) * radius)
  }
  build(d, m, selected, edge, active, proposal = []) {
    this.content.traverse((o) => {
      o.geometry?.dispose()
      o.material?.dispose()
    })
    this.content.clear()
    this.m = m
    this.items = []
    this.dynamic = []
    this.body = null
    const add = (obj) => {
      this.content.add(obj)
      return obj
    }
    const ball = (q, color, size = 5) =>
      add(new T.Mesh(new T.SphereGeometry(size, 10, 8), new T.MeshBasicMaterial({ color }))).position.copy(q)
    const stroke = (pts, color, top = false) => {
      if (!pts.length) return
      const l = add(
        new T.Line(
          new T.BufferGeometry().setFromPoints(pts),
          new T.LineBasicMaterial({ color, depthTest: !top }),
        ),
      )
      if (top) l.renderOrder = 2
      return l
    }
    if (m.body) {
      const geo = new T.BufferGeometry().setFromPoints(m.body.vertices.map(vec))
      geo.setIndex(m.body.faces.flatMap(([a, b, c]) => [a, c, b]))
      geo.computeVertexNormals()
      this.body = add(
        new T.Mesh(geo, new T.MeshStandardMaterial({ color: 0xc9beae, roughness: 0.88, side: T.DoubleSide })),
      )
      const { cols, step, rows } = m.body
      for (const i of [0, cols / 4, cols / 2, (3 * cols) / 4])
        stroke(
          Array.from({ length: rows }, (_, j) => this.at([i * step, j * step])),
          0xb4a897,
        )
      for (const j of [13, 21, 29])
        stroke(
          Array.from({ length: cols + 1 }, (_, i) => this.at([i * step, j * step])),
          0xb4a897,
        )
      for (const p of proposal) {
        const r = p.report
        for (const loop of r.zones3 || []) stroke(loop.map(vec), 0x1b669b, true)
        stroke(r.surface.map(vec), 0xc45119)
        ball(vec(r.point), r.failed ? 0xd33a16 : 0xda841d, 9)
        if (r.comparison) ball(vec(r.comparison.point), 0x1981c0, 7)
      }
    } else if (m.profile.length) {
      this.body = add(
        new T.Mesh(
          new T.LatheGeometry(
            m.profile.map(([y, r]) => new T.Vector2(r, -y)),
            120,
          ),
          new T.MeshStandardMaterial({ color: 0xc9beae, roughness: 0.88, side: T.DoubleSide }),
        ),
      )
      for (const [y, r] of m.profile)
        stroke(
          Array.from({ length: 121 }, (_, i) => this.at([(Math.PI * i) / 60, y])),
          0xb5aa9b,
        )
      if (Number.isFinite(this.warning)) {
        for (const dy of [-2, 0, 2])
          stroke(
            Array.from({ length: 121 }, (_, i) =>
              this.at([(Math.PI * i) / 60, Math.min(805, Math.max(0, this.warning + dy))]),
            ),
            0xdd4014,
          )
      }
    }
    if (this.body) {
      for (const region of [...d.regions, { points: d.pen || [] }]) {
        const pts = region.points.slice(),
          color = region.id ? (active.has(region.id) ? 0x106554 : 0x81786f) : 0xc25224
        for (const a of pts) ball(this.at(a), color, 6)
        if (region.id) pts.push(pts[0])
        for (let i = 1; i < pts.length; i++) {
          const [t, y] = pts[i - 1],
            [u, z] = pts[i]
          stroke(
            Array.from({ length: 41 }, (_, j) => this.at([t + ((u - t) * j) / 40, y + ((z - y) * j) / 40])),
            color,
          )
        }
      }
    }
    const pos = (i) => vec(m.nodes[i])
    for (const p of m.parts) {
      const src = d.panels.find((q) => q.id === p.id),
        g = new T.BufferGeometry()
      g.setIndex(p.faces.flat())
      g.setAttribute('position', new T.Float32BufferAttribute(new Float32Array(p.xy.length * 3), 3))
      g.setAttribute(
        'uv',
        new T.Float32BufferAttribute(
          p.xy.flat().map((n) => n / 32),
          2,
        ),
      )
      const mat = new T.MeshStandardMaterial({
        color: src.color,
        side: T.DoubleSide,
        roughness: 0.87,
        map: src.print ? this.texture : null,
        polygonOffset: true,
        polygonOffsetFactor: 1,
        polygonOffsetUnits: 1,
      })
      const item = add(new T.Mesh(g, mat))
      item.userData = p
      item.frustumCulled = false
      this.items.push(item)
      this.dynamic.push(() => {
        p.xy.forEach((_, i) => {
          const [x, y, z] = m.nodes[p.offset + i]
          g.attributes.position.setXYZ(i, x, -y, z)
        })
        g.attributes.position.needsUpdate = true
        g.computeVertexNormals()
        g.computeBoundingSphere()
      })
      if (this.loadCell?.id === p.id) {
        const nodes = p.faces[this.loadCell.face].map((i) => pos(i + p.offset))
        stroke([...nodes, nodes[0]], 0xa82974, true)
        ball(nodes[0], 0xa82974, 6)
      }
      for (const [id, indices] of Object.entries(p.edges)) {
        const focus = p.id === selected && id === edge
        const l = stroke(
          indices.map((i) => pos(i + p.offset)),
          focus ? 0xf76728 : p.id === selected ? 0x083b36 : 0x22584e,
          focus,
        )
        this.dynamic.push(() => {
          l.geometry.setFromPoints(indices.map((i) => pos(i + p.offset)))
          l.frustumCulled = false
        })
        if (focus)
          for (const i of [indices[0], indices.at(-1)]) {
            const dot = ball(pos(i + p.offset), 0xf76728)
            this.dynamic.push(() => dot.copy(pos(i + p.offset)))
          }
      }
      for (const i of p.pins) {
        const dot = ball(pos(i + p.offset), 0xecbe47, 8)
        this.dynamic.push(() => dot.copy(pos(i + p.offset)))
      }
      for (const trace of [...src.guides, ...p.darts, ...(d.trace?.id === p.id ? [d.trace.points] : [])]) {
        const maps = trace.map((q) => weights(q, p)).filter(Boolean)
        const project = () =>
          maps.map(([f, w]) => f.reduce((pt, j, i) => pt.addScaledVector(pos(j + p.offset), w[i]), new V()))
        const l = stroke(project(), 0xffb749, true)
        if (l) this.dynamic.push(() => l.geometry.setFromPoints(project()))
        for (const pt of [maps[0], maps.at(-1)])
          if (pt) {
            const dot = ball(new V(), 0xffb749)
            this.dynamic.push(() =>
              dot.copy(pt[0].reduce((v, j, i) => v.addScaledVector(pos(j + p.offset), pt[1][i]), new V())),
            )
          }
      }
    }
    for (const [a, b] of m.joins) {
      const l = stroke([pos(a), pos(b)], 0xb46624)
      this.dynamic.push(() => {
        l.geometry.setFromPoints([pos(a), pos(b)])
        l.frustumCulled = false
      })
    }
    this.frame()
  }
  frame() {
    for (const fn of this.dynamic) fn()
    this.render()
  }
  hit(e, body = false) {
    const r = this.canvas.getBoundingClientRect()
    this.ray.setFromCamera(
      new T.Vector2(((e.clientX - r.left) * 2) / r.width - 1, 1 - ((e.clientY - r.top) * 2) / r.height),
      this.camera,
    )
    if (body) {
      if (!this.body) return
      const hit = this.ray.intersectObject(this.body)[0],
        v = hit?.point,
        m = this.m.body
      if (m && hit) {
        const f = hit.faceIndex,
          k = Math.floor(f / 2),
          i = k % m.cols,
          j = Math.floor(k / m.cols)
        if (j >= m.rows - 1) return
        const [a, b, c] = m.faces[f].map((t) => vec(m.vertices[t]))
        const w = T.Triangle.getBarycoord(v, a, b, c, new V())
        const u = f % 2 ? w.y : w.y + w.z,
          t = f % 2 ? w.y + w.z : w.z
        return [(i + Math.min(1, Math.max(0, u))) * m.step, (j + Math.min(1, Math.max(0, t))) * m.step]
      }
      if (v) return [Math.atan2(v.x, v.z), -v.y]
      return
    }
    const h = this.ray.intersectObjects(this.items)[0]
    if (!h || (this.body && this.ray.intersectObject(this.body)[0]?.distance < h.distance - 0.1)) return
    const p = h.object.userData,
      uv = [h.uv.x * 32, h.uv.y * 32]
    const i = [h.face.a, h.face.b, h.face.c].sort(
      (a, b) =>
        vec(this.m.nodes[p.offset + a]).distanceTo(h.point) -
        vec(this.m.nodes[p.offset + b]).distanceTo(h.point),
    )[0]
    return { p, i, uv }
  }
}
