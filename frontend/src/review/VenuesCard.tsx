import { useRef, useState } from "react";
import { importSjr } from "../api";
import type { Similarity, SjrStatus, Venues } from "./types";

type Props = {
  venues: Venues | null;
  similarity: Similarity | null;
  sjr: SjrStatus | null;
  onSjrImported: (status: SjrStatus) => void;
};

export function SjrImport({ sjr, onImported }: { sjr: SjrStatus | null; onImported: (status: SjrStatus) => void }) {
  const inputRef = useRef<HTMLInputElement>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function upload(file: File | undefined): Promise<void> {
    if (!file) return;
    setBusy(true);
    setError(null);
    try {
      onImported(await importSjr(file));
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err));
    } finally {
      setBusy(false);
      if (inputRef.current) inputRef.current.value = "";
    }
  }

  return (
    <div className="review-sjr">
      <p className="review-muted">
        {sjr?.loaded
          ? `Journal list: ${sjr.venues.toLocaleString()} Scopus-indexed titles from SCImago ${sjr.year ?? ""}.`
          : "Venues need the SCImago journal list (Scopus-based, with quartiles by subject). Download the CSV from scimagojr.com → Journal Rankings → Download data, then import it here."}
      </p>
      <button type="button" className="btn-ghost" disabled={busy} onClick={() => inputRef.current?.click()}>
        {busy ? "Importing…" : sjr?.loaded ? "Replace journal list" : "Import SCImago CSV"}
      </button>
      <input ref={inputRef} type="file" accept=".csv" hidden onChange={(e) => void upload(e.target.files?.[0])} />
      {error && (
        <p className="review-error" role="alert">
          {error}
        </p>
      )}
    </div>
  );
}

export function VenuesCard({ venues, similarity, sjr, onSjrImported }: Props) {
  const matched = similarity?.sources.filter((s) => s.percent >= 1).slice(0, 5) ?? [];
  return (
    <section className="review-card" aria-label="Venues">
      <header className="review-card-head">
        <h3>Publications and venues</h3>
      </header>

      <h4>Sources this Manuscript matches</h4>
      {matched.length === 0 ? (
        <p className="review-muted">{similarity ? "None above 1%." : "Waiting for the similarity check."}</p>
      ) : (
        <ul className="review-list">
          {matched.map((source) => (
            <li key={source.key}>
              {source.title} {source.venue ? <em>({source.venue})</em> : null}: {source.percent}%
            </li>
          ))}
        </ul>
      )}

      <h4>Target venues (Scopus-indexed only)</h4>
      {venues === null ? (
        <p className="review-muted">Waiting for the venue search.</p>
      ) : venues.targets.length === 0 ? (
        <p className="review-muted">{venues.note ?? "No Scopus-indexed venues found among related works."}</p>
      ) : (
        <table className="review-table">
          <thead>
            <tr>
              <th>Venue</th>
              <th>Type</th>
              <th>Quartile</th>
              <th>Category</th>
              <th title="Related works found in this venue">Related</th>
            </tr>
          </thead>
          <tbody>
            {venues.targets.map((venue) => (
              <tr key={venue.issn}>
                <td>
                  {venue.title} <span className="review-chip scopus">Scopus</span>
                </td>
                <td>{venue.type ?? "journal"}</td>
                <td>
                  <span className={`review-chip q-${(venue.quartile ?? "none").toLowerCase()}`}>{venue.quartile ?? "–"}</span>
                </td>
                <td>{venue.category ?? "–"}</td>
                <td>{venue.related_works}</td>
              </tr>
            ))}
          </tbody>
        </table>
      )}
      {venues && venues.skipped_non_scopus > 0 && (
        <p className="review-muted">{venues.skipped_non_scopus} venues of related works were left out: not in the Scopus list.</p>
      )}
      <SjrImport sjr={sjr} onImported={onSjrImported} />
    </section>
  );
}
