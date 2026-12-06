import { useEffect, useState } from "react";
import { deletePaper, fetchDeletionImpact } from "../../api";
import type { PaperDeletionImpact } from "../../types";

type DeletePaperDialogProps = {
  studyId: number;
  onClose: () => void;
  onDeleted: (keptAsLead: boolean) => void;
};

function plural(n: number, one: string, many = `${one}s`): string {
  return `${n} ${n === 1 ? one : many}`;
}

// What deleting this Paper takes with it, one line per kind of thing, skipping empties.
function impactLines(impact: PaperDeletionImpact): string[] {
  const lines: string[] = [];
  const claims = impact.contributions + impact.limitations;
  if (claims > 0) {
    const own = impact.reader_limitations > 0 ? `, including ${plural(impact.reader_limitations, "Limitation")} you wrote` : "";
    lines.push(
      `${plural(impact.contributions, "Contribution")} and ${plural(impact.limitations, "Limitation")}${own}`,
    );
  } else {
    lines.push("Its Extraction");
  }
  for (const board of impact.board_notes) {
    lines.push(`${plural(board.notes, "note")} on the ${board.board_name} board's canvas`);
  }
  if (impact.strings > 0) lines.push(`${plural(impact.strings, "String")} connected to those notes`);
  if (impact.references > 0) {
    const leads = impact.orphan_leads > 0 ? `, and ${plural(impact.orphan_leads, "Lead")} only this Paper pointed to` : "";
    lines.push(`${plural(impact.references, "Reference")}${leads}`);
  } else if (impact.orphan_leads > 0) {
    lines.push(`${plural(impact.orphan_leads, "Lead")} only this Paper pointed to`);
  }
  const files = [impact.has_pdf ? "the uploaded PDF" : null, impact.figures > 0 ? plural(impact.figures, "figure") : null]
    .filter(Boolean)
    .join(" and ");
  if (files) lines.push(files.charAt(0).toUpperCase() + files.slice(1));
  return lines;
}

export function DeletePaperDialog({ studyId, onClose, onDeleted }: DeletePaperDialogProps) {
  const [impact, setImpact] = useState<PaperDeletionImpact | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [deleting, setDeleting] = useState(false);

  useEffect(() => {
    let live = true;
    fetchDeletionImpact(studyId)
      .then((found) => live && setImpact(found))
      .catch((err: unknown) => live && setError(err instanceof Error ? err.message : String(err)));
    return () => {
      live = false;
    };
  }, [studyId]);

  useEffect(() => {
    function onKey(event: KeyboardEvent): void {
      if (event.key === "Escape" && !deleting) onClose();
    }
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [onClose, deleting]);

  async function confirm(): Promise<void> {
    if (impact === null) return;
    setDeleting(true);
    setError(null);
    try {
      await deletePaper(studyId);
      onDeleted(impact.kept_as_lead);
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err));
      setDeleting(false);
    }
  }

  return (
    <div className="research-modal-backdrop" onClick={() => !deleting && onClose()}>
      <div
        className="research-modal surface"
        role="alertdialog"
        aria-modal="true"
        aria-labelledby="research-delete-title"
        aria-describedby="research-delete-impact"
        onClick={(event) => event.stopPropagation()}
      >
        <h3 id="research-delete-title">Delete this paper?</h3>
        {impact === null && error === null && <p className="research-muted">Counting what goes with it…</p>}
        {impact !== null && (
          <div id="research-delete-impact" className="research-delete-impact">
            <p>
              <strong>{impact.title}</strong> will be deleted, along with:
            </p>
            <ul>
              {impactLines(impact).map((line) => (
                <li key={line}>{line}</li>
              ))}
            </ul>
            {impact.kept_as_lead && (
              <p className="research-muted">
                {plural(impact.cited_by, "other study", "other studies")} cite{impact.cited_by === 1 ? "s" : ""} it, so
                it stays in the Library as a Lead to keep their Lineage intact.
              </p>
            )}
            {impact.processing && (
              <p className="research-muted">It is being processed right now. Wait for that to finish first.</p>
            )}
            <p className="research-muted">This can't be undone.</p>
          </div>
        )}
        {error && <p className="research-error">{error}</p>}
        <div className="research-row research-row-end">
          <button type="button" className="nav-btn" onClick={onClose} disabled={deleting}>
            Cancel
          </button>
          <button
            type="button"
            className="nav-btn research-danger-btn"
            onClick={() => void confirm()}
            disabled={impact === null || impact.processing || deleting}
          >
            {deleting ? "Deleting…" : "Delete paper"}
          </button>
        </div>
      </div>
    </div>
  );
}
