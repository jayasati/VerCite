"""Retrain the label predictor on SciFact train + HealthVer train (D-071) and compare it fairly.

Why: on development data the model errs more when evidence reports a non-significant result
(SciFact validation 24 % vs 19 %, HealthVer dev 40 % vs 33 %), and SciFact train has only 307 examples
with such wording against 2,867 in HealthVer train (TEST_LOG run 166).

Data rules: SciFact train (Phase 2 file, unchanged) + HealthVer **train** only. SciFact validation
chooses the epoch and is the main comparison; HealthVer **dev** is the second check. SciFact dev and
HealthVer test stay locked (D-005, D-037). Adoption rule fixed before training (D-071).

    python -m vericite build-mixed-label-data
    python -m vericite train-label --config configs/label_predictor_mixed.json
    python -m vericite evaluate-label --label-model <name> --name <name>_evaluation      (SciFact validation)
    python -m vericite evaluate-healthver-dev --label-model <name>                        (HealthVer dev)
"""

import json
from collections import Counter

import torch

from vericite.config import Settings
from vericite.data.healthver import load_healthver
from vericite.evaluation.classification import label_metrics
from vericite.labels import LABELS, NOT_ENOUGH_INFO
from vericite.models.label import best_label, label_probabilities
from vericite.pipeline import NO_EVIDENCE_SELECTED, VeriCitePipeline
from vericite.pipeline_experiment import SELECTOR, sha256_of
from vericite.text import split_sentences

MIXED_FILE = "train_label_scifact_healthver.jsonl"
ADOPTION_RULE = {"scifact_validation_pipeline_f1_max_drop": 0.01, "healthver_dev_pipeline_macro_f1_min_gain": 0.02}


def read_jsonl(path):
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]


def build_mixed_label_data(settings: Settings) -> dict:
    """SciFact train label examples + every HealthVer train pair, in one training file."""
    processed = settings.data_dir / "processed" / "scifact"
    scifact = read_jsonl(processed / "train_label.jsonl")
    healthver = load_healthver(settings.data_dir / "raw" / "healthver" / "healthver_train.csv")
    mixed = [{**e, "source": "scifact"} for e in scifact] + [
        {"claim_id": f"healthver-{p.id}", "doc_id": None, "claim": p.claim, "evidence_indices": [], "evidence": p.evidence,
         "label": p.label, "evidence_is_sampled": False, "source": "healthver"} for p in healthver]
    with (processed / MIXED_FILE).open("w", encoding="utf-8") as file:
        for example in mixed:
            file.write(json.dumps(example) + "\n")
    return {"file": str(processed / MIXED_FILE), "examples": len(mixed),
            "by_source": dict(Counter(e["source"] for e in mixed)),
            "labels": {source: dict(Counter(e["label"] for e in mixed if e["source"] == source)) for source in ("scifact", "healthver")}}


def evaluate_healthver_dev(settings: Settings, label_model: str) -> dict:
    """The Phase 6 HealthVer dev settings (C1 given evidence, C2 pipeline) for any label model."""
    device = "cuda" if torch.cuda.is_available() else "cpu"
    finetuned = settings.checkpoint_dir / "finetuned"
    pipeline = VeriCitePipeline.load(finetuned / SELECTOR, finetuned / label_model, device=device)
    pairs = load_healthver(settings.data_dir / "raw" / "healthver" / "healthver_dev.csv")
    true = [p.label for p in pairs]
    lp = pipeline.label_predictor
    given = [best_label(row) for row in label_probabilities(lp.model, lp.tokenizer, [p.claim for p in pairs],
                                                            [p.evidence for p in pairs], lp.max_length, 16, device)]
    pipeline_labels, reasons, predictions = [], Counter(), []
    for pair in pairs:
        result = pipeline.verify(pair.claim, split_sentences(pair.evidence))
        pipeline_labels.append(result.label)
        reasons[result.reason] += 1
        predictions.append({"healthver_id": pair.id, "true": pair.label, **result.to_dict()})
    out = settings.reports_dir / "experiments" / f"{label_model}_healthver_dev"
    out.mkdir(parents=True, exist_ok=True)
    with (out / "predictions.jsonl").open("w", encoding="utf-8") as file:
        for row in predictions:
            file.write(json.dumps(row) + "\n")
    metrics = {"label_model": label_model, "label_sha256": sha256_of(finetuned / label_model / "model.safetensors"),
               "pairs": len(pairs), "given_evidence": label_metrics(true, given, LABELS, NOT_ENOUGH_INFO),
               "pipeline": label_metrics(true, pipeline_labels, LABELS, NOT_ENOUGH_INFO),
               "no_evidence_selected": reasons[NO_EVIDENCE_SELECTED],
               "note": "HealthVer DEV (development data); HealthVer test not opened"}
    (out / "metrics.json").write_text(json.dumps(metrics, indent=2) + "\n", encoding="utf-8")
    return {"label_model": label_model, "given_evidence_macro_f1": metrics["given_evidence"]["macro_f1"],
            "pipeline_macro_f1": metrics["pipeline"]["macro_f1"], "pipeline_accuracy": metrics["pipeline"]["accuracy"],
            "no_evidence_selected": metrics["no_evidence_selected"], "output_dir": str(out)}
