pub use crate::cloth::{DT, STEPS, V};
use crate::cloth::{Link, drape};
use crate::{
    N,
    form::collide,
    pattern::{WAIST, pattern},
};
use std::f64::consts::PI;
pub fn idx(row: usize, col: usize) -> usize {
    row * N + col % N
}
pub fn faces(rows: usize) -> Vec<[usize; 3]> {
    let mut out = Vec::new();
    for j in 0..rows {
        for i in 0..N {
            let (a, b, c, d) = (idx(j, i), idx(j, i + 1), idx(j + 1, i), idx(j + 1, i + 1));
            out.extend([[a, c, b], [b, c, d]]);
        }
    }
    out
}
pub fn solve(
    h: f64,
    w: f64,
    profile: &[(f64, f64, f64)],
    stiff: bool,
    angle: f64,
) -> Result<(Vec<V>, usize, f64), &'static str> {
    let (shear, bend, damp) = if stiff {
        (0.83, 0.68, 0.954)
    } else {
        (0.38, 0.13, 0.978)
    };
    let scale = w / 0.41;
    let rows = (h / 0.022).ceil() as usize;
    let mut v = vec![];
    let mut links = vec![];
    let du = 2. / N as f64;
    let step = h / rows as f64;
    for j in 0..=rows {
        let drop = j as f64 * step;
        for i in 0..N {
            let a = idx(j, i);
            let a0 = i as f64 * du * PI - PI / 2.;
            let theta = a0 - 0.057 * (2. * a0).sin();
            let wave = 0.036 * (10. * theta + drop).cos() + 0.009 * (7. * theta).sin();
            let flare = drop * 0.19 + wave * (drop / h).sqrt();
            v.push(V(
                (0.145 * scale + flare) * theta.sin(),
                WAIST - drop * 0.96,
                (0.115 * scale + flare) * theta.cos(),
            ));
            // The two side stitches are welded by sharing column 0 and N/2.
            // Horizontal, warp, shear and weak second-neighbour constraints.
            for (di, dj, k) in [
                (1, 0, 0.94),
                (0, 1, 1.),
                (1, 1, shear),
                (-1, 1, shear),
                (2, 0, bend),
                (0, 2, bend - 0.01),
            ] {
                if j + dj > rows {
                    continue;
                }
                let b = idx(j + dj, (i as i32 + N as i32 + di) as usize);
                let x = pattern(0., drop, w, angle);
                let y = pattern(di as f64 * du, drop + dj as f64 * step, w, angle);
                links.push(Link {
                    a,
                    b,
                    length: (x[0] - y[0]).hypot(x[1] - y[1]),
                    k,
                });
            }
        }
    }
    let fixed: Vec<_> = (0..v.len()).map(|i| i < N).collect();
    let err = drape(&mut v, &links, &fixed, STEPS, 16, damp, |p| {
        collide(p, profile)
    })?;
    Ok((v, rows, err))
}
