import { useEffect, useState } from "react";
import { fetchProgress, setReproductionCheck, type ProgressPaper, type ProgressReport } from "../api";
import { useActivePaper } from "../focus/ActivePaper";
import "./progress.css";

const periods = { "7": "7 days", "30": "30 days", all: "All time" };
type Period = keyof typeof periods;
const time = (ms: number) => {
  const minutes = Math.floor(ms / 60000);
  return minutes >= 60 ? `${Math.floor(minutes / 60)}h ${minutes % 60}m` :
    minutes ? `${minutes}m ${Math.floor(ms / 1000) % 60}s` : ms > 0 && ms < 1000 ? "<1s" : `${Math.floor(ms / 1000)}s`;
};
const percent = (n: number, total: number) => total ? Math.round(100 * n / total) + "%" : "—";
const studied = (p: ProgressPaper) => Boolean(p.focus_ms || p.quizzes || p.writing);
const errorText = (e: unknown) => e instanceof Error ? e.message : "Could not load progress.";

export function ProgressView() {
  const [period, setPeriod] = useState<Period>("7");
  const [report, setReport] = useState<ProgressReport>();
  const [error, setError] = useState("");
  const [revision, setRevision] = useState(0);
  const [pending, setPending] = useState(false);
  useEffect(() => {
    if (pending) return;
    const controller = new AbortController();
    fetchProgress(period, controller.signal).then(data => {
      if (!controller.signal.aborted) setReport(data);
    }).catch(e => { if (!controller.signal.aborted) setError(errorText(e)); });
    return () => controller.abort();
  }, [period, revision, pending]);
  useEffect(() => {
    const refresh = () => { if (!document.hidden && !pending) setRevision(r => r + 1); };
    const timer = window.setInterval(refresh, 30000);
    document.addEventListener("visibilitychange", refresh);
    window.addEventListener("atlas-focus-change", refresh);
    return () => {
      clearInterval(timer);
      document.removeEventListener("visibilitychange", refresh);
      window.removeEventListener("atlas-focus-change", refresh);
    };
  }, [pending]);

  async function verify(paper: ProgressPaper, field: string, checked: boolean) {
    setPending(true); setError("");
    const previous = report;
    setReport(old => old && ({ ...old, papers: old.papers.map(p => p.digest !== paper.digest ? p : {
        ...p, checked: checked ? [...new Set([...p.checked, field])] : p.checked.filter(f => f !== field),
      }) }));
    try {
      await setReproductionCheck(paper, field, checked);
    } catch (e) { setReport(previous); setError(errorText(e)); }
    finally { setPending(false); }
  }

  return <main className="progress-page">
    <div className="progress-content">
      <div className="progress-head">
        <h2>Learning progress</h2>
        <div role="group" aria-label="Activity period">
          {(Object.keys(periods) as Period[]).map(key => <button key={key} disabled={pending}
            aria-pressed={key === period} onClick={() => {
              if (key !== period) { setReport(undefined); setPeriod(key); }
            }}>{periods[key]}</button>)}
        </div>
      </div>
      {error && <p role="alert">{error} <button className="btn-ghost" onClick={() => { setError(""); setRevision(r => r+1); }}>Retry</button></p>}
      {!report && !error && <p role="status">Loading progress…</p>}
      {report && <>
        <Overview report={report} period={period} />
        <Library report={report} verify={verify} pending={pending} />
      </>}
    </div>
  </main>;
}

function Overview({ report: r, period }: { report: ProgressReport; period: Period }) {
  const t = r.totals;
  const verified = r.papers.reduce((sum,p) => sum+p.checked.length, 0);
  const stats = [
    ["Study time", time(t.focus_ms), `${t.completed} completed · ${t.sessions-t.completed} stopped`],
    ["Paper coverage", `${r.studied} / ${r.papers.length}`, "Unique papers studied"],
    ["Quiz accuracy", percent(t.correct,t.quizzes), `${t.correct} correct in ${t.quizzes} attempts`],
    ["Writing practice", String(t.writing), `${t.met} met goal · ${t.writing-t.met-t.unassessed} to revise${t.unassessed ? " · "+t.unassessed+" unassessed" : ""}`],
    ["Reproducibility", `${verified} / ${r.fields.length*r.papers.length}`, "Steps you verified · all time"],
  ];
  return <>
    <div className="progress-stats">{stats.map(([name,value,hint]) => <section key={name}>
      <h3>{name}</h3><strong>{value}</strong><small>{hint}</small>
    </section>)}</div>
    <div className="progress-grid">
      <Trend report={r} period={period} />
      <section>
        <h3>Practice review</h3>
        {([["Comprehension",t.correct,t.quizzes],["Writing goals",t.met,t.writing-t.unassessed]] as const).map(([name,good,total]) =>
          <div className="progress-meter" key={name}>
            <div><span>{name}</span><b>{total ? `${good} / ${total}` : "No attempts"}</b></div>
            <progress aria-label={name} max={total || 1} value={good} />
          </div>)}
        <small>Retries count. Unassessed rewrites are excluded from goal scores. Writing verdicts come from the local model.</small>
      </section>
    </div>
    <details className="progress-notes"><summary>How activity is counted</summary>
      <p>Focus time counts when a session ends, on that local date. Pauses and breaks are excluded.
        General study and removed papers account for {time(r.unlinked_ms)}.</p>
      <p>Coverage counts registered Research papers and Review manuscripts with focus time or a submitted exercise.
        Identical files count once. Generating a guide alone does not count as studying.</p>
    </details>
    {r.unregistered > 0 && <p>{r.unregistered} older library entries are outside coverage. Open them in Research or Review to register them.</p>}
  </>;
}

function Trend({ report, period }: {report: ProgressReport; period: Period}) {
  const [selected, setSelected] = useState("");
  const days: string[] = [];
  const monthly = period === "all";
  const values: Record<string, number> = {};
  for (const [date, activity] of Object.entries(report.activity)) {
    const key = monthly ? date.slice(0,7) : date;
    values[key] = (values[key] ?? 0) + activity.focus_ms;
  }
  const date = new Date(report.today+"T00:00:00Z");
  if (monthly) date.setUTCDate(1);
  const earliest = Object.keys(values).sort()[0] ?? report.today.slice(0,7);
  while (monthly ? date.toISOString().slice(0,7) >= earliest : days.length < Number(period)) {
    days.unshift(date.toISOString().slice(0,monthly ? 7 : 10));
    if (monthly) date.setUTCMonth(date.getUTCMonth()-1);
    else date.setUTCDate(date.getUTCDate()-1);
  }
  const label = (day: string) => new Date(day+(monthly ? "-01" : "")+"T00:00:00Z").toLocaleDateString(undefined,
    { month:"short", day:monthly ? undefined : "numeric", year:monthly ? "numeric" : undefined, timeZone:"UTC" });
  const peak = Math.max(1,...Object.values(values));
  const point = days.includes(selected) ? selected : days[days.length-1];
  return <section className="progress-trend">
    <div className="progress-head"><h3>{monthly ? "Monthly" : "Daily"} focus</h3>
      <span aria-live="polite">{label(point)} · {time(values[point] ?? 0)}</span></div>
    <div className="progress-bars">
      {days.map(day => <button key={day} aria-pressed={day===point} aria-label={label(day)+" · "+time(values[day] ?? 0)}
        onFocus={() => setSelected(day)} onClick={() => setSelected(day)} onMouseEnter={() => setSelected(day)}>
        <span style={{height: Math.max(2, (values[day] ?? 0)/peak*100)+"%"}} data-empty={!values[day]}/>
      </button>)}
    </div>
    <div className="progress-head"><small>{label(days[0])}</small><small>{label(days[days.length-1])}</small></div>
  </section>;
}

type LibraryProps = { report: ProgressReport; pending: boolean;
  verify: (paper: ProgressPaper, field: string, checked: boolean) => Promise<void> };

function Library({ report, verify, pending }: LibraryProps) {
  const [query, setQuery] = useState("");
  const [filter, setFilter] = useState("all");
  const [selected, setSelected] = useState("");
  const papers = report.papers.filter(p => [p.title,...p.aliases].some(s => s.toLowerCase().includes(query.toLowerCase().trim())))
    .filter(p => filter === "all" || (filter === "studied" && studied(p)) || (filter === "new" && !studied(p)) ||
      (filter === "practice" && (p.quizzes > p.correct || p.writing-p.unassessed > p.met)) ||
      (filter === "open" && p.checked.length < report.fields.length))
    .sort((a,b) => b.focus_ms-a.focus_ms || b.quizzes+b.writing-a.quizzes-a.writing || a.title.localeCompare(b.title));
  const paper = papers.find(p => p.digest === selected);
  useActivePaper(paper?.source,paper?.title);
  return <section className="progress-papers">
    <div className="progress-head">
      <h3>Paper breakdown · {papers.length}</h3>
      <div className="progress-search">
        <input type="search" placeholder="Find a paper" aria-label="Find a paper" value={query} onChange={e => setQuery(e.target.value)} />
        <select aria-label="Filter papers" value={filter} onChange={e => setFilter(e.target.value)}>
          <option value="all">All papers</option><option value="studied">Studied</option>
          <option value="new">No activity</option><option value="practice">Misses or revisions</option>
          <option value="open">Open replication steps</option>
        </select>
      </div>
    </div>
    {!papers.length ? <p>{report.papers.length ? "No papers match these filters." : "Add a paper in Research or Review to begin."}</p> :
      <div className="progress-table"><table>
        <thead><tr>{["Paper","Focus","Quiz correct","Writing goals met","Steps verified"].map(h => <th key={h}>{h}</th>)}</tr></thead>
        {papers.map(p => <tbody key={p.digest}>
          <tr data-active={p === paper}>
            <td><button aria-expanded={p===paper} onClick={() => setSelected(p===paper ? "" : p.digest)}>
              {p === paper ? "−" : "+"} {p.title}</button>
              <small>{p.modules.join(" · ")} · {p.guides.length} Learn guides</small></td>
            <td>{time(p.focus_ms)}</td><td>{p.quizzes ? `${p.correct} / ${p.quizzes}` : "—"}</td>
            <td>{p.writing > p.unassessed ? `${p.met} / ${p.writing-p.unassessed}` : "—"}</td>
            <td>{p.checked.length} / {report.fields.length}</td>
          </tr>
          {p===paper && <tr><td colSpan={5}><div className="progress-detail">
            <h4>Reproducibility · all time</h4>
            <p>Check steps you have verified yourself. Labels show what Learn found in the paper.</p>
            {!p.guides.includes("reproduction") && <p>Generate a Reproducibility guide in Learn for evidence labels.</p>}
            <div className="progress-checks">
              {report.fields.map(field => <label key={field}>
                <input type="checkbox" disabled={pending} checked={p.checked.includes(field)}
                  onChange={e => void verify(p,field,e.target.checked)} />
                {field}<small>{p.evidence[field] ?? "No guide"}</small>
              </label>)}
            </div>
            <small>{p.sessions} focus sessions in this period. Start the floating timer to study this paper.</small>
          </div></td></tr>}
        </tbody>)}
      </table></div>}
  </section>;
}
