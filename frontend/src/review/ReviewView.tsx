import { useActivePaper } from "../focus/ActivePaper";
import { PaperTools } from "../components/PaperTools";
import { MiddleTruncate } from "../components/MiddleTruncate";
import { useCallback, useEffect, useRef, useState, type DragEvent } from "react";
import {
  deleteManuscript,
  fetchManuscript,
  fetchManuscripts,
  fetchSjrStatus,
  retryReview,
  runReview,
  uploadManuscript,
} from "../api";
import { AiScoreCard } from "./AiScoreCard";
import { AssessmentCard } from "./AssessmentCard";
import { SimilarityCard } from "./SimilarityCard";
import type { ManuscriptDetail, ManuscriptSummary, ReviewJob, SjrStatus } from "./types";
import { VenuesCard } from "./VenuesCard";
import "./review.css";

const POLL_MS = 2000;
const SELECTED_KEY = "review.selectedManuscript";

const STEP_LABELS: Record<string, string> = {
  parse: "Reading the file",
  related: "Searching related work",
  similarity: "Checking similarity",
  venues: "Finding venues",
  ai: "Estimating AI writing",
  assess: "Reviewer is reading (a few minutes)",
  done: "Done",
};

function message(error: unknown): string {
  return error instanceof Error ? error.message : String(error);
}

function active(job: ReviewJob | null | undefined): boolean {
  return job?.status === "queued" || job?.status === "running";
}

function readSelected(): number | null {
  try {
    const raw = window.localStorage.getItem(SELECTED_KEY);
    return raw ? Number(raw) : null;
  } catch {
    return null;
  }
}

function JobLine({ job, onRetry }: { job: ReviewJob | null; onRetry: () => void }) {
  if (!job) return null;
  if (job.status === "failed") {
    return (
      <p className="review-error" role="alert">
        {STEP_LABELS[job.step] ?? job.step} failed: {job.error}{" "}
        <button type="button" className="btn-ghost" onClick={onRetry}>
          Retry
        </button>
      </p>
    );
  }
  if (job.status === "done") return null;
  return (
    <p className="review-progress" role="status">
      <span className="review-spinner" aria-hidden /> {STEP_LABELS[job.step] ?? job.step}…
    </p>
  );
}

export function ReviewView() {
  const [manuscripts, setManuscripts] = useState<ManuscriptSummary[]>([]);
  const [selectedId, setSelectedId] = useState<number | null>(readSelected);
  const [detail, setDetail] = useState<ManuscriptDetail | null>(null);
  useActivePaper(detail && detail.id === selectedId ? { module: "review", id: detail.id } : undefined, detail?.title);
  const [sjr, setSjr] = useState<SjrStatus | null>(null);
  const [uploading, setUploading] = useState(false);
  const [dragging, setDragging] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const inputRef = useRef<HTMLInputElement>(null);

  const loadList = useCallback(async (): Promise<ManuscriptSummary[]> => {
    const list = await fetchManuscripts();
    setManuscripts(list);
    return list;
  }, []);

  const loadDetail = useCallback(async (id: number | null): Promise<void> => {
    if (id === null) {
      setDetail(null);
      return;
    }
    try {
      setDetail(await fetchManuscript(id));
    } catch {
      setDetail(null);
    }
  }, []);

  function select(id: number | null): void {
    setSelectedId(id);
    setError(null);
    try {
      if (id === null) window.localStorage.removeItem(SELECTED_KEY);
      else window.localStorage.setItem(SELECTED_KEY, String(id));
    } catch {
      // Remembering the selection is a convenience only.
    }
  }

  useEffect(() => {
    loadList()
      .then((list) => {
        if (list.length > 0 && !list.some((m) => m.id === selectedId)) select(list[0].id);
      })
      .catch((err: unknown) => setError(message(err)));
    fetchSjrStatus()
      .then(setSjr)
      .catch(() => setSjr(null));
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [loadList]);

  useEffect(() => {
    void loadDetail(selectedId);
  }, [selectedId, loadDetail]);

  // Poll while any run is in progress, so the list and the open report fill in step by step.
  const running = manuscripts.some((m) => active(m.job)) || active(detail?.job);
  useEffect(() => {
    if (!running) return;
    const timer = window.setInterval(() => {
      void loadList();
      void loadDetail(selectedId);
    }, POLL_MS);
    return () => window.clearInterval(timer);
  }, [running, selectedId, loadList, loadDetail]);

  async function upload(file: File | undefined): Promise<void> {
    if (!file) return;
    setUploading(true);
    setError(null);
    try {
      const created = await uploadManuscript(file);
      await loadList();
      select(created.id);
    } catch (err) {
      setError(message(err));
    } finally {
      setUploading(false);
      if (inputRef.current) inputRef.current.value = "";
    }
  }

  async function act(action: (id: number) => Promise<ManuscriptDetail>): Promise<void> {
    if (selectedId === null) return;
    setError(null);
    try {
      setDetail(await action(selectedId));
      await loadList();
    } catch (err) {
      setError(message(err));
    }
  }

  async function remove(): Promise<void> {
    if (detail === null) return;
    if (!window.confirm(`Delete "${detail.title}" and all its reports? The uploaded file is removed too.`)) return;
    try {
      await deleteManuscript(detail.id);
      const list = await loadList();
      select(list[0]?.id ?? null);
    } catch (err) {
      setError(message(err));
    }
  }

  function onDrop(event: DragEvent<HTMLElement>): void {
    event.preventDefault();
    setDragging(false);
    void upload(event.dataTransfer.files[0]);
  }

  const report = detail?.report ?? null;
  const busy = active(detail?.job);

  return (
    <div className="review">
      <div className="surface pane">
        <aside className="review-side" aria-label="Manuscripts">
          <div className="review-row review-head">
            <h2 className="review-title">Manuscripts</h2>
            <button type="button" className="btn" disabled={uploading} onClick={() => inputRef.current?.click()}>
              {uploading ? "Uploading…" : "Add"}
            </button>
            <input
              ref={inputRef}
              type="file"
              accept=".pdf,.docx"
              hidden
              onChange={(event) => void upload(event.target.files?.[0])}
            />
          </div>
          <p className="review-muted">PDF or Word drafts stay local. Review may send titles and keyphrases to OpenAlex.</p>
          <ul className="review-manuscripts">
            {manuscripts.map((m) => (
              <li key={m.id} className={m.id === selectedId ? "sel" : undefined}>
                <button type="button" onClick={() => select(m.id)}>
                  <span className="review-ms-title">{m.title}</span>
                  <small>
                    {active(m.job)
                      ? STEP_LABELS[m.job?.step ?? ""] ?? "Working"
                      : m.job?.status === "failed"
                        ? "Failed"
                        : new Date(m.created_at).toLocaleDateString()}
                  </small>
                </button>
              </li>
            ))}
          </ul>
        </aside>
      </div>

      <div className="surface pane">
        <section
          className={`review-main ${dragging ? "review-dragging" : ""}`}
          aria-label="Review Report"
          onDragOver={(event) => {
            if (event.dataTransfer.types.includes("Files")) {
              event.preventDefault();
              setDragging(true);
            }
          }}
          onDragLeave={(event) => {
            if (event.currentTarget === event.target) setDragging(false);
          }}
          onDrop={onDrop}
        >
          {error && (
            <p className="review-error" role="alert">
              {error}
            </p>
          )}
          {detail === null ? (
            <div className="review-empty">
              <h2>Review a Manuscript before you submit it</h2>
              <p className="review-muted">
                Add a PDF or Word draft. Atlas checks its similarity to papers you allow for comparison and related work on OpenAlex,
                estimates AI writing, suggests Scopus-indexed venues, and has a local model review it as a demanding peer
                reviewer would.
              </p>
              <button type="button" className="btn" onClick={() => inputRef.current?.click()}>
                Add a Manuscript
              </button>
            </div>
          ) : (
            <>
              <div className="review-row review-header">
                <div>
                  <h2 className="review-title">{detail.title}</h2>
                  <p className="review-muted">
                    <MiddleTruncate value={detail.filename} max={40} /> · {detail.word_count.toLocaleString()} words
                    {report ? ` · report from ${new Date(report.created_at).toLocaleString()}` : ""}
                  </p>
                </div>
                <div className="review-row">
                  <button type="button" className="btn-ghost" disabled={busy} onClick={() => void remove()}>
                    Delete
                  </button>
                  <button type="button" className="btn" disabled={busy} onClick={() => void act(runReview)}>
                    {busy ? "Reviewing…" : "Run again"}
                  </button>
                </div>
              </div>
              <PaperTools key={detail.id} source={{ module: "review", id: detail.id }} pdf={detail.kind === "pdf"} />
              <JobLine job={detail.job} onRetry={() => void act(retryReview)} />

              {report?.similarity && <SimilarityCard similarity={report.similarity} manuscript={detail} />}
              {report?.ai && <AiScoreCard ai={report.ai} />}
              {(report?.similarity || report?.venues) && (
                <VenuesCard venues={report?.venues ?? null} similarity={report?.similarity ?? null} sjr={sjr} onSjrImported={setSjr} />
              )}
              {report?.assessment && <AssessmentCard assessment={report.assessment} reviewer={report.models.reviewer} />}
            </>
          )}
        </section>
      </div>
    </div>
  );
}
