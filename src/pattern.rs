use crate::N;
pub const W: f64 = 0.41; // half waist circumference

pub const WAIST: f64 = 1.05;
pub const BAND: f64 = 0.04;
// Local coordinates on one cut piece. The solver uses these same coordinates.
pub fn pattern(u: f64, drop: f64, w: f64, angle: f64) -> [f64; 2] {
    let a = (u - 0.5) * angle;
    let r = w / angle + drop;
    [r * a.sin(), r * a.cos() - (w / angle) * (angle / 2.).cos()]
}
pub fn outline(h: f64, w: f64, angle: f64) -> Vec<[f64; 2]> {
    (0..=N / 2)
        .map(|i| pattern(i as f64 * 2. / N as f64, 0., w, angle))
        .chain(
            (0..=N / 2)
                .rev()
                .map(|i| pattern(i as f64 * 2. / N as f64, h, w, angle)),
        )
        .collect()
}
