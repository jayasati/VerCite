"""Turn per-sentence evidence scores into selections, and pick the threshold.

Shared by the TF-IDF baseline (Phase 3) and the neural rationale selector (Phase 4),
so both are selected and tuned in exactly the same way.
"""

from collections import defaultdict

from vericite.evaluation.scifact_metrics import rationale_selection_metrics

MAX_EVIDENCE_SENTENCES = 3
THRESHOLD_GRID = [round(0.05 * i, 2) for i in range(1, 20)]


def select_sentences(scored: list[tuple[int, float]], threshold: float) -> list[int]:
    """Keep sentences scoring >= threshold, best first, at most three."""
    kept = sorted((item for item in scored if item[1] >= threshold), key=lambda item: (-item[1], item[0]))
    return [index for index, _ in kept[:MAX_EVIDENCE_SENTENCES]]


def rationale_predictions(examples: list[dict], probabilities: list[float], claim_ids: list[int], threshold: float) -> list[dict]:
    """Official rationale format, one row per claim, in claim order."""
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
    """Best threshold on THRESHOLD_GRID by rationale-selection F1 (ties: lower threshold)."""
    sweep = []
    for threshold in THRESHOLD_GRID:
        preds = rationale_predictions(examples, probabilities, claim_ids, threshold)
        sweep.append({"threshold": threshold, **rationale_selection_metrics(gold_rows, preds)})
    best = max(sweep, key=lambda row: (row["rationale_selection_f1"], -row["threshold"]))
    return best["threshold"], sweep
