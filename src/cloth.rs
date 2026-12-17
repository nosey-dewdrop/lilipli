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

/// A distance constraint. length is the rest length in metres.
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
