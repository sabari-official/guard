use std::path::{Path, PathBuf};

#[derive(Debug, Clone)]
pub struct BackendLaunchSpec {
    pub program: PathBuf,
    pub args: Vec<String>,
    pub working_dir: PathBuf,
}

/// Resolve either a bundled sidecar executable or the repo's local Python virtualenv.
pub fn resolve_backend_launch_spec(repo_or_app_root: &Path) -> Result<BackendLaunchSpec, String> {
    // 1. Packaged sidecar executable next to desktop binary
    if let Ok(exe_path) = std::env::current_exe() {
        if let Some(exe_dir) = exe_path.parent() {
            let bundled = exe_dir.join("guardian-backend.exe");
            if bundled.is_file() {
                return Ok(BackendLaunchSpec {
                    program: bundled,
                    args: Vec::new(),
                    working_dir: exe_dir.to_path_buf(),
                });
            }
        }
    }

    // 2. Development workspace Python virtualenv
    let backend_dir = repo_or_app_root.join("apps").join("backend");
    let win_python = backend_dir.join(".venv").join("Scripts").join("python.exe");
    let unix_python = backend_dir.join(".venv").join("bin").join("python");

    let python_exe = if win_python.is_file() {
        win_python
    } else if unix_python.is_file() {
        unix_python
    } else {
        return Err(format!(
            "Could not locate Guardian backend virtualenv under {}",
            backend_dir.display()
        ));
    };

    Ok(BackendLaunchSpec {
        program: python_exe,
        args: vec!["-m".to_string(), "guardian.sidecar".to_string()],
        working_dir: backend_dir,
    })
}
