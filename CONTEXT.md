# Note Atlas

A local-first spatial notebook: thoughts are captured as notes on a board, polished by a local LLM, and joined by strings.

## Language

**Board**:
A container for one domain of knowledge: it holds Notes on its canvas and Files folders, and references Studies. Each Note belongs to exactly one Board.
_Avoid_: workspace, space, domain (for the container itself)

**Canvas**:
The spatial surface of a Board, where its Notes live and are linked.

**Domain description**:
The user's own words for what a Board is about; it steers the local LLM for that Board.

**Note**:
A single card on a Board's canvas; its first line is its title.

**String**:
A link between two Notes on the same Board, either drawn by the user or accepted from a suggestion.

**Citation**:
An Ask answer's pointer to a Note, File chunk, or Paper it drew on, kept as a snapshot of what was quoted. A cited Note gets a String; a cited File chunk or Paper shows as a chip on the answer.
_Avoid_: source link, reference (a Reference is a Paper citing a Study)

**Research Track**:
A separate workspace, apart from any Board, dedicated to reading and relating academic papers.
_Avoid_: research mode, research board

**Study**:
Any academic work the Research Track knows about; it is either a Lead or a Paper.
_Avoid_: work, publication, document, article, source

**Paper**:
A Study whose PDF the user has uploaded, and which therefore has an Extraction.
_Avoid_: document, article, source

### Research Track

**Extraction**:
The structured reading of one Paper: its metadata, research question, contributions, method, key results, limitations, scope, and references.
_Avoid_: summary, key info

**Claim**:
A single Contribution or Limitation, individually editable and sendable to the board.

**Contribution**:
A single claim of novelty a Paper makes about its own work — a new dataset, method, analysis, or synthesis. A finding is not a Contribution; findings belong to the Paper's key results.

**Limitation**:
A single weakness or boundary a Paper explicitly admits (backed by its own words), or that a reader attributes to it.

**Scope**:
The conditions under which a Paper's results are claimed to hold (domain, data, setting).

**Reference**:
A Paper's citing of another Study, as listed in its bibliography; every Reference points at a Study, usually a Lead.
_Avoid_: citation (reserve for the act of citing)

**Parent Paper**:
A Reference that a Paper substantially builds on, as opposed to merely mentions; one hop up its lineage.
_Avoid_: mother source, major source

**Ancestor**:
A Parent Paper of a Parent Paper, and so on up the Lineage.

**Sibling**:
A study that shares a Parent Paper with a given Paper.

**Lead**:
A Study without an uploaded PDF, known only from a reference entry or API metadata; Atlas surfaces Leads as Parents, Siblings, or Ancestors worth reading. Uploading its PDF turns the same Study into a Paper.
_Avoid_: stub, placeholder, suggestion

**Lineage**:
The graph of Papers and Leads connected by parent relationships.

**Library**:
The Research Track's browsable collection of Papers, shown one Folder at a time.

**Folder**:
A named group of Studies in the Research Track. A Study belongs to exactly one Folder, and Ask reads only that Folder's Extractions and Claims.
_Avoid_: collection, project, board (a Board is a separate workspace), files folder (those belong to a Board)

### Review

**Review**:
The workspace where the user checks their own draft before submitting it: similarity, an AI-writing estimate, target venues, and a reviewer's assessment.
_Avoid_: checker, plagiarism tool, referee mode

**Manuscript**:
The user's own draft under review. A Manuscript is never a Paper: a Paper is someone else's published work in the Library.
_Avoid_: paper, draft paper, submission

**Review Report**:
One run's findings on a Manuscript: similarity, AI-writing estimate, venues, and assessment. A re-run writes a new Review Report and keeps the old ones.
_Avoid_: score, result

**Venue**:
A journal or proceedings series a Manuscript could be submitted to, identified by ISSN. Atlas shows only Venues on the imported SCImago (Scopus-based) list, with the quartile in the subject category that fits the Manuscript.
_Avoid_: publisher, outlet

**Similarity**:
The share of a Manuscript's words that match a Paper in the Library or an OpenAlex abstract, word for word (at least 8 words) or as a close paraphrase. Quotations and the reference list are not counted.
_Avoid_: plagiarism score

**AI-writing estimate**:
A percentage from how predictable the Manuscript's wording is to a small local model. An estimate, never evidence of misconduct.
_Avoid_: AI detection, AI score
