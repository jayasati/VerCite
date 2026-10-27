# Test fixtures

`sample_claims.jsonl` is **hand-written and synthetic**. "Drug X" is not a real drug,
and the abstract is not from a real paper. It exists only so tests have a tiny,
fixed input. It must never be used as training data or reported as a result.

One JSON object per line:

| Field | Meaning |
|---|---|
| `id` | unique example id |
| `claim` | the sentence being checked |
| `abstract` | the cited abstract, already split into sentences |
| `label` | `SUPPORTS`, `CONTRADICTS` or `NEI` |
| `evidence_sentences` | 0-based indices into `abstract` of the gold evidence; empty for `NEI` |

Note: the gold NEI example has no evidence sentences. That is correct for *gold
labels*. The separate rule "NEI training examples get 1–3 sampled sentences, never
empty evidence" applies later, when label-predictor *training examples* are built.
