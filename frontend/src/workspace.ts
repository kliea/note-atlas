export const workspaces = ["board", "research", "files", "review", "grammar", "learn", "progress"] as const;
export type Workspace = typeof workspaces[number];

export const WORKSPACE_LABELS: Record<Workspace, string> = {
  board: "Canvas",
  research: "Research",
  files: "Files",
  review: "Review",
  grammar: "Grammar",
  learn: "Learn",
  progress: "Progress",
};
