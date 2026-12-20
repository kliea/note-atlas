import type {
  ApiStatus,
  AskMeta,
  ResearchAskMeta,
  ScholarlySource,
  Citation,
  Connection,
  ConnectionCreate,
  HealthResponse,
  LinkSuggestion,
  LlmPingResponse,
  Board,
  BoardCreate,
  BoardPatch,
  NoteCreate,
  NoteDetail,
  NotePatch,
  NoteSummary,
  Point,
  PointPatch,
  Claim,
  PaperDeletionImpact,
  ParentMark,
  ResearchFolder,
  StudyDetail,
  StudySummary,
} from "./types";
import type {
  ChunkPreviewResult,
  FileAsk,
  FilesAskDone,
  FilesSettings,
  FileDocument,
  FileFolder,
  FileJob,
  IndexStatus,
  ModelList,
  UploadResult,
} from "./files/types";
import type { ManuscriptDetail, ManuscriptSummary, SjrStatus } from "./review/types";

const API_BASE = import.meta.env.VITE_API_BASE ?? "http://127.0.0.1:8888";

export function studyFigureUrl(studyId: number, role: "framework" | "results"): string {
  return `${API_BASE}/research/studies/${studyId}/figure/${role}`;
}

export function studyPaperFigureUrl(studyId: number, number: number): string {
  return `${API_BASE}/research/studies/${studyId}/figures/${number}`;
}

export function studyPaperTableUrl(studyId: number, number: number): string {
  return `${API_BASE}/research/studies/${studyId}/tables/${number}`;
}

export function studyFileUrl(studyId: number): string {
  return `${API_BASE}/research/studies/${studyId}/file`;
}

async function requestJson<T>(path: string, init?: RequestInit): Promise<T> {
  const response = await fetch(`${API_BASE}${path}`, init);
  if (!response.ok) {
    let detail = `${path} failed: ${response.status}`;
    try {
      const body: unknown = await response.json();
      if (
        typeof body === "object" &&
        body !== null &&
        "detail" in body &&
        body.detail !== undefined
      ) {
        detail = String(body.detail);
      }
    } catch {
      // Keep the status line when the body is not JSON.
    }
    throw new Error(detail);
  }
  return (await response.json()) as T;
}

export function fetchHealth(): Promise<HealthResponse> {
  return requestJson<HealthResponse>("/health");
}

export function fetchLlmPing(): Promise<LlmPingResponse> {
  return requestJson<LlmPingResponse>("/llm/ping");
}

// The Board the canvas is showing. Note, String, import, and Ask calls are scoped to it,
// so the canvas code never has to thread a Board id through every call.
let activeBoardId: number | null = null;

export function setActiveBoard(id: number | null): void {
  activeBoardId = id;
}

function boardQuery(): string {
  return activeBoardId === null ? "" : `?board_id=${activeBoardId}`;
}

export function fetchBoards(): Promise<Board[]> {
  return requestJson<Board[]>("/boards");
}

export function createBoard(payload: BoardCreate): Promise<Board> {
  return requestJson<Board>("/boards", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload),
  });
}

export function patchBoard(id: number, payload: BoardPatch): Promise<Board> {
  return requestJson<Board>(`/boards/${id}`, {
    method: "PATCH",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload),
  });
}

export function openBoard(id: number): Promise<Board> {
  return requestJson<Board>(`/boards/${id}/open`, { method: "POST" });
}

export async function deleteBoard(id: number): Promise<void> {
  const response = await fetch(`${API_BASE}/boards/${id}`, { method: "DELETE" });
  if (!response.ok) {
    const body = (await response.json().catch(() => null)) as { detail?: unknown } | null;
    throw new Error(body?.detail ? String(body.detail) : `delete board failed: ${response.status}`);
  }
}

export function fetchNotes(): Promise<NoteSummary[]> {
  return requestJson<NoteSummary[]>(`/notes${boardQuery()}`);
}

export function fetchNote(id: number): Promise<NoteDetail> {
  return requestJson<NoteDetail>(`/notes/${id}`);
}

export function fetchSuggestions(id: number): Promise<LinkSuggestion[]> {
  return requestJson<LinkSuggestion[]>(`/notes/${id}/suggestions`);
}

export function createNote(payload: NoteCreate): Promise<NoteDetail> {
  return requestJson<NoteDetail>("/notes", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(activeBoardId === null ? payload : { ...payload, board_id: activeBoardId }),
  });
}

export function patchNote(id: number, payload: NotePatch): Promise<NoteDetail> {
  return requestJson<NoteDetail>(`/notes/${id}`, {
    method: "PATCH",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload),
  });
}

export function patchPoint(id: number, payload: PointPatch): Promise<Point> {
  return requestJson<Point>(`/points/${id}`, {
    method: "PATCH",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload),
  });
}

export async function deleteNote(id: number): Promise<void> {
  const response = await fetch(`${API_BASE}/notes/${id}`, { method: "DELETE" });
  if (!response.ok) {
    throw new Error(`delete note failed: ${response.status}`);
  }
}

export function fetchConnections(): Promise<Connection[]> {
  return requestJson<Connection[]>(`/connections${boardQuery()}`);
}

export function createConnection(payload: ConnectionCreate): Promise<Connection> {
  return requestJson<Connection>("/connections", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload),
  });
}

export async function deleteConnection(id: number): Promise<void> {
  const response = await fetch(
    `${API_BASE}/connections/${id}`,
    { method: "DELETE" },
  );
  if (!response.ok) {
    throw new Error(`delete connection failed: ${response.status}`);
  }
}

export async function downloadNoteExport(
  id: number,
  format: "json" | "markdown",
): Promise<void> {
  const response = await fetch(`${API_BASE}/notes/${id}/export?format=${format}`);
  if (!response.ok) {
    throw new Error(`export failed: ${response.status}`);
  }
  const blob = await response.blob();
  const extension = format === "json" ? "json" : "md";
  const url = URL.createObjectURL(blob);
  const link = document.createElement("a");
  link.href = url;
  link.download = `note-${id}.${extension}`;
  document.body.append(link);
  link.click();
  link.remove();
  URL.revokeObjectURL(url);
}

export async function importNoteFile(file: File): Promise<NoteDetail> {
  const text = await file.text();
  const name = file.name.toLowerCase();
  let payload: unknown;
  if (name.endsWith(".md") || name.endsWith(".markdown")) {
    payload = { format: "markdown", text };
  } else {
    payload = JSON.parse(text) as unknown;
  }
  return requestJson<NoteDetail>(`/notes/import${boardQuery()}`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload),
  });
}

type AskHandlers = {
  onMeta: (meta: AskMeta) => void;
  onToken: (text: string) => void;
  onError?: (detail: string) => void;
};

function isAskMeta(value: unknown): value is AskMeta {
  if (typeof value !== "object" || value === null) {
    return false;
  }
  const record = value as { grounded?: unknown; citations?: unknown };
  return typeof record.grounded === "boolean" && Array.isArray(record.citations);
}

function isCitation(value: unknown): value is Citation {
  if (typeof value !== "object" || value === null) {
    return false;
  }
  const record = value as Record<string, unknown>;
  return (
    typeof record.note_id === "number" &&
    typeof record.note_title === "string" &&
    (record.topic_id === null || typeof record.topic_id === "number") &&
    (record.topic_title === null || typeof record.topic_title === "string") &&
    typeof record.score === "number"
  );
}

function dispatchSse(event: string, raw: string, handlers: AskHandlers): void {
  if (!raw) {
    return;
  }
  const payload: unknown = JSON.parse(raw);
  if (event === "meta" && isAskMeta(payload)) {
    handlers.onMeta({
      grounded: payload.grounded,
      citations: payload.citations.filter(isCitation),
    });
    return;
  }
  if (
    event === "token" &&
    typeof payload === "object" &&
    payload !== null &&
    "text" in payload &&
    typeof payload.text === "string"
  ) {
    handlers.onToken(payload.text);
    return;
  }
  if (
    event === "error" &&
    typeof payload === "object" &&
    payload !== null &&
    "detail" in payload
  ) {
    handlers.onError?.(String(payload.detail));
  }
}

async function postSse(
  path: string,
  payload: unknown,
  onEvent: (event: string, raw: string) => void,
  signal?: AbortSignal,
): Promise<void> {
  const response = await fetch(`${API_BASE}${path}`, {
    method: "POST",
    headers: {
      "Content-Type": "application/json",
      Accept: "text/event-stream",
    },
    body: JSON.stringify(payload),
    signal,
  });
  if (!response.ok || response.body === null) {
    throw new Error(`ask failed: ${response.status}`);
  }

  const reader = response.body.getReader();
  const decoder = new TextDecoder();
  let buffer = "";
  while (true) {
    const { done, value } = await reader.read();
    buffer += decoder.decode(value, { stream: !done });
    buffer = buffer.replace(/\r\n/g, "\n");
    let split = buffer.indexOf("\n\n");
    while (split >= 0) {
      const block = buffer.slice(0, split);
      buffer = buffer.slice(split + 2);
      let eventName = "message";
      const dataLines: string[] = [];
      for (const line of block.split("\n")) {
        if (line.startsWith("event:")) {
          eventName = line.slice(6).trim();
        } else if (line.startsWith("data:")) {
          dataLines.push(line.slice(5).trimStart());
        }
      }
      onEvent(eventName, dataLines.join("\n"));
      split = buffer.indexOf("\n\n");
    }
    if (done) {
      break;
    }
  }
}

export async function streamAsk(
  question: string,
  handlers: AskHandlers,
  signal?: AbortSignal,
  noteIds?: number[],
): Promise<void> {
  const payload: { question: string; note_ids?: number[]; board_id?: number } = { question };
  if (activeBoardId !== null) {
    payload.board_id = activeBoardId;
  }
  if (noteIds && noteIds.length > 0) {
    payload.note_ids = noteIds;
  }
  await postSse("/ask", payload, (event, raw) => dispatchSse(event, raw, handlers), signal);
}

type ResearchAskHandlers = {
  onMeta: (meta: ResearchAskMeta) => void;
  onToken: (text: string) => void;
  onError: (detail: string) => void;
};

// Ask across Papers in one Folder: the ticked ones, or every Paper in the Folder when none are ticked.
export async function streamResearchAsk(
  question: string,
  studyIds: number[],
  folderId: number,
  handlers: ResearchAskHandlers,
  signal?: AbortSignal,
): Promise<void> {
  const payload = {
    question,
    study_ids: studyIds.length > 0 ? studyIds : null,
    folder_id: folderId,
  };
  await postSse(
    "/research/ask",
    payload,
    (event, raw) => {
      if (!raw) return;
      const data = JSON.parse(raw) as Record<string, unknown>;
      if (event === "meta") handlers.onMeta(data as unknown as ResearchAskMeta);
      else if (event === "token" && typeof data.text === "string") handlers.onToken(data.text);
      else if (event === "error") handlers.onError(String(data.detail));
    },
    signal,
  );
}

export type StudyFilter = "all" | "paper" | "lead";

export function uploadPapers(files: File[], folderId: number): Promise<StudySummary[]> {
  const body = new FormData();
  body.append("folder_id", String(folderId));
  for (const file of files) {
    body.append("files", file, file.name);
  }
  return requestJson<StudySummary[]>("/research/papers", { method: "POST", body });
}

export function fetchResearchFolders(): Promise<ResearchFolder[]> {
  return requestJson<ResearchFolder[]>("/research/folders");
}

export function createResearchFolder(name: string): Promise<ResearchFolder> {
  return requestJson<ResearchFolder>("/research/folders", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ name }),
  });
}

export function renameResearchFolder(id: number, name: string): Promise<ResearchFolder> {
  return requestJson<ResearchFolder>(`/research/folders/${id}`, {
    method: "PATCH",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ name }),
  });
}

export function deleteResearchFolder(id: number): Promise<void> {
  return requestNoContent(`/research/folders/${id}`, { method: "DELETE" });
}

export function fetchStudies(state: StudyFilter, q: string, folderId: number): Promise<StudySummary[]> {
  const params = new URLSearchParams({ state, q, folder_id: String(folderId) });
  return requestJson<StudySummary[]>(`/research/studies?${params.toString()}`);
}

export function renamePaper(studyId: number, title: string): Promise<StudyDetail> {
  return requestJson<StudyDetail>(`/research/studies/${studyId}/title`, {
    method: "PATCH",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ title }),
  });
}

export function movePaper(studyId: number, folderId: number): Promise<StudyDetail> {
  return requestJson<StudyDetail>(`/research/studies/${studyId}/folder`, {
    method: "PATCH",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ folder_id: folderId }),
  });
}

export function fetchStudy(id: number): Promise<StudyDetail> {
  return requestJson<StudyDetail>(`/research/studies/${id}`);
}

export function fetchDeletionImpact(id: number): Promise<PaperDeletionImpact> {
  return requestJson<PaperDeletionImpact>(`/research/studies/${id}/deletion-impact`);
}

export async function deletePaper(id: number): Promise<void> {
  const response = await fetch(`${API_BASE}/research/studies/${id}`, { method: "DELETE" });
  if (!response.ok) {
    let detail = `delete paper failed: ${response.status}`;
    try {
      const body = (await response.json()) as { detail?: unknown };
      if (body.detail !== undefined) detail = String(body.detail);
    } catch {
      // Keep the status line when the body is not JSON.
    }
    throw new Error(detail);
  }
}

export function retryStudy(id: number): Promise<StudyDetail> {
  return requestJson<StudyDetail>(`/research/studies/${id}/retry`, { method: "POST" });
}

export function addReaderLimitation(studyId: number, text: string): Promise<Claim> {
  return requestJson<Claim>(`/research/studies/${studyId}/claims`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ kind: "limitation", text }),
  });
}

export function keepClaim(id: number): Promise<Claim> {
  return requestJson<Claim>(`/research/claims/${id}/keep`, { method: "POST" });
}

export function editClaim(id: number, text: string): Promise<Claim> {
  return requestJson<Claim>(`/research/claims/${id}`, {
    method: "PATCH",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ text }),
  });
}

export async function deleteClaim(id: number): Promise<void> {
  const response = await fetch(`${API_BASE}/research/claims/${id}`, { method: "DELETE" });
  if (!response.ok) {
    throw new Error(`delete claim failed: ${response.status}`);
  }
}

export function fetchApiStatus(): Promise<ApiStatus> {
  return requestJson<ApiStatus>("/research/api-status");
}

export function setApiSource(source: ScholarlySource): Promise<ApiStatus> {
  return requestJson<ApiStatus>("/research/api-status", {
    method: "PUT",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ source }),
  });
}

export function setApiEnabled(enabled: boolean): Promise<ApiStatus> {
  return requestJson<ApiStatus>("/research/api-status", {
    method: "PUT",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ enabled }),
  });
}

export function decideIdentity(studyId: number, same: boolean): Promise<StudyDetail> {
  return requestJson<StudyDetail>(`/research/studies/${studyId}/identity`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ same }),
  });
}

export function retryResolution(studyId: number): Promise<StudyDetail> {
  return requestJson<StudyDetail>(`/research/studies/${studyId}/resolve`, { method: "POST" });
}

export function markParent(paperId: number, studyId: number, mark: ParentMark | null): Promise<StudyDetail> {
  return requestJson<StudyDetail>(`/research/studies/${paperId}/parents/${studyId}`, {
    method: "PUT",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ mark }),
  });
}

export function refreshParents(paperId: number): Promise<StudyDetail> {
  return requestJson<StudyDetail>(`/research/studies/${paperId}/parents/refresh`, { method: "POST" });
}

export function refreshLeads(paperId: number): Promise<StudyDetail> {
  return requestJson<StudyDetail>(`/research/studies/${paperId}/leads/refresh`, { method: "POST" });
}

export function sendClaimToBoard(
  claimId: number,
  centre: { x: number; y: number } | null,
  boardId: number | null = null,
): Promise<StudyDetail> {
  return requestJson<StudyDetail>(`/research/claims/${claimId}/send`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ ...(centre ?? {}), ...(boardId === null ? {} : { board_id: boardId }) }),
  });
}

// Strings to notes left behind on the old Board are cut.
export function moveNote(noteId: number, boardId: number): Promise<NoteDetail> {
  return requestJson<NoteDetail>(`/notes/${noteId}/move`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ board_id: boardId }),
  });
}

export function dismissLead(paperId: number, studyId: number, dismissed: boolean): Promise<StudyDetail> {
  return requestJson<StudyDetail>(`/research/studies/${paperId}/leads/${studyId}`, {
    method: "PUT",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ dismissed }),
  });
}

export function reextractPaper(paperId: number): Promise<StudyDetail> {
  return requestJson<StudyDetail>(`/research/studies/${paperId}/reextract`, { method: "POST" });
}

export function reextractAll(folderId: number): Promise<{ queued: number; busy: number }> {
  const params = new URLSearchParams({ folder_id: String(folderId) });
  return requestJson<{ queued: number; busy: number }>(`/research/reextract-all?${params.toString()}`, {
    method: "POST",
  });
}

// --- Files pipeline (lab RAG) ---------------------------------------------------

async function requestNoContent(path: string, init: RequestInit): Promise<void> {
  const response = await fetch(`${API_BASE}${path}`, init);
  if (!response.ok) {
    const body = (await response.json().catch(() => null)) as { detail?: unknown } | null;
    throw new Error(body?.detail ? String(body.detail) : `${path} failed: ${response.status}`);
  }
}

export function fetchFileFolders(): Promise<FileFolder[]> {
  return requestJson<FileFolder[]>("/files/folders");
}

export function createFileFolder(name: string): Promise<FileFolder> {
  return requestJson<FileFolder>("/files/folders", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ name }),
  });
}

export function renameFileFolder(id: number, name: string): Promise<FileFolder> {
  return requestJson<FileFolder>(`/files/folders/${id}`, {
    method: "PATCH",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ name }),
  });
}

export function deleteFileFolder(id: number): Promise<void> {
  return requestNoContent(`/files/folders/${id}`, { method: "DELETE" });
}

export function fetchFileDocuments(folderId: number): Promise<FileDocument[]> {
  return requestJson<FileDocument[]>(`/files/folders/${folderId}/documents`);
}

export function uploadFileDocuments(folderId: number, files: File[]): Promise<UploadResult> {
  const body = new FormData();
  for (const file of files) body.append("files", file);
  return requestJson<UploadResult>(`/files/folders/${folderId}/documents`, { method: "POST", body });
}

export function deleteFileDocument(id: number): Promise<void> {
  return requestNoContent(`/files/documents/${id}`, { method: "DELETE" });
}

export function fetchChunkPreview(documentId: number, limit = 20): Promise<ChunkPreviewResult> {
  return requestJson<ChunkPreviewResult>(`/files/documents/${documentId}/chunks?limit=${limit}`);
}

export function buildFileFolder(folderId: number): Promise<FileJob> {
  return requestJson<FileJob>(`/files/folders/${folderId}/build`, { method: "POST" });
}

export function fetchFileJob(jobId: number): Promise<FileJob> {
  return requestJson<FileJob>(`/files/jobs/${jobId}`);
}

export function clearFileIndex(folderId: number): Promise<void> {
  return requestNoContent(`/files/folders/${folderId}/index`, { method: "DELETE" });
}

export function fetchFilesStatus(): Promise<IndexStatus> {
  return requestJson<IndexStatus>("/files/status");
}

type FilesAskHandlers = {
  onToken: (text: string) => void;
  onDone: (done: FilesAskDone) => void;
  onError: (detail: string) => void;
};

// Ask the Files pipeline: one folder, several, or every folder when folderIds is null.
export async function streamFilesAsk(
  question: string,
  folderIds: number[] | null,
  handlers: FilesAskHandlers,
  signal?: AbortSignal,
  model?: string | null,
): Promise<void> {
  await postSse(
    "/files/ask",
    { question, folder_ids: folderIds, model: model ?? null },
    (event, raw) => {
      if (!raw) return;
      const data = JSON.parse(raw) as Record<string, unknown>;
      if (event === "token" && typeof data.text === "string") handlers.onToken(data.text);
      else if (event === "done") handlers.onDone(data as unknown as FilesAskDone);
      else if (event === "error") handlers.onError(String(data.detail));
    },
    signal,
  );
}

export function fetchFileAsks(): Promise<FileAsk[]> {
  return requestJson<FileAsk[]>("/files/asks");
}

export function clearFileAsks(): Promise<void> {
  return requestNoContent("/files/asks", { method: "DELETE" });
}

export function fetchFilesSettings(): Promise<FilesSettings> {
  return requestJson<FilesSettings>("/files/settings");
}

export function fetchFilesModels(): Promise<ModelList> {
  return requestJson<ModelList>("/files/models");
}

// --- Review workspace -------------------------------------------------------------

export function fetchManuscripts(): Promise<ManuscriptSummary[]> {
  return requestJson<ManuscriptSummary[]>("/review/manuscripts");
}

export function fetchManuscript(id: number): Promise<ManuscriptDetail> {
  return requestJson<ManuscriptDetail>(`/review/manuscripts/${id}`);
}

export function uploadManuscript(file: File): Promise<ManuscriptSummary> {
  const body = new FormData();
  body.append("file", file);
  return requestJson<ManuscriptSummary>("/review/manuscripts", { method: "POST", body });
}

export function runReview(id: number): Promise<ManuscriptDetail> {
  return requestJson<ManuscriptDetail>(`/review/manuscripts/${id}/run`, { method: "POST" });
}

export function retryReview(id: number): Promise<ManuscriptDetail> {
  return requestJson<ManuscriptDetail>(`/review/manuscripts/${id}/retry`, { method: "POST" });
}

export async function deleteManuscript(id: number): Promise<void> {
  const response = await fetch(`${API_BASE}/review/manuscripts/${id}`, { method: "DELETE" });
  if (!response.ok) throw new Error(`delete failed: ${response.status}`);
}

export function fetchSjrStatus(): Promise<SjrStatus> {
  return requestJson<SjrStatus>("/review/sjr");
}

export function importSjr(file: File): Promise<SjrStatus> {
  const body = new FormData();
  body.append("file", file);
  return requestJson<SjrStatus>("/review/sjr", { method: "POST", body });
}

export type PaperSource = { module: "research" | "review"; id: number; folder_id?: number };
export type PaperAnswer = {
  answer: string | null;
  citations?: number[];
  warning?: string;
  fallback: boolean;
  passages: { section: string; matched_by: "overview" | "both" | "semantic" | "keyword"; ordinal: number; title: string; citation: number; body: string }[];
};

function knowledgeRequest<T>(action: string, body: PaperSource) {
  return requestJson<T>(`/knowledge/${action}`, {
    method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body),
  });
}

export const paperStatus = (source: PaperSource) => knowledgeRequest<{ allowed: boolean; papers: { id: number; title: string }[] }>("status", source);
export const reusePaper = (source: PaperSource) => knowledgeRequest<{ created: boolean; id: number }>("reuse", source);
export const setComparison = (source: PaperSource, allowed: boolean) =>
  knowledgeRequest<{ allowed: boolean }>("comparison", Object.assign({}, source, { allowed }));
export const askPaper = (source: PaperSource, question: string, comparison_id?: number) =>
  knowledgeRequest<PaperAnswer>("ask", Object.assign({}, source, { question, comparison_id }));

export function grammarRequest<T>(action: "map" | "lesson" | "attempt", source: PaperSource, fields: Record<string, unknown> = {}) {
  return requestJson<T>(`/grammar/${action}`, {
    method: "POST", headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ ...source, ...fields }),
  });
}

export type LearnTopic = "methods" | "datasets" | "formulas" | "experiments" | "reproduction";
export type LearnEntry = {
  field: string; ordinal: number; quote: string; explanation: string;
  status: "reported" | "partial" | "blocked"; next_step: string;
};
export type LearnGuide = {
  fields: string[]; passages: { ordinal: number; section: string; body: string }[];
  entries: LearnEntry[]; rejected: number; generated: boolean; fallback: boolean;
};
export function fetchLearnGuide(source: PaperSource, topic: LearnTopic, generate: boolean, signal?: AbortSignal) {
  return requestJson<LearnGuide>("/learn/guide", {
    method: "POST", headers: { "Content-Type": "application/json" }, signal,
    body: JSON.stringify({ ...source, topic, generate }),
  });
}

export type FocusSettings = { focus: number; short: number; long: number; frequency: number };
export type FocusSession = {
  id: number; linked: number; title: string | null; document: string | null;
  workspace: string; started_ms: number; planned_ms: number;
  focused_ms: number | null; outcome: "completed" | "stopped" | null;
};
export type FocusClock = FocusSettings & {
  now: number; revision: number; phase: "idle" | "focus" | "short" | "long"; cycle: number;
  paused_ms: number | null; deadline: number | null; session: FocusSession | null;
};
export type StudyHistory = { count: number; total_ms: number; items: FocusSession[]; more: boolean };
export type FocusAction = "start" | "pause" | "resume" | "finish" | "skip" | "settings";

export function focusClock(command?: {
  action: FocusAction; revision: number; workspace: string; source?: PaperSource; settings?: FocusSettings;
}) {
  return requestJson<FocusClock>("/focus", command ? {
    method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(command),
  } : {});
}

export function focusHistory(before?: number, document?: string) {
  const query = new URLSearchParams();
  if (before) query.set("before", String(before));
  if (document) query.set("document", document);
  return requestJson<StudyHistory>(`/focus/history?${query}`);
}

export type Activity = {
  focus_ms: number; sessions: number; completed: number; quizzes: number;
  correct: number; writing: number; met: number; unassessed: number;
};
export type ProgressPaper = Activity & {
  digest: string; title: string; aliases: string[]; modules: string[]; source: PaperSource;
  guides: LearnTopic[]; checked: string[]; evidence: Record<string, string>;
};
export type ProgressReport = {
  today: string; totals: Activity; activity: Record<string, Activity>; unlinked_ms: number;
  papers: ProgressPaper[]; studied: number; unregistered: number; fields: string[];
};
export function fetchProgress(days: string, signal: AbortSignal) {
  const zone = Intl.DateTimeFormat().resolvedOptions().timeZone || "UTC";
  return requestJson<ProgressReport>(`/progress?${new URLSearchParams({ days, zone })}`, { signal });
}
export function setReproductionCheck(paper: ProgressPaper, field: string, checked: boolean) {
  return requestJson<{ checked: boolean }>("/progress/checks", {
    method: "PUT", headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ ...paper.source, digest: paper.digest, field, checked }),
  });
}
