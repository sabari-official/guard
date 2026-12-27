pub mod commands;
pub mod events;
pub mod lifecycle;
pub mod logging;
pub mod permissions;
pub mod platform;
pub mod security;
pub mod sidecar;

use tauri::Manager;

use crate::lifecycle::{handle_run_event, handle_window_event, setup_tray, TrayPreferences};
use crate::logging::{log_error, log_info};
use crate::sidecar::{discover_workspace_root, SidecarManager};

#[cfg_attr(mobile, tauri::mobile_entry_point)]
pub fn run() {
    let workspace_root = discover_workspace_root();
    let sidecar_manager = SidecarManager::new(workspace_root);

    let app = tauri::Builder::default()
        .manage(sidecar_manager)
        .manage(TrayPreferences::default())
        .setup(|app| {
            setup_tray(app)?;
            let manager = app.state::<SidecarManager>();
            if let Err(err) = manager.start() {
                log_error("startup", &format!("Sidecar startup failed: {err}"));
            } else {
                log_info("startup", "Guard desktop shell initialized.");
            }
            // Launch minimized when invoked at login with --minimized; otherwise enforce maximized workspace.
            if let Some(window) = app.get_webview_window("main") {
                if std::env::args().any(|arg| arg == "--minimized") {
                    let _ = window.hide();
                } else {
                    let _ = window.maximize();
                }
            }
            Ok(())
        })
        .on_window_event(handle_window_event)
        .invoke_handler(tauri::generate_handler![
            commands::get_backend_connection,
            commands::get_sidecar_status,
            commands::restart_backend_sidecar,
            commands::set_minimize_to_tray,
            commands::set_windows_autostart,
            commands::pick_project_folder,
        ])
        .build(tauri::generate_context!())
        .expect("Failed to build Guard Tauri application");

    app.run(handle_run_event);
}
