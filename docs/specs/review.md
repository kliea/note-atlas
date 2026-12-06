# Review — implementation spec

A fourth workspace beside Canvas, Research and Files. The user adds their own draft, a **Manuscript** (PDF or Word), and gets a **Review Report**:

1. **Similarity** to their Library and to related work on OpenAlex, with matched passages highlighted per source.
2. An **AI-writing estimate**, as a percentage with a fixed warning.
3. **Venues**: the sources the Manuscript matches, and Scopus-indexed journals and proceedings that fit it, with quartiles.
4. A **reviewer assessment**: readiness tier (Q1 to not ready), what a peer reviewer would raise, contribution verdicts, and the research gap.

Vocabulary: [`CONTEXT.md`](../../CONTEXT.md) (Review section).

## Principles

- **The Manuscript never leaves the machine.** Only its title and up to 8 keyphrases (picked by a local model) go to OpenAlex as searches. The UI shows exactly what was sent.
- **No invented venues or quartiles.** Venues and quartiles come only from the SCImago list the user imports. The reviewer may name a venue only from that list: the JSON schema makes it an enum.
- **Honest limits, on screen.**
  - Similarity covers the Library plus OpenAlex abstracts, not the web or student submissions as Turnitin does.
  - The AI-writing estimate always carries its warning and the measured accuracy from this machine's calibration.
- **Atlas downloads nothing.** The user downloads the SCImago CSV themselves (scimagojr.com → Journal Rankings → Download data); Atlas only imports it.

## Components

| Component | Choice |
|---|---|
| Reviewer | `REVIEW_MODEL`, default `gemma4:12b-it-q4_K_M`, `think: true`, temperature 0.2, schema-constrained, up to the 64K context bucket. Chosen over `qwen3.5:9b-q4_K_M` in trials on a real Paper: it was the only one to catch the paper's key weakness (a non-significant end-to-end result). Must be a GGUF tag: Ollama's Mac MLX builds answer `501 structured output is unavailable`. |
| Observer | `REVIEW_OBSERVER_MODEL`, default `qwen3:4b`. Picks keyphrases; its next-token ranks (`/api/generate`, `raw`, `top_logprobs: 20`) feed the AI-writing estimate. |
| Parsing | GROBID TEI for PDFs (the Research Track's on-demand container), pypdf text otherwise; Word via the Files pipeline's extractor. Headings are detected in plain text; the reference list is dropped. |
| Embeddings | The existing MiniLM model, for paraphrase matching. |
| Scholarly API | OpenAlex `/works?search=` with the same budget, cache and on/off switch as the Research Track. |

## Data model (migration v15 in `notes.db`)

| Table | Contents |
|---|---|
| `manuscripts` | title, filename, kind (`pdf` / `docx`). Files live in `manuscripts/` next to the database: `<id>.<kind>`, `<id>.parsed.json`, and `<id>.job<job>.related.json` per run. |
| `review_jobs` | One row per run: current step, status (`queued`, `running`, `failed`, `done`), error. |
| `review_reports` | One per run: `models_json` plus one JSON column per section (`similarity`, `venues`, `ai`, `assessment`). |
| `sjr_venues` | The imported SCImago list: one row per ISSN, with source id, title, type, SJR, best quartile, and categories with their quartiles. |

## Pipeline (one worker, resumable by step)

`parse → related → similarity → venues → ai → assess`

- **parse**: once per Manuscript; later runs reuse it.
- **related**: keyphrases from the title and abstract, then an OpenAlex search for each and for the title. Searches are cached. A spent budget or the API switch leaves a note and continues with the Library only.
- **similarity**:
  - Exact matches are runs of at least 8 words (case and punctuation ignored).
  - Paraphrases are sentences with MiniLM cosine ≥ 0.85 that are not already mostly exact matches.
  - Words in quotation marks are not counted; an unclosed mark of more than 80 words is ignored.
  - A passage shared by several sources is credited to the source with the most matched words overall.
- **venues**:
  - Related works' ISSNs are looked up in `sjr_venues`. Only journals and conference proceedings are kept.
  - Venues are ranked by the sum of search hits divided by (1 + search rank).
  - The quartile is read in the subject category most shared across the candidates.
- **ai**:
  - Up to 24 passages of 120 words are evenly sampled. Each word is ranked among the observer's top 20 next-token candidates (the whole word, or a real word-piece of at least 4 characters for words of at least 6 letters).
  - The share of first picks, the share outside the top 20, and the variation in sentence length go through a calibrated logistic curve.
- **assess**: the Manuscript text, the similarity summary and the candidate venues go to the reviewer.

## AI-writing calibration

```bash
cd backend && python -m app.review.calibrate
```

**Inputs:**
- **Human passages:** from Library Papers dated 2022 or earlier, before ChatGPT's release.
- **Machine passages:** written by the local reviewer models from those Papers' titles only.

**Output:** the fitted weights and a leave-one-out accuracy, written to `review_calibration.json` next to the database. The report shows that accuracy.

The first run on the development machine used 24 passages from the older library (`DB_PATH=./data/notes.db`, because the active library had no Papers from 2022 or earlier) and scored 95.8%. That figure is an upper bound: it is unedited text from the same model families. Text from other AI tools, or edited by a person, will score lower.

## API

| Method | Path | |
|---|---|---|
| POST | `/review/manuscripts` | Upload one PDF or .docx (50 MB max); queues a run |
| GET | `/review/manuscripts` | List with the latest job |
| GET | `/review/manuscripts/{id}` | Detail: sections, word count, latest Review Report |
| POST | `/review/manuscripts/{id}/run` | A new run; 409 while one is active |
| POST | `/review/manuscripts/{id}/retry` | Re-queue a failed run at its failed step |
| DELETE | `/review/manuscripts/{id}` | Removes the rows and files |
| GET / POST | `/review/sjr` | Status / import a SCImago CSV |

## Known limits

- The similarity check cannot see the web, theses or other students' work.
- Quartiles are per subject category and per SCImago year. A venue can be Q1 in one field and Q3 in another; the report names the category it used.
- The readiness tier is a model's judgement, not a prediction of acceptance.
