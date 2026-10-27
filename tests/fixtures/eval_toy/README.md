# Toy evaluation fixtures (hand-calculated, synthetic)

Seven made-up claims used only to check that the metric code is correct. These are
**toy checks, not results**: no number computed from these files says anything about
VeriCite's quality.

Files use the official SciFact formats: `gold.jsonl` (claims), `pipeline_preds.jsonl`
(leaderboard format), `rationale_preds.jsonl`, `label_preds.jsonl`,
`retrieval_preds.jsonl`, and a dummy `corpus.jsonl` (the reference scripts require one).

| Claim | What it tests |
|---|---|
| 1 | The worked example in allenai/scifact `doc/evaluation.md`: two gold docs, two evidence sets in doc 11 (`[0,1]` and `[11]`), partial overlap (predicts 1 but not 0), an extra wrong doc 16 |
| 2 | Right evidence sentence, wrong label |
| 3 | Gold NEI (no evidence) but a doc is predicted |
| 4 | Gold evidence set of 4 sentences, all predicted (the official 3-sentence cap becomes 4) |
| 5 | Gold evidence missed entirely (predicted NEI) |
| 6 | Correct sentence predicted 4th, so it is cut by the 3-sentence abstract cap |
| 7 | Contradiction predicted NEI in the pipeline, SUPPORT in label prediction |

## Hand calculation — pipeline metrics (official leaderboard definitions)

Abstracts: relevant = gold docs with evidence = 2+1+0+1+1+1+1 = **7**;
retrieved = predicted docs = 2+1+1+1+0+1+0 = **6**.
- label-only correct: claim 1 doc 11, claim 4 doc 40, claim 6 doc 60 = **3** →
  P = 3/6, R = 3/7, F1 = 2·3/(6+7) = **6/13**
- rationalized correct: claim 1 doc 11 (`[11]` ⊂ `[1,11,13]`), claim 4 (cap = max(3,4) = 4)
  = **2** (claim 6 fails: first 3 are `[4,5,6]`) → P = 2/6, R = 2/7, F1 = **4/13**

Sentences: relevant = 3+1 (claim 1) +1 +0 +4 +1 +1 +1 = **12**;
retrieved = 5+1+1+4+0+4+0 = **15**.
- selection correct: claim 1: sentence 11 only (1 lacks 0; 13, 18, 20 not gold) = 1;
  claim 2: 1; claim 4: 4; claim 6: 1 → **7** → P = 7/15, R = 7/12, F1 = 14/27
- label correct: as selection but drop claim 2 (wrong label) → **6** →
  P = 6/15, R = 6/12, F1 = 12/27 = **4/9**

## Hand calculation — rationale selection

Same sentences as above, labels ignored: P = 7/15, R = 7/12, F1 = **14/27**.

## Hand calculation — label prediction

Pairs (true → predicted): S→S, S→C, C→C, N→N, N→S, C→S.
- accuracy = 3/6 = **0.5**
- SUPPORT: P = 1/3, R = 1/2, F1 = 0.4 · CONTRADICT: P = 1/2, R = 1/2, F1 = 0.5 ·
  NEI: P = 1/1, R = 1/2, F1 = 2/3
- macro-F1 = (0.4 + 0.5 + 2/3)/3 = **47/90** ≈ 0.5222; without NEI = **0.45**
- confusion (rows true C, N, S; columns predicted C, N, S): `[[1,0,1],[0,1,1],[1,0,1]]`

## Hand calculation — retrieval hits

hit-one: claims 1, 2, 3 (no gold docs counts as a hit), 5, 7 = **5/7**;
hit-all: claims 2, 3, 5, 7 = **4/7**.
