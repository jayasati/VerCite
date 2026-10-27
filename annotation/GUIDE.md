# Real-report evaluation set — labelling guide (D-028)

Goal: measure how well VeriCite works on **real AI-generated reports**, not only on
SciFact. Your team builds a small, carefully labelled test set; VeriCite is run on it
**once, in Phase 7, after the labels are frozen**.

> Golden rule: labellers never see VeriCite's output, and these labels are never used
> to train or tune anything. They are a second held-out test set.

## Step 1 — Generate the reports (one person, ~1 hour)

1. Choose **3 biomedical topics** (VeriCite is trained on biomedical claims), e.g.
   "Does vitamin D supplementation reduce respiratory infections?". Write them in
   `reports/topics.txt`.
2. Use **exactly** this prompt for each topic, in a fresh chat, and record the tool,
   model name/version shown, and date in `reports/generation_log.csv`:

   ```
   Write a short research summary (about 300 words) answering: <TOPIC>
   Support each factual statement with numbered citations like [1], [2].
   End with a reference list giving, for each number, the paper title, authors,
   year and DOI.
   ```

3. Save each answer **verbatim** (no edits, even if wrong) as `reports/R1.txt`,
   `R2.txt`, `R3.txt`.
4. Copy each reference list into `reports/R1_references.csv` (template:
   `templates/references.csv`): number, DOI and title exactly as ChatGPT wrote them.

If the three reports give fewer than ~50 cited sentence–reference pairs, add a 4th topic.

## Step 2 — Split into items (one person, ~30 min)

Fill `templates/items.csv` → `items.csv`: one row per **(sentence, reference)** pair.
A sentence citing [1] and [3] becomes two rows. Sentences with no citation are **not**
items (VeriCite lists them as uncited). Give each row an `item_id` like `R1-S04-ref3`.

## Step 3 — Label independently (two people, ~2 hours each)

Each labeller copies `templates/labels.csv` to `labels/labeller_A.csv` /
`labels/labeller_B.csv` and labels **every item alone**. **Do not discuss items until
both files are complete and committed.**

For each item:
1. Look up the reference by its DOI (https://doi.org/<DOI>). If that fails, search the
   exact title on Google Scholar / PubMed. Record what you did in `lookup`.
2. Read **only the abstract** — not the full text, not your own knowledge.
3. Choose exactly one label:

| Label | Use when |
|---|---|
| `SUPPORTS` | The abstract states what the sentence claims (same direction; numbers/population compatible). |
| `CONTRADICTS` | The abstract states the opposite or an incompatible result. |
| `NEI` | The paper exists and has an abstract, but the abstract does not establish the claim either way — including when it supports only **part** of a multi-part sentence (write `partial` in notes). |
| `CITATION_NOT_FOUND` | No paper matches: the DOI does not resolve **and** an exact-title search finds nothing. (Likely fabricated.) |
| `WRONG_PAPER` | The DOI resolves to a paper whose title clearly differs from the cited title. Label against nothing; note both titles. |
| `NO_ABSTRACT` | The paper exists but no abstract is available. |

4. If `SUPPORTS` or `CONTRADICTS`, copy the abstract sentence(s) that justify it into
   `evidence` (at most 3).
5. If unsure, still choose the best label and write `unsure` + reason in `notes`.

Tie-breakers: hedged claims ("may reduce") vs firm findings in the abstract → judge the
substance, note the hedge. A claim about humans supported only by an animal study →
`NEI` (note `population`). Over-precise numbers not in the abstract → `NEI`.

## Step 4 — Agree on gold labels (third person, ~1 hour)

After both label files are committed: list the disagreements, and the third team member
decides each one (with the two labellers explaining) in `labels/adjudicated.csv`.
Record the reason. **Keep both original files unchanged** — Phase 7 reports raw
agreement and Cohen's kappa between labellers A and B.

## Step 5 — Freeze

Commit `reports/`, `items.csv` and `labels/` **before** VeriCite is run on them. The
commit hash is the proof that labels were not influenced by the system. After that,
the files are never edited (corrections go in a new, dated file with reasons).

## What Phase 7 will report
- Agreement between labellers (raw %, Cohen's kappa) — how hard the task is for humans.
- VeriCite vs adjudicated labels: accuracy and per-label results on items with an
  abstract; how many citations were not found / wrong paper.
- Every limitation: small sample, three topics, one generator, abstracts only.
