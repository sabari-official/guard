pub mod common;
#[cfg(windows)]
pub mod windows;

pub fn set_autostart_enabled(enabled: bool) -> Result<(), String> {
    #[cfg(windows)]
    {
        windows::set_windows_run_entry(enabled)
    }
    #[cfg(not(windows))]
    {
        common::unsupported_autostart(enabled)
    }
}
