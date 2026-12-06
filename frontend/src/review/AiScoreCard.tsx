import type { AiScore } from "./types";

export const AI_WARNING =
  "Estimate only. Not evidence of misconduct. Less reliable for non-native English and heavily edited text.";

export function AiScoreCard({ ai }: { ai: AiScore }) {
  const high = ai.passages.filter((p) => p.percent >= 70).length;
  return (
    <section className="review-card" aria-label="AI-writing estimate">
      <header className="review-card-head">
        <h3>AI-writing estimate</h3>
        <span className="review-big">{ai.percent}%</span>
      </header>
      <p className="review-warning" role="note">
        {AI_WARNING}
      </p>
      <p className="review-muted">
        How predictable the wording is to a local model ({ai.observer}), measured on {ai.sampled_windows} passages: AI text
        tends to pick the model's top-ranked next word more often and vary sentence length less. This is not Turnitin's
        trained detector.
      </p>
      <p className="review-muted">
        {ai.calibrated && ai.calibration_accuracy !== null
          ? `On this machine's test set (${ai.calibration_passages} passages: pre-2023 papers vs unedited text from local models) it was right ${Math.round(
              ai.calibration_accuracy * 100,
            )}% of the time. Expect less on text from other AI tools or text a person has edited.`
          : "Not calibrated on this machine yet (run python -m app.review.calibrate), so the percentage uses rough defaults."}
      </p>
      <div className="review-buckets" aria-label="Where the actual next word ranked">
        {(
          [
            ["Model's first pick", ai.buckets.top1],
            ["Top 2–5", ai.buckets.top5],
            ["Top 6–20", ai.buckets.top20],
            ["Not in top 20", ai.buckets.rest],
          ] as const
        ).map(([label, value]) => (
          <div key={label}>
            <div className="review-bar" style={{ ["--w" as string]: `${Math.round(value * 100)}%` }} />
            <small>
              {label}: {Math.round(value * 100)}%
            </small>
          </div>
        ))}
      </div>
      <p className="review-muted">
        {high} of {ai.passages.length} passages scored 70% or more.
      </p>
      {ai.note && <p className="review-muted">{ai.note}</p>}
    </section>
  );
}
