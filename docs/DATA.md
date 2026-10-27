# Data preparation

Sources, licences and checksums: see `DATA_MANIFEST.md`.

## Commands (repo root, `.venv` active)
```bash
python -m vericite download   # ~17 MB into data/raw/, verifies SHA-256, writes data/raw/manifest.json
python -m vericite prepare    # validates everything, splits, builds examples, prints counts
```
Both are safe to re-run. `download` skips files already present (but still verifies
them). `prepare` overwrites `data/processed/scifact/` with byte-identical output for
the same seed (`VERICITE_SEED`, default 42).

If `download` reports a SHA-256 mismatch, the upstream file has changed. Do not
delete and re-download without a team decision: it would change our data.

## Actual file formats (inspected, not assumed)

**SciFact `corpus.jsonl`** — one abstract per line:
`doc_id` (int), `title` (str), `abstract` (list of sentence strings), `structured` (bool).

**SciFact `claims_train.jsonl` / `claims_dev.jsonl`** — one claim per line:
`id` (int), `claim` (str), `cited_doc_ids` (list of int),
`evidence` (object: **doc id as a string** → list of evidence sets
`{"sentences": [int, ...], "label": "SUPPORT" | "CONTRADICT"}`).
A cited doc with no `evidence` entry means NOT ENOUGH INFO. Several evidence sets
for one doc each independently justify the same label.

**SciFact `claims_test.jsonl`** — only `id` and `claim`. **No labels** (0 of 300 rows
have evidence), confirming D-005.

**HealthVer `healthver_*.csv`** — columns `id, evidence, claim, label, topic_ip,
question`. `evidence` is a text snippet (not a whole abstract, no sentence
rationales). Labels: `Supports`, `Refutes`, `Neutral`.

## Label mapping
| Source | Raw label | VeriCite label |
|---|---|---|
| SciFact | `SUPPORT` | SUPPORTS |
| SciFact | `CONTRADICT` | CONTRADICTS |
| SciFact | cited doc without evidence | NEI |
| HealthVer | `Supports` | SUPPORTS |
| HealthVer | `Refutes` | CONTRADICTS |
| HealthVer | `Neutral` | NEI |

## How data is used
| Data | Use | Never used for |
|---|---|---|
| SciFact official train | our **train** + **validation** split (grouped, see below) | — |
| SciFact official dev | **final held-out evaluation only** (D-005); `prepare` only integrity-checks and counts it | exploration, tuning, threshold or model selection |
| SciFact official test | unused (no labels) | — |
| SciFact `cross_validation/` | **unused** — contains the dev claims | anything |
| HealthVer | cross-domain evaluation of the label predictor only (D-013) | training |

**Validation split.** Claims that share a cited document — directly or through a
chain of claims — form a group; whole groups go to one side. Groups are shuffled with
the seed and validation is filled to ≈20 % of claims. The claim ids on each side are
saved in `data/processed/scifact/split.json`. `prepare` stops if any claim or doc is on
both sides.

## Output files (`data/processed/scifact/`, generated)
| File | One row = |
|---|---|
| `train_rationale.jsonl`, `validation_rationale.jsonl` | (claim, one abstract sentence) with `is_evidence` 0/1 |
| `train_label.jsonl`, `validation_label.jsonl` | (claim, evidence text) with label; NEI evidence is 1–3 sampled sentences (`evidence_is_sampled: true`), the count drawn with the same odds as real evidence lengths in our train split (D-015) |
| `split.json` | seed, fraction, claim ids per side |
| `stats.json` | all counts printed by `prepare` |
