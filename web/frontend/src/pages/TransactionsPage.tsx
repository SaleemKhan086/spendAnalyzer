import { useEffect, useState } from "react";
import { api } from "../api";
import { useFilters } from "../context/FiltersContext";
import type { Category, Transaction } from "../types";

export function TransactionsPage() {
  const { month, selectedAccounts, loading: filtersLoading, refresh, version } = useFilters();
  const [rows, setRows] = useState<Transaction[]>([]);
  const [categories, setCategories] = useState<Category[]>([]);
  const [search, setSearch] = useState("");
  const [category, setCategory] = useState("");
  const [spendOnly, setSpendOnly] = useState(true);
  const [editingId, setEditingId] = useState("");
  const [newCategory, setNewCategory] = useState("");
  const [message, setMessage] = useState<string | null>(null);

  useEffect(() => {
    api.categories().then(setCategories).catch(() => undefined);
  }, []);

  useEffect(() => {
    if (!month || filtersLoading) return;
    const timer = setTimeout(async () => {
      try {
        const data = await api.transactions({
          month,
          account: selectedAccounts.length ? selectedAccounts : undefined,
          category: category || undefined,
          search: search || undefined,
          spend_only: spendOnly,
        });
        setRows(data);
      } catch {
        setRows([]);
      }
    }, 250);
    return () => clearTimeout(timer);
  }, [month, selectedAccounts, category, search, spendOnly, filtersLoading, version]);

  const saveCategory = async () => {
    if (!editingId || !newCategory) return;
    try {
      await api.updateCategory(editingId, newCategory);
      setMessage("Category updated");
      setEditingId("");
      refresh();
    } catch (err) {
      setMessage(err instanceof Error ? err.message : "Update failed");
    }
  };

  return (
    <div className="space-y-4">
      <h2 className="text-2xl font-semibold">Transactions</h2>

      <div className="flex flex-wrap gap-3">
        <input
          className="input min-w-[200px] flex-1"
          placeholder="Search description…"
          value={search}
          onChange={(event) => setSearch(event.target.value)}
        />
        <select className="input" value={category} onChange={(event) => setCategory(event.target.value)}>
          <option value="">All categories</option>
          {categories.map((item) => (
            <option key={item.name} value={item.name}>
              {item.name}
            </option>
          ))}
        </select>
        <label className="flex items-center gap-2 text-sm">
          <input type="checkbox" checked={spendOnly} onChange={(event) => setSpendOnly(event.target.checked)} />
          Spend only
        </label>
      </div>

      <p className="text-sm text-slate-500">{rows.length} transactions</p>

      <div className="card overflow-x-auto">
        <table className="w-full text-left text-sm">
          <thead className="border-b border-slate-200 text-xs uppercase text-slate-500 dark:border-slate-700">
            <tr>
              <th className="p-2">Date</th>
              <th className="p-2">Description</th>
              <th className="p-2 text-right">Amount</th>
              <th className="p-2">Category</th>
              <th className="p-2">Account</th>
            </tr>
          </thead>
          <tbody>
            {rows.map((row) => (
              <tr key={row.id} className="border-b border-slate-100 dark:border-slate-800">
                <td className="p-2 whitespace-nowrap">{row.date}</td>
                <td className="p-2 max-w-md truncate" title={row.description}>
                  {row.description}
                </td>
                <td className="p-2 text-right whitespace-nowrap">₹{row.amount}</td>
                <td className="p-2">{row.category}</td>
                <td className="p-2 whitespace-nowrap">{row.bank}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>

      <div className="card space-y-3">
        <h3 className="font-medium">Edit category</h3>
        <div className="flex flex-wrap gap-2">
          <select className="input" value={editingId} onChange={(event) => setEditingId(event.target.value)}>
            <option value="">Select transaction…</option>
            {rows.slice(0, 100).map((row) => (
              <option key={row.id} value={row.id}>
                {row.date} · {row.description.slice(0, 40)}
              </option>
            ))}
          </select>
          <select className="input" value={newCategory} onChange={(event) => setNewCategory(event.target.value)}>
            <option value="">Category…</option>
            {categories.map((item) => (
              <option key={item.name} value={item.name}>
                {item.name}
              </option>
            ))}
          </select>
          <button type="button" className="btn-primary" onClick={saveCategory}>
            Save
          </button>
        </div>
        {message && <p className="text-sm text-emerald-600">{message}</p>}
      </div>
    </div>
  );
}
