fn main() {
    let mut args = std::env::args().skip(1);
    let length = args.next().and_then(|v| v.parse().ok()).unwrap_or(0);
    let body = args.next().map(|v| v.parse().unwrap_or(u32::MAX)).unwrap_or(0);
    let fabric = args.next().unwrap_or_else(|| "soft".to_owned());
    if args.next().is_some() {
        eprintln!("lilipli LENGTH_CM [BODY_CM [soft|firm]]");
        std::process::exit(2);
    }
    match lilipli::garment(length, body, &fabric) {
        Ok(document) => println!("{document}"),
        Err(message) => {
            eprintln!("{message}");
            std::process::exit(2);
        }
    }
}
