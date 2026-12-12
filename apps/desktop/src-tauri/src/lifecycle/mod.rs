use std::sync::atomic::{AtomicBool, Ordering};

use tauri::menu::{Menu, MenuItem};
use tauri::tray::{MouseButton, MouseButtonState, TrayIconBuilder, TrayIconEvent};
use tauri::{AppHandle, Manager, RunEvent, WindowEvent};

use crate::logging::{log_error, log_info};
use crate::sidecar::SidecarManager;

pub struct TrayPreferences {
    pub minimize_to_tray: AtomicBool,
}

impl Default for TrayPreferences {
    fn default() -> Self {
        Self {
            minimize_to_tray: AtomicBool::new(true),
        }
    }
}

pub fn setup_tray(app: &tauri::App) -> tauri::Result<()> {
    let show_item = MenuItem::with_id(app, "show", "Open Guardian AI", true, None::<&str>)?;
    let restart_item = MenuItem::with_id(app, "restart_sidecar", "Restart Engine", true, None::<&str>)?;
    let quit_item = MenuItem::with_id(app, "quit", "Quit Guardian AI", true, None::<&str>)?;
    let menu = Menu::with_items(app, &[&show_item, &restart_item, &quit_item])?;

    let mut builder = TrayIconBuilder::new()
        .menu(&menu)
        .tooltip("Guardian AI — Running locally")
        .show_menu_on_left_click(false)
        .on_menu_event(|app_handle, event| match event.id.as_ref() {
            "show" => reveal_main_window(app_handle),
            "restart_sidecar" => {
                let manager = app_handle.state::<SidecarManager>();
                if let Err(err) = manager.restart() {
                    log_error("tray", &format!("Failed restarting sidecar: {err}"));
                }
            }
            "quit" => {
                log_info("tray", "Quit requested from system tray.");
                app_handle.state::<SidecarManager>().stop();
                app_handle.exit(0);
            }
            _ => {}
        })
        .on_tray_icon_event(|tray, event| {
            if let TrayIconEvent::Click {
                button: MouseButton::Left,
                button_state: MouseButtonState::Up,
                ..
            } = event
            {
                reveal_main_window(tray.app_handle());
            }
        });

    if let Some(icon) = app.default_window_icon() {
        builder = builder.icon(icon.clone());
    }

    builder.build(app)?;
    Ok(())
}

pub fn reveal_main_window(app: &AppHandle) {
    if let Some(window) = app.get_webview_window("main") {
        let _ = window.show();
        let _ = window.unminimize();
        let _ = window.set_focus();
    }
}

pub fn handle_window_event(window: &tauri::Window, event: &WindowEvent) {
    if let WindowEvent::CloseRequested { api, .. } = event {
        let prefs = window.app_handle().state::<TrayPreferences>();
        if prefs.minimize_to_tray.load(Ordering::Relaxed) {
            api.prevent_close();
            let _ = window.hide();
            log_info("lifecycle", "Minimized main window to system tray.");
        }
    }
}

pub fn handle_run_event(app_handle: &AppHandle, event: RunEvent) {
    if let RunEvent::Exit = event {
        app_handle.state::<SidecarManager>().stop();
    }
}
