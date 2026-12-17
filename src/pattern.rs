use crate::N;
pub const W: f64 = 0.41; // half waist circumference
pub const ANGLE: f64 = 0.82;
pub const WAIST: f64 = 1.05;
pub const BAND: f64 = 0.04;
// Local coordinates on one cut piece. The solver uses these same coordinates.
pub fn pattern(u:f64, drop:f64)->[f64;2] {
    let a=(u-0.5)*ANGLE;
    let r=W/ANGLE+drop;
    [r*a.sin(),r*a.cos()-(W/ANGLE)*(ANGLE/2.).cos()]
}
pub fn outline(h:f64)->Vec<[f64;2]> {
    (0..=N/2).map(|i|pattern(i as f64*2./N as f64,0.))
        .chain((0..=N/2).rev().map(|i|pattern(i as f64*2./N as f64,h))).collect()
}
