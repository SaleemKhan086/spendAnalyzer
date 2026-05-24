import type {
  Account,
  BudgetLine,
  Category,
  Merchant,
  Summary,
  Transaction,
  TrendPoint,
} from "./types";

const API = "/api";

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const response = await fetch(`${API}${path}`, init);
  if (!response.ok) {
    const text = await response.text();
    throw new Error(text || response.statusText);
  }
  return response.json() as Promise<T>;
}

export const api = {
  health: () => request<{ status: string }>("/health"),
  months: () => request<string[]>("/months"),
  accounts: () => request<Account[]>("/accounts"),
  categories: () => request<Category[]>("/categories"),
  summary: (month: string, account?: string[]) => {
    const query = new URLSearchParams({ month });
    account?.forEach((value) => query.append("account", value));
    return request<Summary>(`/summary?${query}`);
  },
  trend: () => request<TrendPoint[]>("/summary/trend"),
  budgetStatus: (month: string, account?: string[]) => {
    const query = new URLSearchParams({ month });
    account?.forEach((value) => query.append("account", value));
    return request<BudgetLine[]>(`/budget-status?${query}`);
  },
  merchants: (month: string, top = 10, account?: string[]) => {
    const query = new URLSearchParams({ month, top: String(top) });
    account?.forEach((value) => query.append("account", value));
    return request<Merchant[]>(`/merchants?${query}`);
  },
  transactions: (params: {
    month: string;
    account?: string[];
    category?: string;
    search?: string;
    spend_only?: boolean;
  }) => {
    const query = new URLSearchParams({ month: params.month });
    params.account?.forEach((value) => query.append("account", value));
    if (params.category) query.set("category", params.category);
    if (params.search) query.set("search", params.search);
    if (params.spend_only) query.set("spend_only", "true");
    return request<Transaction[]>(`/transactions?${query}`);
  },
  updateCategory: (id: string, category: string) =>
    request<Transaction>(`/transactions/${id}`, {
      method: "PATCH",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ category }),
    }),
  importFile: async (file: File) => {
    const body = new FormData();
    body.append("file", file);
    const response = await fetch(`${API}/import`, { method: "POST", body });
    if (!response.ok) throw new Error(await response.text());
    return response.json() as Promise<{
      file_name: string;
      inserted: number;
      skipped: number;
      errors: string[];
    }>;
  },
  normalize: () =>
    request<{ updated: number }>("/pipeline/normalize", { method: "POST" }),
  dedupe: () =>
    request<{
      internal_transfers: number;
      duplicate_groups: number;
      transactions_tagged: number;
    }>("/pipeline/dedupe", { method: "POST" }),
  categorize: (options?: { recategorize?: boolean }) =>
    request<{
      rule_applied: number;
      llm_applied: number;
      llm_failed: number;
      llm_low_confidence: number;
      unchanged: number;
    }>("/pipeline/categorize", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ use_llm: false, recategorize: options?.recategorize ?? false }),
    }),
};
