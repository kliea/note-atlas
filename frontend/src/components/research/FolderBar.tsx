import { ThemeIcon } from "../Appearance";
import { useState, type FormEvent } from "react";
import type { ResearchFolder } from "../../types";

type FolderBarProps = {
  folders: ResearchFolder[];
  selectedId: number | null;
  onSelect: (id: number) => void;
  onCreate: (name: string) => Promise<void>;
  onRename: (id: number, name: string) => Promise<void>;
  onDelete: (folder: ResearchFolder) => Promise<void>;
};

export function FolderBar({ folders, selectedId, onSelect, onCreate, onRename, onDelete }: FolderBarProps) {
  const [newName, setNewName] = useState("");
  const [editing, setEditing] = useState(false);
  const [editName, setEditName] = useState("");
  const selected = folders.find((folder) => folder.id === selectedId) ?? null;

  async function submitNew(event: FormEvent): Promise<void> {
    event.preventDefault();
    const name = newName.trim();
    if (!name) return;
    await onCreate(name);
    setNewName("");
  }

  async function submitRename(event: FormEvent): Promise<void> {
    event.preventDefault();
    if (selected === null) return;
    const name = editName.trim();
    if (name) await onRename(selected.id, name);
    setEditing(false);
  }

  return (
    <div className="research-folders">
      <form className="research-row" onSubmit={(event) => void submitNew(event)}>
        <input
          className="research-search"
          placeholder="New folder"
          aria-label="New folder name"
          maxLength={100}
          value={newName}
          onChange={(event) => setNewName(event.target.value)}
        />
        <button type="submit" className="nav-btn" disabled={!newName.trim()}>
          Create folder
        </button>
      </form>
      <div className="research-row research-chips" role="group" aria-label="Folders">
        {folders.map((folder) => (
          <button
            key={folder.id}
            type="button"
            className={`research-chip ${folder.id === selectedId ? "on" : ""}`}
            aria-pressed={folder.id === selectedId}
            onClick={() => onSelect(folder.id)}
          >
            <ThemeIcon name="folder" />{folder.name}
            <span className="research-folder-count">{folder.study_count}</span>
          </button>
        ))}
      </div>
      {selected && (
        <div className="research-row">
          {editing ? (
            <form className="research-row" onSubmit={(event) => void submitRename(event)}>
              <input
                className="research-search"
                aria-label={`Rename ${selected.name}`}
                maxLength={100}
                autoFocus
                value={editName}
                onChange={(event) => setEditName(event.target.value)}
                onKeyDown={(event) => {
                  if (event.key === "Escape") setEditing(false);
                }}
              />
              <button type="submit" className="nav-btn" disabled={!editName.trim()}>
                Save
              </button>
            </form>
          ) : (
            <>
              <button
                type="button"
                className="research-link-btn"
                onClick={() => {
                  setEditing(true);
                  setEditName(selected.name);
                }}
              >
                Rename
              </button>
              {folders.length > 1 && selected.study_count === 0 && (
                <button type="button" className="research-link-btn" onClick={() => void onDelete(selected)}>
                  Delete folder
                </button>
              )}
            </>
          )}
        </div>
      )}
    </div>
  );
}
