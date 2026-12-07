export type LoanStatus =
  | "SUBMITTED"
  | "UNDER_REVIEW"
  | "PENDING_APPROVAL"
  | "NEEDS_INFO"
  | "APPROVED"
  | "REJECTED";

export type Decision = "APPROVE" | "REJECT" | "NEEDS_INFO";

export interface Recommendation {
  decision: Decision;
  confidence: number;
  reasons: string[];
  missing_documents: string[];
  requires_human: boolean;
}

export interface LoanApplication {
  id: string;
  applicant_name: string;
  loan_amount: number;
  term_months: number;
  annual_income: number;
  monthly_debt: number;
  credit_score: number;
  purpose: string;
  documents: string[];
  status: LoanStatus;
  recommendation: Recommendation | null;
  decided_by: string | null;
  created_at: string;
}

export interface WorkflowEvent {
  id: string;
  type: string;
  actor: string;
  data: Record<string, unknown>;
  timestamp: string;
}

const BASE = import.meta.env.VITE_API_URL ?? "/api";

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const res = await fetch(`${BASE}${path}`, {
    headers: { "Content-Type": "application/json" },
    ...init,
  });
  if (!res.ok) {
    const body = await res.json().catch(() => ({}));
    throw new Error(typeof body.detail === "string" ? body.detail : `Request failed (${res.status})`);
  }
  return res.json() as Promise<T>;
}

export const api = {
  list: () => request<LoanApplication[]>("/applications"),
  events: (id: string) => request<WorkflowEvent[]>(`/applications/${id}/events`),
  review: (id: string) => request<LoanApplication>(`/applications/${id}/review`, { method: "POST" }),
  addDocuments: (id: string, documents: string[]) =>
    request<LoanApplication>(`/applications/${id}/documents`, {
      method: "POST",
      body: JSON.stringify({ documents }),
    }),
  decide: (id: string, decision: Decision, reviewer: string, note?: string) =>
    request<LoanApplication>(`/applications/${id}/decision`, {
      method: "POST",
      body: JSON.stringify({ decision, reviewer, note }),
    }),
};
