# VeriCite

VeriCite checks whether a cited paper's **abstract** supports a claim sentence, and
answers **SUPPORTS**, **CONTRADICTS** or **NEI** (not enough info), showing the abstract
sentences it used as evidence.

> **Status:** Phase 12 — a local app (`python -m vericite app`) uploads a report, shows the citations it
> found, fetches the cited abstracts, verifies each cited sentence with the two trained models and exports
> CSV/Markdown. The final held-out evaluation (Phase 13) follows. See `docs/PROJECT_STATE.md`.

**Limitations:** it reads abstracts only (not full text, tables or figures), it will
be trained on biomedical data, its confidence scores are not calibrated, and its
predictions can be wrong.

## Setup (once per laptop)

Needs **Python 3.11** (newer versions lack reliable PyTorch support for later
phases) and Git. On Windows the `py` launcher selects the version.

```bash
git clone <repo-url> VerCite      # or open your existing copy
cd VerCite
py -3.11 -m venv .venv            # macOS/Linux: python3.11 -m venv .venv
```

Activate the environment:

| Shell | Command |
|---|---|
| PowerShell | `.venv\Scripts\Activate.ps1` |
| Git Bash | `source .venv/Scripts/activate` |
| macOS/Linux | `source .venv/bin/activate` |

Then install the development tools:

```bash
python -m pip install -r requirements.txt -r requirements-dev.txt
```

Optional: `cp .env.example .env` and edit it to change where data, checkpoints and
reports are stored. Without `.env`, the defaults in `.env.example` are used. VeriCite
needs no API keys.

## Run

Always run commands from the repository root, with the environment active.

```bash
python -m vericite info       # health check: version, resolved folders, seed
```

Expected: it prints `VeriCite 0.1.0`, the three folders (they may say
`not created yet`), the seed, and `heavy ML modules loaded: none`.

### Data

```bash
python -m vericite download   # SciFact + HealthVer into data/raw/ (~17 MB), checksum-verified
python -m vericite prepare    # validate, split train/validation, build training examples
```

Details, file formats and the rules about the held-out split: `docs/DATA.md`.
Sources, licences and checksums: `docs/DATA_MANIFEST.md`.

### Rationale selector (Phase 4, needs an NVIDIA GPU)

```bash
python -m pip install "torch==2.14.1" --index-url https://download.pytorch.org/whl/cu130   # once; see requirements.txt
python -m vericite gate              # memory/speed check (D-003), keeps no weights
python -m vericite smoke-rationale   # tiny end-to-end check, keeps no weights
python -m vericite train-rationale   # ~15-20 min on an RTX 3050 laptop GPU
```

Settings: `configs/rationale_selector.json`. The model is saved to
`checkpoints/finetuned/phase4_rationale_selector_seed42/` (~750 MB, not in Git); logs and
metrics to `reports/generated/experiments/phase4_rationale_selector_seed42/`.

### Label predictor (Phase 5, needs an NVIDIA GPU; ~5 min)

```bash
python -m vericite smoke-label      # tiny end-to-end check, keeps no weights
python -m vericite train-label      # saves checkpoints/finetuned/phase5_label_predictor_seed42/
python -m vericite evaluate-label   # gold vs selected evidence, NLI-transfer vs fine-tuned, full pipeline
```

### Read a report (Phase 8, no GPU, no network)

```bash
python -m vericite extract tests/fixtures/reports/sample_report.docx   # JSON blocks + warnings
```

Supported: `.txt`, `.md`, `.docx`. PDF is not supported (D-049). Details: `docs/REPORT_FORMAT_SUPPORT.md`.

```bash
python -m vericite parse-report tests/fixtures/reports/sample_report.docx   # cited sentence -> reference pairs
```

### Find the cited papers (Phase 10, network, no GPU)

```bash
python -m vericite lookup-report my_report.docx              # DOI lookup, then title search (Semantic Scholar)
python -m vericite lookup-report my_report.docx --offline    # no network: cache and --abstracts file only
python -m vericite lookup-report my_report.docx --abstracts abstracts.json   # {"<doi>": {"title", "abstract", "year"}}
python -m vericite clear-cache                               # delete data/cache/papers.sqlite
```

Only DOIs and extracted paper titles are sent (titles to Semantic Scholar; DOIs also to PubMed, which
supplies abstracts Semantic Scholar lacks); report sentences never leave the laptop.
An optional key goes in `.env` as `SEMANTIC_SCHOLAR_API_KEY=...` (never commit it). Answers are
cached for 30 days (`--refresh` to fetch again). A paper the service cannot be reached for is
`ABSTRACT_UNAVAILABLE`, never "not found" — run the command again later.

### The app (Phase 12)

```bash
python -m vericite app        # opens http://localhost:8501; Ctrl+C to stop
```

Upload a `.txt`, `.md` or `.docx` report → preview → **Find papers** → (optionally choose among candidate
papers) → **Verify** → filter and open rows → download CSV / Markdown / JSON. Runs only on this computer
(127.0.0.1, no usage statistics). The report stays in memory and is never saved; the only file written is
the paper cache (`data/cache/papers.sqlite`, cleared from the sidebar). Demo without network: tick
**Offline** and upload `tests/fixtures/check/synthetic_abstracts.json` in the sidebar, then the report
`tests/fixtures/check/synthetic_report.md`. Walkthrough: `docs/PHASE_REPORTS/PHASE_12.md`.

### Check a folder of reports, and the HTML report

```bash
python -m vericite check-folder my_reports/                  # every .txt/.md/.docx; one HTML per report + summary.csv
python -m vericite check-folder my_reports/ --output-dir results/
```

Each report gets a one-file HTML page (open it in any browser or send it): the report with each cited sentence
coloured by its result (click it to jump to the evidence), cards with the paper links and evidence, and the
calibrated confidence. The app offers the same HTML as a download. `summary.md` / `summary.csv` compare the
reports: results and how many cited references were found, not found, the wrong paper or without abstract.

### AI second check (OpenAI)

Put `OPENAI_API_KEY=...` in `.env` (never commit it). After VeriCite's own model has checked each sentence, an OpenAI
model checks it again; if it disagrees **and** the abstract sentences it quotes really exist, its verdict is shown
(the model's verdict is still listed). This sends each checked sentence and its abstract to OpenAI (`store: false`).
`VERICITE_AI_CHECK=off` in `.env` keeps everything on the laptop; `doubtful` checks only CONTRADICTS / NEI / unsure rows.

### Calibrated confidence

`python -m vericite calibrate` fits one temperature on the validation split (`configs/calibration.json`, committed);
`python scripts/plot_reliability.py` draws the reliability diagram. Verdicts do not change; the app shows
"confidence 92 % (calibrated)" next to a verdict. See `docs/EVALUATION.md` and D-069 for how it was chosen.

### Check a whole report from the command line (Phase 11, needs the two checkpoints; GPU optional)

```bash
python -m vericite check-report my_report.docx --output result.json
python -m vericite check-report tests/fixtures/check/synthetic_report.md --offline \
    --abstracts tests/fixtures/check/synthetic_abstracts.json --device cpu   # synthetic demo
```

Each (sentence, reference) pair gets a status; only pairs whose paper and abstract were found are
verified (SUPPORTS / CONTRADICTS / NEI with up to 3 evidence sentences). `scores` are raw model
outputs, **not calibrated** and not a probability that the claim is true. Without the checkpoints the
command still maps and looks up, marks rows `VERIFICATION_ERROR` (`model_unavailable`) and exits with 3.

### Pipeline evaluation (Phase 6, GPU, ~3.5 min)

```bash
python -m vericite evaluate-pipeline   # oracle + BM25 top-3 (validation), HealthVer dev
```

In Python: `VeriCitePipeline.load(selector_dir, label_dir).verify(claim, sentences)`.

### Baselines (validation split only, CPU, a few seconds)

```bash
python -m vericite baselines   # writes reports/generated/experiments/phase3_baselines_seed42/
```

What each metric means: `docs/EVALUATION.md`. To re-check our metric code against the
official SciFact scripts, see the header of `scripts/compare_reference_metrics.py`.

## Test

```bash
python -m pytest
```

Expected: all tests pass. Tests use only tiny synthetic files in `tests/fixtures/`,
never a real dataset, so they run without downloading anything.

## Folders

| Folder | What it holds | In Git? |
|---|---|---|
| `vericite/` | the Python package (all project code) | yes |
| `tests/` | automated tests and tiny synthetic fixtures | yes |
| `docs/` | project brief, decisions, state, phase reports, test log | yes |
| `data/` | downloaded and processed datasets (created in later phases) | no |
| `checkpoints/` | trained model weights (later phases) | no |
| `reports/generated/` | generated metrics and plots (later phases) | no |
| `.venv/` | your local Python environment | no |
