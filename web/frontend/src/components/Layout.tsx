import { NavLink, Outlet } from "react-router-dom";
import { useFilters } from "../context/FiltersContext";
import { ThemeToggle } from "./ThemeToggle";

const links = [
  { to: "/", label: "Dashboard" },
  { to: "/transactions", label: "Transactions" },
  { to: "/budgets", label: "Budgets" },
  { to: "/categories", label: "Categories" },
  { to: "/import", label: "Import" },
  { to: "/guide", label: "Guide" },
];

export function Layout() {
  const { months, month, setMonth, accounts, selectedAccounts, setSelectedAccounts, loading, error, refresh } =
    useFilters();

  return (
    <div className="flex min-h-screen">
      <aside className="flex w-64 flex-col border-r border-slate-200 bg-white p-4 dark:border-slate-800 dark:bg-slate-900">
        <div className="mb-6">
          <h1 className="text-lg font-semibold tracking-tight">Spend Analyzer</h1>
          <p className="text-xs text-slate-500 dark:text-slate-400">Local · private</p>
        </div>

        <nav className="flex flex-1 flex-col gap-1">
          {links.map((link) => (
            <NavLink
              key={link.to}
              to={link.to}
              end={link.to === "/"}
              className={({ isActive }) =>
                `rounded-lg px-3 py-2 text-sm ${
                  isActive
                    ? "bg-emerald-600 text-white"
                    : "text-slate-600 hover:bg-slate-100 dark:text-slate-300 dark:hover:bg-slate-800"
                }`
              }
            >
              {link.label}
            </NavLink>
          ))}
        </nav>

        <div className="mt-6 space-y-3 border-t border-slate-200 pt-4 dark:border-slate-800">
          <label className="block text-xs font-medium text-slate-500">Month</label>
          <select
            className="input w-full"
            value={month}
            onChange={(event) => setMonth(event.target.value)}
            disabled={loading || months.length === 0}
          >
            {months.map((item) => (
              <option key={item} value={item}>
                {item}
              </option>
            ))}
          </select>

          <label className="block text-xs font-medium text-slate-500">Accounts</label>
          <div className="max-h-40 space-y-1 overflow-y-auto text-sm">
            {accounts.map((account) => (
              <label key={account.id} className="flex items-center gap-2">
                <input
                  type="checkbox"
                  checked={selectedAccounts.includes(account.account_number)}
                  onChange={(event) => {
                    if (event.target.checked) {
                      setSelectedAccounts([...selectedAccounts, account.account_number]);
                    } else {
                      setSelectedAccounts(
                        selectedAccounts.filter((value) => value !== account.account_number),
                      );
                    }
                  }}
                />
                <span className="truncate" title={account.bank}>
                  {account.bank}
                </span>
              </label>
            ))}
          </div>

          <button type="button" className="btn-ghost w-full" onClick={refresh}>
            Refresh
          </button>
          <ThemeToggle />
        </div>
      </aside>

      <main className="flex-1 overflow-auto p-6">
        {error && (
          <div className="mb-4 rounded-lg border border-red-300 bg-red-50 p-3 text-sm text-red-800 dark:border-red-900 dark:bg-red-950 dark:text-red-200">
            {error}
          </div>
        )}
        <Outlet />
      </main>
    </div>
  );
}
