# annotation/

Team-built evaluation set of real AI-generated reports (D-028). Read `GUIDE.md` first.

| Path | Filled by | Notes |
|---|---|---|
| `reports/topics.txt`, `reports/generation_log.csv` | generator | prompt, tool, model, date |
| `reports/R*.txt`, `reports/R*_references.csv` | generator | verbatim output, never edited |
| `items.csv` | splitter | one row per (sentence, reference) |
| `labels/labeller_A.csv`, `labels/labeller_B.csv` | two labellers, independently | never edited after commit |
| `labels/adjudicated.csv` | third member | final labels + reasons |
| `templates/` | — | copy, don't edit |

Held out: never used for training or tuning; VeriCite runs on it once, in Phase 7.
Small team-written text files are committed to Git; no abstracts or model outputs are
stored here.
