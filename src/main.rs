fn main() {
    let cm = std::env::args().nth(1).and_then(|s| s.parse().ok()).unwrap_or(0);
    match lilipli::skirt(cm) {
        Ok(document) => println!("{document}"),
        Err(message) => {
            eprintln!("{message}");
            std::process::exit(2);
        }
    }
}
