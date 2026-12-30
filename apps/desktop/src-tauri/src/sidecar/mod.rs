use std::io::{BufRead, BufReader};
use std::path::PathBuf;
use std::process::{Child, Command, Stdio};
use std::sync::{mpsc, Mutex};
use std::time::Duration;

use serde::{Deserialize, Serialize};

use crate::events::BackendConnectionEvent;
use crate::logging::{log_error, log_info};
use crate::permissions::resolve_backend_launch_spec;
use crate::security::{generate_launch_token, validate_loopback_port};

#[cfg(windows)]
use std::os::windows::process::CommandExt;

#[cfg(windows)]
const CREATE_NO_WINDOW: u32 = 0x08000000;

#[derive(Debug, Deserialize)]
struct SidecarReadiness {
    event: String,
    host: String,
    port: u16,
    pid: u32,
}

#[derive(Debug, Clone, Serialize)]
pub struct SidecarStatus {
    pub running: bool,
    pub port: Option<u16>,
    pub pid: Option<u32>,
    pub restart_count: u32,
}

struct ActiveSidecar {
    child: Child,
    connection: BackendConnectionEvent,
}

pub struct SidecarManager {
    workspace_root: PathBuf,
    state: Mutex<Option<ActiveSidecar>>,
    restart_count: Mutex<u32>,
}

impl SidecarManager {
    pub fn new(workspace_root: PathBuf) -> Self {
        Self {
            workspace_root,
            state: Mutex::new(None),
            restart_count: Mutex::new(0),
        }
    }

    pub fn start(&self) -> Result<BackendConnectionEvent, String> {
        let mut guard = self
            .state
            .lock()
            .map_err(|_| "Sidecar state lock poisoned.".to_string())?;

        if let Some(active) = guard.as_mut() {
            if active.child.try_wait().map_err(|e| e.to_string())?.is_none() {
                return Ok(active.connection.clone());
            }
            *guard = None;
        }

        let launched = self.spawn_and_verify()?;
        let connection = launched.connection.clone();
        *guard = Some(launched);
        Ok(connection)
    }

    pub fn connection(&self) -> Result<BackendConnectionEvent, String> {
        let mut guard = self
            .state
            .lock()
            .map_err(|_| "Sidecar state lock poisoned.".to_string())?;
        if let Some(active) = guard.as_mut() {
            if active.child.try_wait().map_err(|e| e.to_string())?.is_none() {
                return Ok(active.connection.clone());
            }
        }
        drop(guard);
        self.restart()
    }

    pub fn status(&self) -> SidecarStatus {
        let restarts = self.restart_count.lock().map(|g| *g).unwrap_or(0);
        let Ok(mut guard) = self.state.lock() else {
            return SidecarStatus {
                running: false,
                port: None,
                pid: None,
                restart_count: restarts,
            };
        };
        if let Some(active) = guard.as_mut() {
            if matches!(active.child.try_wait(), Ok(None)) {
                return SidecarStatus {
                    running: true,
                    port: Some(active.connection.port),
                    pid: Some(active.connection.pid),
                    restart_count: restarts,
                };
            }
        }
        SidecarStatus {
            running: false,
            port: None,
            pid: None,
            restart_count: restarts,
        }
    }

    pub fn restart(&self) -> Result<BackendConnectionEvent, String> {
        self.stop();
        if let Ok(mut count) = self.restart_count.lock() {
            *count += 1;
        }
        self.start()
    }

    pub fn stop(&self) {
        let active = self.state.lock().ok().and_then(|mut guard| guard.take());
        let Some(mut active) = active else {
            return;
        };

        let shutdown_url = format!("{}/api/v1/internal/shutdown", active.connection.base_url);
        let auth_header = format!("Bearer {}", active.connection.auth_token);
        let _ = ureq::post(&shutdown_url)
            .set("Authorization", &auth_header)
            .timeout(Duration::from_secs(2))
            .call();

        for _ in 0..10 {
            if matches!(active.child.try_wait(), Ok(Some(_))) {
                log_info("sidecar", "Backend sidecar stopped gracefully.");
                return;
            }
            std::thread::sleep(Duration::from_millis(100));
        }

        if let Err(err) = active.child.kill() {
            log_error("sidecar", &format!("Failed to kill sidecar child: {err}"));
        }
        let _ = active.child.wait();
        log_info("sidecar", "Backend sidecar terminated.");
    }

    fn spawn_and_verify(&self) -> Result<ActiveSidecar, String> {
        let spec = resolve_backend_launch_spec(&self.workspace_root)?;
        let token = generate_launch_token();

        let mut cmd = Command::new(&spec.program);
        cmd.args(&spec.args)
            .current_dir(&spec.working_dir)
            .env("GUARDIAN_HOST", "127.0.0.1")
            .env("GUARDIAN_PORT", "8765")
            .env("GUARDIAN_REQUIRE_AUTH", "true")
            .env("GUARDIAN_API_AUTH_TOKEN", &token)
            .stdout(Stdio::piped())
            .stderr(Stdio::null());

        #[cfg(windows)]
        {
            cmd.creation_flags(CREATE_NO_WINDOW);
        }

        let mut child = cmd
            .spawn()
            .map_err(|e| format!("Failed to spawn Guardian backend sidecar: {e}"))?;

        let stdout = child
            .stdout
            .take()
            .ok_or_else(|| "Sidecar stdout pipe unavailable.".to_string())?;

        let (tx, rx) = mpsc::channel();
        std::thread::spawn(move || {
            let mut reader = BufReader::new(stdout);
            let mut line = String::new();
            let result = reader
                .read_line(&mut line)
                .map_err(|e| format!("Failed reading sidecar readiness: {e}"))
                .and_then(|_| {
                    serde_json::from_str::<SidecarReadiness>(line.trim())
                        .map_err(|e| format!("Invalid sidecar readiness JSON: {e}"))
                });
            let _ = tx.send(result);
        });

        let readiness = match rx.recv_timeout(Duration::from_secs(15)) {
            Ok(Ok(r)) => r,
            Ok(Err(e)) => {
                let _ = child.kill();
                let _ = child.wait();
                return Err(e);
            }
            Err(_) => {
                let _ = child.kill();
                let _ = child.wait();
                return Err("Timed out waiting for sidecar readiness.".to_string());
            }
        };

        if readiness.event != "ready" {
            let _ = child.kill();
            let _ = child.wait();
            return Err("Unexpected sidecar readiness event.".to_string());
        }

        let port = validate_loopback_port(readiness.port)?;
        let base_url = format!("http://{}:{}", readiness.host, port);
        let health_url = format!("{base_url}/api/v1/health");

        let resp = ureq::get(&health_url)
            .timeout(Duration::from_secs(5))
            .call()
            .map_err(|e| format!("Sidecar health check failed: {e}"))?;

        if resp.status() != 200 {
            let _ = child.kill();
            let _ = child.wait();
            return Err(format!("Sidecar health returned HTTP {}", resp.status()));
        }

        log_info(
            "sidecar",
            &format!("Backend sidecar ready at {base_url} (pid={})", readiness.pid),
        );

        Ok(ActiveSidecar {
            child,
            connection: BackendConnectionEvent {
                base_url,
                auth_token: token,
                port,
                pid: readiness.pid,
            },
        })
    }
}

pub fn discover_workspace_root() -> PathBuf {
    let manifest_dir = PathBuf::from(env!("CARGO_MANIFEST_DIR"));
    // apps/desktop/src-tauri -> repo root (3 levels up)
    manifest_dir
        .parent()
        .and_then(|p| p.parent())
        .and_then(|p| p.parent())
        .map(PathBuf::from)
        .unwrap_or(manifest_dir)
}
