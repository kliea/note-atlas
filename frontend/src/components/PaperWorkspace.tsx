import { useActivePaper } from "../focus/ActivePaper";
import { useEffect, useMemo, useState, type ComponentType } from "react";
import { fetchManuscripts, fetchResearchFolders, fetchStudies, type PaperSource } from "../api";
import "./paper-workspace.css";

type Item = { id: number; title: string };
function message(e: unknown) { return e instanceof Error ? e.message : "Unable to load. Please retry."; }

type Props = { title: string; Reader: ComponentType<{source: PaperSource}> };
export function PaperWorkspace({title, Reader}: Props) {
  const [folders, setFolders] = useState<Item[]>([]);
  const [library, setLibrary] = useState("");
  const [error, setError] = useState("");
  useEffect(() => {
    let live = true;
    fetchResearchFolders().then(items => {
      if (!live) return;
      setFolders(items.map(f => ({ id: f.id, title: f.name })));
      setLibrary(items.length ? String(items[0].id) : "review");
    }).catch(e => { if (live) { setError(message(e)); setLibrary("review"); } });
    return () => { live = false; };
  }, []);
  return <main className="paper-workspace">
    <header>
      <h2>{title}</h2>
      <select aria-label="Source library" value={library} onChange={e => setLibrary(e.target.value)}>
        {!library && <option value="">Loading…</option>}
        {folders.map(f => <option key={f.id} value={f.id}>Research · {f.title}</option>)}
        <option value="review">Review · Manuscripts</option>
      </select>
      {error && <span role="alert">{error}</span>}
      {library && <Library Reader={Reader} key={library} library={library} />}
    </header>
  </main>;
}

function Library({ library, Reader }: { library: string; Reader: Props["Reader"] }) {
  const [papers, setPapers] = useState<Item[]>();
  const [id, setId] = useState(0);
  const [error, setError] = useState("");
  const review = library === "review";
  const source = useMemo<PaperSource>(() => review
    ? { module: "review", id }
    : { module: "research", id, folder_id: Number(library) }, [review, id, library]);
  useEffect(() => {
    let live = true;
    const load = async () => {
      const items = review ? await fetchManuscripts() : await fetchStudies("paper", "", Number(library));
      if (live) { setPapers(items); setId(items[0]?.id ?? 0); }
    };
    load().catch(e => { if (live) setError(message(e)); });
    return () => { live = false; };
  }, [library, review]);
  useActivePaper(source, papers?.find(p => p.id === id)?.title);
  if (error) return <span role="alert">{error}</span>;
  if (!papers) return <span>Loading papers…</span>;
  if (!papers.length) return <span>Choose another collection or add a document in {review ? "Review" : "Research"}.</span>;
  return <>
    <select aria-label="Paper" value={id} onChange={e => setId(Number(e.target.value))}>
      {papers.map(p => <option key={p.id} value={p.id}>{p.title}</option>)}
    </select>
    <Reader key={id} source={source} />
  </>;
}
