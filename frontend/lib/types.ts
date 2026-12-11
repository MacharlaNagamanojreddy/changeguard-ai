export type Role = "viewer" | "member" | "admin" | "owner";
export type Organization = { id: number; name: string; role: Role };
export type Me = { id: number; email: string; organizations: Organization[] };

export type Repository = {
  id: number;
  organization_id: number;
  full_name: string;
  is_demo: boolean;
  critical_paths: string[];
};

export type AnalysisSummary = {
  id: number;
  status: "queued" | "running" | "completed" | "failed";
  error: string | null;
  score: number | null;
  category: string | null;
  determined: boolean;
  readiness: string | null;
  outcome: string | null;
  head_sha: string | null;
  created_at: string;
};

export type Pull = {
  id: number;
  number: number;
  title: string;
  author: string;
  state: string;
  analysis: AnalysisSummary | null;
};

export type Overview = {
  repositories: number;
  analyzed_pull_requests: number;
  high_risk: number;
  open_warnings: number;
  categories: Record<string, number>;
  readiness: Record<string, number>;
  outcomes: { recorded: number; regressions: number; regressions_rated_high: number };
  recent: (AnalysisSummary & { number: number; title: string; repository: string })[];
};

export type Evidence = { id: string; kind: string; summary: string; file: string | null };

export type Factor = {
  key: string;
  name: string;
  weight: number;
  value: number | null;
  reason: string;
  evidence: string[];
};

export type ImpactNode = { path: string; depth: number; is_test: boolean; uses?: string[] };

export type Report = {
  base_sha: string;
  head_sha: string;
  summary: { files: number; additions: number; deletions: number; change_types: string[] };
  changed_files: {
    path: string;
    status: string;
    additions: number;
    deletions: number;
    types: string[];
    symbols: {
      name: string;
      kind: string;
      change: string;
      complexity: number;
      signature_changed: boolean;
    }[];
  }[];
  impact: {
    nodes: ImpactNode[];
    edges: [string, string][];
    dependents: number;
    modules_total: number;
  };
  tests: {
    related: { path: string; covers: string[] }[];
    coverage: {
      available: boolean;
      percent: number | null;
      covered: number;
      total: number;
      uncovered: Record<string, number[]>;
    };
    junit: {
      total: number;
      failed: number;
      skipped: number;
      relevant_failures: { name: string; test_file: string }[];
    } | null;
    untested_files: string[];
  };
  evidence: Evidence[];
  factors: Factor[];
  score: {
    estimate: number | null;
    lower: number;
    upper: number;
    evidence_coverage: number;
    category: string | null;
    determined: boolean;
  };
  readiness: { status: string; blockers: string[]; warnings: string[] };
  recommendations: { priority: "high" | "medium" | "low"; text: string; evidence: string[] }[];
  missing_evidence: string[];
  limitations: string[];
};

export type Explanation = {
  provider: string;
  summary: string;
  points: { text: string; evidence: string[] }[];
  note: string | null;
};

export type AnalysisDetail = AnalysisSummary & {
  pull_request: { id: number; number: number; title: string };
  repository: Repository;
  report: Report | null;
  explanation: Explanation | null;
  model_configured: boolean;
};
