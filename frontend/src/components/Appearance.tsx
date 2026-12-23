import { createContext, useContext, useRef } from "react";
import { colors, icons, type IconTheme, type useTheme } from "../hooks/useTheme";
import "./appearance.css";

const paths = {
  folder: "M3 6Q3 4 5 4H10L13 7H19Q21 7 21 9V18Q21 20 19 20H5Q3 20 3 18Z M3 10H21",
  document: "M5 3H14L19 8V21H5Z M14 3V8H19 M9 12H15 M9 16H13",
  board: "M3 4H11V13H3Z M15 4H21V20H15Z M3 17H11V20H3Z",
  research: "M17 10A7 7 0 1 1 3 10A7 7 0 1 1 17 10Z M15 15L21 21",
  files: "M3 4H21V9H3Z M5 9V20H19V9Z M10 13H14",
  review: "M4 3H20V21H4Z M8 12L11 15L16 9",
  grammar: "M3 18L9 4L15 18 M5 13H13 M15 14L17 16L22 10",
  learn: "M2 9L12 4L22 9L12 14Z M6 11V17Q12 21 18 17V11 M22 9V16",
  progress: "M3 20V13H7V20Z M10 20V9H14V20Z M17 20V4H21V20Z",
};

export const FileIconTheme = createContext<IconTheme>("none");

export function ThemeIcon({ name, theme }: { name: keyof typeof paths; theme?: IconTheme }) {
  const fileTheme = useContext(FileIconTheme);
  const style = theme ?? fileTheme;
  if (style === "none") return null;
  return (
    <svg className="theme-icon" aria-hidden="true" width="16" height="16" viewBox="0 0 24 24"
      stroke="currentColor" strokeWidth="1.8" strokeLinejoin="round" strokeLinecap="round"
      fill={style === "duotone" ? "currentColor" : "none"} fillOpacity="0.32">
      <path d={paths[name]} />
    </svg>
  );
}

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

export function Appearance({ color, file, product }: ReturnType<typeof useTheme>) {
  const dialog = useRef<HTMLDialogElement>(null);
  return (
    <>
      <button type="button" className="nav-btn button" aria-haspopup="dialog"
        onClick={() => dialog.current?.showModal()}>Appearance</button>
      <dialog ref={dialog} className="appearance" aria-labelledby="appearance-title">
        <h2 id="appearance-title">Appearance</h2>
        <Choices label="Color theme" options={colors} {...color} />
        <Choices label="File icon theme" options={icons} {...file}
          sample={theme => <ThemeIcon name="folder" theme={theme} />} />
        <Choices label="Product icon theme" options={icons} {...product}
          sample={theme => <ThemeIcon name="board" theme={theme} />} />
        <form method="dialog"><button className="button">Done</button></form>
      </dialog>
    </>
  );
}
