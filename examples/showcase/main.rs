use std::fs;

fn main() -> Result<(), Box<dyn std::error::Error>> {
    let mut qr = qr::world::Client::new()?;
    let mut zstd = zstd::world::Client::new()?;
    let expected = fs::read("example.svg")?;
    let frame = fs::read("node.zst")?;
    let decoded = zstd.decompress(frame, expected.len().try_into()?)?;
    assert_eq!(decoded, expected);
    let svg = qr.generate_svg(
        "https://www.nayuki.io/page/qr-code-generator-library".into(),
        qr::world::Ecc::Medium,
        4,
    )?;
    assert_eq!(svg.as_bytes(), expected);
    fs::write("rust.svg", svg)?;
    fs::write("rust.zst", zstd.compress(expected, 3)?)?;
    println!("Node frame decoded by Rust; QR SVGs match");
    Ok(())
}
