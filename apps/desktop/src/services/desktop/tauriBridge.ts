import { invoke } from "@tauri-apps/api/core";

export interface BackendConnection {
  base_url: string;
  auth_token: string;
  port: number;
  pid: number;
}

export interface SidecarStatus {
  running: boolean;
  port: number | null;
  pid: number | null;
  restart_count: number;
}

export function isTauriRuntime(): boolean {
  return typeof window !== "undefined" && "__TAURI_INTERNALS__" in window;
}

export async function getBackendConnection(): Promise<BackendConnection | null> {
  if (!isTauriRuntime()) {
    return null;
  }
  return invoke<BackendConnection>("get_backend_connection");
}

export async function getSidecarStatus(): Promise<SidecarStatus | null> {
  if (!isTauriRuntime()) {
    return null;
  }
  return invoke<SidecarStatus>("get_sidecar_status");
}

export async function restartBackendSidecar(): Promise<BackendConnection | null> {
  if (!isTauriRuntime()) {
    return null;
  }
  return invoke<BackendConnection>("restart_backend_sidecar");
}

export async function syncTrayPreference(enabled: boolean): Promise<void> {
  if (!isTauriRuntime()) {
    return;
  }
  await invoke("set_minimize_to_tray", { enabled });
}

export async function syncWindowsAutostart(enabled: boolean): Promise<void> {
  if (!isTauriRuntime()) {
    return;
  }
  await invoke("set_windows_autostart", { enabled });
}
