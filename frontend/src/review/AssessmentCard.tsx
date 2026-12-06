import type { Assessment, Tier } from "./types";

const TIER_LABELS: Record<Tier, string> = {
  q1_ready: "Q1-ready",
  q1_with_major_revision: "Q1 with major revision",
  mid_tier_journal: "Mid-tier journal",
  conference_or_workshop: "Conference or workshop",
  not_ready: "Not ready",
};

const VERDICT_LABELS = {
  supported: "Supported",
  weakly_supported: "Weakly supported",
  unsupported: "Unsupported",
} as const;

// Models sometimes write inline LaTeX ("$DocLeak_{crit}$"); show it as plain text.
function plain(text: string): string {
  return text.replace(/\$(?![\d\s])([^$\n]+?)\$/g, (_, math: string) =>
    math.replace(/_\{([^}]*)\}/g, "_$1").replace(/\\([A-Za-z]+)/g, "$1"),
  );
}

// Reports made before the prompt said to skip venue fit can name the schema field itself.
const CANNOT_JUDGE_LABELS: Record<string, string> = {
  venue_fit: "Venue fit: no SCImago journal list was loaded.",
};

function hasContent(text: string | null | undefined): text is string {
  return !!text && !/^(none|n\/a|nothing)\.?$/i.test(text.trim());
}

export function AssessmentCard({ assessment, reviewer }: { assessment: Assessment; reviewer?: string }) {
  const { readiness, criticisms, contributions, research_gap, cannot_judge, venue_fit } = assessment;
  return (
    <section className="review-card" aria-label="Reviewer assessment">
      <header className="review-card-head">
        <h3>Reviewer assessment</h3>
        <span className={`review-tier tier-${readiness.tier}`}>{TIER_LABELS[readiness.tier] ?? readiness.tier}</span>
      </header>
      <p className="review-muted">
        A readiness judgement from a local model{reviewer ? ` (${reviewer})` : ""}, not a prediction of acceptance.
      </p>
      <ul className="review-list">
        {readiness.reasons.map((reason) => (
          <li key={reason}>{plain(reason)}</li>
        ))}
      </ul>

      <h4>What a peer reviewer would raise</h4>
      {criticisms.length === 0 ? (
        <p className="review-muted">No criticisms returned.</p>
      ) : (
        <ol className="review-criticisms">
          {criticisms.map((item, index) => (
            <li key={`${index}-${item.issue}`}>
              <div className="review-row">
                <span className={`review-chip sev-${item.severity}`}>{item.severity}</span>
                <strong>{plain(item.issue)}</strong>
              </div>
              <p>{plain(item.why_it_matters)}</p>
              <p className="review-fix">
                <span>Fix:</span> {plain(item.fix)}
              </p>
            </li>
          ))}
        </ol>
      )}

      <h4>Contributions</h4>
      <ul className="review-contributions">
        {contributions.map((item, index) => (
          <li key={`${index}-${item.contribution}`}>
            <div className="review-row">
              <span className={`review-chip verdict-${item.verdict}`}>{VERDICT_LABELS[item.verdict] ?? item.verdict}</span>
              <span>{plain(item.contribution)}</span>
            </div>
            {hasContent(item.missing) && <p className="review-muted">Missing: {plain(item.missing)}</p>}
          </li>
        ))}
      </ul>

      <h4>
        Research gap <span className={`review-chip gap-${research_gap.status}`}>{research_gap.status}</span>
      </h4>
      <p>{plain(research_gap.assessment)}</p>
      <p className="review-fix">
        <span>A stronger gap needs:</span> {plain(research_gap.stronger_gap_needs)}
      </p>

      {venue_fit && venue_fit.length > 0 && (
        <>
          <h4>Venues the reviewer would aim for</h4>
          <ul className="review-list">
            {venue_fit.map((item) => (
              <li key={item.venue}>
                <strong>{item.venue}</strong>: {plain(item.why)}
              </li>
            ))}
          </ul>
        </>
      )}

      {cannot_judge.length > 0 && (
        <>
          <h4>What it could not judge</h4>
          <ul className="review-list review-muted">
            {cannot_judge.map((item) => (
              <li key={item}>{CANNOT_JUDGE_LABELS[item] ?? plain(item)}</li>
            ))}
          </ul>
        </>
      )}
    </section>
  );
}
