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
                log_info("startup", "Guardian desktop shell initialized.");
            }
            // Start minimized in background when launched with --minimized (Windows Startup).
            if std::env::args().any(|arg| arg == "--minimized") {
                if let Some(window) = app.get_webview_window("main") {
                    let _ = window.hide();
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
        ])
        .build(tauri::generate_context!())
        .expect("Failed to build Guardian AI Tauri application");

    app.run(handle_run_event);
}
