use serde::Serialize;

#[derive(Debug, Clone, Serialize)]
pub struct BackendConnectionEvent {
    pub base_url: String,
    pub auth_token: String,
    pub port: u16,
    pub pid: u32,
}
