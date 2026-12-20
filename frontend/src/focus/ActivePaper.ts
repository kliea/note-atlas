import { createContext, useContext, useEffect } from "react";
import type { PaperSource } from "../api";

export type ActivePaper = { source: PaperSource; title: string };
export const PaperContext = createContext<(paper: ActivePaper | null) => void>(() => {});

export function useActivePaper(source?: PaperSource, title?: string) {
  const publish = useContext(PaperContext);
  const { module, id, folder_id } = source ?? {};
  useEffect(() => {
    if (!module || !id || !title) return;
    publish({ source: { module, id, folder_id }, title });
    return () => publish(null);
  }, [publish, module, id, folder_id, title]);
}
