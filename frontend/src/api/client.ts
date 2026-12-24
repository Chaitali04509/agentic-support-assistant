export interface Customer {
  id: number;
  name: string;
  email: string;
  plan: string;
  tenure_months: number;
  monthly_spend: number;
  tickets_last_90d: number;
}

export interface Ticket {
  id: number;
  customer_id: number;
  subject: string;
  body: string;
  status: "open" | "awaiting_approval" | "resolved";
  created_at: string;
  customer: Customer;
}

export interface Action {
  id: number;
  ticket_id: number;
  run_id: number | null;
  type: "send_reply" | "refund" | "cancel_order";
  payload: Record<string, unknown>;
  rationale: string;
  status: "pending" | "executed" | "rejected" | "failed";
  decided_by: string | null;
  decided_at: string | null;
  result: string | null;
  created_at: string;
}

export type Step =
  | { type: "text"; text: string }
  | { type: "tool"; name: string; input: unknown; output: unknown; is_error: boolean };

export interface AgentRun {
  id: number;
  ticket_id: number;
  status: "running" | "completed" | "failed";
  summary: string;
  steps: Step[];
  input_tokens: number;
  output_tokens: number;
  created_at: string;
}

export interface TicketDetail extends Ticket {
  actions: Action[];
  runs: AgentRun[];
}

export interface Order {
  id: number;
  item: string;
  total: number;
  status: string;
  tracking_number: string | null;
  refunded_amount: number;
  created_at: string;
}

export interface Churn {
  probability: number;
  risk: "low" | "medium" | "high";
  source: string;
}

const BASE = import.meta.env.VITE_API_URL ?? "";

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const res = await fetch(`${BASE}${path}`, {
    ...init,
    headers: { "Content-Type": "application/json", ...init?.headers },
  });
  if (!res.ok) {
    const detail = await res.json().catch(() => ({}));
    throw new Error(detail.detail ?? `${res.status} ${res.statusText}`);
  }
  return res.json() as Promise<T>;
}

export const api = {
  tickets: () => request<Ticket[]>("/api/tickets"),
  ticket: (id: number) => request<TicketDetail>(`/api/tickets/${id}`),
  createTicket: (body: { customer_email: string; subject: string; body: string }) =>
    request<Ticket>("/api/tickets", { method: "POST", body: JSON.stringify(body) }),
  runAgent: (id: number) => request<AgentRun>(`/api/tickets/${id}/run`, { method: "POST" }),
  orders: (customerId: number) => request<Order[]>(`/api/customers/${customerId}/orders`),
  churn: (customerId: number) => request<Churn>(`/api/customers/${customerId}/churn`),
  approve: (id: number, reviewer: string, edited_message?: string) =>
    request<Action>(`/api/actions/${id}/approve`, {
      method: "POST",
      body: JSON.stringify({ reviewer, edited_message }),
    }),
  reject: (id: number, reviewer: string, note?: string) =>
    request<Action>(`/api/actions/${id}/reject`, {
      method: "POST",
      body: JSON.stringify({ reviewer, note }),
    }),
};
