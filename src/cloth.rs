use std::ops::{Add, Mul, Sub};
pub const DT: f64 = 1. / 240.;
pub const STEPS: usize = 180;
#[derive(Copy, Clone, Debug, Default)]
pub struct V(pub f64, pub f64, pub f64);
impl Add for V {
    type Output = V;
    fn add(self, b: V) -> V {
        V(self.0 + b.0, self.1 + b.1, self.2 + b.2)
    }
}
impl Sub for V {
    type Output = V;
    fn sub(self, b: V) -> V {
        V(self.0 - b.0, self.1 - b.1, self.2 - b.2)
    }
}
impl Mul<f64> for V {
    type Output = V;
    fn mul(self, b: f64) -> V {
        V(self.0 * b, self.1 * b, self.2 * b)
    }
}
impl V {
    fn norm(self) -> f64 {
        (self.0 * self.0 + self.1 * self.1 + self.2 * self.2).sqrt()
    }
    pub fn array(self) -> [f64; 3] {
        [self.0, self.1, self.2]
    }
}

/// Rest length in solver coordinates (m for drape, mm for the workshop).
#[derive(Clone, Copy, Debug)]
pub struct Link {
    pub a: usize,
    pub b: usize,
    pub length: f64,
    pub k: f64,
}
impl Link {
    fn relax(&self, v: &mut [V], fixed: &[bool]) {
        let (a, b) = (self.a, self.b);
        let delta = v[b] - v[a];
        let d = delta.norm();
        if d < 1e-12 {
            return;
        }
        let free = (!fixed[a]) as u8 + (!fixed[b]) as u8;
        if free == 0 {
            return;
        }
        let move_by = delta * (self.k * (1. - self.length / d) / free as f64);
        if !fixed[a] {
            v[a] = v[a] + move_by;
        }
        if !fixed[b] {
            v[b] = v[b] - move_by;
        }
    }
}

/// Equal-mass particles, SI units, positive Y up. Caller supplies a contact
/// projection (e.g. form, plane) and a pin mask independent of vertex order.
/// Returns maximum extension or compression on links stiffer than 0.9.
pub fn drape(
    v: &mut [V],
    links: &[Link],
    fixed: &[bool],
    steps: usize,
    passes: usize,
    damp: f64,
    mut project: impl FnMut(&mut V),
) -> Result<f64, &'static str> {
    if v.is_empty()
        || v.len() != fixed.len()
        || steps == 0
        || passes == 0
        || !(0.0..=1.0).contains(&damp)
        || v.iter().any(|p| !p.norm().is_finite())
        || links.is_empty()
        || links.iter().any(|l| {
            l.a >= v.len()
                || l.b >= v.len()
                || l.a == l.b
                || !l.length.is_finite()
                || l.length <= 0.
                || !(0.0..=1.0).contains(&l.k)
        })
    {
        return Err("invalid cloth input");
    }
    let mut prev = v.to_vec();
    for _ in 0..steps {
        for i in 0..v.len() {
            if fixed[i] {
                continue;
            }
            let now = v[i];
            v[i] = now + (now - prev[i]) * damp + V(0., -9.81 * DT * DT, 0.);
            prev[i] = now;
        }
        for pass in 0..passes {
            if pass % 2 == 0 {
                for l in links {
                    l.relax(v, fixed);
                }
            } else {
                for l in links.iter().rev() {
                    l.relax(v, fixed);
                }
            }
            for (p, &pinned) in v.iter_mut().zip(fixed) {
                if !pinned {
                    project(p);
                }
            }
        }
    }
    if v.iter().any(|p| !p.norm().is_finite()) {
        return Err("nonfinite solution");
    }
    Ok(links
        .iter()
        .filter(|l| l.k > 0.9)
        .map(|l| ((v[l.a] - v[l.b]).norm() / l.length - 1.).abs())
        .fold(0., f64::max))
}

#[cfg(test)]
mod tests {
    use super::*;
    #[test]
    fn noncontiguous_pins_and_plane() {
        let mut v = [V(-1., 1., 0.), V(0., 1., 0.), V(1., 1., 0.)];
        let links = [
            Link {
                a: 0,
                b: 1,
                length: 1.5,
                k: 1.,
            },
            Link {
                a: 1,
                b: 2,
                length: 1.5,
                k: 1.,
            },
        ];
        let fixed = [true, false, true];
        drape(&mut v, &links, &fixed, 180, 16, 0.98, |p| p.1 = p.1.max(0.)).unwrap();
        assert_eq!(v[0].1, 1.);
        assert_eq!(v[2].1, 1.);
        assert!(v[1].1 < 0.2 && v[1].1 >= 0.);
        let invalid = [Link { b: 3, ..links[0] }];
        assert!(drape(&mut v, &invalid, &fixed, 10, 16, 0.98, |_| {}).is_err());
    }
}

/// Live material-space solver. Rows are x,y,z, previous x,y,z (mm),
/// inverse relative particle mass and per-step velocity retention.
pub fn advance(rows: &mut [[f64; 8]], links: &[Link], body: &[[f64; 2]], steps: usize) {
    simulate(rows, links, body, steps, None);
}
pub fn simulate(
    rows: &mut [[f64; 8]],
    links: &[Link],
    body: &[[f64; 2]],
    steps: usize,
    contact: Option<&crate::contact::Contacts>,
) {
    fn project_distance(rows: &mut [[f64; 8]], l: Link) {
        let (a, b) = (rows[l.a], rows[l.b]);
        let free = a[6] + b[6];
        if free == 0. {
            return;
        }
        let d = V(b[0] - a[0], b[1] - a[1], b[2] - a[2]);
        let length = d.norm();
        if length < 1e-10 {
            return;
        }
        let shift = d * (l.k * (1. - l.length / length) / free);
        for (i, x) in shift.array().iter().enumerate() {
            rows[l.a][i] += x * a[6];
            rows[l.b][i] -= x * b[6];
        }
    }
    // A sub-thickness material link needs more relaxation than a long one:
    // an equal position residual produces far greater relative extension.
    let short: Vec<_> = links
        .iter()
        .copied()
        .filter(|l| l.length > 0. && l.length < 4.)
        .collect();
    for _ in 0..steps {
        // Sewing initially separated panels at rest is an assembly operation.
        // Do not turn the initial position correction into launch velocity.
        let assemble = assembly_mask(rows, links);
        let origin = contact.and_then(|c| c.begin(rows));
        for p in rows.iter_mut().filter(|p| p[6] > 0.) {
            for j in 0..3 {
                let x = p[j];
                p[j] += (x - p[j + 3]) * p[7];
                p[j + 3] = x;
            }
            p[1] += 9810. * DT * DT;
        }
        for pass in 0..8 {
            for j in 0..links.len() {
                let l = links[if pass % 2 == 0 {
                    j
                } else {
                    links.len() - j - 1
                }];
                project_distance(rows, l);
            }
            // Finish both sweep directions with seams. Otherwise the reverse
            // sweep ends on elastic links, reopening the newly closed lips.
            for _ in 0..if short.is_empty() { 1 } else { 4 } {
                for &l in &short {
                    project_distance(rows, l);
                }
                if let Some(c) = contact {
                    c.relax_metric(rows)
                }
                for link in links.iter().filter(|link| link.length == 0.) {
                    let (a, b) = (rows[link.a], rows[link.b]);
                    let free = a[6] + b[6];
                    if free <= 0. {
                        continue;
                    }
                    for j in 0..3 {
                        let shift = (b[j] - a[j]) * link.k / free;
                        rows[link.a][j] += shift * a[6];
                        rows[link.b][j] -= shift * b[6];
                    }
                }
            }
            for p in rows.iter_mut().filter(|p| p[6] > 0.) {
                p[1] = p[1].min(870.);
                for pair in body.windows(2) {
                    let [[y, r], [z, s]] = [pair[0], pair[1]];
                    if p[1] < y || p[1] > z {
                        continue;
                    }
                    let limit = r + (s - r) * (p[1] - y) / (z - y) + 3.;
                    let dist = p[0].hypot(p[2]);
                    if dist < limit && dist > 1e-8 {
                        p[0] *= limit / dist;
                        p[2] *= limit / dist;
                    }
                    break;
                }
            }
            if let Some(c) = contact {
                c.project(rows, pass);
            }
        }
        if let (Some(c), Some(start)) = (contact, origin) {
            c.sweep(&start, rows);
        }
        if let Some(mask) = assemble {
            for (p, flag) in rows.iter_mut().zip(mask) {
                if !flag || p[6] <= 0. {
                    continue;
                }
                p.copy_within(0..3, 3);
                p[4] -= 9810. * DT * DT;
            }
        }
    }
}

// A moving panel on a different island must neither inhibit nor inherit
// startup damping. Rebuild connectivity from this frame's actual constraints.
fn assembly_mask(rows: &[[f64; 8]], links: &[Link]) -> Option<Vec<bool>> {
    let open = |l: &Link| {
        if l.length != 0. || l.k == 0. {
            return false;
        }
        let (a, b) = (rows[l.a], rows[l.b]);
        V(a[0] - b[0], a[1] - b[1], a[2] - b[2]).norm() > 2.
    };
    if !links.iter().any(open) {
        return None;
    }
    let mut groups = vec![Vec::new(); rows.len()];
    for l in links.iter().filter(|l| l.k > 0.) {
        groups[l.a].push(l.b);
        groups[l.b].push(l.a);
    }
    let mut mask = vec![false; rows.len()];
    let mut seen = mask.clone();
    for l in links.iter().filter(|l| open(l)) {
        if seen[l.a] {
            continue;
        }
        let mut island = vec![l.a];
        seen[l.a] = true;
        let mut i = 0;
        while i < island.len() {
            for &j in &groups[island[i]] {
                if !seen[j] {
                    seen[j] = true;
                    island.push(j);
                }
            }
            i += 1;
        }
        if island.iter().all(|&j| rows[j][..3] == rows[j][3..6]) {
            for j in island {
                mask[j] = true;
            }
        }
    }
    Some(mask)
}

#[test]
fn distant_sewing_keeps_other_panel_velocity() {
    let mut nodes = [
        [0., 0., 0., 0., 0., 0., 1., 1.],
        [40., 0., 0., 40., 0., 0., 1., 1.],
        [0., 0., 50., -5., 0., 50., 1., 1.],
    ];
    advance(
        &mut nodes,
        &[Link {
            a: 0,
            b: 1,
            length: 0.,
            k: 1.,
        }],
        &[],
        1,
    );
    assert_eq!(nodes[2][0], 5.);
    for n in &nodes[..2] {
        assert_eq!(n[0], 20.);
        assert_eq!(n[0], n[3]);
    }
}
