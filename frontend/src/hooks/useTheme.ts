import { useLayoutEffect, useState } from "react";

export const colors = ["system", "light", "dark"] as const;
export const palettes = ["atlas", "forest", "lagoon", "violet", "rose", "amber"] as const;
export const icons = ["none", "lucide", "outline", "duotone", "solid", "pixel", "badge"] as const;
export const workspaceIcons = [
  "default", "wand", "pencil", "layers", "compass", "microscope",
  "flask", "brain", "idea", "orbit", "search", "book", "palette",
] as const;
export type WorkspaceChoice = typeof workspaceIcons[number];
export type ThemePref = typeof colors[number];
export type IconTheme = typeof icons[number];
export type ResolvedTheme = Exclude<ThemePref, "system">;

function previousIconTheme(): IconTheme {
  const file = localStorage.getItem("note-atlas-file-icons");
  const product = localStorage.getItem("note-atlas-product-icons");
  // Respect an explicit opt-out in either old selector.
  if (file === "none" || product === "none") return "none";
  return icons.find(icon => icon === product) ?? icons.find(icon => icon === file) ?? "none";
}

function usePreference<T extends string>(key: string, options: readonly T[], fallback?: () => T) {
  const [value, setValue] = useState<T>(() => {
    try {
      const saved = localStorage.getItem(key);
      return options.find(option => option === saved) ?? fallback?.() ?? options[0];
    } catch {
      return options[0];
    }
  });

  function select(next: T) {
    setValue(next);
    try {
      localStorage.setItem(key, next);
    } catch {
      // Keep the selection for this session when storage is blocked.
    }
  }
  return { value, select };
}

export function useTheme() {
  const color = usePreference("note-atlas-theme", colors);
  const palette = usePreference("note-atlas-palette", palettes);
  const icon = usePreference("note-atlas-icon-theme", icons, previousIconTheme);
  const overrides = {
    board: usePreference("note-atlas-icon-board", workspaceIcons),
    research: usePreference("note-atlas-icon-research", workspaceIcons),
    files: usePreference("note-atlas-icon-files", workspaceIcons),
    review: usePreference("note-atlas-icon-review", workspaceIcons),
    grammar: usePreference("note-atlas-icon-grammar", workspaceIcons),
    learn: usePreference("note-atlas-icon-learn", workspaceIcons),
    progress: usePreference("note-atlas-icon-progress", workspaceIcons),
  };
  const [media] = useState(() => window.matchMedia?.("(prefers-color-scheme: light)"));
  const [light, setLight] = useState(() => media?.matches);

  useLayoutEffect(() => {
    const sync = () => setLight(media?.matches);
    media?.addEventListener("change", sync);
    return () => media?.removeEventListener("change", sync);
  }, [media]);

  const resolved: ResolvedTheme = color.value === "system" ? (light ? "light" : "dark") : color.value;
  useLayoutEffect(() => {
    document.documentElement.dataset.palette = palette.value;
    document.documentElement.dataset.theme = resolved;
    document.documentElement.style.colorScheme = resolved;
  }, [resolved, palette.value]);

  return { color, palette, icon, overrides, resolved };
}
