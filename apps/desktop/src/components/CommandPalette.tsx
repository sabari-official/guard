import { type KeyboardEvent, type ReactElement, useEffect, useMemo, useRef, useState } from "react";

export interface PaletteCommand {
  id: string;
  label: string;
  category: string;
  shortcut?: string;
  keywords?: string;
  onExecute: () => void;
}

interface CommandPaletteProps {
  open: boolean;
  commands: PaletteCommand[];
  onClose: () => void;
}

export function CommandPalette({
  open,
  commands,
  onClose,
}: CommandPaletteProps): ReactElement | null {
  const [query, setQuery] = useState("");
  const [selectedIndex, setSelectedIndex] = useState(0);
  const inputRef = useRef<HTMLInputElement>(null);

  const filtered = useMemo(() => {
    const q = query.trim().toLowerCase();
    if (!q) {
      return commands;
    }
    return commands.filter(
      (cmd) =>
        cmd.label.toLowerCase().includes(q) ||
        cmd.category.toLowerCase().includes(q) ||
        (cmd.keywords?.toLowerCase().includes(q) ?? false),
    );
  }, [commands, query]);

  useEffect(() => {
    if (!open) {
      return;
    }
    const timer = window.setTimeout(() => {
      inputRef.current?.focus();
    }, 0);
    return () => {
      window.clearTimeout(timer);
    };
  }, [open]);

  if (!open) {
    return null;
  }

  const closePalette = () => {
    setQuery("");
    setSelectedIndex(0);
    onClose();
  };

  const runSelected = (index: number) => {
    const cmd = filtered[index];
    if (!cmd) {
      return;
    }
    closePalette();
    cmd.onExecute();
  };

  const handleKeyDown = (event: KeyboardEvent<HTMLDivElement>) => {
    if (event.key === "Escape") {
      event.preventDefault();
      event.stopPropagation();
      closePalette();
      return;
    }
    if (event.key === "ArrowDown") {
      event.preventDefault();
      if (filtered.length > 0) {
        setSelectedIndex((prev) => (prev + 1) % filtered.length);
      }
      return;
    }
    if (event.key === "ArrowUp") {
      event.preventDefault();
      if (filtered.length > 0) {
        setSelectedIndex((prev) => (prev - 1 + filtered.length) % filtered.length);
      }
      return;
    }
    if (event.key === "Enter") {
      event.preventDefault();
      runSelected(selectedIndex);
    }
  };

  return (
    <div
      className="palette-backdrop"
      role="presentation"
      onClick={(e) => {
        if (e.target === e.currentTarget) {
          closePalette();
        }
      }}
    >
      <div
        className="palette-dialog"
        role="dialog"
        aria-modal="true"
        aria-label="Guardian Command Palette"
        onKeyDown={handleKeyDown}
      >
        <div className="palette-header">
          <input
            ref={inputRef}
            type="text"
            className="palette-input"
            aria-label="Filter commands"
            placeholder="Type a command, project, or tab (Esc to close)..."
            value={query}
            onChange={(e) => {
              setQuery(e.target.value);
              setSelectedIndex(0);
            }}
          />
          <button type="button" onClick={closePalette} aria-label="Close command palette">
            Esc
          </button>
        </div>

        <ul className="palette-list" role="listbox" aria-label="Matching commands">
          {filtered.length === 0 ? (
            <li className="palette-empty">No commands match "{query}".</li>
          ) : (
            filtered.map((cmd, idx) => (
              <li key={cmd.id} role="option" aria-selected={idx === selectedIndex}>
                <button
                  type="button"
                  className={`palette-item ${idx === selectedIndex ? "selected" : ""}`}
                  onMouseEnter={() => {
                    setSelectedIndex(idx);
                  }}
                  onClick={() => {
                    runSelected(idx);
                  }}
                >
                  <span>
                    <span className="badge">{cmd.category}</span> {cmd.label}
                  </span>
                  {cmd.shortcut && <kbd className="kbd-hint">{cmd.shortcut}</kbd>}
                </button>
              </li>
            ))
          )}
        </ul>
      </div>
    </div>
  );
}
