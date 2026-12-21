import { useEffect, useState } from "react";
import { fetchLearnGuide, type LearnTopic, type LearnGuide, type LearnEntry, type PaperSource } from "../api";
import { PaperWorkspace } from "../components/PaperWorkspace";
import "./learn.css";

const topics: Record<LearnTopic, [string, string]> = {
  methods: ["Methodology", "Trace the research question through the design, sampling decisions and analysis."],
  datasets: ["Datasets", "Inspect sources, sample sizes, variables, preparation and access conditions."],
  formulas: ["Formulas", "Read equations alongside the paper’s definitions and assumptions."],
  experiments: ["Experiments", "Follow the procedure, settings, comparisons and reported outcomes."],
  reproduction: ["Reproducibility", "Identify what you could repeat and which details you still need."],
};
type Props = { source: PaperSource; topic: LearnTopic };

export function LearnView() {
  return <PaperWorkspace title="Learn" Reader={Reader} />;
}

function Reader({ source }: { source: PaperSource }) {
  const [topic, setTopic] = useState<LearnTopic>("methods");
  return <div className="learn">
    <nav aria-label="Study areas" className="surface">
      {(Object.keys(topics) as LearnTopic[]).map((key, i) =>
        <button type="button" key={key} aria-pressed={topic === key} onClick={() => setTopic(key)}>
          <span>0{i + 1}</span>{topics[key][0]}
        </button>)}
    </nav>
    <Guide key={topic} topic={topic} source={source} />
  </div>;
}

function Guide({ source, topic }: Props) {
  const [data, setData] = useState<LearnGuide>();
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const [reload, setReload] = useState(0);
  const [filter, setFilter] = useState("");

  useEffect(() => {
    const controller = new AbortController();
    fetchLearnGuide(source, topic, false, controller.signal).then(result => {
      if (!controller.signal.aborted) setData(result);
    }).catch(e => { if (!controller.signal.aborted) setError(e.message); });
    return () => controller.abort();
  }, [source, topic, reload]);

  async function generate() {
    setBusy(true); setError(""); setFilter("");
    try { setData(await fetchLearnGuide(source, topic, true)); }
    catch (e) { setError(e instanceof Error ? e.message : "Please retry."); }
    finally { setBusy(false); }
  }

  return <article className="surface">
    <h3>{topics[topic][0]}</h3>
    <p>{topics[topic][1]}</p>
    {topic === "formulas" && <p className="learn-note">PDF extraction can lose signs, fractions and subscripts. Check the original before calculating.</p>}
    {error && <p role="alert">{error} {!data && <button className="btn-ghost" onClick={() => { setError(""); setReload(reload+1); }}>Retry</button>}</p>}
    {!data && !error && <p role="status">Finding evidence in this paper…</p>}
    {data && (data.passages.length === 0 ? <p>No matching passages found in the extracted text. Check the paper directly.</p> : <>
      <div className="learn-actions">
        <button className="btn" disabled={busy} onClick={generate}>{busy ? "Preparing guide…" : data.generated ? "Regenerate guide" : "Generate guide"}</button>
        <span>{data.passages.length} source passage{data.passages.length === 1 ? "" : "s"} · {data.fallback ? "Keyword fallback" : "Hybrid search"}</span>
      </div>
      {data.generated && <>
        <p className="learn-note">Quotes are checked against extracted text. Explanations and suggested actions come from the local model.</p>
        {data.rejected > 0 && <p role="status">{data.rejected} unsupported item(s) omitted.</p>}
        {topic === "reproduction" && <Assessment data={data} />}
        {topic === "datasets" && <select aria-label="Dataset detail" value={filter} onChange={e => setFilter(e.target.value)}>
          <option value="">All dataset details</option>{data.fields.map(f => <option key={f}>{f}</option>)}
        </select>}
        {data.fields.filter(field => !filter || filter === field).map(field => {
          const entries = data.entries.filter(item => item.field === field);
          return <section key={field}>
            <h4>{field}</h4>
            {!entries.length && <p className="learn-empty">Not established by the retrieved passages.</p>}
            {entries.map((entry, i) => <Finding key={i} entry={entry} guide={data}
              step={field === "Procedure" ? i + 1 : undefined} />)}
          </section>;
        })}
      </>}
      <section>
        <h4>Source passages</h4>
        {data.passages.map(p => <details key={p.ordinal}>
          <summary>{p.section} · Passage {p.ordinal}</summary><p>{p.body}</p>
        </details>)}
      </section>
    </>)}
  </article>;
}

function Finding({ entry, guide, step }: { entry: LearnEntry; guide: LearnGuide; step?: number }) {
  const passage = guide.passages.find(p => p.ordinal === entry.ordinal)!;
  const start = passage.body.indexOf(entry.quote);
  return <div className="learn-entry">
    <div className="learn-source">{step && <strong>Step {step} · </strong>}
      <span data-status={entry.status}>{entry.status}</span> {passage.section} · Passage {passage.ordinal}</div>
    {entry.field === "Equation" ? <pre>{entry.quote}</pre> : <blockquote>{entry.quote}</blockquote>}
    <p>{entry.explanation}</p>
    <p><b>Suggested next step</b> · {entry.next_step}</p>
    <details><summary>Read in context</summary>
      <p>{passage.body.slice(0,start)}<mark>{entry.quote}</mark>{passage.body.slice(start + entry.quote.length)}</p>
    </details>
  </div>;
}

function Assessment({ data }: { data: LearnGuide }) {
  const counts = { reported: 0, partial: 0, blocked: 0, unknown: 0 };
  for (const field of data.fields) {
    const states = data.entries.filter(e => e.field === field).map(e => e.status);
    counts[states.includes("blocked") ? "blocked" : states.includes("partial") ? "partial" : states.length ? "reported" : "unknown"]++;
  }
  return <div className="learn-assessment">
    <b>Evidence coverage</b>
    <p>{counts.reported} reported · {counts.partial} partial · {counts.blocked} blocked · {counts.unknown} unconfirmed</p>
    <small>Each category uses its least complete finding. Access, code and results have not been independently tested.</small>
  </div>;
}
