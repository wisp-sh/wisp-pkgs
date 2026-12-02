#[tokio::main(flavor = "current_thread")]
async fn main() -> Result<(), Box<dyn std::error::Error>> {
    rustls::crypto::ring::default_provider()
        .install_default()
        .map_err(|_| "could not install the Rustls ring provider")?;
    #[cfg(target_os = "wasi")]
    let config = {
        let home =
            std::env::var_os("HOME").ok_or("Arti requires a preopened HOME directory on WASI")?;
        let root = std::path::PathBuf::from(home).join("arti-wasip3");
        arti_client::config::TorClientConfigBuilder::from_directories(
            root.join("state"),
            root.join("cache"),
        )
        .build()?
    };
    #[cfg(not(target_os = "wasi"))]
    let config = arti_client::TorClientConfig::default();
    let client = arti_client::TorClient::create_bootstrapped(config).await?;
    let _stream = client.connect(("www.torproject.org", 443)).await?;
    println!("arti-client 0.47.0: Tor bootstrap and connection passed");
    Ok(())
}
