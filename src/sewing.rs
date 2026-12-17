// Seam identities and their measured lengths in material space.
// Indices in a skirt contour follow the waist arc, then the hem in reverse.
use crate::N;

type Point = [f64; 2];
fn length(p: &[Point]) -> f64 {
    p.windows(2).map(|w| (w[0][0]-w[1][0]).hypot(w[0][1]-w[1][1])).sum()
}

pub fn audit(piece:&[Point], belt:&[Point]) -> Result<String, &'static str> {
    let n=N/2;
    let waist=length(&piece[..=n]);
    let right=length(&piece[n..=n+1]);
    let left=length(&[piece[0],piece[2*n+1]]);
    let band_bottom=length(&belt[2..]);
    let band_right=length(&belt[1..3]);
    let band_left=length(&[belt[0],belt[3]]);
    let pairs=[
        ("front.right","back.left",right,left),
        ("front.left","back.right",left,right),
        ("band-front.bottom","front.waist",band_bottom,waist),
        ("band-back.bottom","back.waist",band_bottom,waist),
        ("band-front.right","band-back.left",band_right,band_left),
        ("band-front.left","band-back.right",band_left,band_right)
    ];
    let mut ids=Vec::new();
    let mut measurements=Vec::new();
    for (a,b,x,y) in pairs {
        // Equal-length seams only. 0.1 mm allowance for arc discretisation.
        if !x.is_finite() || !y.is_finite() || x<=0. || y<=0. || (x-y).abs()>0.0001 {
            return Err("unmatched seam");
        }
        ids.push(format!(r#"["{a}","{b}"]"#));
        measurements.push([x,y]);
    }
    let hem=2.*length(&piece[n+1..]);
    Ok(format!(r#""seams":[{}],"lengths_m":{measurements:?},"hem_m":{hem}"#,ids.join(",")))
}

#[cfg(test)]
mod tests {
    use super::*;
    use crate::pattern::*;
    #[test]
    fn rejects_displaced_side() {
        let belt=[[0.,0.],[W,0.],[W,BAND],[0.,BAND]];
        let mut p=outline(0.65);
        assert!(audit(&p,&belt).is_ok());
        p[N/2+1][1]+=0.01;
        assert!(audit(&p,&belt).is_err());
    }
}
