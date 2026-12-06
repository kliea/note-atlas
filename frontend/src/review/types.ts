// Review workspace: the user's own Manuscripts and their Review Reports.

export type ReviewJobStatus = "queued" | "running" | "failed" | "done";

export type ReviewJob = {
  id: number;
  step: string;
  status: ReviewJobStatus;
  error: string | null;
  updated_at: string;
};

export type ManuscriptSummary = {
  id: number;
  title: string;
  filename: string;
  kind: "pdf" | "docx";
  created_at: string;
  job: ReviewJob | null;
};

export type Tier = "q1_ready" | "q1_with_major_revision" | "mid_tier_journal" | "conference_or_workshop" | "not_ready";

export type Assessment = {
  readiness: { tier: Tier; reasons: string[] };
  criticisms: { severity: "major" | "minor"; issue: string; why_it_matters: string; fix: string }[];
  contributions: { contribution: string; verdict: "supported" | "weakly_supported" | "unsupported"; missing: string }[];
  research_gap: { status: "explicit" | "implied" | "missing"; assessment: string; stronger_gap_needs: string };
  cannot_judge: string[];
  venue_fit?: { venue: string; why: string }[];
};

export type SimilaritySource = {
  key: string;
  title: string;
  kind: "library" | "openalex";
  percent: number;
  words: number;
  year: number | null;
  venue: string | null;
  doi: string | null;
  study_id: number | null;
};

export type SimilarityMatch = {
  section: number;
  start: number; // word offsets inside that section's text
  end: number;
  source: string; // SimilaritySource.key
  kind: "exact" | "paraphrase";
};

export type Similarity = {
  percent: number;
  total_words: number;
  library_papers: number;
  openalex_abstracts: number;
  query: string[];
  sources: SimilaritySource[];
  matches: SimilarityMatch[];
  note?: string;
};

export type Venue = {
  title: string;
  issn: string;
  type: string | null;
  quartile: string | null;
  category: string | null;
  sjr: number | null;
  related_works: number;
};

export type Venues = {
  sjr_loaded: boolean;
  sjr_year: number | null;
  targets: Venue[];
  skipped_non_scopus: number;
  query: string[];
  note?: string;
};

export type AiPassage = { section: number; start: number; end: number; percent: number };

export type AiScore = {
  percent: number;
  passages: AiPassage[];
  observer: string;
  sampled_windows: number;
  calibrated: boolean;
  calibration_accuracy: number | null;
  calibration_passages: number;
  buckets: { top1: number; top5: number; top20: number; rest: number };
  note?: string;
};

export type ReviewReport = {
  id: number;
  created_at: string;
  models: Record<string, string>;
  ai: AiScore | null;
  similarity: Similarity | null;
  venues: Venues | null;
  assessment: Assessment | null;
};

export type ManuscriptDetail = ManuscriptSummary & {
  abstract: string;
  sections: { head: string; text: string }[];
  word_count: number;
  report: ReviewReport | null;
};

export type SjrStatus = { loaded: boolean; venues: number; year: number | null };
