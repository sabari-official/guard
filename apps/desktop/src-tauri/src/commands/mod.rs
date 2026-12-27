use std::sync::atomic::Ordering;

use tauri::State;

use crate::events::BackendConnectionEvent;
use crate::lifecycle::TrayPreferences;
use crate::platform::set_autostart_enabled;
use crate::sidecar::{SidecarManager, SidecarStatus};

#[tauri::command]
pub fn get_backend_connection(
    manager: State<'_, SidecarManager>,
) -> Result<BackendConnectionEvent, String> {
    manager.connection()
}

#[tauri::command]
pub fn get_sidecar_status(manager: State<'_, SidecarManager>) -> SidecarStatus {
    manager.status()
}

#[tauri::command]
pub fn restart_backend_sidecar(
    manager: State<'_, SidecarManager>,
) -> Result<BackendConnectionEvent, String> {
    manager.restart()
}

#[tauri::command]
pub fn set_minimize_to_tray(enabled: bool, prefs: State<'_, TrayPreferences>) {
    prefs.minimize_to_tray.store(enabled, Ordering::Relaxed);
}

#[tauri::command]
pub fn set_windows_autostart(enabled: bool) -> Result<(), String> {
    set_autostart_enabled(enabled)
}

#[tauri::command]
pub async fn pick_project_folder() -> Result<Option<String>, String> {
    tauri::async_runtime::spawn_blocking(|| {
        Ok(rfd::FileDialog::new()
            .set_title("Select Local Project Folder for Guard")
            .pick_folder()
            .map(|p| p.to_string_lossy().into_owned()))
    })
    .await
    .map_err(|err| format!("Folder dialog worker failed: {err}"))?
}
