import { useLayoutEffect, useState } from "react";

export const colors = ["system", "light", "dark"] as const;
export const icons = ["none", "outline", "duotone"] as const;
export type ThemePref = typeof colors[number];
export type IconTheme = typeof icons[number];
export type ResolvedTheme = Exclude<ThemePref, "system">;

function usePreference<T extends string>(key: string, options: readonly T[]) {
  const [value, setValue] = useState<T>(() => {
    try {
      const saved = localStorage.getItem(key);
      return options.find(option => option === saved) ?? options[0];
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
  const file = usePreference("note-atlas-file-icons", icons);
  const product = usePreference("note-atlas-product-icons", icons);
  const [media] = useState(() => window.matchMedia?.("(prefers-color-scheme: light)"));
  const [light, setLight] = useState(() => media?.matches);

  useLayoutEffect(() => {
    const sync = () => setLight(media?.matches);
    media?.addEventListener("change", sync);
    return () => media?.removeEventListener("change", sync);
  }, [media]);

  const resolved: ResolvedTheme = color.value === "system" ? (light ? "light" : "dark") : color.value;
  useLayoutEffect(() => {
    document.documentElement.dataset.theme = resolved;
    document.documentElement.style.colorScheme = resolved;
  }, [resolved]);

  return { color, file, product, resolved };
}
