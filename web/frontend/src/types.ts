export interface Account {
  id: string;
  account_number: string;
  bank: string;
  account_name?: string | null;
  source: string;
}

export interface Transaction {
  id: string;
  date: string;
  description: string;
  amount: string;
  type: string;
  category: string;
  category_source?: string | null;
  bank: string;
  account: string;
  source: string;
  tags?: string | null;
  counts_as_spend: boolean;
}

export interface Summary {
  month: string;
  total_in: string;
  total_out: string;
  net: string;
  spend: string;
  transaction_count: number;
  by_category: Record<string, string>;
  by_account: Record<string, string>;
  largest_category?: string | null;
}

export interface BudgetLine {
  category: string;
  budget: string;
  spent: string;
  remaining: string;
  percent_used: number;
  over_budget: boolean;
}

export interface Merchant {
  merchant: string;
  amount: string;
  count: number;
}

export interface Category {
  name: string;
  budget?: number | null;
}

export interface TrendPoint {
  month: string;
  spend: string;
}
