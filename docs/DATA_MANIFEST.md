# Data Manifest

What was actually downloaded, from where, and how to verify it. All values below
were observed on **2026-10-27** by `python -m vericite download` (TEST_LOG run 21).
The download code pins every SHA-256 below and stops if a file differs
(`vericite/data/download.py`). Raw data is git-ignored; this file is the record.

## SciFact
| Field | Value |
|---|---|
| Official source | https://github.com/allenai/scifact (README "Download the dataset here") |
| URL downloaded | https://scifact.s3-us-west-2.amazonaws.com/release/latest/data.tar.gz |
| Version | "release/latest" tarball (no version number published). Repo HEAD at download time: `68b98a56d93e0f9da0d2aab4e6c3294699a0f72e` |
| Download date | 2026-10-27 |
| Tarball size / SHA-256 | 3,115,079 bytes · `11c621288d41ac144d29b13b0f8503b3820b7d6e8b1f6ff24dff335c196d76be` |
| Licence (official `LICENSE.md` in the repo) | claims files: **CC BY 4.0**; `corpus.jsonl` abstracts: **ODC-By 1.0** (from S2ORC); code: Apache 2.0 |
| Licence discrepancy | The Hugging Face card `allenai/scifact` states **CC BY-NC 2.0** while linking to the same `LICENSE.md`. We use the official GitHub source. Both permit academic, non-commercial use. |

Extracted files (inside `data/raw/scifact/data/`):

| File | Bytes | SHA-256 |
|---|---|---|
| `corpus.jsonl` | 8,307,875 | `b8d6c89624cb2ed74dee8938effc4f5d8bd2086887880af8110d64be4ceade62` |
| `claims_train.jsonl` | 175,616 | `f4c8fa82d8bd0653a9cc8d61a6ea48c25eacea64e90af5dbf390ebb1b74372f0` |
| `claims_dev.jsonl` | 65,007 | `86f0435d08fdb65d1aa41d1472684f57e6e71930626497bdf4d7a9ec1a632217` |
| `claims_test.jsonl` | 33,769 | `558930d75215c73f84a28fe538307d6d397c9de1ec7239514cf45f80d75d2ca3` |

The tarball also contains `cross_validation/fold_*/` and macOS `._*` metadata files.
**Never use `cross_validation/`**: every fold contains all 300 official dev claims
(checked 2026-10-27), so using it would leak the held-out set.

## HealthVer
| Field | Value |
|---|---|
| Official source | https://github.com/sarrouti/HealthVer |
| Commit pinned | `b5feab16b849e78164ef30ea4f41972ebebc42c8` (repo HEAD on 2026-10-27) |
| URLs | `https://raw.githubusercontent.com/sarrouti/HealthVer/<commit>/data/healthver_{train,dev,test}.csv` |
| Download date | 2026-10-27 |
| Licence (repo README) | **CC BY 4.0**; cite Sarrouti et al., "Evidence-based Fact-Checking of Health-related Claims" (BibTeX in the repo README: `booktitle={EMNLP}`, 2021) |

| File | Bytes | SHA-256 |
|---|---|---|
| `healthver_train.csv` | 4,303,261 | `57668949f79d0f46e66d74df4b0bc9812cad4d5ad7c5dd03dfba008a608b3f2a` |
| `healthver_dev.csv` | 804,885 | `6f8ea31cbcf2ea5a2d3c82d65587d66e96de4f70e72642bbf7f61fec6ef8a93a` |
| `healthver_test.csv` | 749,351 | `cf457d2dcddd7a736408082d0037527884f7ca3bda06729e1da5ec9e3b135819` |

## Generated (not source) files
`data/raw/manifest.json` (written by `download`), and everything in
`data/processed/` (written by `prepare`). Both git-ignored, both reproducible.
