"""`python -m vericite evaluate-label`: Phase 5 comparison on OUR validation split.

Two inference modes, always reported separately:
  A. gold evidence      - each (claim, cited abstract) gets its gold evidence sentences
  B. selected evidence  - each gets the Phase 4 selector's sentences (<= 3); if the
                          selector picks none, the answer is NEI without calling a model
Models compared under one protocol (D-021): NLI-transfer (pretrained checkpoint, no
SciFact training, weights checked unchanged) and the fine-tuned label predictor.
Then the full pipeline with the official SciFact metrics.
Writes reports/generated/experiments/phase5_label_evaluation_seed42/.
"""

import hashlib
import json
from pathlib import Path

import torch
from transformers import AutoModelForSequenceClassification, AutoTokenizer

from vericite.config import Settings
from vericite.data.prepare import write_jsonl
from vericite.evaluation.classification import label_metrics
from vericite.evaluation.label_inputs import selected_label_inputs
from vericite.evaluation.rationale_threshold import rationale_predictions
from vericite.evaluation.scifact_metrics import pipeline_metrics
from vericite.labels import CONTRADICTS, LABELS, NOT_ENOUGH_INFO, SUPPORTS
from vericite.models.label import best_label, label_probabilities, use_canonical_names
from vericite.models.pretrained import fetch_pretrained
from vericite.models.rationale import EvidenceSelector, predict_probabilities
from vericite.train_label import load_data
from vericite.train_rationale import load_split
from vericite.training_utils import load_config

SELECTOR = "phase4_rationale_selector_seed42"
LABEL_MODEL = "phase5_label_predictor_seed42"
TO_OFFICIAL = {SUPPORTS: "SUPPORT", CONTRADICTS: "CONTRADICT"}


def weights_fingerprint(model) -> str:
    digest = hashlib.sha256()
    for name, tensor in sorted(model.state_dict().items()):
        digest.update(name.encode())
        digest.update(tensor.detach().cpu().contiguous().numpy().tobytes())
    return digest.hexdigest()


def predict_labels(model, tokenizer, inputs: list[dict], max_length: int, device) -> list[str]:
    """NEI for inputs without evidence (nothing selected); the model for the rest."""
    with_evidence = [i for i, x in enumerate(inputs) if x["evidence_indices"]]
    rows = label_probabilities(model, tokenizer, [inputs[i]["claim"] for i in with_evidence],
                               [inputs[i]["evidence"] for i in with_evidence], max_length, 32, device)
    predicted = [NOT_ENOUGH_INFO] * len(inputs)
    for i, row in zip(with_evidence, rows):
        predicted[i] = best_label(row)
    return predicted


def pipeline_rows(inputs: list[dict], predicted: list[str], rationale_rows: list[dict], claim_ids: list[int]) -> list[dict]:
    """Official leaderboard format; NEI = abstract left out; sentences best-first as selected."""
    order = {(r["claim_id"], int(d)): s for r in rationale_rows for d, s in r["evidence"].items()}
    rows = {claim_id: {"id": claim_id, "evidence": {}} for claim_id in claim_ids}
    for item, label in zip(inputs, predicted):
        if label != NOT_ENOUGH_INFO and item["evidence_indices"]:
            rows[item["claim_id"]]["evidence"][str(item["doc_id"])] = {
                "sentences": order[(item["claim_id"], item["doc_id"])], "label": TO_OFFICIAL[label]}
    return [rows[claim_id] for claim_id in claim_ids]


def run_label_evaluation(settings: Settings, label_model: str = LABEL_MODEL,
                         name: str = "phase5_label_evaluation_seed42") -> dict:
    device = torch.device("cuda" if torch.cuda.is_available() else "cpu")
    max_length = load_config(Path(__file__).resolve().parent.parent / "configs" / "label_predictor.json")["max_length"]
    out = settings.reports_dir / "experiments" / name
    out.mkdir(parents=True, exist_ok=True)

    _, gold_inputs, corpus = load_data(settings)
    _, val_rationale, gold_rows, claim_ids = load_split(settings)
    gold_inputs = sorted(gold_inputs, key=lambda x: (x["claim_id"], x["doc_id"]))

    selector = EvidenceSelector.load(settings.checkpoint_dir / "finetuned" / SELECTOR, device=device)
    scores = predict_probabilities(selector.model, selector.tokenizer, [e["claim"] for e in val_rationale],
                                   [e["sentence"] for e in val_rationale], selector.max_length, 32, device)
    rationale_rows = rationale_predictions(val_rationale, scores, claim_ids, selector.threshold)
    selected_inputs = selected_label_inputs(gold_inputs, rationale_rows, corpus)
    del selector
    torch.cuda.empty_cache()

    models = {}
    pretrained_dir = fetch_pretrained(settings)
    nli = AutoModelForSequenceClassification.from_pretrained(pretrained_dir, dtype=torch.float32)
    use_canonical_names(nli)  # checks the NLI order matches LABEL_TO_ID; renames only
    before = weights_fingerprint(nli)
    models["nli_transfer"] = (nli.to(device), AutoTokenizer.from_pretrained(pretrained_dir))
    finetuned_dir = settings.checkpoint_dir / "finetuned" / label_model
    models["fine_tuned"] = (AutoModelForSequenceClassification.from_pretrained(finetuned_dir, dtype=torch.float32).to(device),
                            AutoTokenizer.from_pretrained(finetuned_dir))

    true = [x["label"] for x in gold_inputs]
    results, predictions = {"gold_evidence": {}, "selected_evidence": {}, "pipeline_official": {}}, []
    for name, (model, tokenizer) in models.items():
        gold_pred = predict_labels(model, tokenizer, gold_inputs, max_length, device)
        selected_pred = predict_labels(model, tokenizer, selected_inputs, max_length, device)
        results["gold_evidence"][name] = label_metrics(true, gold_pred, LABELS, NOT_ENOUGH_INFO)
        results["selected_evidence"][name] = label_metrics(true, selected_pred, LABELS, NOT_ENOUGH_INFO)
        results["pipeline_official"][name] = pipeline_metrics(gold_rows, pipeline_rows(selected_inputs, selected_pred, rationale_rows, claim_ids))
        predictions.append((name, gold_pred, selected_pred))
    after = weights_fingerprint(models["nli_transfer"][0])

    no_selection = sum(1 for x in selected_inputs if not x["evidence_indices"])
    results["notes"] = {
        "split": "our validation split (163 claims, 187 claim-abstract pairs); NOT the held-out dev split",
        "selected_mode": f"Phase 4 selector at its saved threshold; {no_selection} of 187 pairs had no sentence selected -> NEI without a model call",
        "nli_transfer_weights_unchanged": before == after,
        "nli_transfer_fingerprint": before,
        "true_label_counts": {label: true.count(label) for label in LABELS},
        "selected_sentence_counts_true_label": {
            label: {n: sum(1 for x in selected_inputs if x["label"] == label and len(x["evidence_indices"]) == n) for n in range(4)}
            for label in LABELS},
    }
    rows = []
    for i, item in enumerate(gold_inputs):
        row = {"claim_id": item["claim_id"], "doc_id": item["doc_id"], "true": item["label"],
               "gold_evidence_indices": item["evidence_indices"], "selected_evidence_indices": selected_inputs[i]["evidence_indices"]}
        for name, gold_pred, selected_pred in predictions:
            row[f"{name}_gold"], row[f"{name}_selected"] = gold_pred[i], selected_pred[i]
        rows.append(row)
    write_jsonl(out / "predictions.jsonl", rows)
    (out / "metrics.json").write_text(json.dumps(results, indent=2) + "\n", encoding="utf-8")
    return results
