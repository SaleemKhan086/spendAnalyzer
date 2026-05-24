import { Link } from "react-router-dom";

const steps = [
  {
    order: 1,
    name: "Import",
    where: "Import page",
    summary: "Parse a statement file and load transactions into your local database.",
    detail:
      "Supports PNB CSV, HDFC Excel, Google Pay PDF, and HDFC credit card PDF. The file is saved under statements/ on your machine, then parsed. Re-importing the same transactions is safe — duplicates are skipped by stable IDs.",
  },
  {
    order: 2,
    name: "Normalize",
    where: "Import page",
    summary: "Clean up merchant descriptions (UPI, NEFT, ACH patterns) on all rows.",
    detail:
      "Runs across the whole database, not just the file you imported. Useful after bulk imports or if narrations look noisy in the Transactions table. Does not change amounts or categories.",
  },
  {
    order: 3,
    name: "Categorize (rules)",
    where: "Import page",
    summary: "Apply keyword/regex rules from config/rules.yaml.",
    detail:
      "The UI button runs rules only. Rows that do not match stay uncategorized until you run LLM categorization from the terminal (see below). “Re-categorize all” re-runs rules on every transaction. Manual edits in Transactions are kept unless you re-categorize.",
  },
  {
    order: 4,
    name: "Dedupe",
    where: "Import page",
    summary: "Link GPay ↔ bank duplicates and tag internal transfers.",
    detail:
      "Marks duplicate rows with exclude:spend so Dashboard spend is not double-counted. Also tags credit-card bill payments and similar internal moves. Run after categorization so transfer categories are consistent.",
  },
];

export function GuidePage() {
  return (
    <div className="mx-auto max-w-3xl space-y-8">
      <div>
        <h2 className="text-2xl font-semibold">Guide</h2>
        <p className="mt-1 text-sm text-slate-500">
          Local-first workflow: your statements and database never leave this machine.
        </p>
      </div>

      <section className="card space-y-3">
        <h3 className="font-medium">Recommended order</h3>
        <p className="text-sm text-slate-600 dark:text-slate-400">
          After adding new statements:{" "}
          <strong>Import → Normalize → Categorize (rules) → Dedupe</strong>. For remaining
          uncategorized rows, run <strong>LLM categorize in the terminal</strong> (optional). Then
          click <strong>Refresh</strong> in the sidebar.
        </p>
        <p className="text-sm">
          <Link to="/import" className="text-emerald-600 hover:underline">
            Go to Import &amp; pipeline →
          </Link>
        </p>
      </section>

      <section className="space-y-4">
        <h3 className="font-medium">Pipeline steps</h3>
        {steps.map((step) => (
          <article key={step.name} className="card space-y-2">
            <div className="flex items-baseline gap-2">
              <span className="flex h-6 w-6 shrink-0 items-center justify-center rounded-full bg-emerald-600 text-xs font-medium text-white">
                {step.order}
              </span>
              <h4 className="font-medium">{step.name}</h4>
              <span className="text-xs text-slate-500">({step.where})</span>
            </div>
            <p className="text-sm text-slate-700 dark:text-slate-300">{step.summary}</p>
            <p className="text-sm text-slate-500">{step.detail}</p>
          </article>
        ))}
      </section>

      <section id="llm" className="card space-y-4 scroll-mt-6">
        <h3 className="font-medium">LLM categorization (Ollama, CLI only)</h3>
        <p className="text-sm text-slate-600 dark:text-slate-400">
          Sends transaction descriptions to <strong>local Ollama only</strong> — nothing leaves your
          machine. Run this after rule-based categorize, for rows still marked Uncategorized.
        </p>

        <div className="space-y-2">
          <h4 className="text-sm font-medium">1. Install and start Ollama</h4>
          <p className="text-sm text-slate-500">
            Download from{" "}
            <a
              href="https://ollama.com"
              className="text-emerald-600 hover:underline"
              target="_blank"
              rel="noreferrer"
            >
              ollama.com
            </a>
            . On macOS, open the Ollama app or run <code className="text-xs">ollama serve</code> so
            the API is listening on port 11434.
          </p>
        </div>

        <div className="space-y-2">
          <h4 className="text-sm font-medium">2. Pull a model</h4>
          <p className="text-sm text-slate-500">
            For a MacBook Air (8–16 GB RAM), a small model is usually enough:
          </p>
          <pre className="overflow-x-auto rounded-lg bg-slate-100 p-3 text-xs dark:bg-slate-800">
            ollama pull llama3.2:3b
          </pre>
        </div>

        <div className="space-y-2">
          <h4 className="text-sm font-medium">3. Run categorize from the repo root</h4>
          <p className="text-sm text-slate-500">
            Activate your venv, then use <code className="text-xs">PYTHONPATH=.</code> so imports
            resolve:
          </p>
          <pre className="overflow-x-auto rounded-lg bg-slate-100 p-3 text-xs dark:bg-slate-800">
{`cd /path/to/spendAnalyzer
source venv/bin/activate

# Basic: rules already ran in UI; LLM fills uncategorized rows
PYTHONPATH=. python -m spend_analyzer categorize --use-llm --model llama3.2:3b

# Smaller batches if requests time out (default batch size is 10)
PYTHONPATH=. python -m spend_analyzer categorize --use-llm --model llama3.2:3b --batch-size 5

# Re-run LLM on everything (including rows already categorized)
PYTHONPATH=. python -m spend_analyzer categorize --use-llm --model llama3.2:3b --recategorize`}
          </pre>
        </div>

        <div className="space-y-2">
          <h4 className="text-sm font-medium">Optional environment variables</h4>
          <ul className="list-inside list-disc space-y-1 text-sm text-slate-500">
            <li>
              <code className="text-xs">OLLAMA_MODEL</code> — default model if you omit{" "}
              <code className="text-xs">--model</code>
            </li>
            <li>
              <code className="text-xs">OLLAMA_BASE_URL</code> — default{" "}
              <code className="text-xs">http://localhost:11434</code>
            </li>
            <li>
              <code className="text-xs">LLM_CATEGORIZE_BATCH_SIZE</code> — transactions per request
              (default 10)
            </li>
            <li>
              <code className="text-xs">USE_LLM_CATEGORIZATION=true</code> — enable LLM without{" "}
              <code className="text-xs">--use-llm</code>
            </li>
          </ul>
        </div>

        <p className="text-sm text-slate-500">
          When finished, click <strong>Refresh</strong> in the UI sidebar to see updated categories.
        </p>
      </section>

      <section className="card space-y-3">
        <h3 className="font-medium">Dashboard metrics</h3>
        <ul className="list-inside list-disc space-y-2 text-sm text-slate-600 dark:text-slate-400">
          <li>
            <strong>Spend</strong> — outflows that count as real spending (excludes Transfer, Income,
            and duplicate-tagged rows).
          </li>
          <li>
            <strong>Total in / out</strong> — all credits and debits in the selected month, including
            salary, transfers, and both GPay and bank lines before dedupe. Use for cash-flow view, not
            budget tracking.
          </li>
          <li>
            <strong>Month &amp; accounts</strong> — sidebar filters apply to Dashboard, Transactions,
            and Budgets.
          </li>
        </ul>
      </section>

      <section className="card space-y-3">
        <h3 className="font-medium">CLI equivalent (no LLM)</h3>
        <p className="text-sm text-slate-500">Same pipeline steps as the UI buttons:</p>
        <pre className="overflow-x-auto rounded-lg bg-slate-100 p-3 text-xs dark:bg-slate-800">
{`PYTHONPATH=. python -m spend_analyzer import statements/your-file.csv
PYTHONPATH=. python -m spend_analyzer normalize
PYTHONPATH=. python -m spend_analyzer categorize
PYTHONPATH=. python -m spend_analyzer dedupe
PYTHONPATH=. python -m spend_analyzer summary --month 2026-04`}
        </pre>
      </section>

      <section className="card space-y-2">
        <h3 className="font-medium">Dev servers</h3>
        <ul className="list-inside list-disc text-sm text-slate-600 dark:text-slate-400">
          <li>
            API: <code className="text-xs">./scripts/dev-api.sh</code> → localhost:8000
          </li>
          <li>
            UI: <code className="text-xs">./scripts/dev-ui.sh</code> → localhost:5173
          </li>
        </ul>
      </section>
    </div>
  );
}
