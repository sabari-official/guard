/// Emit non-secret diagnostic messages for desktop shell lifecycle.
pub fn log_info(component: &str, message: &str) {
    println!("[guardian-desktop][INFO][{component}] {message}");
}

pub fn log_error(component: &str, message: &str) {
    eprintln!("[guardian-desktop][ERROR][{component}] {message}");
}
