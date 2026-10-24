use std::{fs, path::PathBuf};
use zstd::{CallError, world::Client};

fn main() -> Result<(), Box<dyn std::error::Error>> {
    let directory = PathBuf::from(std::env::args().nth(1).expect("interop directory"));
    let mut client = Client::new()?;
    let original = fs::read(directory.join("all-bytes.bin"))?;
    let host_frame = fs::read(directory.join("all-bytes-known.zst"))?;
    assert_eq!(client.decompress(host_frame, original.len().try_into()?)?, original);
    for level in [-5, 0, 3, 19] {
        let frame = client.compress(original.clone(), level)?;
        assert_eq!(client.decompress(frame, original.len().try_into()?)?, original);
    }
    let empty_frame = client.compress(Vec::new(), 3)?;
    assert!(client.decompress(empty_frame, 0)?.is_empty());
    assert!(matches!(client.compress(original.clone(), 20), Err(CallError::Guest(_))));
    assert!(matches!(client.decompress(vec![0, 1, 2], 100), Err(CallError::Guest(_))));
    for _ in 0..40 {
        let frame = client.compress(original.clone(), 3)?;
        assert_eq!(client.decompress(frame, original.len().try_into()?)?, original);
    }
    fs::write(directory.join("rust-encoded.zst"), client.compress(original, 3)?)?;
    println!("Rust consumer passed: binary/empty buffers, levels, typed errors, recovery, native frame interoperability");
    Ok(())
}
