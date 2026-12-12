use rand::rngs::OsRng;
use rand::RngCore;

/// Generate a cryptographically random 256-bit hex token for per-launch loopback IPC auth.
pub fn generate_launch_token() -> String {
    let mut bytes = [0u8; 32];
    OsRng.fill_bytes(&mut bytes);
    let mut out = String::with_capacity(64);
    for b in bytes {
        use std::fmt::Write;
        let _ = write!(&mut out, "{b:02x}");
    }
    out
}

/// Validate that a sidecar reported a valid non-zero ephemeral TCP port.
pub fn validate_loopback_port(port: u16) -> Result<u16, String> {
    if port == 0 {
        return Err("Sidecar reported invalid port 0.".to_string());
    }
    Ok(port)
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn launch_tokens_are_unique_and_64_hex_chars() {
        let a = generate_launch_token();
        let b = generate_launch_token();
        assert_eq!(a.len(), 64);
        assert_eq!(b.len(), 64);
        assert_ne!(a, b);
        assert!(a.chars().all(|c| c.is_ascii_hexdigit()));
    }

    #[test]
    fn loopback_port_rejects_zero() {
        assert!(validate_loopback_port(0).is_err());
        assert_eq!(validate_loopback_port(8765), Ok(8765));
    }
}
