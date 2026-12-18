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
    use std::io::{Read, Write};
    let mut bytes = Vec::new();
    std::io::stdin()
        .take(lilipli::frame::MAX_BYTES as u64 + 1)
        .read_to_end(&mut bytes)
        .map_err(|_| "read")?;
    let result = lilipli::frame::solve(&bytes)?;
    std::io::stdout().write_all(&result).map_err(|_| "write")
}
