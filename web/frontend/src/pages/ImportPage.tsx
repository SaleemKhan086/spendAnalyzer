import { useState } from "react";
import { Link } from "react-router-dom";
import { api } from "../api";
import { useFilters } from "../context/FiltersContext";

type PipelineAction = "normalize" | "dedupe" | "categorize" | null;

export function ImportPage() {
  const { refresh } = useFilters();
  const [file, setFile] = useState<File | null>(null);
  const [status, setStatus] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [pipelineBusy, setPipelineBusy] = useState<PipelineAction>(null);
  const [recategorize, setRecategorize] = useState(false);

  const upload = async () => {
    if (!file) return;
    setBusy(true);
    setStatus(null);
    try {
      const result = await api.importFile(file);
      setStatus(`Imported ${result.file_name}: ${result.inserted} new, ${result.skipped} skipped`);
      refresh();
    } catch (err) {
      setStatus(err instanceof Error ? err.message : "Import failed");
    } finally {
      setBusy(false);
    }
  };

  const runPipeline = async (action: PipelineAction) => {
    if (!action) return;
    setPipelineBusy(action);
    setStatus(null);
    try {
      if (action === "normalize") {
        const result = await api.normalize();
        setStatus(`Normalized ${result.updated} description(s)`);
      } else if (action === "dedupe") {
        const result = await api.dedupe();
        setStatus(
          `Dedupe: ${result.internal_transfers} internal transfer(s), ` +
            `${result.duplicate_groups} duplicate group(s), ` +
            `${result.transactions_tagged} transaction(s) tagged`,
        );
      } else if (action === "categorize") {
        const result = await api.categorize({ recategorize });
        setStatus(
          `Categorized: ${result.rule_applied} by rules` +
            (result.unchanged ? `, ${result.unchanged} still uncategorized` : ""),
        );
      }
      refresh();
    } catch (err) {
      setStatus(err instanceof Error ? err.message : `${action} failed`);
    } finally {
      setPipelineBusy(null);
    }
  };

  const anyBusy = busy || pipelineBusy !== null;

  return (
    <div className="mx-auto max-w-2xl space-y-8">
      <div>
        <h2 className="text-2xl font-semibold">Import &amp; pipeline</h2>
        <p className="mt-1 text-sm text-slate-500">
          Run steps in order after new statements.{" "}
          <Link to="/guide" className="text-emerald-600 hover:underline">
            Read the guide
          </Link>{" "}
          for LLM categorization via CLI.
        </p>
      </div>

      <section className="card space-y-4">
        <h3 className="font-medium">1. Import statement</h3>
        <p className="text-sm text-slate-500">
          PNB CSV, HDFC Excel, GPay PDF, or HDFC credit card PDF → saved to statements/ and loaded
          into SQLite.
        </p>
        <input
          type="file"
          accept=".csv,.xls,.xlsx,.pdf"
          disabled={anyBusy}
          onChange={(event) => setFile(event.target.files?.[0] ?? null)}
        />
        <button type="button" className="btn-primary" disabled={!file || anyBusy} onClick={upload}>
          {busy ? "Importing…" : "Import"}
        </button>
      </section>

      <section className="card space-y-4">
        <h3 className="font-medium">2. Process data</h3>
        <p className="text-sm text-slate-500">
          Normalize descriptions, apply rule-based categories, then dedupe cross-source duplicates.
          For uncategorized rows, use Ollama from the terminal — see the{" "}
          <Link to="/guide#llm" className="text-emerald-600 hover:underline">
            Guide
          </Link>
          .
        </p>

        <div className="flex flex-col gap-2 sm:flex-row sm:flex-wrap">
          <button
            type="button"
            className="btn-ghost"
            disabled={anyBusy}
            onClick={() => runPipeline("normalize")}
          >
            {pipelineBusy === "normalize" ? "Normalizing…" : "Normalize"}
          </button>
          <button
            type="button"
            className="btn-ghost"
            disabled={anyBusy}
            onClick={() => runPipeline("categorize")}
          >
            {pipelineBusy === "categorize" ? "Categorizing…" : "Categorize (rules)"}
          </button>
          <button
            type="button"
            className="btn-ghost"
            disabled={anyBusy}
            onClick={() => runPipeline("dedupe")}
          >
            {pipelineBusy === "dedupe" ? "Deduping…" : "Dedupe"}
          </button>
        </div>

        <div className="border-t border-slate-200 pt-3 text-sm dark:border-slate-800">
          <label className="flex items-center gap-2">
            <input
              type="checkbox"
              checked={recategorize}
              disabled={anyBusy}
              onChange={(event) => setRecategorize(event.target.checked)}
            />
            Re-categorize all (overwrites rule-based categories)
          </label>
        </div>
      </section>

      {status && (
        <p className="rounded-lg border border-slate-200 bg-slate-50 p-3 text-sm dark:border-slate-800 dark:bg-slate-900">
          {status}
        </p>
      )}
    </div>
  );
}
