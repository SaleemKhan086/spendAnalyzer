import { useEffect, useState } from "react";
import {
  Bar,
  BarChart,
  CartesianGrid,
  Cell,
  Line,
  LineChart,
  Pie,
  PieChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import { api } from "../api";
import { MetricCard } from "../components/MetricCard";
import { useFilters } from "../context/FiltersContext";
import type { Merchant, Summary, TrendPoint } from "../types";

const PIE_COLORS = ["#059669", "#0ea5e9", "#f59e0b", "#ef4444", "#8b5cf6", "#64748b"];

function parseAmount(value: string): number {
  return Number(value.replace(/,/g, "")) || 0;
}

export function DashboardPage() {
  const { month, selectedAccounts, loading: filtersLoading, version } = useFilters();
  const [summary, setSummary] = useState<Summary | null>(null);
  const [trend, setTrend] = useState<TrendPoint[]>([]);
  const [merchants, setMerchants] = useState<Merchant[]>([]);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    if (!month || filtersLoading) return;
    let cancelled = false;
    (async () => {
      try {
        const accounts = selectedAccounts.length ? selectedAccounts : undefined;
        const [summaryData, trendData, merchantData] = await Promise.all([
          api.summary(month, accounts),
          api.trend(),
          api.merchants(month, 8, accounts),
        ]);
        if (!cancelled) {
          setSummary(summaryData);
          setTrend(trendData);
          setMerchants(merchantData);
          setError(null);
        }
      } catch (err) {
        if (!cancelled) setError(err instanceof Error ? err.message : "Failed to load dashboard");
      }
    })();
    return () => {
      cancelled = true;
    };
  }, [month, selectedAccounts, filtersLoading, version]);

  if (!summary) {
    return <p className="text-slate-500">Loading dashboard…</p>;
  }

  const categoryData = Object.entries(summary.by_category).map(([name, amount]) => ({
    name,
    value: parseAmount(amount),
  }));

  const trendData = trend.map((point) => ({ month: point.month, spend: parseAmount(point.spend) }));
  const merchantData = merchants.map((item) => ({
    name: item.merchant,
    amount: parseAmount(item.amount),
  }));

  return (
    <div className="space-y-6">
      <div>
        <h2 className="text-2xl font-semibold">Dashboard</h2>
        <p className="text-sm text-slate-500">{month} · spend excludes transfers & duplicates</p>
      </div>

      {error && <p className="text-sm text-red-600">{error}</p>}

      <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
        <MetricCard label="Spend" value={`₹${summary.spend}`} />
        <MetricCard label="Total in" value={`₹${summary.total_in}`} />
        <MetricCard label="Total out" value={`₹${summary.total_out}`} />
        <MetricCard
          label="Transactions"
          value={String(summary.transaction_count)}
          hint={summary.largest_category ?? undefined}
        />
      </div>

      <div className="grid gap-4 lg:grid-cols-2">
        <div className="card h-80">
          <h3 className="mb-4 text-sm font-medium text-slate-500">Spend by category</h3>
          {categoryData.length > 0 ? (
            <ResponsiveContainer width="100%" height="90%">
              <PieChart>
                <Pie data={categoryData} dataKey="value" nameKey="name" innerRadius={50} outerRadius={90}>
                  {categoryData.map((_, index) => (
                    <Cell key={index} fill={PIE_COLORS[index % PIE_COLORS.length]} />
                  ))}
                </Pie>
                <Tooltip formatter={(value: number) => `₹${value.toLocaleString()}`} />
              </PieChart>
            </ResponsiveContainer>
          ) : (
            <p className="text-sm text-slate-500">No spend data</p>
          )}
        </div>

        <div className="card h-80">
          <h3 className="mb-4 text-sm font-medium text-slate-500">Monthly trend</h3>
          {trendData.length > 0 ? (
            <ResponsiveContainer width="100%" height="90%">
              <LineChart data={trendData}>
                <CartesianGrid strokeDasharray="3 3" opacity={0.3} />
                <XAxis dataKey="month" tick={{ fontSize: 11 }} />
                <YAxis tick={{ fontSize: 11 }} />
                <Tooltip formatter={(value: number) => `₹${value.toLocaleString()}`} />
                <Line type="monotone" dataKey="spend" stroke="#059669" strokeWidth={2} dot={false} />
              </LineChart>
            </ResponsiveContainer>
          ) : (
            <p className="text-sm text-slate-500">No trend data</p>
          )}
        </div>
      </div>

      <div className="card h-80">
        <h3 className="mb-4 text-sm font-medium text-slate-500">Top merchants</h3>
        {merchantData.length > 0 ? (
          <ResponsiveContainer width="100%" height="90%">
            <BarChart data={merchantData} layout="vertical" margin={{ left: 80 }}>
              <CartesianGrid strokeDasharray="3 3" opacity={0.3} />
              <XAxis type="number" tick={{ fontSize: 11 }} />
              <YAxis type="category" dataKey="name" width={80} tick={{ fontSize: 10 }} />
              <Tooltip formatter={(value: number) => `₹${value.toLocaleString()}`} />
              <Bar dataKey="amount" fill="#0ea5e9" radius={4} />
            </BarChart>
          </ResponsiveContainer>
        ) : (
          <p className="text-sm text-slate-500">No merchants</p>
        )}
      </div>
    </div>
  );
}
