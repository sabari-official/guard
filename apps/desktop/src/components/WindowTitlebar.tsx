import { type MouseEvent, type ReactElement, useEffect, useState } from "react";
import type { ThemeMode } from "@guardian/shared-types";
import {
  closeDesktopWindow,
  minimizeDesktopWindow,
  startWindowDragging,
} from "../services/desktop/tauriBridge";
import { BrandMark } from "./BrandMark";
import { SearchIcon, ThemePaletteIcon } from "./Icons";

interface WindowTitlebarProps {
  healthy: boolean;
  breadcrumb: string;
  liveSyncLabel: string;
  activeTheme: ThemeMode;
  onOpenPalette: () => void;
  onToggleTheme: () => void;
}

export function WindowTitlebar({
  healthy,
  breadcrumb,
  liveSyncLabel,
  activeTheme,
  onOpenPalette,
  onToggleTheme,
}: WindowTitlebarProps): ReactElement {
  const [sysMenuOpen, setSysMenuOpen] = useState(false);

  useEffect(() => {
    const onKeyDown = (event: KeyboardEvent) => {
      if (event.altKey && event.code === "Space" && !event.ctrlKey && !event.metaKey) {
        event.preventDefault();
        setSysMenuOpen((prev) => !prev);
      } else if (event.key === "Escape" && sysMenuOpen) {
        setSysMenuOpen(false);
      }
    };
    window.addEventListener("keydown", onKeyDown);
    return () => {
      window.removeEventListener("keydown", onKeyDown);
    };
  }, [sysMenuOpen]);

  const handleDragMouseDown = (event: MouseEvent<HTMLDivElement>) => {
    if (event.button !== 0 || event.detail === 2) {
      return;
    }
    const target = event.target as HTMLElement;
    if (target.closest("button") || target.closest("input") || target.closest("select")) {
      return;
    }
    void startWindowDragging();
  };

  return (
    <header className="window-titlebar" data-tauri-drag-region onMouseDown={handleDragMouseDown}>
      <div className="titlebar-left" data-tauri-drag-region>
        <button
          type="button"
          className="titlebar-menu-trigger"
          aria-label="Window system menu (Alt+Space)"
          aria-expanded={sysMenuOpen}
          title="Window menu (Alt+Space)"
          onClick={() => {
            setSysMenuOpen((prev) => !prev);
          }}
        >
          <BrandMark healthy={healthy} size={21} withWordmark />
        </button>
        <div className="titlebar-identity" data-tauri-drag-region>
          <span className="titlebar-divider" aria-hidden="true">
            /
          </span>
          <span className="titlebar-crumb">{breadcrumb}</span>
        </div>
        {sysMenuOpen && (
          <div className="window-sys-menu" role="menu" aria-label="Window actions">
            <button
              type="button"
              role="menuitem"
              onClick={() => {
                setSysMenuOpen(false);
                void minimizeDesktopWindow();
              }}
            >
              Minimize Window
            </button>
            <button
              type="button"
              role="menuitem"
              className="danger"
              onClick={() => {
                setSysMenuOpen(false);
                void closeDesktopWindow();
              }}
            >
              Close / Minimize to Tray
            </button>
          </div>
        )}
      </div>

      <div className="titlebar-center">
        <button
          type="button"
          className="titlebar-cmd-trigger"
          title="Quick Command Search (Ctrl+K)"
          onClick={onOpenPalette}
        >
          <SearchIcon size={13} />
          <span className="titlebar-cmd-text">Search projects, actions, or commands...</span>
          <kbd className="kbd-hint">Ctrl+K</kbd>
        </button>
      </div>

      <div className="titlebar-right">
        <span className="titlebar-endpoint mono-num">
          <span className={`live-dot ${healthy ? "on" : "warn"}`} aria-hidden="true" />
          {liveSyncLabel}
        </span>
        <button
          type="button"
          className="titlebar-tool-btn"
          title="Cycle Theme: Ledger / Daylight / AAA (Alt+T)"
          onClick={onToggleTheme}
        >
          <ThemePaletteIcon size={13} />
          <span>
            {activeTheme === "high-contrast"
              ? "Contrast: AAA"
              : activeTheme === "daylight"
                ? "Daylight"
                : "Ledger"}
          </span>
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
            <svg width="12" height="12" viewBox="0 0 12 12" aria-hidden="true">
              <line x1="2" y1="6.5" x2="10" y2="6.5" stroke="currentColor" strokeWidth="1.6" />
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
                strokeWidth="1.6"
                strokeLinecap="round"
              />
            </svg>
          </button>
        </div>
      </div>
    </header>
  );
}
