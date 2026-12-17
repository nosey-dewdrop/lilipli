//! Seam matching in material space. Lengths and offsets are in metres.
//! Both edge chains are ordered in their own panel's contour direction.

#[derive(Debug, Clone, Copy)]
pub struct MatchRule {
    /// Target length of A is ratio times B plus ease.
    pub ratio: f64,
    pub ease_m: f64,
    pub reverse_b: bool,
}

#[derive(Debug)]
pub struct Fit {
    pub lengths_m: [f64; 2],
    pub target_m: f64,
    pub residual_m: f64,
}

fn total(edges: &[f64]) -> Result<f64, &'static str> {
    let n: f64 = edges.iter().sum();
    if edges.is_empty() || !n.is_finite() || edges.iter().any(|&v| v <= 0.) {
        return Err("invalid edge chain");
    }
    Ok(n)
}

impl MatchRule {
    pub fn measure(self, a: &[f64], b: &[f64]) -> Result<Fit, &'static str> {
        let lengths_m = [total(a)?, total(b)?];
        let target_m = self.ratio * lengths_m[1] + self.ease_m;
        if self.ratio <= 0. || !target_m.is_finite() || target_m <= 0. {
            return Err("invalid seam target");
        }
        Ok(Fit { lengths_m, target_m, residual_m: lengths_m[0] - target_m })
    }

    /// Convert a notch fraction on A to paired arc distances.
    /// On eased chains with corresponding segments, preserve the local fraction.
    pub fn notch(self, a: &[f64], b: &[f64], f: f64) -> Result<[f64; 2], &'static str> {
        if !(f > 0. && f < 1.) {
            return Err("notch must be inside seam");
        }
        let [la, lb] = self.measure(a, b)?.lengths_m;
        let x = f * la;
        let mut y = f * lb;
        if self.ease_m != 0. && a.len() == b.len() {
            let mut start = 0.;
            y = 0.;
            for (i, &length) in a.iter().enumerate() {
                let j = if self.reverse_b { b.len() - 1 - i } else { i };
                let part = ((x - start) / length).clamp(0., 1.);
                y += part * b[j];
                start += length;
            }
        }
        Ok([x, if self.reverse_b { lb - y } else { y }])
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    const RULE: MatchRule = MatchRule { ratio: 1., ease_m: 0., reverse_b: true };

    #[test]
    fn gathered_edges_with_ease() {
        let rule = MatchRule { ratio: 1.5, ease_m: 0.01, ..RULE };
        let fit = rule.measure(&[0.2, 0.11], &[0.2]).unwrap();
        assert!(fit.residual_m.abs() < 1e-12);
        assert!(rule.measure(&[0.3], &[0.2]).unwrap().residual_m < -0.009);
    }

    #[test]
    fn eased_reverse_uses_matching_segment() {
        let rule = MatchRule { ease_m: 0.02, ..RULE };
        // Halfway into A's first segment corresponds to halfway into B's last.
        let [x, y] = rule.notch(&[0.1, 0.1], &[0.11, 0.07], 0.25).unwrap();
        assert!((x - 0.05).abs() < 1e-12 && (y - 0.145).abs() < 1e-12);
        assert_eq!(RULE.notch(&[1.], &[1.], 0.25).unwrap(), [0.25, 0.75]);
    }

    #[test]
    fn rejects_invalid_chains_and_notches() {
        assert!(RULE.measure(&[], &[1.]).is_err());
        assert!(RULE.measure(&[f64::NAN], &[1.]).is_err());
        assert!(RULE.measure(&[1.], &[0.]).is_err());
        assert!(RULE.notch(&[1.], &[1.], 1.).is_err());
    }
}
