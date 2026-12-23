import { workspaces, WORKSPACE_LABELS, type Workspace } from "../workspace";
import { useRef, useState } from "react";
import { colors, icons, palettes, workspaceIcons, type useTheme } from "../hooks/useTheme";
import { ThemeIcon, WorkspaceIcon } from "./ThemeIcon";
import "./appearance.css";

function Choices<T extends string>({ label, options, value, select, sample }: {
  label: string;
  options: readonly T[];
  value: T;
  select: (next: T) => void;
  sample?: (option: T) => React.ReactNode;
}) {
  return (
    <fieldset>
      <legend>{label}</legend>
      <div className="theme-options">
        {options.map(option => (
          <label key={option}>
            <input type="radio" name={label} checked={option === value} onChange={() => select(option)} />
            {sample?.(option)}
            {option[0].toUpperCase() + option.slice(1)}
          </label>
        ))}
      </div>
    </fieldset>
  );
}

export function Appearance({ color, palette, icon, overrides, workspace }: ReturnType<typeof useTheme> & { workspace: Workspace }) {
  const [target, setTarget] = useState(workspace);
  const dialog = useRef<HTMLDialogElement>(null);
  return (
    <>
      <button type="button" className="nav-btn button" aria-haspopup="dialog"
        onClick={() => {
          setTarget(workspace);
          dialog.current?.showModal();
        }}>Appearance</button>
      <dialog ref={dialog} className="appearance" aria-labelledby="appearance-title">
        <h2 id="appearance-title">Appearance</h2>
        <Choices label="Color mode" options={colors} {...color} />
        <Choices label="Color theme" options={palettes} {...palette}
          sample={name => <span aria-hidden="true" className="palette-swatch" data-palette={name} />} />
        <Choices label="Icon theme" options={icons} {...icon}
          sample={theme => (
            <>
              <ThemeIcon name="folder" theme={theme} />
              <ThemeIcon name="board" theme={theme} />
            </>
          )} />
        {icon.value !== "none" && (
          <details className="workspace-icons">
            <summary>Customize workspace icons</summary>
            <label>
              Workspace
              <select value={target} onChange={event => setTarget(event.target.value as Workspace)}>
                {workspaces.map(name => (
                  <option key={name} value={name}>{WORKSPACE_LABELS[name]}</option>
                ))}
              </select>
            </label>
            <p>Choose a Lucide icon for this tab. Default follows the icon theme.</p>
            <Choices label={WORKSPACE_LABELS[target] + " icon"} options={workspaceIcons} {...overrides[target]}
              sample={choice => <WorkspaceIcon name={target} choice={choice} />} />
          </details>
        )}
        <form method="dialog"><button className="button">Done</button></form>
      </dialog>
    </>
  );
}
