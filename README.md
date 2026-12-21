# Note Atlas

Local-first spatial notebook. Capture a thought on the canvas; on save a local LLM extracts topics and suggests context for terse points, keeping your wording as written, and related notes offer a faint string you can accept. Ask with a lasso. Paper text and the shared search index stay local. Model setup can download weights. Scholarly lookups can send bibliographic metadata, and Review can send the manuscript title and keyphrases to OpenAlex.

## Share a paper between Research and Review

Open **Ask full text** in a paper or manuscript. **Use in Review** creates a manuscript and starts a review. **Add to Research** copies a Review PDF to the folder you choose and queues extraction. Repeating the action reuses the matching PDF in that destination. Review accepts PDFs up to 50 MB. Word drafts support full-text questions in Review but cannot be added to Research.

**Comparison is opt-in.** In Research, enable the comparison checkbox for each reference paper you want Review to use. In Review, choose a reference beside the manuscript question. New similarity checks also use only enabled local papers and exclude identical copies of the subject. Previously saved reports and independent copies remain when you disable comparison. OpenAlex results are separate.

The local single-owner app checks module membership, folder and comparison grants. It does not authenticate separate users. Keep the server on a trusted local machine. A transfer preserves two independently deletable source files and shares one searchable version keyed by file content. Existing uploads register on demand. Schema v20 requires SQLite FTS5. Rolling back to v19 removes the shared index and grants.

Full-text questions combine SQLite FTS5 keyword ranks and local MiniLM similarity with reciprocal rank fusion. The first question builds a local embedding cache. If the model fails, the interface flags keyword-only retrieval. Expand numbered evidence to see the section, passage and match type. Passage numbers are index positions, not PDF pages. When no heading is available the label is “Full text”. Scans without extracted text need OCR outside this flow. The original folder Ask continues to use extraction fields and claims.

### Shared retrieval benchmark

From `backend`, run `HF_HUB_OFFLINE=1 .venv/bin/python -m scripts.benchmark_shared` with MiniLM cached. The command creates a temporary database, indexes 12 synthetic sections and prints JSON metrics and misses. It uses the configured embedding model without calling the answer generator. Schema v21 adds a disposable section and embedding cache. Existing v20 passages rebuild their headings on first access when parse files are available.

| Retrieval | Recall@1 | Recall@5 | MRR@5 | Exact top 1 | Paraphrase top 1 | Unrelated queries with no hits |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Keyword | 50.0% | 50.0% | 0.500 | 6/6 | 1/8 | 3/4 |
| Semantic | 92.9% | 92.9% | 0.929 | 6/6 | 7/8 | 4/4 |
| Hybrid | 92.9% | 92.9% | 0.929 | 6/6 | 7/8 | 4/4 |

Measured with `all-MiniLM-L6-v2`. Each answerable question has one labeled section. MRR@5 averages the reciprocal rank of the first correct section, counting a miss as zero. All modes missed the question about preventing patient leakage across splits. This development fixture informed the hybrid filter for incidental keyword matches. It measures retrieval on short synthetic passages only. Validate separately on held-out papers before drawing conclusions about real research questions or generated answer accuracy.

## Grammar

Open **Grammar** and choose a Research folder or Review manuscripts, then a paper. The rhetorical map estimates sentence roles from English wording and section headings. Filter by role and select a sentence to see its source passage and language cues. These local estimates work without Ollama.

**Prepare lesson** retrieves related passages from that document and asks the local model for a clause and tense analysis, a rhetorical explanation and two exercises. Try **Comprehension** to check a reading against a quoted excerpt. In **Writing**, submit a revision for feedback on meaning, grammar and clarity. Open **Suggested revision** in Analysis to compare after practicing. Grammar checks quoted evidence and keeps the original sentence when a rewrite changes numbers or adds or drops a detected negation or uncertainty cue. For common active openings such as “We compare”, it identifies the main verb separately from subordinate clauses. These checks cannot guarantee a valid interpretation or meaning-preserving edit.

Schema v22 stores lessons, responses and feedback locally per Research or Review entry. Recent attempts shows the last ten for the current lesson. Deleting that entry removes its lessons and attempts. Reindexing can change sentence identifiers and start fresh lessons. The original document stays unchanged. Rolling back to v21 removes all Grammar records.

## Learn

Choose **Learn**, a Research folder or Review, and a document. Select a study area to inspect retrieved passages. **Generate guide** asks the local model to explain those passages, with **Read in context** highlighting the source of each item.

- **Methodology** follows design choices from the question through sampling, procedures and analysis.
- **Datasets** filters findings by source, population, variables, preparation, splits or access terms. Learn checks excerpts for relevant wording and requires an explicit barrier for a blocked status. When the model misses a benchmark dataset, Learn can surface the source sentence as partial evidence. These conservative checks can omit valid details, especially when evidence spans sentences.
- **Formulas** looks for mathematical notation alongside hybrid retrieval. Check equations against the original PDF because extraction can lose symbols. Learn displays text and does not evaluate code or expressions.
- **Experiments** orders procedural steps and connects settings and baselines to evaluation and outcomes.
- **Reproducibility** summarizes seven categories. A blocked item takes precedence over partial or reported items in the same category. Unconfirmed means no supported finding in the retrieved passages. It does not establish that the whole paper omitted the information.

Each guide uses up to nine passages from the selected document. ATLAS checks quote membership and filters unsupported numeric tokens in explanations. These checks cannot establish whether a model interpreted the evidence correctly. Suggested next steps are advice. The app does not download datasets, run experiments or verify external access.

Schema v23 caches successful guides by indexed paper and topic. Identical authorized copies share a guide. Regenerating replaces the cached guide after accepted results. Reindexing or removing the last copy invalidates it. Rolling back to v22 removes the cache.

## Floating Pomodoro

Open **Focus** in the lower-right corner. Drag the grip to move the timer, or focus the grip and use the arrow keys. Enter resets its position. Select a paper in Research, Review, Grammar or Learn before pressing **Start focus**. Check the displayed title first. Canvas, Files and views without a selected paper start a general study session.

The original paper and starting workspace stay linked when you switch views. Minimize the timer to keep the countdown visible. One timer is shared across tabs. Refreshing or closing the app keeps the deadline. Time away counts until the deadline unless paused. Paused time and breaks never contribute to study totals.

Under **Settings**, set focus minutes, short and long break durations and the number of completed sessions per long break. Defaults are 25, 5, 15 and 4. Completed intervals start a break automatically. Skip or pause a break as needed. Each focus requires a manual start. **Finish early** records elapsed focus time without advancing the cycle.

**History** lists completed and stopped sessions in local time. Select a paper title to see its combined total across matching Research and Review copies. Removing a source keeps its elapsed time under “Removed paper” and clears its paper link. Schema v24 stores timer state, settings and history in SQLite. Rolling back to v23 removes these records.

## Learning progress

Open **Progress** for the last seven days, last 30 days or all time. Periods include today in your browser’s time zone. The daily chart changes to monthly totals for all time. Hover, tap or focus a bar for its duration.

- Study time includes completed and early-ended focus sessions on the date they ended. Pauses, breaks and the active session are excluded. General study and removed-paper time contribute only to the overall total.
- Paper coverage counts registered documents with positive focus time or a submitted Grammar exercise during the period. Matching file contents count once across Research and Review. Older unregistered entries are listed separately by count.
- Quiz accuracy includes retries. Writing shows submissions and how many received “Meets goal” from the local model. Deleting a source removes the associated Grammar attempts.
- Select a paper title to compare Learn’s evidence labels with your own seven reproducibility checks. Only check steps you personally verified. Checks apply across date ranges and matching copies. Expanding a paper also links the next Pomodoro to it.

Use the paper filters to find missed questions, writing revisions, unstudied papers or open replication steps. The overview refreshes when focus state changes and every 30 seconds while visible. Schema v25 stores personal checks by document digest. Reindexing preserves them. Removing the last matching copy or rolling back to v24 clears them.

## Video explainer

[![Note Atlas: local RAG explainer (4:01)](docs/video/note-atlas-explainer-poster.jpg)](docs/video/note-atlas-explainer.mp4)

A 4:01 walkthrough covering why Atlas keeps RAG local, how Boards, Files and the Research Track work, how each uploaded paper is parsed, extracted, quote-checked and placed in its lineage, and the optional Claude MCP bridge. English captions are in [`note-atlas-explainer.srt`](docs/video/note-atlas-explainer.srt). The video is generated entirely from code, and [`docs/video/`](docs/video/README.md) has the script and the steps to rebuild it.

## Interaction model

The app opens on the **board**. There is no Capture / Repository / Map / Ask chrome.

- **Write** — double-click empty space, press `N`, tear off **New note**, or paste. First line is the title.
- **Extract** — after save, the local LLM extracts topics and tags, then suggests context for terse points that you can accept or dismiss. Your own wording is never rewritten. The card shimmers while that runs. Ask answers are left alone.
- **Link** — drag a handle, or select two notes and press `L`. Cut the bead on a string to disconnect. Suggested links appear as dashed ghosts; accept or dismiss.
- **Ask** — Shift-drag a cluster, then `/`. Tab to a note, Space to select, Shift-Space to add more, then `/`. With nothing selected, ask spans the whole board. The answer pins as a note with strings to cited sources. Off-topic questions are declined, not invented.
- **Undo** — ⌘Z / Ctrl+Z, depth 50.

## Gestures and shortcuts

| Input | Action |
| --- | --- |
| Double-click canvas | New note |
| `N` | New note at view center |
| Enter | Edit selected note |
| `Tab` | Move focus between notes and controls |
| `Space` | Select the focused note |
| `Shift-Space` | Add or remove the focused note from the selection |
| Esc | Close ask, shortcuts, or finish editing |
| Arrow keys | Nudge selected note (Shift = larger step, snapped to 24px) |
| Shift-drag | Lasso notes |
| ⌘/Ctrl-click | Add to selection |
| `L` | Link two selected notes |
| `R` | Re-fetch related links for the selection, or every note |
| `/` | Ask (scoped to the selection if any) |
| `?` | Shortcuts overlay |
| Backspace / Delete | Delete selected note |
| ⌘Z / Ctrl+Z | Undo |
| ⇧⌘Z / Ctrl+Shift+Z | Redo |
| Paste | Drop clipboard text as a note |
| Drag a `.json` / `.md` file onto the board | Import |

Visible focus uses a 2px accent ring (`:focus-visible`). `prefers-reduced-motion: reduce` turns fit/auto-pan into instant moves; CSS animations collapse. The canvas keeps `@xyflow/react` because the board still uses it; the retired Capture/Map/Ask/Repository screens and their CSS are gone.

## Prerequisites

- Python 3.11+ (3.12 used in development)
- Node.js 18+ and [pnpm](https://pnpm.io/)
- [Ollama](https://ollama.com/) running locally
- [Docker](https://www.docker.com/) for the Research Track's PDF parser (GROBID). Atlas starts the `grobid/grobid:0.9.1-crf` container on `127.0.0.1:8070` when you upload a paper and stops it after the queue has been idle for two minutes. It needs about 4 GB of RAM while running. Without Docker, uploads still work but keep only plain text, with no references.

No accounts or telemetry, and the board never leaves localhost. Keep `OLLAMA_HOST` on loopback.

The one exception is the Research Track's scholarly lookups. When it's on, the default, Atlas sends paper and reference **titles, DOIs, and OpenAlex ids** (never PDFs, extracted text, or notes) to [OpenAlex](https://openalex.org), and falls back to [Crossref](https://www.crossref.org) for references OpenAlex doesn't link. Switch it off with the status pill in the Research view; year, DOI, and links then come only from the PDF.

## Environment

From this directory:

```bash
cp .env.example .env
```

`.env.example` keys:

| Variable | Default | Purpose |
| --- | --- | --- |
| `OLLAMA_HOST` | `http://127.0.0.1:11434` | Local Ollama HTTP API |
| `OLLAMA_MODEL` | `qwen3:4b` | Chat, extraction, and Ask |
| `EMBED_MODEL` | `all-MiniLM-L6-v2` | sentence-transformers model for search/Ask |
| `DB_PATH` | `./data/notes.db` | SQLite + sqlite-vec file (resolved from this directory); uploaded papers go in `papers/` next to it |
| `GROBID_URL` | `http://127.0.0.1:8070` | Local GROBID service for parsing papers |
| `GROBID_IMAGE` | `grobid/grobid:0.9.1-crf` | Image Atlas starts on demand |
| `GROBID_AUTOSTART` | `1` | Set to `0` to never start the container, e.g. if you run GROBID yourself |
| `OPENALEX_API_KEY` | _(blank)_ | Optional free key; raises OpenAlex's daily budget from $0.10 to $1. A paper cost about $0.001 in testing, so the keyless budget covers dozens a day |
| `S2_API_KEY` | _(blank)_ | Optional Semantic Scholar key of your own, for influence signals when ranking Parent Papers |
| `CROSSREF_MAILTO` | _(blank)_ | Optional email for Crossref's faster "polite" pool; blank by default because it identifies you |
| `REVIEW_MODEL` | `gemma4:12b-it-q4_K_M` | Review workspace reviewer. Use a GGUF tag: Ollama's Mac MLX builds (plain `gemma4:12b`, `qwen3.5:9b`) refuse JSON schemas |
| `REVIEW_OBSERVER_MODEL` | `qwen3:4b` | Small model whose next-word ranks feed Review's AI-writing estimate, and that picks the keyphrases sent to OpenAlex |

## Offline run

1. **Ollama**

```bash
ollama serve
ollama pull qwen3:4b
# or: ollama pull qwen3:4b
```

2. **Backend** — install once, then run with no network except Ollama on localhost:

```bash
cd backend
python3.12 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
pytest
uvicorn app.main:app --reload --host 127.0.0.1 --port 8888
```

3. **Frontend** — in a second terminal:

```bash
cd frontend
pnpm install
pnpm dev
```

4. Open [http://localhost:5252](http://localhost:5252). You land on the canvas.

5. Write a jot and leave the card. Topics appear, with suggested context on terse points. Ask with `/`. Off-topic questions return `I don't have that in the notes.`

Checks:

- `GET http://127.0.0.1:8888/health` → `{"status":"ok"}`
- `GET http://127.0.0.1:8888/llm/ping` → `reachable: true` when Ollama is up
- Header pills: `backend = ok`, `model = reachable`

The UI calls `http://127.0.0.1:8888` (override with `VITE_API_BASE` if needed).

Theme defaults to the OS light/dark preference; the header control cycles System → Light → Dark.

## Swap the local models

Chat / extraction / Ask all go through `backend/app/llm.py`. Point `OLLAMA_MODEL` at any instruct model already pulled in Ollama:

```bash
OLLAMA_MODEL=qwen3:4b uvicorn app.main:app --host 127.0.0.1 --port 8888
```

Vector search uses `sentence-transformers` via `backend/app/embed.py`. Change `EMBED_MODEL` to another MiniLM-class model with **384 dimensions**. After changing it, run `POST /reindex`. A different embedding dimension needs a schema bump — do not mix sizes in one `notes.db`.

## Files pipeline (lab RAG)

The **Files** tab (`?view=files`) is a third, isolated RAG pipeline: folders of PDFs and `.txt` files, fixed 500-character chunks, `nomic-embed-text` embeddings in ChromaDB (`data/chroma_files/`), top-3 retrieval, and `phi3` answers. It uses its own `FILES_*` settings (see `.env.example`) and never touches notes, papers, or their vector tables.

```bash
ollama pull phi3 && ollama pull nomic-embed-text
```

The same pipeline has a Streamlit front end for the MSIT lab: see [`lab/README.md`](lab/README.md) (`streamlit run lab/app.py` → http://localhost:8501).

## Use Atlas from Claude (MCP)

`backend/mcp_server.py` lets Claude Code and Claude Desktop list your Boards, read and search notes, read Research Track Papers and their Claims, run Ask and Research Ask, and add notes, through the running backend. Setup and the Desktop config are in [`docs/claude-mcp.md`](docs/claude-mcp.md).

## Squash-merge notes (`refactor/nui-board` → `main`)

This branch is a strangler-fig cutover (R1–R7, R8 skipped, R9). Prefer a **squash merge** onto `main` so the public history is one commit, not the intermediate board-behind-a-hash steps.

Suggested squash message:

```
Replace the Capture/Map/Ask chrome with a spatial board.

Notes live on a canvas: one-gesture capture, background extraction,
drag-to-link strings, lasso-scoped Ask, and keyboard shortcuts.
Schema stays additive (v3 space, v4 extract_status). Old view hash
routing is gone; the app opens on the board. React Flow stays because
the board canvas uses it.
```

Do not squash if you still want the R1–R9 commits for archaeology; in that case merge with `--no-ff`.
