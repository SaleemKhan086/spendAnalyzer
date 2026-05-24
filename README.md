# Spend Analyzer

Local-first CLI to import bank, credit card, and Google Pay statements, normalize merchants, categorize spending, and link duplicate transactions across sources. Data stays on your machine in SQLite.

## Requirements

- Python 3.9+
- macOS / Linux (developed on macOS; Windows should work with the same commands)

Optional for LLM categorization:

- [Ollama](https://ollama.com) with a small model (e.g. `llama3.2:3b` on 8–16 GB RAM)

## Setup

```bash
git clone <your-repo-url>
cd spendAnalyzer

python3 -m venv venv
source venv/bin/activate          # Windows: venv\Scripts\activate
pip install -r requirements.txt
```

Create a folder for your statement files (gitignored):

```bash
mkdir -p statements data
```

Put exports in `statements/` — CSV, Excel (`.xls`/`.xlsx`), or PDF. The app picks the best format when duplicates exist (CSV > Excel > PDF).

## Run from repo root

Always set `PYTHONPATH` so imports resolve:

```bash
export PYTHONPATH=.
```

Or prefix each command: `PYTHONPATH=. python -m spend_analyzer …`

## Typical workflow

```bash
# 1. Import all statements in a folder
python -m spend_analyzer import statements/

# 2. List imported accounts
python -m spend_analyzer list-accounts

# 3. Normalize merchant names (also runs on import; use to backfill)
python -m spend_analyzer normalize

# 4. Categorize with rules (config/rules.yaml)
python -m spend_analyzer categorize

# 5. Optional: LLM for remaining uncategorized rows (Ollama must be running)
python -m spend_analyzer categorize --use-llm --model llama3.2:3b

# 6. Tag cross-source duplicates (bank ↔ GPay ↔ card)
python -m spend_analyzer dedupe
```

Re-import and refresh existing rows:

```bash
python -m spend_analyzer import statements/ --update
```

Re-apply all categorization rules:

```bash
python -m spend_analyzer categorize --recategorize
```

## Supported statement types

| Source | Formats | Parser |
|--------|---------|--------|
| PNB bank | CSV | `pnb_csv` |
| HDFC bank | Excel | `hdfc_excel` |
| Google Pay | PDF | `gpay_pdf` |
| HDFC credit card | PDF (year-end) | `hdfc_credit_card_pdf` |

Folder import dedupes the same statement period (e.g. skips PNB PDF when CSV exists).

## Configuration

| File | Purpose |
|------|---------|
| `config/merchant_aliases.yaml` | Display names for merchants |
| `config/categories.yaml` | Category list and optional budgets |
| `config/rules.yaml` | Keyword/regex rules (run before LLM) |

Edit rules, then run `categorize` again. Rules win over existing categories only when you pass `--recategorize`.

## LLM categorization (optional)

1. Install and start Ollama.
2. Pull a model sized for your RAM:

```bash
ollama pull llama3.2:3b    # good default for MacBook Air
```

3. Run:

```bash
python -m spend_analyzer categorize --use-llm --model llama3.2:3b
```

Useful environment variables:

| Variable | Default | Description |
|----------|---------|-------------|
| `LLM_CATEGORIZE_BATCH_SIZE` | `10` | Transactions per Ollama request |
| `LLM_OLLAMA_TIMEOUT` | auto | Request timeout in seconds (`0` = scale with batch size) |
| `OLLAMA_MODEL` | `devstral-2` | Model if `--model` not passed |
| `OLLAMA_BASE_URL` | `http://localhost:11434` | Ollama API URL |
| `USE_LLM_CATEGORIZATION` | off | Set to `true` to enable LLM without `--use-llm` |

Smaller batches if requests time out:

```bash
LLM_CATEGORIZE_BATCH_SIZE=5 PYTHONPATH=. python -m spend_analyzer categorize --use-llm --model llama3.2:3b
```

Progress is printed per batch.

## Data location

- SQLite database: `data/spend_analyzer.db` (created on first import)
- Override: `export SPEND_ANALYZER_DB=/path/to/other.db`

These paths are in `.gitignore` — they are not pushed to GitHub.

## Tests

```bash
export PYTHONPATH=.
pytest
```

Fixture-based tests run without real statements. Tests that need files under `statements/` are skipped if that folder is empty.

## CLI reference

```bash
python -m spend_analyzer --help
python -m spend_analyzer import --help
python -m spend_analyzer categorize --help
```

| Command | Description |
|---------|-------------|
| `import <file\|folder>` | Parse and store transactions |
| `list-accounts` | Show accounts in the database |
| `normalize` | Re-run merchant normalization on all rows |
| `categorize` | Apply rules (+ optional `--use-llm`) |
| `dedupe` | Link duplicates and tag internal transfers |

## Project layout

```
spend_analyzer/     CLI entrypoint
parsers/            Bank / GPay / card parsers
services/           Import, normalize, categorize, dedupe
db/                 SQLAlchemy schema and repository
models/             Transaction dataclasses
config/             YAML rules and aliases
tests/              Pytest suite and fixtures
statements/         Your files (local only, gitignored)
data/               SQLite DB (gitignored)
```

## Privacy

- Statement files and the database are **not** committed to git.
- Do not commit `.env`, API keys, or real statement exports.
- LLM mode sends transaction descriptions to **local** Ollama only when you opt in with `--use-llm`.
