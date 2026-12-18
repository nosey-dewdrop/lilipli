// Lilipli: two annular sectors joined at the sides and a fixed two-piece belt.
// Units are metres. Positive Y is up, the front of the form faces positive Z.
mod bridge;
pub mod cloth;
pub mod contact;
mod form;
pub mod frame;
pub mod matching;
mod pattern;
mod physics;
mod sewing;
use form::*;
use pattern::*;
use physics::*;

const N: usize = 96;
/// Generate the full editable skirt snapshot for a length measured below the belt.
/// No working-directory assumptions, assets, global state or network.
pub fn skirt(cm: u32) -> Result<String, &'static str> {
    garment(cm, 0, "soft")
}

/// Body waist in cm. Zero preserves the original reference form.
/// The graded pattern includes 40 mm of positive ease at the waistband.
pub fn garment(cm: u32, body: u32, fabric: &str) -> Result<String, &'static str> {
    draft(cm, body, fabric, 82)
}

/// Sector angle per panel in hundredths of a radian. 82 preserves v1 assets.
pub fn draft(cm: u32, body: u32, fabric: &str, flare: u32) -> Result<String, &'static str> {
    if !matches!(flare, 60 | 82 | 104) {
        return Err("invalid skirt flare.");
    }
    let angle = flare as f64 / 100.;
    if body != 0 && !(68..=90).contains(&body) {
        return Err("waist must be 68–90 cm.");
    }
    if !matches!(fabric, "soft" | "firm") {
        return Err("unknown fabric");
    }
    let profile = grade(body);
    let w = if body == 0 {
        W
    } else {
        (body + 4) as f64 / 200.
    };
    if !(40..=75).contains(&cm) {
        return Err("length below waistband must be a whole number from 40 to 75 cm.");
    }
    let h = cm as f64 / 100.;
    let piece = outline(h, w, angle);
    let belt = [[0., 0.], [w, 0.], [w, BAND], [0., BAND]];
    let seams = sewing::audit(&piece, &belt)?;
    let (verts, rows, strain) = solve(h, w, &profile, fabric == "firm", angle)?;
    let points: Vec<_> = verts.iter().map(|v| v.array()).collect();
    let tris = faces(rows);
    let half = N / 2;
    let waist = 2. * w;
    let dt = physics::DT;
    let hem_y = verts[rows * N..].iter().map(|v| v.1).sum::<f64>() / N as f64;
    let form = lathe(&profile);
    let stand = lathe(&[
        (0., 0.15, 0.15),
        (0.018, 0.15, 0.15),
        (0.035, 0.09, 0.09),
        (0.045, 0.016, 0.016),
        (0.73, 0.016, 0.016),
        (0.735, 0.158, 0.113),
    ]);
    let cap = lathe(&[
        (1.565, 0.056, 0.056),
        (1.58, 0.056, 0.056),
        (1.584, 0.022, 0.022),
        (1.61, 0.022, 0.022),
        (1.612, 0.001, 0.001),
    ]);
    // Sew the lower belt ring to the very same pinned vertices.
    let mut band_points: Vec<_> = points[..N]
        .iter()
        .map(|p| [p[0], p[1] + BAND, p[2]])
        .collect();
    band_points.extend_from_slice(&points[..N]);
    let band = format!(r#"{{"vertices":{band_points:?},"faces":{:?}}}"#, faces(1));
    let local: Vec<_> = (0..=rows)
        .flat_map(|j| {
            (0..=N / 2).map(move |i| {
                pattern(
                    i as f64 * 2. / N as f64,
                    h * j as f64 / rows as f64,
                    w,
                    angle,
                )
            })
        })
        .collect();
    Ok(format!(
        r#"{{
      "schema":1,"cm":{cm},"unit":"m","spec":{{"body_cm":{body},"fabric":"{fabric}","length_cm":{cm},"waist_m":{waist},"sector_rad":{angle}}},
      "template":{{"panels":[
        {{"id":"band-front","points":{belt:?}}},{{"id":"band-back","points":{belt:?}}},
        {{"id":"front","points":{piece:?}}},{{"id":"back","points":{piece:?}}}],
        {seams}}},
      "cloth":{{"vertices":{points:?},"faces":{tris:?},"columns":{N},"rows":{rows},
        "local_m":{local:?},"panels":{{"front":[0,{half}],"back":[{half},{N}]}}}},
      "avatar":{form},"stand":{stand},"cap":{cap},"band":{band},
      "simulation":{{"steps":{STEPS},"dt":{dt},"backend":"lilipli-pbd","meanHemY":{hem_y},"maxStrain":{strain}}}
    }}"#
    ))
}
#[cfg(test)]
mod tests {
    use super::*;
    #[test]
    fn radial_length() {
        for n in 40..=75 {
            let h = n as f64 / 100.;
            for u in [0., 0.5, 1.] {
                let (a, b) = (pattern(u, 0., W, 0.82), pattern(u, h, W, 0.82));
                assert!(((a[0] - b[0]).hypot(a[1] - b[1]) - h).abs() < 1e-12);
            }
        }
    }
    #[test]
    fn closed_sides() {
        assert_eq!(idx(2, N), idx(2, 0));
        assert_eq!(faces(1).len(), 2 * N);
    }
}
