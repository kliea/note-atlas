import {
  BookOpen, Brain, Compass, FlaskConical, Layers, Lightbulb, Microscope, Orbit,
  Palette, PencilRuler, Search, WandSparkles,
  BookOpenText, ChartNoAxesCombined, ClipboardCheck, Files, FileText, FolderOpen,
  GraduationCap, LayoutDashboard, SpellCheck, type LucideIcon,
} from "lucide-react";
import { createContext, useContext } from "react";
import type { Workspace } from "../workspace";
import type { IconTheme, WorkspaceChoice } from "../hooks/useTheme";

// Closed silhouettes take the duotone fill. Interior marks stay stroke-only.
const paths = {
  folder: "M2 6Q2 4 4 4H9L12 7H20Q22 7 22 9V18Q22 20 20 20H4Q2 20 2 18Z",
  document: "M5 4Q5 2 7 2H13L19 8V20Q19 22 17 22H7Q5 22 5 20Z",
  board: "M2 6Q2 4 4 4H20Q22 4 22 6V18Q22 20 20 20H4Q2 20 2 18Z",
  research: "M17 10A7 7 0 1 1 3 10A7 7 0 1 1 17 10Z",
  files: "M4 9H20V19Q20 21 18 21H6Q4 21 4 19Z",
  review: "M4 5Q4 3 6 3H18Q20 3 20 5V19Q20 21 18 21H6Q4 21 4 19Z",
  grammar: "M5 14L9 4L13 14Z",
  learn: "M2 9L12 4L22 9L12 14Z",
  progress: "M3 20V14Q3 13 4 13H6Q7 13 7 14V20Z M10 20V10Q10 9 11 9H13Q14 9 14 10V20Z M17 20V5Q17 4 18 4H20Q21 4 21 5V20Z",
};

type IconName = keyof typeof paths;

const lucideIcons: Record<IconName, LucideIcon> = {
  folder: FolderOpen,
  document: FileText,
  board: LayoutDashboard,
  research: BookOpenText,
  files: Files,
  review: ClipboardCheck,
  grammar: SpellCheck,
  learn: GraduationCap,
  progress: ChartNoAxesCombined,
};

const details: Partial<Record<IconName, string>> = {
  folder: "M2 10H22",
  document: "M13 2V6Q13 8 15 8H19 M9 12H15 M9 16H13",
  board: "M2 9H22 M10 9V20",
  research: "M15 15L21 21",
  files: "M4 9Q2 9 2 7V5Q2 3 4 3H20Q22 3 22 5V7Q22 9 20 9 M10 13H14",
  review: "M8 12L11 15L16 9",
  grammar: "M5 14L3 19 M13 14L15 19 M15 10L17 12L22 6",
  learn: "M6 11V17Q12 21 18 17V11 M22 9V16",
};

const solid: Record<IconName, string> = {
  folder: "M2 5H10L13 8H22V20H2Z",
  document: "M5 2H14L20 8V22H5Z M14 4V8H18Z M8 12H17V14H8Z M8 16H14V18H8Z",
  board: "M2 3H12V12H2Z M15 3H22V21H15Z M2 15H12V21H2Z",
  research: "M17 14L23 20L20 23L14 17A8 8 0 1 1 17 14Z M15 10A5 5 0 1 0 5 10A5 5 0 1 0 15 10Z",
  files: "M2 3H22V8H2Z M4 10H20V21H4Z M9 12H15V14H9Z",
  review: "M3 2H21V22H3Z M6 12L11 17L19 9L17 7L11 13L8 10Z",
  grammar: "M1 20L7 4H11L17 20H13L12 17H6L5 20Z M7 14H11L9 8Z M14 9L16 7L18 9L22 5L24 7L18 13Z",
  learn: "M0 8L12 2L24 8L12 14Z M5 13L12 16L19 13V19Q12 24 5 19Z M21 11H23V18H21Z",
  progress: "M2 21V13H7V21Z M10 21V8H15V21Z M18 21V3H23V21Z",
};

// Pixel artwork uses a 16-unit grid to align with the rendered icon size.
const pixel: Record<IconName, string> = {
  folder: "M1 3H7V5H15V14H1Z M3 7V12H13V7Z",
  document: "M3 1H10V3H12V5H14V15H3Z M5 3V13H12V7H9V3Z M6 9H11V11H6Z",
  board: "M1 1H7V9H1Z M9 1H15V5H9Z M1 11H7V15H1Z M9 7H15V15H9Z",
  research: "M3 1H9V3H11V9H9V11H3V9H1V3H3Z M3 3V9H9V3Z M9 9H12V12H9Z M12 12H15V15H12Z",
  files: "M1 2H15V5H1Z M2 6H14V14H2Z M6 7H10V9H6Z",
  review: "M1 1H15V15H1Z M2 2V14H14V2Z M4 7H6V9H8V7H10V5H12V8H10V10H8V12H6V10H4Z",
  grammar: "M1 14V5H3V3H8V5H10V14H8V10H3V14Z M3 5V8H8V5Z M11 7H13V5H15V8H13V10H11Z",
  learn: "M1 4H5V2H11V4H15V7H11V9H5V7H1Z M3 10H5V11H11V10H13V13H11V14H5V13H3Z",
  progress: "M1 14V10H5V14Z M6 14V6H10V14Z M11 14V2H15V14Z",
};

export const IconThemeContext = createContext<IconTheme>("none");

export function ThemeIcon({ name, theme }: { name: IconName; theme?: IconTheme }) {
  const activeTheme = useContext(IconThemeContext);
  const style = theme ?? activeTheme;
  if (style === "none") return null;
  if (style === "lucide") {
    const Icon = lucideIcons[name];
    return <Icon className="theme-icon" size={16} aria-hidden="true" />;
  }
  if (style === "solid" || style === "pixel") {
    return (
      <svg className="theme-icon" aria-hidden="true" width="16" height="16"
        viewBox={style === "pixel" ? "0 0 16 16" : "0 0 24 24"} fill="currentColor" fillRule="evenodd">
        <path d={style === "pixel" ? pixel[name] : solid[name]} />
      </svg>
    );
  }
  if (style === "badge") {
    return (
      <svg className="theme-icon" aria-hidden="true" width="16" height="16" viewBox="0 0 32 32">
        <rect width="32" height="32" rx="8" fill="currentColor" />
        <path transform="translate(4 4)" d={solid[name]} fill="var(--surface)" fillRule="evenodd" />
      </svg>
    );
  }
  return (
    <svg className="theme-icon" aria-hidden="true" width="16" height="16" viewBox="0 0 24 24"
      stroke="currentColor" strokeWidth="2" strokeLinejoin="round" strokeLinecap="round"
      fill={style === "duotone" ? "currentColor" : "none"} fillOpacity="0.32">
      <path d={paths[name]} />
      <path d={details[name]} fill="none" />
    </svg>
  );
}

const customIcons: Record<Exclude<WorkspaceChoice, "default">, LucideIcon> = {
  wand: WandSparkles,
  pencil: PencilRuler,
  layers: Layers,
  compass: Compass,
  microscope: Microscope,
  flask: FlaskConical,
  brain: Brain,
  idea: Lightbulb,
  orbit: Orbit,
  search: Search,
  book: BookOpen,
  palette: Palette,
};

export function WorkspaceIcon({ name, choice }: {
  name: Workspace;
  choice: WorkspaceChoice;
}) {
  const theme = useContext(IconThemeContext);
  if (theme === "none") return null;
  if (choice === "default") return <ThemeIcon name={name} />;
  const Icon = customIcons[choice];
  return <Icon className="theme-icon" size={16} aria-hidden="true" />;
}
