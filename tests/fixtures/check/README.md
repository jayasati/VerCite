# Report-check fixtures (synthetic — not real research)

"Drug X", the authors, journals, DOIs (`10.1234/fake.11xx`) and abstracts are invented. Each
abstract starts with "SYNTHETIC ABSTRACT, NOT A REAL STUDY." Model outputs on these files say
nothing about VeriCite's accuracy.

`synthetic_report.md` + `synthetic_abstracts.json` (used with `--offline --abstracts`) give a
deterministic processing path:

| Reference | Abstract file | Processing path |
|---|---|---|
| [1] fake.1101 | supports "lowered" | resolved → model (cited by 3 sentences; one sentence repeated → 1 shared model call) |
| [2] fake.1102 | says BP fell | resolved → model (the "raised" claim is written to contradict it) |
| [1, 2] | — | two rows, each verified against its own abstract only |
| [3] fake.1103 | unrelated (sleep history) | resolved → model (expected to find no evidence) |
| [4] fake.1104 | empty abstract | `ABSTRACT_UNAVAILABLE` `no_abstract_published` — model not called |
| [5] | no DOI, no reliable title | `NEEDS_REVIEW` `no_identifier` — model not called |
| "Regular exercise…" | — | `UNCITED` — model not called |

Unit tests run these files through a **fake pipeline** whose verdicts are fixed in the test, so the
path is deterministic. The real models are only run by the integration smoke test.
