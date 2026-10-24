#[tokio::main(flavor = "current_thread")]
async fn main() -> Result<(), Box<dyn std::error::Error>> {
    let config = arti_client::TorClientConfig::default();
    let client = arti_client::TorClient::create_bootstrapped(config).await?;
    let _stream = client.connect(("www.torproject.org", 443)).await?;
    println!("arti-client 0.47.0: Tor bootstrap and connection passed");
    Ok(())
}
