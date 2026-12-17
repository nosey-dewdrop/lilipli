// An open trapezoid, attached only at its two upper corners.
use lilipli::cloth::{Link, V, drape};

fn main() {
    let (cols, rows) = (25, 17);
    let mut flat = vec![];
    let mut xyz = vec![];
    let mut links = vec![];
    let mut fixed = vec![];
    for j in 0..rows {
        let v = j as f64 / (rows - 1) as f64;
        for i in 0..cols {
            let u = i as f64 / (cols - 1) as f64;
            let x = (u - 0.5) * (0.22 + v * 0.14);
            let y = 0.29 * v;
            let a = xyz.len();
            flat.push((x, y));
            xyz.push(V(x, 1.35 - y * 0.86, 0.14 + y * 0.51));
            fixed.push(j == 0 && (i == 0 || i == cols - 1));
            for (di, dj, k) in [
                (1, 0, 1.),
                (0, 1, 1.),
                (1, 1, 0.5),
                (2, 0, 0.2),
                (0, 2, 0.2),
            ] {
                if i < di || j < dj {
                    continue;
                }
                let b = a - cols * dj - di;
                let (s, t) = flat[b];
                links.push(Link {
                    a,
                    b,
                    length: (x - s).hypot(y - t),
                    k,
                });
            }
        }
    }
    let strain = drape(&mut xyz, &links, &fixed, 180, 96, 0.97, |p| {
        p.2 = p.2.max(0.13)
    })
    .unwrap();
    eprintln!("bottom {:?}, strain {}", xyz.last(), strain);
    assert!(xyz.last().unwrap().1 < 1.09 && strain < 0.05);
    eprintln!("{} vertices, max strain {}", xyz.len(), strain);
    for V(x, y, z) in xyz {
        println!("v {x} {y} {z}");
    }
    for j in 1..rows {
        for i in 1..cols {
            let a = (j - 1) * cols + i;
            println!("f {a} {} {} {}", a + cols, a + cols + 1, a + 1);
        }
    }
}
