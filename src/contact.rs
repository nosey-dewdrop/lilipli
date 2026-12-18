// Triangle contacts in millimetres. Positive Y points down, normals point out.
use crate::cloth::{Link, V};
use std::collections::{HashMap, HashSet};
type Row = [f64; 8];
fn at(r: &Row) -> V {
    V(r[0], r[1], r[2])
}
fn dot(a: V, b: V) -> f64 {
    a.0 * b.0 + a.1 * b.1 + a.2 * b.2
}
fn cross(a: V, b: V) -> V {
    V(
        a.1 * b.2 - a.2 * b.1,
        a.2 * b.0 - a.0 * b.2,
        a.0 * b.1 - a.1 * b.0,
    )
}
fn norm(a: V) -> f64 {
    dot(a, a).sqrt()
}
fn unit(a: V) -> V {
    a * (1. / norm(a).max(1e-12))
}
#[derive(Clone, Copy)]
struct Triangle {
    a: V,
    b: V,
    c: V,
    normal: V,
}
impl Triangle {
    fn new([a, b, c]: [V; 3]) -> Self {
        Self {
            a,
            b,
            c,
            normal: unit(cross(b - a, c - a)),
        }
    }
    fn closest(&self, p: V) -> (V, [f64; 3]) {
        let a = self.a;
        let x = self.b - a;
        let y = self.c - a;
        let v = p - a;
        let (xx, xy, yy, xv, yv) = (dot(x, x), dot(x, y), dot(y, y), dot(x, v), dot(y, v));
        let det = xx * yy - xy * xy;
        let u = (xv * yy - yv * xy) / det;
        let w = (yv * xx - xv * xy) / det;
        if u >= 0. && w >= 0. && u + w <= 1. {
            return (a + x * u + y * w, [1. - u - w, u, w]);
        }
        let mut best = f64::INFINITY;
        let mut result = (a, [1., 0., 0.]);
        for (i, (start, end)) in [(a, self.b), (self.b, self.c), (self.c, a)]
            .into_iter()
            .enumerate()
        {
            let diff = end - start;
            let t = (dot(p - start, diff) / dot(diff, diff).max(1e-18)).clamp(0., 1.);
            let q = start + diff * t;
            let d = dot(q - p, q - p);
            if d < best {
                best = d;
                let mut bary = [0.; 3];
                bary[i] = 1. - t;
                bary[(i + 1) % 3] = t;
                result = (q, bary);
            }
        }
        result
    }
}
struct Tree {
    low: [f64; 3],
    high: [f64; 3],
    leaf: Vec<Triangle>,
    children: Option<Box<[Tree; 2]>>,
}
impl Tree {
    fn build(mut tris: Vec<Triangle>) -> Self {
        let mut low = [f64::INFINITY; 3];
        let mut high = [f64::NEG_INFINITY; 3];
        for t in &tris {
            for v in [t.a, t.b, t.c] {
                for (i, x) in v.array().iter().enumerate() {
                    low[i] = low[i].min(*x);
                    high[i] = high[i].max(*x);
                }
            }
        }
        if tris.len() <= 6 {
            return Tree {
                low,
                high,
                leaf: tris,
                children: None,
            };
        }
        let k = (0..3)
            .max_by(|&i, &j| (high[i] - low[i]).total_cmp(&(high[j] - low[j])))
            .unwrap();
        let n = tris.len() / 2;
        let key = |t: &Triangle| (t.a + t.b + t.c).array()[k];
        tris.select_nth_unstable_by(n, |a, b| key(a).total_cmp(&key(b)));
        let right = tris.split_off(n);
        Tree {
            low,
            high,
            leaf: vec![],
            children: Some(Box::new([Tree::build(tris), Tree::build(right)])),
        }
    }
    fn bound(&self, p: V) -> f64 {
        let mut sum = 0.;
        for (k, v) in p.array().iter().enumerate() {
            let d = (self.low[k] - *v).max(*v - self.high[k]).max(0.);
            sum += d * d;
        }
        sum
    }
    fn nearest(&self, p: V, best: &mut (f64, V, V)) {
        if let Some(tree) = &self.children {
            let distances = [tree[0].bound(p), tree[1].bound(p)];
            let i = usize::from(distances[0] > distances[1]);
            for j in [i, 1 - i] {
                if distances[j] <= best.0 + 1e-8 {
                    tree[j].nearest(p, best)
                }
            }
        } else {
            for tri in &self.leaf {
                let (q, _) = tri.closest(p);
                let d = dot(p - q, p - q);
                if d + 1e-8 < best.0 {
                    *best = (d, q, tri.normal)
                } else if (d - best.0).abs() < 1e-8 {
                    best.2 = best.2 + tri.normal;
                }
            }
        }
    }
    fn correction(&self, p: V) -> Option<V> {
        const GAP: f64 = 3.5;
        if self.bound(p) > GAP * GAP {
            return None;
        }
        let mut hit = (f64::INFINITY, V::default(), V::default());
        self.nearest(p, &mut hit);
        let d = p - hit.1;
        let n = unit(hit.2);
        if dot(d, n) < 0. {
            return Some(n * GAP - d);
        }
        if hit.0 >= GAP * GAP {
            return None;
        }
        Some((if hit.0 < 1e-10 { n } else { unit(d) }) * (GAP - hit.0.sqrt()))
    }
}
pub struct Contacts {
    body: Option<Tree>,
    faces: Vec<[usize; 3]>,
    mode: u8,
    omit: HashSet<(usize, usize)>,
}
impl Contacts {
    pub fn new(
        vertices: &[V],
        body: &[[usize; 3]],
        faces: Vec<[usize; 3]>,
        mode: u8,
        links: &[Link],
    ) -> Self {
        let mut omit = HashSet::new();
        for l in links {
            omit.insert((l.a, l.b));
            omit.insert((l.b, l.a));
        }
        Self {
            body: if body.is_empty() {
                None
            } else {
                Some(Tree::build(
                    body.iter()
                        .map(|f| Triangle::new(f.map(|i| vertices[i])))
                        .collect(),
                ))
            },
            faces,
            mode,
            omit,
        }
    }
    pub fn project(&self, rows: &mut [Row], pass: usize) {
        if self.mode != 0 && (pass == 3 || pass == 7) {
            self.separate(rows);
        }
        let Some(body) = &self.body else { return };
        if pass == 7 {
            for f in &self.faces {
                for weights in [[1. / 3.; 3], [0.5, 0.5, 0.], [0.5, 0., 0.5], [0., 0.5, 0.5]] {
                    let mut p = V::default();
                    let mut free = 0.;
                    for (k, &i) in f.iter().enumerate() {
                        p = p + at(&rows[i]) * weights[k];
                        free += rows[i][6] * weights[k] * weights[k];
                    }
                    if free > 0. {
                        if let Some(shift) = body.correction(p) {
                            for (k, &i) in f.iter().enumerate() {
                                add(&mut rows[i], shift * (weights[k] / free));
                            }
                        }
                    }
                }
            }
        }
        if pass % 2 == 1 {
            for r in rows.iter_mut().filter(|r| r[6] > 0.) {
                if let Some(shift) = body.correction(at(r)) {
                    let mass = r[6];
                    add(r, shift * (1. / mass))
                }
            }
        }
    }
    fn separate(&self, rows: &mut [Row]) {
        // Discrete vertex-face constraints. Exclude adjacent material and seam links.
        let cell = |x: f64| (x / 22.).floor() as i32;
        let mut bins: HashMap<[i32; 3], Vec<usize>> = HashMap::new();
        for (i, r) in rows.iter().enumerate() {
            bins.entry(at(r).array().map(cell)).or_default().push(i);
        }
        for face in &self.faces {
            let tri = Triangle::new(face.map(|i| at(&rows[i])));
            let a = tri.a.array();
            let b = tri.b.array();
            let c = tri.c.array();
            let ranges = [0, 1, 2]
                .map(|i| cell(a[i].min(b[i]).min(c[i]) - 2.)..=cell(a[i].max(b[i]).max(c[i]) + 2.));
            if ranges
                .iter()
                .any(|r| r.end().saturating_sub(*r.start()) > 8)
            {
                continue;
            }
            for x in ranges[0].clone() {
                for y in ranges[1].clone() {
                    for z in ranges[2].clone() {
                        let Some(list) = bins.get(&[x, y, z]) else {
                            continue;
                        };
                        for &i in list {
                            if face.contains(&i)
                                || face.iter().any(|&v| self.omit.contains(&(i, v)))
                            {
                                continue;
                            }
                            let p = at(&rows[i]);
                            let (q, bary) = tri.closest(p);
                            let d = norm(p - q);
                            if d >= 2. {
                                continue;
                            }
                            let dir = if d > 1e-7 { unit(p - q) } else { tri.normal };
                            let free = rows[i][6]
                                + (0..3)
                                    .map(|k| rows[face[k]][6] * bary[k] * bary[k])
                                    .sum::<f64>();
                            if free > 1e-10 {
                                let delta = dir * ((2. - d) / free);
                                add(&mut rows[i], delta);
                                for k in 0..3 {
                                    add(&mut rows[face[k]], delta * (-bary[k]));
                                }
                            }
                        }
                    }
                }
            }
        }
    }
}
fn add(row: &mut Row, delta: V) {
    // Depenetration is not an impulse. Translate Verlet history too and
    // remove only the component of velocity going into the obstacle.
    if row[6] == 0. {
        return;
    }
    let n = unit(delta);
    let incoming = dot(at(row) - V(row[3], row[4], row[5]), n).min(0.);
    for (i, x) in delta.array().iter().enumerate() {
        row[i] += x * row[6];
        row[i + 3] += x * row[6] + incoming * n.array()[i];
    }
}

// Swept primitive bounds, measured over one integration tick. The last two
// entries of a vertex or the last entry of an edge repeat its first index.
#[derive(Clone, Copy)]
struct Sweep {
    ids: [usize; 3],
    count: usize,
    lo: [f64; 3],
    hi: [f64; 3],
}
impl Sweep {
    fn new(ids: [usize; 3], count: usize, start: &[V], rows: &[Row]) -> Self {
        let mut lo = [f64::INFINITY; 3];
        let mut hi = [f64::NEG_INFINITY; 3];
        for &i in &ids[..count] {
            let a = start[i].array();
            let b = at(&rows[i]).array();
            for j in 0..3 {
                lo[j] = lo[j].min(a[j]).min(b[j]);
                hi[j] = hi[j].max(a[j]).max(b[j]);
            }
        }
        Self { ids, count, lo, hi }
    }
}

// Closest segment pair, considering both the interior and all four endpoint cases.
fn edge_weights([a, b, c, d]: [V; 4]) -> [f64; 4] {
    let (u, v, r) = (b - a, d - c, a - c);
    let (uu, vv, uv, ur, vr) = (
        dot(u, u).max(1e-20),
        dot(v, v).max(1e-20),
        dot(u, v),
        dot(u, r),
        dot(v, r),
    );
    let det = uu * vv - uv * uv;
    let mut best = f64::INFINITY;
    let mut weights = [0.; 4];
    let mut test = |s: f64, t: f64| {
        let s = s.clamp(0., 1.);
        let t = t.clamp(0., 1.);
        let q = r + u * s - v * t;
        let dist = dot(q, q);
        if dist < best {
            best = dist;
            weights = [1. - s, s, t - 1., -t];
        }
    };
    if det > 1e-14 * uu * vv {
        test((uv * vr - vv * ur) / det, (uu * vr - uv * ur) / det);
    }
    test(0., vr / vv);
    test(1., (vr + uv) / vv);
    test(-ur / uu, 0.);
    test((uv - ur) / uu, 1.);
    weights
}

fn weighted(points: [V; 4], w: [f64; 4]) -> V {
    (0..4).fold(V::default(), |s, i| s + points[i] * w[i])
}

// Conservative advancement with a separating-plane speed bound. No uniform
// time samples. This is a local PBD correction, not a global feasibility proof.
fn constrain(ids: [usize; 4], split: usize, start: &[V], rows: &mut [Row]) -> bool {
    let x = ids.map(|i| start[i]);
    let end = ids.map(|i| at(&rows[i]));
    let v: [V; 4] = std::array::from_fn(|i| end[i] - x[i]);
    let mut t = 0.;
    for _ in 0..32 {
        let q = std::array::from_fn(|i| x[i] + v[i] * t);
        let w = if split == 2 {
            edge_weights(q)
        } else {
            let (_, b) = Triangle::new([q[1], q[2], q[3]]).closest(q[0]);
            [1., -b[0], -b[1], -b[2]]
        };
        let gap = weighted(q, w);
        let d = norm(gap);
        if d < 1e-10 {
            return false;
        }
        let n = unit(gap);
        if d <= 2.000001 {
            let need = 2. - dot(weighted(end, w), n);
            let inv = (0..4).map(|k| rows[ids[k]][6] * w[k] * w[k]).sum::<f64>();
            if need <= 1e-8 || inv < 1e-12 {
                return false;
            }
            for k in 0..4 {
                add(&mut rows[ids[k]], n * (w[k] * need / inv));
            }
            return true;
        }
        let mut speed: f64 = 0.;
        for a in &v[..split] {
            for b in &v[split..] {
                speed = speed.max(dot(*b - *a, n));
            }
        }
        if speed * (1. - t) < d - 2. {
            return false;
        }
        t += (d - 2.) / speed;
    }
    false
}
impl Contacts {
    pub fn begin(&self, rows: &mut [Row]) -> Option<Vec<V>> {
        if self.mode != 2 {
            return None;
        }
        Some(
            rows.iter_mut()
                .map(|r| {
                    if r[6] > 0. {
                        return at(r);
                    }
                    let old = V(r[3], r[4], r[5]);
                    r.copy_within(0..3, 3);
                    old
                })
                .collect(),
        )
    }
    pub fn sweep(&self, start: &[V], rows: &mut [Row]) {
        let mut edges = std::collections::BTreeSet::new();
        for &[a, b, c] in &self.faces {
            for (i, j) in [(a, b), (b, c), (c, a)] {
                edges.insert((i.min(j), i.max(j)));
            }
        }
        for _ in 0..3 {
            let mut changed = false;
            for ee in [false, true] {
                let mut list = Vec::new();
                if ee {
                    for &(a, b) in &edges {
                        list.push(Sweep::new([a, b, a], 2, start, rows));
                    }
                } else {
                    for i in 0..rows.len() {
                        list.push(Sweep::new([i; 3], 1, start, rows));
                    }
                    for &f in &self.faces {
                        list.push(Sweep::new(f, 3, start, rows));
                    }
                }
                list.sort_unstable_by(|a, b| a.lo[0].total_cmp(&b.lo[0]));
                for (i, a) in list.iter().enumerate() {
                    for b in &list[i + 1..] {
                        if b.lo[0] > a.hi[0] + 2. {
                            break;
                        }
                        if a.count + b.count != 4
                            || (1..3).any(|k| a.lo[k] > b.hi[k] + 2. || b.lo[k] > a.hi[k] + 2.)
                        {
                            continue;
                        }
                        let (l, r) = if a.count <= b.count { (a, b) } else { (b, a) };
                        let ls = &l.ids[..l.count];
                        let rs = &r.ids[..r.count];
                        if ls
                            .iter()
                            .any(|&i| rs.iter().any(|&j| i == j || self.omit.contains(&(i, j))))
                        {
                            continue;
                        }
                        let ids = if ee {
                            [ls[0], ls[1], rs[0], rs[1]]
                        } else {
                            [ls[0], rs[0], rs[1], rs[2]]
                        };
                        changed |= constrain(ids, l.count, start, rows);
                    }
                }
            }
            if !changed {
                break;
            }
        }
    }
}
