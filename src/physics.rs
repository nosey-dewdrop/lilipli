use crate::{N,pattern::{WAIST,pattern},form::collide};
use std::f64::consts::PI;
use std::ops::{Add, Sub, Mul};
pub const DT: f64 = 1. / 240.;
pub const STEPS: usize = 180;
#[derive(Copy,Clone,Debug,Default)]
pub struct V(pub f64,pub f64,pub f64);
impl Add for V { type Output=V; fn add(self,b:V)->V{ V(self.0+b.0,self.1+b.1,self.2+b.2) } }
impl Sub for V { type Output=V; fn sub(self,b:V)->V{ V(self.0-b.0,self.1-b.1,self.2-b.2) } }
impl Mul<f64> for V { type Output=V; fn mul(self,b:f64)->V{ V(self.0*b,self.1*b,self.2*b) } }
impl V {
    fn norm(self)->f64 { (self.0*self.0+self.1*self.1+self.2*self.2).sqrt() }
    pub fn array(self)->[f64;3] { [self.0,self.1,self.2] }
}

pub fn idx(row:usize,col:usize)->usize { row*N+col%N }
pub fn faces(rows:usize)->Vec<[usize;3]> {
    let mut out=Vec::new();
    for j in 0..rows {
        for i in 0..N {
            let (a,b,c,d)=(idx(j,i),idx(j,i+1),idx(j+1,i),idx(j+1,i+1));
            out.extend([[a,c,b],[b,c,d]]);
        }
    }
    out
}
struct Link { a:usize,b:usize,length:f64,k:f64 }
impl Link {
    fn relax(&self,v:&mut [V]) {
        let (a,b)=(self.a,self.b);
        let delta=v[b]-v[a];
        let d=delta.norm();
        if d<1e-12 {return;}
        let free=(a>=N) as u8+(b>=N) as u8;
        if free==0 {return;}
        let move_by=delta*(self.k*(1.-self.length/d)/free as f64);
        if a>=N {v[a]=v[a]+move_by;}
        if b>=N {v[b]=v[b]-move_by;}
    }
}

pub fn solve(h:f64,w:f64,profile:&[(f64,f64,f64)],stiff:bool)->(Vec<V>,usize,f64) {
    let (shear, bend, damp) = if stiff {(0.83,0.68,0.954)} else {(0.38,0.13,0.978)};
    let scale = w/0.41;
    let rows=(h/0.022).ceil() as usize;
    let mut v=vec![];
    let mut links=vec![];
    let du=2./N as f64;
    let step=h/rows as f64;
    for j in 0..=rows {
        let drop=j as f64*step;
        for i in 0..N {
            let a=idx(j,i);
            let a0=i as f64*du*PI-PI/2.;
            let theta=a0-0.057*(2.*a0).sin();
            let wave=0.036*(10.*theta+drop).cos()+0.009*(7.*theta).sin();
            let flare=drop*0.19+wave*(drop/h).sqrt();
            v.push(V((0.145*scale+flare)*theta.sin(),WAIST-drop*0.96,(0.115*scale+flare)*theta.cos()));
            // The two side stitches are welded by sharing column 0 and N/2.
            // Horizontal, warp, shear and weak second-neighbour constraints.
            for (di,dj,k) in [(1,0,0.94),(0,1,1.),(1,1,shear),(-1,1,shear),(2,0,bend),(0,2,bend-0.01)] {
                if j+dj>rows {continue;}
                let b=idx(j+dj,(i as i32+N as i32+di) as usize);
                let x=pattern(0.,drop,w);
                let y=pattern(di as f64*du,drop+dj as f64*step,w);
                links.push(Link{a,b,length:(x[0]-y[0]).hypot(x[1]-y[1]),k});
            }
        }
    }
    let mut prev=v.clone();
    for _ in 0..STEPS {
        for i in N..v.len() {
            let now=v[i];
            v[i]=now+(now-prev[i])*damp+V(0.,-9.81*DT*DT,0.);
            prev[i]=now;
        }
        for pass in 0..16 {
            if pass%2==0 { for l in &links {l.relax(&mut v);} }
            else { for l in links.iter().rev() {l.relax(&mut v);} }
            for p in &mut v[N..] {collide(p,profile);}
        }
    }
    let err=links.iter().filter(|l|l.k>0.9)
        .map(|l|((v[l.a]-v[l.b]).norm()/l.length-1.).abs()).fold(0.,f64::max);
    (v,rows,err)
}
