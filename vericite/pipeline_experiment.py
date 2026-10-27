"""`python -m vericite evaluate-pipeline`: Phase 6 evaluation of the two-model pipeline.

Every prediction goes through `VeriCitePipeline.verify` — the same function a user calls.
Settings, always labelled in every output:
  A  scifact_validation_oracle   our validation split; the claim's cited abstracts
  B  scifact_validation_bm25_top3 our validation split; top-3 abstracts by BM25 over all 5,183
  C1 healthver_dev_given_evidence HealthVer dev; label predictor on the whole snippet (no selector)
  C2 healthver_dev_pipeline       HealthVer dev; snippet split into sentences -> full pipeline
Locked, never opened here: official SciFact dev (D-005) and HealthVer test (D-037).
Writes reports/generated/experiments/phase6_pipeline_evaluation/.
"""

import hashlib
import json
import platform
from collections import Counter
from pathlib import Path

import torch
import transformers
from transformers import AutoModelForSequenceClassification, AutoTokenizer

from vericite.baseline_experiment import git_state
from vericite.baselines import TfidfLabelClassifier, label_input, majority_label
from vericite.config import Settings
from vericite.data.healthver import load_healthver
from vericite.data.prepare import write_jsonl
from vericite.data.scifact import load_corpus, read_jsonl
from vericite.evaluation.classification import label_metrics
from vericite.evaluation.scifact_metrics import pipeline_metrics, rationale_selection_metrics, retrieval_hits
from vericite.labels import CONTRADICTS, LABELS, NOT_ENOUGH_INFO, SUPPORTS
from vericite.models.label import best_label, label_probabilities, use_canonical_names
from vericite.models.pretrained import fetch_pretrained
from vericite.pipeline import NO_EVIDENCE_SELECTED, VeriCitePipeline
from vericite.retrieval.bm25 import BM25, abstract_text
from vericite.text import split_sentences

SELECTOR = "phase4_rationale_selector_seed42"
LABEL_MODEL = "phase5_label_predictor_seed42"
BM25_K = 3
TO_OFFICIAL = {SUPPORTS: "SUPPORT", CONTRADICTS: "CONTRADICT"}
OUT_NAME = "phase6_pipeline_evaluation"


def sha256_of(path: Path) -> str:
    digest = hashlib.sha256()
    with Path(path).open("rb") as file:
        for block in iter(lambda: file.read(1 << 20), b""):
            digest.update(block)
    return digest.hexdigest()


def gold_label(gold_row: dict, doc_id: int) -> str:
    entries = gold_row["evidence"].get(str(doc_id), [])
    return {"SUPPORT": SUPPORTS, "CONTRADICT": CONTRADICTS}[entries[0]["label"]] if entries else NOT_ENOUGH_INFO


def run_scifact_setting(pipeline, gold_rows, corpus, docs_for_claim, setting: str) -> tuple[dict, list[dict]]:
    """Verify every (claim, abstract) pair of one SciFact setting; official + stage metrics."""
    predictions, pipeline_rows, rationale_rows = [], [], []
    for row in gold_rows:
        official, rationale = {"id": row["id"], "evidence": {}}, {"claim_id": row["id"], "evidence": {}}
        for doc_id in docs_for_claim(row):
            result = pipeline.verify(row["claim"], list(corpus[doc_id].sentences))
            ids = [e.sentence_id for e in result.evidence]
            if ids:
                rationale["evidence"][str(doc_id)] = ids
            if result.label != NOT_ENOUGH_INFO:
                official["evidence"][str(doc_id)] = {"sentences": ids, "label": TO_OFFICIAL[result.label]}
            predictions.append({"setting": setting, "claim_id": row["id"], "doc_id": doc_id,
                                "true": gold_label(row, doc_id), **result.to_dict()})
        pipeline_rows.append(official)
        rationale_rows.append(rationale)
    true = [p["true"] for p in predictions]
    predicted = [p["label"] for p in predictions]
    metrics = {
        "setting": setting,
        "pipeline_official": pipeline_metrics(gold_rows, pipeline_rows),
        "rationale_selection": rationale_selection_metrics(gold_rows, rationale_rows),
        "label_per_claim_abstract": label_metrics(true, predicted, LABELS, NOT_ENOUGH_INFO),
        "pairs": len(predictions),
        "no_evidence_selected": sum(p["reason"] == NO_EVIDENCE_SELECTED for p in predictions),
    }
    return metrics, predictions


def healthver_label_baselines(pairs, train_label_rows, nli_model, nli_tokenizer, max_length, device) -> dict:
    """Phase 3/5 baselines on HealthVer given evidence, all trained on SciFact only."""
    true = [p.label for p in pairs]
    majority = majority_label([r["label"] for r in train_label_rows])
    tfidf = TfidfLabelClassifier().fit([label_input(r["claim"], r["evidence"]) for r in train_label_rows],
                                       [r["label"] for r in train_label_rows])
    nli_rows = label_probabilities(nli_model, nli_tokenizer, [p.claim for p in pairs], [p.evidence for p in pairs],
                                   max_length, 16, device)
    return {
        "majority": {"predicted_label": majority, **label_metrics(true, [majority] * len(true), LABELS, NOT_ENOUGH_INFO)},
        "tfidf_logreg": label_metrics(true, tfidf.predict([label_input(p.claim, p.evidence) for p in pairs]), LABELS, NOT_ENOUGH_INFO),
        "nli_transfer": label_metrics(true, [best_label(r) for r in nli_rows], LABELS, NOT_ENOUGH_INFO),
    }


def run_pipeline_evaluation(settings: Settings) -> dict:
    device = "cuda" if torch.cuda.is_available() else "cpu"
    scifact = settings.data_dir / "raw" / "scifact" / "data"
    processed = settings.data_dir / "processed" / "scifact"
    healthver_file = settings.data_dir / "raw" / "healthver" / "healthver_dev.csv"
    out = settings.reports_dir / "experiments" / OUT_NAME
    out.mkdir(parents=True, exist_ok=True)

    selector_dir, label_dir = settings.checkpoint_dir / "finetuned" / SELECTOR, settings.checkpoint_dir / "finetuned" / LABEL_MODEL
    pipeline = VeriCitePipeline.load(selector_dir, label_dir, device=device)
    corpus = load_corpus(scifact / "corpus.jsonl")
    validation_ids = json.loads((processed / "split.json").read_text(encoding="utf-8"))["validation_claim_ids"]
    rows_by_id = {row["id"]: row for row in read_jsonl(scifact / "claims_train.jsonl")}
    gold_rows = [rows_by_id[i] for i in validation_ids]

    results, predictions = {}, []
    # A. oracle: the cited abstracts
    metrics, preds = run_scifact_setting(pipeline, gold_rows, corpus, lambda row: row["cited_doc_ids"], "A_scifact_validation_oracle")
    results["A_scifact_validation_oracle"] = metrics
    predictions += preds

    # B. open retrieval: BM25 top-3 over the whole corpus
    index = BM25({doc_id: abstract_text(a.title, a.sentences) for doc_id, a in corpus.items()})
    retrieved = {row["id"]: [doc_id for doc_id, _ in index.search(row["claim"], BM25_K)] for row in gold_rows}
    metrics, preds = run_scifact_setting(pipeline, gold_rows, corpus, lambda row: retrieved[row["id"]], "B_scifact_validation_bm25_top3")
    metrics["retrieval"] = retrieval_hits(gold_rows, [{"claim_id": i, "doc_ids": retrieved[i]} for i in validation_ids])
    results["B_scifact_validation_bm25_top3"] = metrics
    predictions += preds

    # C. HealthVer dev (cross-domain; never used for training or tuning)
    pairs = load_healthver(healthver_file)
    true = [p.label for p in pairs]
    lp = pipeline.label_predictor
    given_rows = label_probabilities(lp.model, lp.tokenizer, [p.claim for p in pairs], [p.evidence for p in pairs], lp.max_length, 16, device)
    given = [best_label(r) for r in given_rows]
    pretrained_dir = fetch_pretrained(settings)
    nli = AutoModelForSequenceClassification.from_pretrained(pretrained_dir, dtype=torch.float32)
    use_canonical_names(nli)
    baselines = healthver_label_baselines(pairs, read_jsonl(processed / "train_label.jsonl"), nli.to(device),
                                          AutoTokenizer.from_pretrained(pretrained_dir), lp.max_length, device)
    del nli
    results["C1_healthver_dev_given_evidence"] = {
        "setting": "C1_healthver_dev_given_evidence", "pairs": len(pairs),
        "fine_tuned_label_predictor": label_metrics(true, given, LABELS, NOT_ENOUGH_INFO), "baselines": baselines}

    split_counts, pipeline_labels, reasons = Counter(), [], Counter()
    for pair, given_label in zip(pairs, given):
        sentences = split_sentences(pair.evidence)
        split_counts[len(sentences)] += 1
        result = pipeline.verify(pair.claim, sentences)
        pipeline_labels.append(result.label)
        reasons[result.reason] += 1
        predictions.append({"setting": "C_healthver_dev", "healthver_id": pair.id, "true": pair.label,
                            "given_evidence_label": given_label, "pipeline": result.to_dict()})
    results["C2_healthver_dev_pipeline"] = {
        "setting": "C2_healthver_dev_pipeline", "pairs": len(pairs),
        "label": label_metrics(true, pipeline_labels, LABELS, NOT_ENOUGH_INFO),
        "no_evidence_selected": reasons[NO_EVIDENCE_SELECTED],
        "sentences_per_snippet": dict(sorted(split_counts.items()))}
    results["notes"] = {
        "not_held_out": "A/B: OUR validation split (from official SciFact train). C: HealthVer DEV. "
                        "Official SciFact dev and HealthVer test were not opened (D-005, D-037).",
        "selector_threshold": pipeline.selector.threshold,
        "healthver_true_label_counts": dict(Counter(true)),
    }

    manifest = settings.data_dir / "raw" / "manifest.json"
    config = {
        "experiment": OUT_NAME, "command": "python -m vericite evaluate-pipeline", "git": git_state(),
        "device": torch.cuda.get_device_name(0) if device == "cuda" else "cpu",
        "versions": {"python": platform.python_version(), "torch": torch.__version__, "transformers": transformers.__version__},
        "checkpoints": {
            name: {"dir": str(path), "model_sha256": sha256_of(path / "model.safetensors"),
                   "metadata": json.loads((path / meta).read_text(encoding="utf-8"))}
            for name, path, meta in (("rationale_selector", selector_dir, "vericite_selector.json"),
                                     ("label_predictor", label_dir, "vericite_label.json"))},
        "training_seeds": {"rationale_selector": 42, "label_predictor": 42},
        "inference": "deterministic (eval mode, no sampling); no random seed used",
        "data": {"raw_manifest_sha256": sha256_of(manifest), "raw_manifest": json.loads(manifest.read_text(encoding="utf-8")),
                 "processed_sha256": {p.name: sha256_of(p) for p in sorted(processed.glob("*.json*")) if p.name != "stats.json"}},
        "bm25": {"k1": index.k1, "b": index.b, "top_k": BM25_K, "document_text": "title + abstract"},
        "sentence_splitter": "vericite/text.py split_sentences (HealthVer snippets only)",
    }
    (out / "config.json").write_text(json.dumps(config, indent=2) + "\n", encoding="utf-8")
    (out / "metrics.json").write_text(json.dumps(results, indent=2) + "\n", encoding="utf-8")
    write_jsonl(out / "predictions.jsonl", predictions)
    return results
