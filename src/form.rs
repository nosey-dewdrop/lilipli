use crate::{N,physics::{V,faces}};
use std::f64::consts::PI;
pub const FORM: &[(f64,f64,f64)] = &[
    (0.735,0.158,0.113),(0.745,0.166,0.117),(0.81,0.175,0.122),
    (0.87,0.174,0.123),(0.94,0.161,0.116),(1.00,0.140,0.103),
    (1.05,0.127,0.096),(1.09,0.126,0.095),(1.14,0.136,0.103),
    (1.20,0.150,0.111),(1.26,0.160,0.125),(1.30,0.161,0.128),
    (1.35,0.159,0.113),(1.395,0.171,0.094),(1.415,0.185,0.083),
    (1.446,0.176,0.080),(1.473,0.107,0.071),(1.49,0.061,0.059),
    (1.51,0.054,0.054),(1.565,0.054,0.054)
];

pub fn ring(y:f64,x:f64,z:f64)->Vec<[f64;3]> {
    (0..N).map(|i| {
        let t=2.*PI*i as f64/N as f64-PI/2.;
        [x*t.sin(),y,z*t.cos()]
    }).collect()
}
pub fn lathe(profile:&[(f64,f64,f64)])->String {
    let verts:Vec<_>=profile.iter().rev().flat_map(|&(y,x,z)|ring(y,x,z)).collect();
    format!(r#"{{"vertices":{verts:?},"faces":{:?}}}"#,faces(profile.len()-1))
}
pub fn collide(p:&mut V,profile:&[(f64,f64,f64)]) {
    for pair in profile.windows(2) {
        let (y,x,z)=pair[0];
        let (yy,xx,zz)=pair[1];
        if p.1<y || p.1>yy { continue; }
        let t=(p.1-y)/(yy-y);
        let a=x+t*(xx-x)+0.004;
        let b=z+t*(zz-z)+0.004;
        let d=(p.0/a).hypot(p.2/b);
        if d<1. && d>1e-10 {p.0/=d; p.2/=d;}
        break;
    }
}

// Grade the waist cross-section at 1.05 m, tapering the adjustment toward
// the bust and hips. This is a geometric dress form, not a population model.
pub fn grade(cm: u32) -> Vec<(f64, f64, f64)> {
    if cm == 0 { return FORM.to_vec(); }
    let ring0 = ring(1.05, 0.127, 0.096);
    let perimeter:f64 = (0..N).map(|i| {
        let (p,q) = (ring0[i],ring0[(i+1)%N]);
        (p[0]-q[0]).hypot(p[2]-q[2])
    }).sum();
    let ratio = cm as f64 / 100. / perimeter;
    FORM.iter().map(|&(y,x,z)| {
        let blend = (1. - ((y-1.07).abs()-0.02).max(0.)/0.18).max(0.);
        let scale = 1. + (ratio-1.)*blend;
        (y, x*scale, z*scale)
    }).collect()
}
