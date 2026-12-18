fn main() {
    if std::env::args().nth(1).as_deref() == Some("--step") {
        if let Err(msg) = step() {
            eprintln!("{msg}");
            std::process::exit(2);
        }
        return;
    }
    let mut args = std::env::args().skip(1);
    let length = args.next().and_then(|v| v.parse().ok()).unwrap_or(0);
    let body = args
        .next()
        .map(|v| v.parse().unwrap_or(u32::MAX))
        .unwrap_or(0);
    let fabric = args.next().unwrap_or_else(|| "soft".to_owned());
    let flare = args.next().map(|v| v.parse().unwrap_or(0)).unwrap_or(82);
    if args.next().is_some() {
        eprintln!("lilipli LENGTH_CM [BODY_CM [soft|firm [60|82|104]]]");
        std::process::exit(2);
    }
    match lilipli::draft(length, body, &fabric, flare) {
        Ok(document) => println!("{document}"),
        Err(message) => {
            eprintln!("{message}");
            std::process::exit(2);
        }
    }
}

fn step() -> Result<(), &'static str> {
    use lilipli::cloth::{Link, advance};
    use std::io::{Read, Write};
    let mut bytes = Vec::new();
    std::io::stdin()
        .take(6_000_000)
        .read_to_end(&mut bytes)
        .map_err(|_| "read")?;
    if bytes.len() % 8 != 0 {
        return Err("incomplete float");
    }
    let buf: Vec<_> = bytes
        .chunks_exact(8)
        .map(|a| f64::from_le_bytes(a.try_into().unwrap()))
        .collect();
    if buf.len() < 4 || buf.iter().any(|x| !x.is_finite() || x.abs() > 1e7) {
        return Err("invalid frame");
    }
    if buf[..4].iter().any(|x| *x < 0. || x.fract() != 0.) {
        return Err("invalid size");
    }
    let [n, m, h, t] = [
        buf[0] as usize,
        buf[1] as usize,
        buf[2] as usize,
        buf[3] as usize,
    ];
    if n > 12000
        || m > 90000
        || h > 65
        || !(1..=12).contains(&t)
        || buf.len() < 4 + 8 * n + 4 * m
        || (h < 65 && buf.len() != 4 + 8 * n + 4 * m + 2 * h)
    {
        return Err("size");
    }
    let mut rows: Vec<[f64; 8]> = buf[4..4 + n * 8]
        .chunks_exact(8)
        .map(|a| a.try_into().unwrap())
        .collect();
    if rows
        .iter()
        .any(|r| r[6] < 0. || !(0.0..=1.0).contains(&r[7]))
    {
        return Err("invalid particle");
    }
    let mut links = vec![];
    for l in buf[4 + n * 8..4 + n * 8 + 4 * m].chunks_exact(4) {
        let (a, b) = (l[0] as usize, l[1] as usize);
        if l[0] != a as f64
            || l[1] != b as f64
            || a >= n
            || b >= n
            || !(0.0..=1.0).contains(&l[3])
            || l[2] < 0.
        {
            return Err("link");
        }
        links.push(Link {
            a,
            b,
            length: l[2],
            k: l[3],
        });
    }
    let payload = &buf[4 + n * 8 + 4 * m..];
    if h == 65 {
        use lilipli::{
            cloth::{V, simulate},
            contact::Contacts,
        };
        if payload.len() < 4 || payload[..4].iter().any(|x| *x < 0. || x.fract() != 0.) {
            return Err("mesh header");
        }
        let (nv, nf, nc) = (
            payload[0] as usize,
            payload[1] as usize,
            payload[2] as usize,
        );
        if payload[3] > 2.
            || nv > 5000
            || nf > 10000
            || nc > 26000
            || payload.len() != 4 + 3 * (nv + nf + nc)
        {
            return Err("mesh size");
        }
        let verts: Vec<_> = payload[4..4 + 3 * nv]
            .chunks_exact(3)
            .map(|a| V(a[0], a[1], a[2]))
            .collect();
        let indices = |data: &[f64], cap: usize| -> Result<Vec<[usize; 3]>, &'static str> {
            if data
                .iter()
                .any(|x| *x < 0. || x.fract() != 0. || *x >= cap as f64)
            {
                return Err("face index");
            }
            Ok(data
                .chunks_exact(3)
                .map(|a| [a[0] as usize, a[1] as usize, a[2] as usize])
                .collect())
        };
        let body = indices(&payload[4 + 3 * nv..4 + 3 * (nv + nf)], nv)?;
        let cloth = indices(&payload[4 + 3 * (nv + nf)..], n)?;
        let contact = Contacts::new(&verts, &body, cloth, payload[3] as u8, &links);
        simulate(&mut rows, &links, &[], t, Some(&contact));
    } else {
        let body: Vec<[f64; 2]> = payload
            .chunks_exact(2)
            .map(|a| a.try_into().unwrap())
            .collect();
        advance(&mut rows, &links, &body, t);
    }
    if rows.iter().flatten().any(|x| !x.is_finite()) {
        return Err("divergence");
    }
    let result: Vec<u8> = rows
        .iter()
        .flatten()
        .flat_map(|x| x.to_le_bytes())
        .collect();
    std::io::stdout().write_all(&result).map_err(|_| "write")
}
