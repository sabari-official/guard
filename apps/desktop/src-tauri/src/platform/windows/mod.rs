use winreg::enums::HKEY_CURRENT_USER;
use winreg::RegKey;

const RUN_SUBKEY: &str = r"Software\Microsoft\Windows\CurrentVersion\Run";
const VALUE_NAME: &str = "GuardianAI";

/// Add or remove the current-user Windows Startup Run entry for Guardian AI.
pub fn set_windows_run_entry(enabled: bool) -> Result<(), String> {
    let hkcu = RegKey::predef(HKEY_CURRENT_USER);
    let (key, _) = hkcu
        .create_subkey(RUN_SUBKEY)
        .map_err(|e| format!("Failed to open HKCU Run key: {e}"))?;

    if enabled {
        let exe_path = std::env::current_exe()
            .map_err(|e| format!("Failed to locate desktop executable path: {e}"))?;
        let quoted = format!("\"{}\" --minimized", exe_path.display());
        key.set_value(VALUE_NAME, &quoted)
            .map_err(|e| format!("Failed to write startup registry value: {e}"))?;
    } else {
        match key.delete_value(VALUE_NAME) {
            Ok(()) => {}
            Err(err) if err.kind() == std::io::ErrorKind::NotFound => {}
            Err(err) => return Err(format!("Failed to delete startup registry value: {err}")),
        }
    }
    Ok(())
}
