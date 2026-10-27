"""`python -m vericite baselines`: run all Phase 3 baselines on OUR validation split.

Reads only: corpus.jsonl, claims_train.jsonl (rows of our validation claims), and the
processed train/validation files. The official dev split (held out, D-005) is never
opened here. Everything is written to
reports/generated/experiments/phase3_baselines_seed<seed>/.
"""

import hashlib
import json
import platform
import subprocess
from collections import defaultdict
from datetime import date
from pathlib import Path

import sklearn

from vericite.baselines import (
    TfidfLabelClassifier,
    TfidfRationaleSelector,
    label_input,
    majority_label,
    select_sentences,
)
from vericite.config import REPO_ROOT, Settings
from vericite.data.prepare import write_jsonl
from vericite.data.scifact import load_corpus, read_jsonl
from vericite.evaluation.classification import label_metrics
from vericite.evaluation.scifact_metrics import pipeline_metrics, rationale_selection_metrics, retrieval_hits
from vericite.labels import CONTRADICTS, LABELS, NOT_ENOUGH_INFO, SUPPORTS
from vericite.retrieval.bm25 import BM25, abstract_text

THRESHOLD_GRID = [round(0.05 * i, 2) for i in range(1, 20)]
RETRIEVAL_KS = (1, 3, 5, 10, 20)
TO_OFFICIAL = {SUPPORTS: "SUPPORT", CONTRADICTS: "CONTRADICT"}


def sha256_of(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def git_state() -> dict:
    """The commit the code came from, and whether uncommitted changes were present."""
    def git(*args: str) -> str:
        return subprocess.run(["git", *args], cwd=REPO_ROOT, capture_output=True, text=True).stdout.strip()

    return {"commit": git("rev-parse", "HEAD") or None, "uncommitted_changes": bool(git("status", "--porcelain"))}


EXPERIMENT_README = """# {name}

REAL results on OUR VALIDATION SPLIT ({claims} claims carved from official SciFact
train). Not the held-out official dev split, which was not opened.

- Rationale threshold was chosen on this same split, so rationale and pipeline
  numbers are optimistic.
- Pipeline numbers use the cited (oracle) abstracts, not retrieved ones.
- BM25 `hit_one`/`hit_all` follow the official script, which counts claims without
  evidence as hits; `bm25_retrieval_claims_with_evidence_only` is our supplementary
  view without them.
- Toy metric checks are NOT here; they are unit tests (tests/test_scifact_metrics.py)
  and the reference comparison in docs/TEST_LOG.md.

Files: config.json (settings, versions, input checksums), metrics.json, and the
predictions behind every number (*.jsonl). Regenerate: `python -m vericite baselines`.
"""


def rationale_predictions(examples: list[dict], probabilities: list[float], claim_ids: list[int], threshold: float) -> list[dict]:
    """Official rationale format, one row per validation claim, in claim order."""
    scored = defaultdict(list)
    for example, probability in zip(examples, probabilities):
        scored[(example["claim_id"], example["doc_id"])].append((example["sentence_index"], probability))
    rows = {claim_id: {"claim_id": claim_id, "evidence": {}} for claim_id in claim_ids}
    for (claim_id, doc_id), sentence_scores in scored.items():
        selected = select_sentences(sentence_scores, threshold)
        if selected:
            rows[claim_id]["evidence"][str(doc_id)] = selected
    return [rows[claim_id] for claim_id in claim_ids]


def tune_threshold(gold_rows, examples, probabilities, claim_ids) -> tuple[float, list[dict]]:
    sweep = []
    for threshold in THRESHOLD_GRID:
        preds = rationale_predictions(examples, probabilities, claim_ids, threshold)
        sweep.append({"threshold": threshold, **rationale_selection_metrics(gold_rows, preds)})
    best = max(sweep, key=lambda row: (row["rationale_selection_f1"], -row["threshold"]))
    return best["threshold"], sweep


def oracle_label_inputs(label_rows: list[dict], corpus) -> list[dict]:
    """One input per (claim, doc): union of its gold evidence sets, or its NEI sample.

    This is the unit the official label_prediction.py scores.
    """
    grouped = {}
    for row in label_rows:
        key = (row["claim_id"], row["doc_id"])
        entry = grouped.setdefault(key, {"claim": row["claim"], "label": row["label"], "indices": set()})
        entry["indices"].update(row["evidence_indices"])
    inputs = []
    for (claim_id, doc_id), entry in grouped.items():
        sentences = corpus[doc_id].sentences
        evidence = " ".join(sentences[i] for i in sorted(entry["indices"]))
        inputs.append({"claim_id": claim_id, "doc_id": doc_id, "text": label_input(entry["claim"], evidence), "label": entry["label"]})
    return inputs


def pipeline_predictions(rationale_rows, claims_by_id, corpus, classifier) -> list[dict]:
    """Official leaderboard format: selected sentences + predicted label per cited doc."""
    rows = []
    for rationale in rationale_rows:
        claim = claims_by_id[rationale["claim_id"]]["claim"]
        evidence = {}
        for doc_id, selected in rationale["evidence"].items():
            sentences = corpus[int(doc_id)].sentences
            text = label_input(claim, " ".join(sentences[i] for i in sorted(selected)))
            label = classifier.predict([text])[0]
            if label != NOT_ENOUGH_INFO:
                evidence[doc_id] = {"sentences": selected, "label": TO_OFFICIAL[label]}
        rows.append({"id": rationale["claim_id"], "evidence": evidence})
    return rows


def run_baselines(settings: Settings) -> dict:
    scifact = settings.data_dir / "raw" / "scifact" / "data"
    processed = settings.data_dir / "processed" / "scifact"
    out = settings.reports_dir / "experiments" / f"phase3_baselines_seed{settings.seed}"
    out.mkdir(parents=True, exist_ok=True)

    split = json.loads((processed / "split.json").read_text(encoding="utf-8"))
    validation_ids = split["validation_claim_ids"]
    rows_by_id = {row["id"]: row for row in read_jsonl(scifact / "claims_train.jsonl")}
    gold_rows = [rows_by_id[claim_id] for claim_id in validation_ids]
    corpus = load_corpus(scifact / "corpus.jsonl")

    train_rationale = read_jsonl(processed / "train_rationale.jsonl")
    val_rationale = read_jsonl(processed / "validation_rationale.jsonl")
    train_label = read_jsonl(processed / "train_label.jsonl")
    val_label = read_jsonl(processed / "validation_label.jsonl")

    metrics = {}

    # 1. Label prediction with oracle (gold) evidence, per (claim, doc).
    val_inputs = oracle_label_inputs(val_label, corpus)
    true = [x["label"] for x in val_inputs]
    majority = majority_label([row["label"] for row in train_label])
    metrics["label_majority"] = {"predicted_label": majority, **label_metrics(true, [majority] * len(true), LABELS, NOT_ENOUGH_INFO)}

    classifier = TfidfLabelClassifier().fit([label_input(r["claim"], r["evidence"]) for r in train_label], [r["label"] for r in train_label])
    label_preds = classifier.predict([x["text"] for x in val_inputs])
    metrics["label_tfidf_logreg"] = label_metrics(true, label_preds, LABELS, NOT_ENOUGH_INFO)
    write_jsonl(out / "label_predictions.jsonl", [
        {"claim_id": x["claim_id"], "doc_id": x["doc_id"], "true": x["label"], "majority": majority, "tfidf_logreg": p}
        for x, p in zip(val_inputs, label_preds)
    ])

    # 2. Rationale selection; threshold tuned on the same validation split (optimistic).
    selector = TfidfRationaleSelector().fit(train_rationale)
    probabilities = selector.probabilities(val_rationale)
    threshold, sweep = tune_threshold(gold_rows, val_rationale, probabilities, validation_ids)
    rationale_rows = rationale_predictions(val_rationale, probabilities, validation_ids, threshold)
    metrics["rationale_tfidf_logreg"] = {"threshold": threshold, **rationale_selection_metrics(gold_rows, rationale_rows)}
    metrics["rationale_threshold_sweep"] = sweep
    write_jsonl(out / "rationale_predictions.jsonl", rationale_rows)

    # 3. Full pipeline on the cited (oracle) abstracts, official leaderboard metrics.
    pipeline_rows = pipeline_predictions(rationale_rows, rows_by_id, corpus, classifier)
    metrics["pipeline_tfidf_oracle_abstracts"] = pipeline_metrics(gold_rows, pipeline_rows)
    write_jsonl(out / "pipeline_predictions.jsonl", pipeline_rows)

    # 4. BM25 abstract retrieval over the whole corpus.
    index = BM25({doc_id: abstract_text(a.title, a.sentences) for doc_id, a in corpus.items()})
    ranked = {row["id"]: [doc_id for doc_id, _ in index.search(row["claim"], max(RETRIEVAL_KS))] for row in gold_rows}
    metrics["bm25_retrieval"] = {
        f"k={k}": retrieval_hits(gold_rows, [{"claim_id": i, "doc_ids": ranked[i][:k]} for i in validation_ids])
        for k in RETRIEVAL_KS
    }
    # Supplementary, not an official metric: the official hit rate counts claims with no
    # evidence docs as automatic hits, so also report it over claims that have evidence.
    with_evidence = [row for row in gold_rows if row["evidence"]]
    metrics["bm25_retrieval_claims_with_evidence_only"] = {
        "claims": len(with_evidence),
        **{f"k={k}": retrieval_hits(with_evidence, [{"claim_id": r["id"], "doc_ids": ranked[r["id"]][:k]} for r in with_evidence])
           for k in RETRIEVAL_KS},
    }
    write_jsonl(out / "bm25_retrieval.jsonl", [{"claim_id": i, "doc_ids": ranked[i]} for i in validation_ids])

    metrics["zero_shot_nli"] = "NOT RUN: no approved pretrained checkpoint (P-7)"

    inputs = [scifact / "corpus.jsonl", scifact / "claims_train.jsonl", processed / "split.json",
              processed / "train_rationale.jsonl", processed / "validation_rationale.jsonl",
              processed / "train_label.jsonl", processed / "validation_label.jsonl"]
    config = {
        "experiment": out.name,
        "evaluated_on": "our validation split (163 claims carved from official SciFact train); NOT the held-out dev split",
        "created": date.today().isoformat(),
        "git": git_state(),
        "seed": settings.seed,
        "python": platform.python_version(),
        "scikit_learn": sklearn.__version__,
        "rationale_threshold_grid": THRESHOLD_GRID,
        "rationale_threshold_chosen": threshold,
        "threshold_note": "chosen and scored on the same validation split, so rationale/pipeline numbers are optimistic",
        "bm25": {"k1": index.k1, "b": index.b, "document_text": "title + abstract"},
        "input_sha256": {str(p.relative_to(settings.data_dir)): sha256_of(p) for p in inputs},
    }
    (out / "config.json").write_text(json.dumps(config, indent=2) + "\n", encoding="utf-8")
    (out / "metrics.json").write_text(json.dumps(metrics, indent=2) + "\n", encoding="utf-8")
    (out / "README.md").write_text(EXPERIMENT_README.format(name=out.name, claims=len(validation_ids)), encoding="utf-8")
    return {"output_dir": str(out), "config": config, "metrics": metrics}
