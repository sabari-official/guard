import { type MouseEvent, type ReactElement, useState } from "react";
import type { ThemeMode } from "@guardian/shared-types";
import {
  closeDesktopWindow,
  minimizeDesktopWindow,
  startWindowDragging,
  toggleMaximizeDesktopWindow,
} from "../services/desktop/tauriBridge";
import { BrandMark } from "./BrandMark";

interface WindowTitlebarProps {
  healthy: boolean;
  breadcrumb: string;
  sidecarLabel: string;
  activeTheme: ThemeMode;
  onOpenPalette: () => void;
  onToggleTheme: () => void;
}

export function WindowTitlebar({
  healthy,
  breadcrumb,
  sidecarLabel,
  activeTheme,
  onOpenPalette,
  onToggleTheme,
}: WindowTitlebarProps): ReactElement {
  const [maximized, setMaximized] = useState(false);

  const handleDragMouseDown = (event: MouseEvent<HTMLDivElement>) => {
    if (event.button !== 0) {
      return;
    }
    const target = event.target as HTMLElement;
    if (target.closest("button") || target.closest("input") || target.closest("select")) {
      return;
    }
    if (event.detail === 2) {
      void toggleMaximizeDesktopWindow().then(setMaximized);
      return;
    }
    void startWindowDragging();
  };

  return (
    <header className="window-titlebar" data-tauri-drag-region onMouseDown={handleDragMouseDown}>
      <div className="titlebar-left" data-tauri-drag-region>
        <BrandMark healthy={healthy} />
        <div className="titlebar-identity" data-tauri-drag-region>
          <span className="titlebar-brand">GUARDIAN AI</span>
          <span className="titlebar-divider" aria-hidden="true">
            /
          </span>
          <span className="titlebar-crumb">{breadcrumb}</span>
        </div>
      </div>

      <div className="titlebar-center">
        <button
          type="button"
          className="titlebar-cmd-trigger"
          title="Open Command Palette (Ctrl+K)"
          onClick={onOpenPalette}
        >
          <span className="titlebar-cmd-text">Search projects, actions, or tabs...</span>
          <kbd className="kbd-hint">Ctrl+K</kbd>
        </button>
      </div>

      <div className="titlebar-right">
        <span className="titlebar-endpoint mono-num">{sidecarLabel}</span>
        <button
          type="button"
          className="titlebar-tool-btn"
          title="Toggle High-Contrast Theme (Alt+T)"
          onClick={onToggleTheme}
        >
          {activeTheme === "high-contrast" ? "Contrast: AAA" : "Theme: Obsidian"}
        </button>
        <div className="window-controls" role="group" aria-label="Window controls">
          <button
            type="button"
            className="win-btn"
            aria-label="Minimize window"
            title="Minimize"
            onClick={() => {
              void minimizeDesktopWindow();
            }}
          >
            <svg width="11" height="11" viewBox="0 0 11 11" aria-hidden="true">
              <line x1="1.5" y1="6" x2="9.5" y2="6" stroke="currentColor" strokeWidth="1.4" />
            </svg>
          </button>
          <button
            type="button"
            className="win-btn"
            aria-label={maximized ? "Restore window" : "Maximize window"}
            title={maximized ? "Restore" : "Maximize"}
            onClick={() => {
              void toggleMaximizeDesktopWindow().then(setMaximized);
            }}
          >
            <svg width="11" height="11" viewBox="0 0 11 11" aria-hidden="true">
              {maximized ? (
                <path
                  d="M3 1.5H9.5V8M1.5 3.5H8V9.5H1.5Z"
                  fill="none"
                  stroke="currentColor"
                  strokeWidth="1.25"
                />
              ) : (
                <rect
                  x="1.75"
                  y="1.75"
                  width="7.5"
                  height="7.5"
                  fill="none"
                  stroke="currentColor"
                  strokeWidth="1.25"
                />
              )}
            </svg>
          </button>
          <button
            type="button"
            className="win-btn win-close"
            aria-label="Close window"
            title="Hide to tray / Close"
            onClick={() => {
              void closeDesktopWindow();
            }}
          >
            <svg width="11" height="11" viewBox="0 0 11 11" aria-hidden="true">
              <path
                d="M2 2L9 9M9 2L2 9"
                stroke="currentColor"
                strokeWidth="1.4"
                strokeLinecap="round"
              />
            </svg>
          </button>
        </div>
      </div>
    </header>
  );
}
