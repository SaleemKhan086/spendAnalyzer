import { useEffect, useState } from "react";
import { api } from "../api";
import { useFilters } from "../context/FiltersContext";
import type { BudgetLine } from "../types";

function parseAmount(value: string): number {
  return Number(value.replace(/,/g, "")) || 0;
}

export function BudgetsPage() {
  const { month, selectedAccounts, loading: filtersLoading, version } = useFilters();
  const [lines, setLines] = useState<BudgetLine[]>([]);

  useEffect(() => {
    if (!month || filtersLoading) return;
    const accounts = selectedAccounts.length ? selectedAccounts : undefined;
    api.budgetStatus(month, accounts).then(setLines).catch(() => setLines([]));
  }, [month, selectedAccounts, filtersLoading, version]);

  return (
    <div className="space-y-4">
      <h2 className="text-2xl font-semibold">Budgets</h2>
      <p className="text-sm text-slate-500">Compared to monthly limits in config/categories.yaml</p>

      <div className="space-y-3">
        {lines.map((line) => {
          const budget = parseAmount(line.budget);
          const spent = parseAmount(line.spent);
          const percent = budget > 0 ? Math.min((spent / budget) * 100, 150) : 0;
          return (
            <div key={line.category} className="card">
              <div className="mb-2 flex items-center justify-between text-sm">
                <span className="font-medium">{line.category}</span>
                <span className={line.over_budget ? "text-red-500" : "text-slate-500"}>
                  ₹{line.spent}
                  {budget > 0 ? ` / ₹${line.budget}` : " (no budget)"}
                </span>
              </div>
              {budget > 0 && (
                <div className="h-2 overflow-hidden rounded-full bg-slate-200 dark:bg-slate-800">
                  <div
                    className={`h-full rounded-full ${line.over_budget ? "bg-red-500" : "bg-emerald-500"}`}
                    style={{ width: `${Math.min(percent, 100)}%` }}
                  />
                </div>
              )}
            </div>
          );
        })}
        {lines.length === 0 && <p className="text-slate-500">No budget data for this month.</p>}
      </div>
    </div>
  );
}
