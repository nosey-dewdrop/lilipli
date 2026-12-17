// The contour follows the waist arc, then returns along the hem.
use crate::{N, matching::MatchRule};

type Point = [f64; 2];

fn lengths(p: &[Point]) -> Vec<f64> {
    p.windows(2).map(|w| (w[0][0]-w[1][0]).hypot(w[0][1]-w[1][1])).collect()
}

fn point_at(path: &[Point], mut offset: f64) -> Result<Point, &'static str> {
    for pair in path.windows(2) {
        let [a,b] = [pair[0],pair[1]];
        let len = (b[0]-a[0]).hypot(b[1]-a[1]);
        if offset <= len {
            let t = offset / len;
            return Ok([a[0]+t*(b[0]-a[0]), a[1]+t*(b[1]-a[1])]);
        }
        offset -= len;
    }
    Err("notch outside contour")
}

pub fn audit(piece: &[Point], belt: &[Point]) -> Result<String, &'static str> {
    let n = N/2;
    let waist = &piece[..=n];
    let right = &piece[n..=n+1];
    let left = &[piece[2*n+1],piece[0]][..];
    let band_bottom = &belt[2..];
    let band_right = &belt[1..3];
    let band_left = &[belt[3],belt[0]][..];
    // Side marks are one third of the length below the belt. The left edge
    // starts at the hem, so the distance on that contour is two thirds.
    let pairs = [
        ("front.right","back.left",right,left,Some(1./3.)),
        ("front.left","back.right",left,right,Some(2./3.)),
        ("band-front.bottom","front.waist",band_bottom,waist,Some(0.5)),
        ("band-back.bottom","back.waist",band_bottom,waist,Some(0.5)),
        ("band-front.right","band-back.left",band_right,band_left,None),
        ("band-front.left","band-back.right",band_left,band_right,None)
    ];
    let rule = MatchRule { ratio: 1., ease_m: 0., reverse_b: true };
    let mut ids = Vec::new();
    let mut measurements = Vec::new();
    let mut marks = Vec::new();
    for (a,b,path_a,path_b,mark) in pairs {
        let (x,y) = (lengths(path_a),lengths(path_b));
        let fit = rule.measure(&x,&y)?;
        if fit.residual_m.abs() > 0.0001 {
            return Err("unmatched seam");
        }
        ids.push(format!(r#"["{a}","{b}"]"#));
        measurements.push(fit.lengths_m);
        if let Some(f) = mark {
            let [u,v] = rule.notch(&x,&y,f)?;
            for (edge,path,offset) in [(a,path_a,u),(b,path_b,v)] {
                let xy = point_at(path,offset)?;
                marks.push(format!(r#"{{"edge":"{edge}","offset_m":{offset},"point_m":{xy:?}}}"#));
            }
        }
    }
    let hem = 2.*lengths(&piece[n+1..]).iter().sum::<f64>();
    Ok(format!(r#""seams":[{}],"lengths_m":{measurements:?},"hem_m":{hem},"notches":[{}]"#,
        ids.join(","),marks.join(",")))
}
#[cfg(test)]
mod tests {
    use super::*;
    use crate::pattern::*;
    #[test]
    fn rejects_displaced_side() {
        let belt=[[0.,0.],[W,0.],[W,BAND],[0.,BAND]];
        let mut p=outline(0.65,W,0.82);
        assert!(audit(&p,&belt).is_ok());
        p[N/2+1][1]+=0.01;
        assert!(audit(&p,&belt).is_err());
    }
}
