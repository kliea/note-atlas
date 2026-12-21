import { useMemo, useState } from "react";
import type { ManuscriptDetail, Similarity } from "./types";

// Distinct hues for up to eight sources; further sources reuse them.
// Values live in the --series-* tokens in index.css so both themes keep contrast.
const SOURCE_COLORS = Array.from({ length: 8 }, (_, i) => `var(--series-${i + 1})`);

export function sourceColor(index: number): string {
  return SOURCE_COLORS[index % SOURCE_COLORS.length];
}

type Piece = { text: string; source: string | null; kind: "exact" | "paraphrase" | null };

function pieces(text: string, ranges: { start: number; end: number; source: string; kind: "exact" | "paraphrase" }[]): Piece[] {
  const words = text.split(/\s+/).filter(Boolean);
  const owner: ({ source: string; kind: "exact" | "paraphrase" } | null)[] = words.map(() => null);
  for (const range of ranges) {
    for (let i = range.start; i < Math.min(range.end, words.length); i += 1) {
      if (owner[i] === null || owner[i]?.kind === "paraphrase") owner[i] = { source: range.source, kind: range.kind };
    }
  }
  const out: Piece[] = [];
  words.forEach((word, i) => {
    const current = owner[i];
    const last = out[out.length - 1];
    if (last && last.source === (current?.source ?? null) && last.kind === (current?.kind ?? null)) {
      last.text += ` ${word}`;
    } else {
      out.push({ text: (out.length ? " " : "") + word, source: current?.source ?? null, kind: current?.kind ?? null });
    }
  });
  return out;
}

export function SimilarityCard({ similarity, manuscript }: { similarity: Similarity; manuscript: ManuscriptDetail }) {
  const [focus, setFocus] = useState<string | null>(null);
  const [showText, setShowText] = useState(false);
  const colors = useMemo(
    () => Object.fromEntries(similarity.sources.map((s, i) => [s.key, sourceColor(i)])),
    [similarity.sources],
  );
  const bySection = useMemo(() => {
    const map = new Map<number, Similarity["matches"]>();
    for (const match of similarity.matches) {
      if (focus && match.source !== focus) continue;
      map.set(match.section, [...(map.get(match.section) ?? []), match]);
    }
    return map;
  }, [similarity.matches, focus]);

  return (
    <section className="review-card" aria-label="Similarity">
      <header className="review-card-head">
        <h3>Similarity</h3>
        <span className="review-big">{similarity.percent}%</span>
      </header>
      <p className="review-muted">
        Share of the Manuscript's words that match a source, word for word or as a close paraphrase. Compared against{" "}
        {similarity.library_papers} library papers included in this check and {similarity.openalex_abstracts} OpenAlex abstracts, not the
        whole web or other students' submissions as Turnitin does. Quotations and the reference list are left out.
      </p>
      {similarity.query.length > 0 && (
        <p className="review-muted">Sent to OpenAlex (keyphrases only): {similarity.query.join(" · ")}</p>
      )}
      {similarity.note && <p className="review-muted">{similarity.note}</p>}

      {similarity.sources.length === 0 ? (
        <p>No matching sources found.</p>
      ) : (
        <ol className="review-sources">
          {similarity.sources.map((source) => (
            <li key={source.key}>
              <button
                type="button"
                className={`review-source ${focus === source.key ? "sel" : ""}`}
                onClick={() => setFocus(focus === source.key ? null : source.key)}
                aria-pressed={focus === source.key}
              >
                <span className="review-swatch" style={{ background: colors[source.key] }} />
                <span className="review-source-title">
                  {source.title}
                  <small>
                    {[source.kind === "library" ? "Your library" : "OpenAlex", source.venue, source.year]
                      .filter(Boolean)
                      .join(" · ")}
                  </small>
                </span>
                <span className="review-source-pct">{source.percent}%</span>
              </button>
            </li>
          ))}
        </ol>
      )}

      {similarity.matches.length > 0 && (
        <button type="button" className="btn-ghost" onClick={() => setShowText(!showText)}>
          {showText ? "Hide highlighted text" : "Show highlighted text"}
        </button>
      )}
      {showText && (
        <div className="review-text">
          {/* Section -1 is the abstract, as the backend numbers it. */}
          {[{ head: "Abstract", text: manuscript.abstract }, ...manuscript.sections].map((section, i) => {
            const index = i - 1;
            if (!section.text) return null;
            return (
            <div key={index}>
              {section.head && <h5>{section.head}</h5>}
              <p>
                {pieces(section.text, bySection.get(index) ?? []).map((piece, i) =>
                  piece.source ? (
                    <mark
                      key={i}
                      className={piece.kind === "paraphrase" ? "review-para" : undefined}
                      style={{ ["--mark" as string]: colors[piece.source] }}
                      title={similarity.sources.find((s) => s.key === piece.source)?.title}
                    >
                      {piece.text}
                    </mark>
                  ) : (
                    <span key={i}>{piece.text}</span>
                  ),
                )}
              </p>
            </div>
            );
          })}
        </div>
      )}
    </section>
  );
}
