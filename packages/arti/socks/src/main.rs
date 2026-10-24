use tor_socksproto::{Handshake, SocksAddr, SocksAuth, SocksClientHandshake, SocksCmd, SocksProxyHandshake, SocksRequest, SocksStatus, SocksVersion};

#[allow(deprecated)]
fn roundtrip(version: SocksVersion, address: &str, port: u16, auth: SocksAuth) {
    let addr = SocksAddr::Hostname(address.to_owned().try_into().unwrap());
    let expected = SocksRequest::new(version, SocksCmd::CONNECT, addr, port, auth).unwrap();
    let mut client = SocksClientHandshake::new(expected.clone());
    let mut proxy = SocksProxyHandshake::new();
    let mut response = vec![];
    for _ in 0..10 {
        let action = client.handshake(&response).unwrap().unwrap();
        assert_eq!(action.drain, response.len());
        if action.finished {
            assert_eq!(client.into_reply().unwrap().status(), SocksStatus::SUCCEEDED);
            return;
        }
        let action = proxy.handshake(&action.reply).unwrap().unwrap();
        response = if action.finished {
            let received = proxy.clone().into_request().unwrap();
            assert_eq!(received.version(), expected.version());
            assert_eq!(received.addr(), expected.addr());
            assert_eq!(received.port(), port);
            assert_eq!(received.auth(), expected.auth());
            received.reply(SocksStatus::SUCCEEDED, None).unwrap()
        } else { action.reply };
    }
    panic!("handshake did not finish");
}

#[allow(deprecated)]
fn parse_hex_request(input: &str) -> Result<String, String> {
    if input.len() % 2 != 0 || !input.bytes().all(|b| b.is_ascii_hexdigit()) {
        return Err("input must contain complete hexadecimal bytes".to_owned());
    }
    let bytes: Vec<u8> = input.as_bytes().chunks_exact(2)
        .map(|pair| u8::from_str_radix(std::str::from_utf8(pair).unwrap(), 16).unwrap())
        .collect();
    let mut remaining = bytes.as_slice();
    let mut proxy = SocksProxyHandshake::new();
    for _ in 0..8 {
        let action = proxy.handshake(remaining)
            .map_err(|_| "truncated SOCKS handshake".to_owned())?
            .map_err(|error| error.to_string())?;
        if action.drain > remaining.len() {
            return Err("invalid parser byte count".to_owned());
        }
        remaining = &remaining[action.drain..];
        if action.finished {
            let request = proxy.into_request().ok_or("SOCKS handshake rejected")?;
            return Ok(format!("host={} port={} version={} command={:?} trailing-bytes={}",
                request.addr(), request.port(), request.version(), request.command(), remaining.len()));
        }
        if action.drain == 0 {
            return Err("SOCKS handshake made no progress".to_owned());
        }
    }
    Err("SOCKS handshake did not finish".to_owned())
}

fn main() {
    let arguments: Vec<String> = std::env::args().skip(1).collect();
    if !arguments.is_empty() {
        if arguments.len() != 2 || arguments[0] != "--parse" {
            eprintln!("usage: arti-socksproto.wasm [--parse HEX]");
            std::process::exit(2);
        }
        match parse_hex_request(&arguments[1]) {
            Ok(request) => println!("{request}"),
            Err(error) => { eprintln!("{error}"); std::process::exit(1); }
        }
        return;
    }
    roundtrip(SocksVersion::V5, "www.torproject.org", 443, SocksAuth::NoAuth);
    roundtrip(SocksVersion::V4, "example.onion", 80, SocksAuth::Socks4(b"user".to_vec()));
    roundtrip(SocksVersion::V4, "example.onion", 80, SocksAuth::NoAuth);
    roundtrip(SocksVersion::V5, "example.onion", 443, SocksAuth::Username(vec![b'u'], vec![b'p']));
    let mut proxy = SocksProxyHandshake::new();
    #[allow(deprecated)]
    { assert!(proxy.handshake(&[5]).is_err()); }
    println!("arti tor-socksproto 0.47.0: SOCKS5, SOCKS4a, authenticated SOCKS5, truncated input passed");
}
