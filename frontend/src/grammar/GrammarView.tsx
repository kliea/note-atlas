import { useEffect, useState } from "react";
import { grammarRequest } from "../api";
import type { PaperSource } from "../api";
import "./grammar.css";

import { PaperWorkspace } from "../components/PaperWorkspace";
type Sentence = {
  text: string; section: string; first: number; last: number; anchor: string; role: string;
  signals: { label: string; cue: string }[];
};
type Feedback = { response: string } & (
  | { kind: "comprehension"; correct: boolean; answer: string; evidence: string; explanation: string }
  | { kind: "writing"; verdict: string; grammar: string; meaning: string; clarity: string; next_step: string }
);
type Lesson = {
  id: number; structure: string; tense_voice: string; rhetorical_move: string; rationale: string;
  improvement: string; revision: string; question: string; options: string[]; writing_task: string;
  context: { section: string; ordinal: number; body: string }[]; fallback: boolean; history: Feedback[];
};
function message(e: unknown) { return e instanceof Error ? e.message : "Unable to load. Please retry."; }

export function GrammarView() {
  return <PaperWorkspace title="Grammar" Reader={Reader} />;
}

function Reader({ source }: { source: PaperSource }) {
  const [items, setItems] = useState<Sentence[]>();
  const [index, setIndex] = useState(0);
  const [filter, setFilter] = useState("");
  const [error, setError] = useState("");
  const [reload, setReload] = useState(0);
  useEffect(() => {
    let live = true;
    grammarRequest<Sentence[]>("map", source).then(rows => { if (live) setItems(rows); })
      .catch(e => { if (live) setError(message(e)); });
    return () => { live = false; };
  }, [source, reload]);
  if (error) return <div role="alert">{error} <button className="btn" onClick={() => { setError(""); setReload(reload+1); }}>Retry</button></div>;
  if (!items) return <span>Mapping sentences…</span>;
  if (!items.length) return <span>No complete sentences found. Check the parsed text.</span>;
  const roles = [...new Set(items.map(s => s.role))];
  const rows = items.filter(s => !filter || s.role === filter);
  const sentence = rows[index] ?? rows[0];
  return <div className="grammar grammar-layout">
    <aside className="surface">
      <h3>Rhetorical map</h3>
      <select aria-label="Rhetorical role" value={filter} onChange={e => { setFilter(e.target.value); setIndex(0); }}>
        <option value="">All sentences · {items.length}</option>
        {roles.map(role => <option key={role}>{role}</option>)}
      </select>
      <p className="muted">Estimates from wording and section headings</p>
      <div className="grammar-list">
        {rows.map((s,i) => <button key={s.anchor} aria-pressed={sentence === s} onClick={() => setIndex(i)}>
          <small>{s.section} · {s.role}</small><span>{s.text}</span>
        </button>)}
      </div>
    </aside>
    {sentence && <Study key={sentence.anchor} sentence={sentence} source={source} />}
  </div>;
}

function Study({ sentence: s, source }: { sentence: Sentence; source: PaperSource }) {
  const [lesson, setLesson] = useState<Lesson>();
  const [tab, setTab] = useState("Analysis");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [draft, setDraft] = useState("");
  const [choice, setChoice] = useState("");
  const [feedback, setFeedback] = useState<Feedback>();
  async function submit() {
    setBusy(true); setError("");
    try {
      if (!lesson) {
        setLesson(await grammarRequest<Lesson>("lesson", source, { anchor: s.anchor }));
      } else {
        const result = await grammarRequest<Feedback>("attempt", source, {
          anchor: s.anchor, lesson_id: lesson.id, kind: tab.toLowerCase(),
          response: tab === "Writing" ? draft : choice,
        });
        setFeedback(result);
        setLesson({ ...lesson, history: [result, ...lesson.history].slice(0,10) });
      }
    } catch (e) { setError(message(e)); }
    finally { setBusy(false); }
  }
  return <article className="surface">
    <small>{s.section} · Passage {s.first}{s.last !== s.first && "–" + s.last}</small>
    <blockquote>{s.text}</blockquote>
    <div className="grammar-signals"><strong>{s.role}</strong>
      {s.signals.map(x => <span key={x.label}>{x.label} · “{x.cue}”</span>)}
    </div>
    {!lesson ? <>
      <p>Explore sentence structure, the author’s purpose and ways to revise this sentence. Practice with two questions based on your paper.</p>
      <button className="btn" disabled={busy} onClick={submit}>{busy ? "Preparing lesson…" : "Prepare lesson"}</button>
    </> : <>
      <nav aria-label="Lesson">
        {["Analysis","Comprehension","Writing"].map(t => <button key={t} className="btn-ghost" disabled={busy}
          aria-pressed={tab === t} onClick={() => { setTab(t); setFeedback(undefined); setError(""); }}>{t}</button>)}
      </nav>
      {tab === "Analysis" ? <>
        <h3>{lesson.rhetorical_move}</h3><p>{lesson.rationale}</p>
        <h3>Clause structure</h3><p>{lesson.structure}</p>
        <h3>Tense and voice</h3><p>{lesson.tense_voice}</p>
        <details><summary>Suggested revision</summary><p>{lesson.revision}</p><p>{lesson.improvement}</p></details>
      </> : <form onSubmit={e => { e.preventDefault(); void submit(); }}>
        {tab === "Comprehension" ? <fieldset disabled={busy}>
          <legend>{lesson.question}</legend>
          {lesson.options.map((option,i) => <label key={i}><input type="radio" name="option" checked={choice === String(i)}
            onChange={() => { setChoice(String(i)); setFeedback(undefined); }} /> {option}</label>)}
        </fieldset> : <label>{lesson.writing_task}
          <textarea disabled={busy} rows={5} maxLength={2500} value={draft} placeholder="Write your revision…"
            onChange={e => { setDraft(e.target.value); setFeedback(undefined); }} /></label>}
        <button className="btn" disabled={busy || !(tab === "Writing" ? draft.trim() : choice)}>{busy ? "Checking…" : "Check answer"}</button>
        {feedback && <div role="status"><Result result={feedback} /></div>}
      </form>}
      {lesson.context.length > 0 && <details><summary>Related passages · {lesson.context.length}</summary>
        {lesson.context.map(p => <section key={p.ordinal}><small>{p.section} · Passage {p.ordinal}</small><p>{p.body}</p></section>)}
      </details>}
      {lesson.fallback && <p>Semantic search was unavailable. Context uses keyword matches.</p>}
      {lesson.history.length > 0 && <details><summary>Recent attempts · {lesson.history.length}</summary>
        {lesson.history.map((f,i) => <section key={i}><p>{f.response}</p><Result result={f} /></section>)}
      </details>}
      <p className="muted">Local model feedback can be wrong. Check it against the original sentence. Your paper stays unchanged.</p>
    </>}
    {error && <p role="alert">{error}</p>}
  </article>;
}

function Result({ result: r }: { result: Feedback }) {
  return r.kind === "comprehension" ? <>
    <h3>{r.correct ? "Correct" : "Try again"}</h3><p>{r.answer}</p><q>{r.evidence}</q><p>{r.explanation}</p>
  </> : <>
    <h3>{r.verdict}</h3><p><b>Meaning</b> · {r.meaning}</p><p><b>Grammar</b> · {r.grammar}</p>
    <p><b>Clarity</b> · {r.clarity}</p><p><b>Next step</b> · {r.next_step}</p>
  </>;
}
