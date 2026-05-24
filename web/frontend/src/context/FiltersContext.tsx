import {
  createContext,
  useCallback,
  useContext,
  useEffect,
  useMemo,
  useState,
  type ReactNode,
} from "react";
import { api } from "../api";
import type { Account } from "../types";

interface FiltersState {
  months: string[];
  month: string;
  setMonth: (month: string) => void;
  accounts: Account[];
  selectedAccounts: string[];
  setSelectedAccounts: (accounts: string[]) => void;
  loading: boolean;
  error: string | null;
  refresh: () => void;
  version: number;
}

const FiltersContext = createContext<FiltersState | null>(null);

export function FiltersProvider({ children }: { children: ReactNode }) {
  const [months, setMonths] = useState<string[]>([]);
  const [month, setMonth] = useState("");
  const [accounts, setAccounts] = useState<Account[]>([]);
  const [selectedAccounts, setSelectedAccounts] = useState<string[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [tick, setTick] = useState(0);

  const refresh = useCallback(() => setTick((value) => value + 1), []);

  useEffect(() => {
    let cancelled = false;
    (async () => {
      setLoading(true);
      setError(null);
      try {
        const [monthList, accountList] = await Promise.all([api.months(), api.accounts()]);
        if (cancelled) return;
        setMonths(monthList);
        setMonth((current) => current || monthList[0] || "");
        setAccounts(accountList);
        setSelectedAccounts(accountList.map((item) => item.account_number));
      } catch (err) {
        if (!cancelled) setError(err instanceof Error ? err.message : "Failed to load filters");
      } finally {
        if (!cancelled) setLoading(false);
      }
    })();
    return () => {
      cancelled = true;
    };
  }, [tick]);

  const value = useMemo(
    () => ({
      months,
      month,
      setMonth,
      accounts,
      selectedAccounts,
      setSelectedAccounts,
      loading,
      error,
      refresh,
      version: tick,
    }),
    [months, month, accounts, selectedAccounts, loading, error, refresh, tick],
  );

  return <FiltersContext.Provider value={value}>{children}</FiltersContext.Provider>;
}

export function useFilters() {
  const context = useContext(FiltersContext);
  if (!context) throw new Error("useFilters must be used within FiltersProvider");
  return context;
}
