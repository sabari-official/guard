import { invoke } from "@tauri-apps/api/core";
import { getCurrentWindow } from "@tauri-apps/api/window";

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

export async function minimizeDesktopWindow(): Promise<void> {
  if (!isTauriRuntime()) {
    return;
  }
  await getCurrentWindow().minimize();
}

export async function toggleMaximizeDesktopWindow(): Promise<boolean> {
  if (!isTauriRuntime()) {
    return false;
  }
  const win = getCurrentWindow();
  await win.toggleMaximize();
  return win.isMaximized();
}

export async function closeDesktopWindow(): Promise<void> {
  if (!isTauriRuntime()) {
    return;
  }
  await getCurrentWindow().close();
}

export async function startWindowDragging(): Promise<void> {
  if (!isTauriRuntime()) {
    return;
  }
  await getCurrentWindow().startDragging();
}

export async function pickProjectFolder(): Promise<string | null> {
  if (!isTauriRuntime()) {
    return null;
  }
  return invoke<string | null>("pick_project_folder");
}

export async function subscribeWindowMaximized(
  onChanged: (maximized: boolean) => void,
): Promise<() => void> {
  if (!isTauriRuntime()) {
    return () => {};
  }
  const internals = (window as unknown as Record<string, unknown>)["__TAURI_INTERNALS__"];
  if (typeof internals !== "object" || internals === null || !("metadata" in internals)) {
    return () => {};
  }
  try {
    const win = getCurrentWindow();
    onChanged(await win.isMaximized());
    return await win.onResized(() => {
      void win.isMaximized().then(onChanged);
    });
  } catch {
    return () => {};
  }
}
