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

const LISTBOX_ID = "guard-palette-listbox";

export function CommandPalette({
  open,
  commands,
  onClose,
}: CommandPaletteProps): ReactElement | null {
  const [query, setQuery] = useState("");
  const [selectedIndex, setSelectedIndex] = useState(0);
  const inputRef = useRef<HTMLInputElement>(null);
  const restoreFocusRef = useRef<HTMLElement | null>(null);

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
    restoreFocusRef.current = document.activeElement as HTMLElement | null;
    const timer = window.setTimeout(() => {
      inputRef.current?.focus();
    }, 0);
    return () => {
      window.clearTimeout(timer);
      restoreFocusRef.current?.focus();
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
    if (event.key === "Tab") {
      event.preventDefault();
      inputRef.current?.focus();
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

  const activeOptionId =
    filtered.length > 0 ? `${LISTBOX_ID}-option-${String(selectedIndex)}` : undefined;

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
        aria-label="Guard Command Palette"
        onKeyDown={handleKeyDown}
      >
        <div className="palette-header">
          <input
            ref={inputRef}
            type="text"
            className="palette-input"
            role="combobox"
            aria-label="Filter commands"
            aria-expanded="true"
            aria-controls={LISTBOX_ID}
            aria-autocomplete="list"
            aria-activedescendant={activeOptionId}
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

        <ul className="palette-list" id={LISTBOX_ID} role="listbox" aria-label="Matching commands">
          {filtered.length === 0 ? (
            <li className="palette-empty">No commands match &quot;{query}&quot;.</li>
          ) : (
            filtered.map((cmd, idx) => (
              <li
                key={cmd.id}
                id={`${LISTBOX_ID}-option-${String(idx)}`}
                role="option"
                aria-selected={idx === selectedIndex}
                className={`palette-item ${idx === selectedIndex ? "selected" : ""}`}
                onMouseEnter={() => {
                  setSelectedIndex(idx);
                }}
                onClick={() => {
                  runSelected(idx);
                }}
              >
                <span>
                  <span className="palette-category">{cmd.category}</span>
                  {cmd.label}
                </span>
                {cmd.shortcut && <kbd className="kbd-hint">{cmd.shortcut}</kbd>}
              </li>
            ))
          )}
        </ul>

        <div className="palette-footer">
          <span>
            <kbd className="kbd-hint">↑</kbd>
            <kbd className="kbd-hint">↓</kbd> move
          </span>
          <span>
            <kbd className="kbd-hint">Enter</kbd> run
          </span>
          <span>
            <kbd className="kbd-hint">Esc</kbd> close
          </span>
        </div>
      </div>
    </div>
  );
}
