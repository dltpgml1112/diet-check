/** Django 검수 API(`/api/v1`)가 내는 모양. 정본은 `server/reviews/serializers.py` 다. */

export type Verdict = 'ALIGNED' | 'OVERREACH' | 'HOLD';
export type Issue = 'DISEASE' | 'OUTCOME' | 'CAUSALITY' | 'CONDITION' | 'NUMERIC' | 'STRENGTH';
export type Method = 'rules' | 'single' | 'multi';
export type ReviewStatus = 'NEEDS_PRODUCT' | 'READY' | 'RUNNING' | 'DONE' | 'FAILED';

export interface Meta {
  demo: boolean;
  llm: { provider: string; model: string; sample: boolean };
  methods: { id: Method; label: string }[];
  default_method: Method;
  user: string | null;
  data: {
    row_count: number;
    is_sample: boolean;
    data_date: string | null;
    source_name: string;
    dataset_page: string;
    license: string;
  } | null;
  regulations: { title: string; source_name: string; source_url: string; as_of: string }[];
}

export interface Sample {
  id: string;
  title: string;
  summary: string;
  product_query: string;
  company: string;
  ad_text: string;
}

export interface Product {
  report_no: string;
  name: string;
  company: string;
  reported_on: string | null;
  primary_function: string;
  source_url: string;
}

export interface Candidate {
  report_no: string;
  name: string;
  company: string;
  primary_function: string;
  signals: { label: string; result: 'MATCH' | 'PARTIAL' | 'MISMATCH' | 'UNKNOWN'; detail: string }[];
}

export interface Citation {
  id: number;
  passage_id: number;
  section: string;
  section_label: string;
  heading: string;
  text: string;
  quote: string;
  start: number;
  end: number;
  document_title: string;
  source_name: string;
  source_url: string;
  as_of: string;
}

export interface Decision {
  id: number;
  verdict: Verdict;
  suggestion: string;
  note: string;
  reviewer: string;
  created_at: string;
}

export interface Claim {
  id: number;
  order: number;
  text: string;
  start: number;
  end: number;
  phrase: string;
  verdict: Verdict;
  issues: Issue[];
  hold_reason: string;
  hold_label: string;
  rationale: string;
  suggestion: string;
  citations: Citation[];
  decisions: Decision[];
}

export interface HeldClaim {
  order: number;
  text: string;
  start: number;
  end: number;
  verdict: 'HOLD';
  hold_reason: string;
  hold_label: string;
}

export interface Step {
  role: 'research' | 'retrieve' | 'judge' | 'verify';
  attempt: number;
  status: 'OK' | 'FAILED';
  failure_reason: string;
  latency_ms: number;
  input?: unknown;
  output?: unknown;
  input_tokens?: number;
  output_tokens?: number;
}

export interface Run {
  id: number;
  method: Method;
  method_label: string;
  provider: string;
  model: string;
  status: 'RUNNING' | 'DONE' | 'FAILED';
  error_code: string;
  started_at: string;
  latency_ms: number;
  input_tokens: number;
  output_tokens: number;
  claims: Claim[];
  steps: Step[];
}

export interface ReviewSummary {
  id: string;
  status: ReviewStatus;
  status_label: string;
  product_query: string;
  company: string;
  ad_text: string;
  match_status: string;
  match_note: string;
  match_evidence: string;
  product: Product | null;
  created_at: string;
  updated_at: string;
}

export interface Review extends ReviewSummary {
  candidates: Candidate[];
  held_claims: HeldClaim[];
  runs: Run[];
}

export interface HistoryRow extends ReviewSummary {
  latest: {
    method_label: string;
    provider: string;
    aligned: number;
    overreach: number;
    held: number;
    decided: number;
  } | null;
}

export interface HistoryPage {
  total: number;
  page: number;
  page_size: number;
  reviews: HistoryRow[];
}

export interface ApiError {
  code: string;
  message: string;
  retry_after?: number;
}
