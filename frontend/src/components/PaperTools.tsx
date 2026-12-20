import { useEffect, useState } from "react";
import { askPaper, fetchResearchFolders, paperStatus, reusePaper, setComparison } from "../api";
import type { PaperAnswer, PaperSource } from "../api";
import type { ResearchFolder } from "../types";
import "./paper-tools.css";

export function PaperTools({ source, pdf = true }: { source: PaperSource; pdf?: boolean }) {
  const [folders, setFolders] = useState<ResearchFolder[]>([]);
  const [destination, setDestination] = useState("");
  const [allowed, setAllowed] = useState<boolean>();
  const [papers, setPapers] = useState<{id: number; title: string}[]>([]);
  const [comparison, setSelectedPaper] = useState("");
  const [busy, setBusy] = useState(false);
  const [message, setMessage] = useState("");
  const [question, setQuestion] = useState("");
  const [result, setResult] = useState<PaperAnswer>();
  const research = source.module === "research";
  const { id, folder_id } = source;

  useEffect(() => {
    let live = true;
    const load = async () => {
      if (research) {
        const status = await paperStatus({ module: "research", id, folder_id });
        if (live) setAllowed(status.allowed);
      } else {
        const status = await paperStatus({ module: "review", id });
        if (live) setPapers(status.papers);
        if (!pdf) return;
        const items = await fetchResearchFolders();
        if (live) setFolders(items);
      }
    };
    load().catch(error => { if (live) setMessage(error.message); });
    return () => { live = false; };
  }, [id, folder_id, pdf, research]);

  async function run(action: () => Promise<void>) {
    setBusy(true);
    setMessage("");
    try { await action(); }
    catch (error) { setMessage(error instanceof Error ? error.message : "Please retry."); }
    finally { setBusy(false); }
  }

  async function reuse() {
    const response = await reusePaper(research ? source : { ...source, folder_id: Number(destination) });
    const target = research ? "Review" : "the selected Research folder";
    setMessage(response.created ? `Added to ${target}. Processing has started.` : `Already in ${target}.`);
  }

  return <details className="paper-tools">
    <summary>Ask full text{pdf && (research ? " · Use in Review" : " · Add to Research")}</summary>
    {!research && <select aria-label="Comparison paper" value={comparison} disabled={busy}
      onChange={event => { setSelectedPaper(event.target.value); setResult(undefined); }}>
      <option value="">This manuscript only</option>
      {papers.map(p => <option key={p.id} value={p.id}>Compare with {p.title}</option>)}
    </select>}
    <form onSubmit={event => {
      event.preventDefault();
      setResult(undefined);
      void run(async () => setResult(await askPaper(source, question.trim(), Number(comparison) || undefined)));
    }}>
      <input aria-label="Question about this document" maxLength={1000} value={question}
        placeholder={comparison ? "Ask about both documents" : "Ask about this document only"} onChange={event => setQuestion(event.target.value)} />
      <button className="btn" disabled={busy || !question.trim()}>Ask</button>
    </form>
    {result && <div className="paper-evidence">
      {result.fallback && <p role="status">Semantic search unavailable. Showing keyword matches only.</p>}
      <p>{result.warning || result.answer || "No supported answer found. Try terms from the paper."}
        {result.citations && <strong> · Sources {result.citations.join(", ")}</strong>}</p>
      {result.passages.map(p => <details key={p.citation} open={result.citations?.includes(p.citation)}>
        <summary>[{p.citation}] {p.title} · {p.section} · Passage {p.ordinal}</summary>
        <small>{p.matched_by === "overview" ? "Opening summary" : p.matched_by === "both" ? "Keyword and semantic match" : p.matched_by === "semantic" ? "Semantic match" : "Keyword match"}</small><p>{p.body}</p>
      </details>)}
    </div>}
    {pdf && <>
      <p>{research ? "Creates an independent manuscript. Review may send the title and keyphrases to OpenAlex."
        : "Adds an independent PDF to the selected folder. Research may look up scholarly metadata."}</p>
      <div className="paper-actions">
        {!research && <select aria-label="Destination research folder" value={destination}
          onChange={event => { setDestination(event.target.value); setMessage(""); }}>
          <option value="">Choose folder</option>
          {folders.map(f => <option key={f.id} value={f.id}>{f.name}</option>)}
        </select>}
        <button className="btn-ghost" disabled={busy || (!research && !destination)}
          onClick={() => void run(reuse)}>{research ? "Use in Review" : "Add to Research"}</button>
      </div>
    </>}
    {research && <label><input type="checkbox" disabled={busy || allowed === undefined}
      checked={allowed ?? false} onChange={() => void run(async () => {
        setAllowed((await setComparison(source, !allowed)).allowed);
      })} /> Allow Review to compare this paper in questions and future reports</label>}
    <div role="status">{busy ? "Working…" : message}</div>
  </details>;
}
