import { type DragEvent, type FormEvent, type ReactElement, useState } from "react";
import type { StackPreset } from "@guardian/shared-types";
import { UploadFolderIcon } from "../../components/Icons";

interface UploadFolderCardProps {
  saving: boolean;
  tauriAvailable: boolean;
  onBrowseFolder: () => Promise<string | null>;
  onRegisterProject: (payload: {
    rootPath: string;
    name: string | null;
    stackPreset: StackPreset;
  }) => Promise<void>;
}

export function UploadFolderCard({
  saving,
  tauriAvailable,
  onBrowseFolder,
  onRegisterProject,
}: UploadFolderCardProps): ReactElement {
  const [selectedPath, setSelectedPath] = useState("");
  const [projectName, setProjectName] = useState("");
  const [stackPreset, setStackPreset] = useState<StackPreset>("auto");
  const [showManualPath, setShowManualPath] = useState(false);
  const [isDragging, setIsDragging] = useState(false);

  const handleChooseClick = async (): Promise<void> => {
    if (!tauriAvailable) {
      setShowManualPath(true);
      return;
    }
    const picked = await onBrowseFolder();
    if (picked) {
      setSelectedPath(picked);
      if (!projectName) {
        const parts = picked.replace(/[\\/]+$/, "").split(/[\\/]/);
        const leaf = parts[parts.length - 1];
        if (leaf) {
          setProjectName(leaf);
        }
      }
    }
  };

  const handleDragOver = (event: DragEvent<HTMLDivElement>): void => {
    event.preventDefault();
    setIsDragging(true);
  };

  const handleDragLeave = (): void => {
    setIsDragging(false);
  };

  const handleDrop = (event: DragEvent<HTMLDivElement>): void => {
    event.preventDefault();
    setIsDragging(false);
    const firstFile = event.dataTransfer.files[0];
    if (!firstFile) {
      return;
    }
    const withPath = firstFile as File & { path?: string };
    const candidate = withPath.path ?? firstFile.name;
    if (candidate) {
      setSelectedPath(candidate);
      if (!projectName) {
        setProjectName(firstFile.name);
      }
    }
  };

  const handleSubmit = async (event: FormEvent): Promise<void> => {
    event.preventDefault();
    const cleaned = selectedPath.trim();
    if (!cleaned) {
      return;
    }
    await onRegisterProject({
      rootPath: cleaned,
      name: projectName.trim() || null,
      stackPreset,
    });
    setSelectedPath("");
    setProjectName("");
    setShowManualPath(false);
  };

  return (
    <div className="status-card" aria-label="Upload Project Folder">
      <div className="status-row">
        <h3>Add Project</h3>
        <button
          type="button"
          className="subtle-link-btn"
          onClick={() => {
            setShowManualPath((prev) => !prev);
          }}
        >
          {showManualPath ? "Hide path field" : "Enter path manually"}
        </button>
      </div>

      <div
        role="button"
        tabIndex={0}
        aria-label="Upload Project Folder"
        className={`folder-dropzone ${isDragging ? "dragging" : ""}`}
        onClick={() => {
          void handleChooseClick();
        }}
        onKeyDown={(e) => {
          if (e.key === "Enter" || e.key === " ") {
            e.preventDefault();
            void handleChooseClick();
          }
        }}
        onDragOver={handleDragOver}
        onDragLeave={handleDragLeave}
        onDrop={handleDrop}
      >
        <div className="folder-dropzone-lead">
          <span className="folder-dropzone-icon">
            <UploadFolderIcon size={22} />
          </span>
          <div>
            <strong>
              {selectedPath ? `Selected: ${selectedPath}` : "Click to upload a project folder"}
            </strong>
            <p className="subtitle">
              {selectedPath
                ? "Confirm name & stack below, then start monitoring."
                : "Drop a local folder here or choose one from your computer"}
            </p>
          </div>
        </div>
        <span className="badge">{selectedPath ? "Change Folder" : "Upload Folder"}</span>
      </div>

      {(selectedPath || showManualPath) && (
        <form className="inline-form upload-confirm-form" onSubmit={(e) => void handleSubmit(e)}>
          {showManualPath && (
            <input
              type="text"
              aria-label="Project folder path"
              placeholder="D:\\Projects\\my-app"
              value={selectedPath}
              onChange={(e) => {
                setSelectedPath(e.target.value);
              }}
            />
          )}
          <input
            type="text"
            aria-label="Optional project name"
            placeholder="Project name (optional)"
            value={projectName}
            onChange={(e) => {
              setProjectName(e.target.value);
            }}
          />
          <select
            aria-label="Stack preset"
            value={stackPreset}
            onChange={(e) => {
              setStackPreset(e.target.value as StackPreset);
            }}
          >
            <option value="auto">Auto-detect stack</option>
            <option value="python-fastapi">Python (FastAPI)</option>
            <option value="node-react-vite">Node (React/Vite)</option>
            <option value="fullstack">Fullstack</option>
            <option value="docker-compose">Docker Compose</option>
            <option value="custom">Custom</option>
          </select>
          <button type="submit" className="primary" disabled={saving || !selectedPath.trim()}>
            Add Project
          </button>
        </form>
      )}
    </div>
  );
}
