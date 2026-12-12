pub fn unsupported_autostart(_enabled: bool) -> Result<(), String> {
    Err("Autostart registry integration is currently implemented for Windows only.".to_string())
}
