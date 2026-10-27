"""Official SciFact metrics, ported line by line (standard library only).

Sources, read 2026-10-27:
- Pipeline metrics: allenai/scifact-evaluator @ 66feffc, `evaluator/eval.py` (the
  leaderboard evaluator, documented in allenai/scifact `doc/evaluation.md`).
- Rationale selection: allenai/scifact @ 68b98a5, `verisci/evaluate/rationale_selection.py`.
- Abstract retrieval: allenai/scifact @ 68b98a5, `verisci/evaluate/abstract_retrieval.py`.

All functions take the official file formats:
- gold rows as in `claims_*.jsonl` (evidence keyed by doc id as a string);
- pipeline predictions `{"id", "evidence": {doc_id: {"sentences": [...], "label": ...}}}`
  with label "SUPPORT" or "CONTRADICT"; NEI = the document is left out;
- rationale predictions `{"claim_id", "evidence": {doc_id: [sentence, ...]}}`;
- retrieval predictions `{"claim_id", "doc_ids": [int, ...]}`.
"""

from collections import Counter

OFFICIAL_LABELS = ("SUPPORT", "CONTRADICT")
#: Abstract-level scoring reads at most this many predicted sentences per abstract.
MAX_ABSTRACT_SENTENCES = 3


def safe_divide(numerator: float, denominator: float) -> float:
    return numerator / denominator if denominator else 0.0


def precision_recall_f1(correct: int, retrieved: int, relevant: int, title: str) -> dict:
    precision = safe_divide(correct, retrieved)
    recall = safe_divide(correct, relevant)
    f1 = safe_divide(2 * precision * recall, precision + recall)
    return {f"{title}_precision": precision, f"{title}_recall": recall, f"{title}_f1": f1}


def gold_by_doc(gold_row: dict) -> dict[str, tuple[str, list[set[int]]]]:
    """doc id -> (label, list of evidence sets). Port of eval.py `unify_label`."""
    result = {}
    for doc_id, entries in gold_row["evidence"].items():
        labels = {entry["label"] for entry in entries}
        if len(labels) > 1:
            raise ValueError("Conflicting labels.")
        result[doc_id] = (labels.pop(), [set(entry["sentences"]) for entry in entries])
    return result


def contains_evidence(gold_sets: list[set[int]], predicted: set[int]) -> bool:
    """True if at least one whole gold evidence set is among the predicted sentences."""
    return any(gold_set.issubset(predicted) for gold_set in gold_sets)


def count_correct_sentences(gold_sets: list[set[int]], predicted: set[int]) -> int:
    """A predicted sentence counts only if its entire gold evidence set was predicted."""
    correct = 0
    for sentence in predicted:
        containing = [gold_set for gold_set in gold_sets if sentence in gold_set]
        if len(containing) > 1:
            raise ValueError("A sentence cannot be in two gold evidence sets.")
        if containing and containing[0].issubset(predicted):
            correct += 1
    return correct


def check_same_claims(gold_ids: list, pred_ids: list) -> None:
    if gold_ids != pred_ids:
        raise ValueError("Predicted claims do not match gold.")


def pipeline_metrics(golds: list[dict], preds: list[dict]) -> dict:
    """Abstract-level and sentence-level P/R/F1, as the SciFact leaderboard computes them."""
    check_same_claims([g["id"] for g in golds], [p["id"] for p in preds])
    abstract, sentence = Counter(), Counter()

    for gold_row, pred in zip(golds, preds):
        gold = gold_by_doc(gold_row)
        abstract["relevant"] += len(gold)
        sentence["relevant"] += sum(len(s) for _, sets in gold.values() for s in sets)

        for doc_id, doc_pred in pred["evidence"].items():
            if doc_pred["label"] not in OFFICIAL_LABELS:
                raise ValueError(f"Unallowed label {doc_pred['label']} predicted.")
            abstract["retrieved"] += 1
            sentence["retrieved"] += len(doc_pred["sentences"])
            if doc_id not in gold:
                continue
            gold_label, gold_sets = gold[doc_id]
            label_correct = doc_pred["label"] == gold_label

            # Abstract level: label, then evidence within the first few sentences.
            if label_correct:
                abstract["correct_label_only"] += 1
                limit = max(MAX_ABSTRACT_SENTENCES, min(len(s) for s in gold_sets))
                if contains_evidence(gold_sets, set(doc_pred["sentences"][:limit])):
                    abstract["correct_rationalized"] += 1

            # Sentence level: every predicted sentence counts, no truncation.
            n_correct = count_correct_sentences(gold_sets, set(doc_pred["sentences"]))
            sentence["correct_selection"] += n_correct
            if label_correct:
                sentence["correct_label"] += n_correct

    return {
        **precision_recall_f1(abstract["correct_label_only"], abstract["retrieved"], abstract["relevant"], "abstract_label_only"),
        **precision_recall_f1(abstract["correct_rationalized"], abstract["retrieved"], abstract["relevant"], "abstract_rationalized"),
        **precision_recall_f1(sentence["correct_selection"], sentence["retrieved"], sentence["relevant"], "sentence_selection"),
        **precision_recall_f1(sentence["correct_label"], sentence["retrieved"], sentence["relevant"], "sentence_label"),
    }


def rationale_sentence_is_correct(sentence: int, predicted: list[int], gold_sets: list[list[int]]) -> bool:
    """Port of verisci `is_correct`: the first gold set holding the sentence decides."""
    for gold_set in gold_sets:
        if sentence in gold_set:
            return all(other in predicted for other in gold_set)
    return False


def rationale_selection_metrics(golds: list[dict], preds: list[dict]) -> dict:
    """Sentence-level P/R/F1 of the rationale selector alone (labels ignored)."""
    check_same_claims([g["id"] for g in golds], [p["claim_id"] for p in preds])
    counts = Counter()
    for gold_row, pred in zip(golds, preds):
        for entries in gold_row["evidence"].values():
            counts["relevant"] += sum(len(entry["sentences"]) for entry in entries)
        for doc_id, predicted in pred["evidence"].items():
            gold_sets = [entry["sentences"] for entry in gold_row["evidence"].get(doc_id, [])]
            for sentence in predicted:
                counts["retrieved"] += 1
                counts["correct"] += rationale_sentence_is_correct(sentence, predicted, gold_sets)
    return precision_recall_f1(counts["correct"], counts["retrieved"], counts["relevant"], "rationale_selection")


def retrieval_hits(golds: list[dict], retrievals: list[dict]) -> dict:
    """Share of claims where >=1 / all gold evidence docs were retrieved.

    As in the official script, a claim with no evidence docs counts as a hit.
    """
    gold_by_id = {g["id"]: {int(doc_id) for doc_id in g["evidence"]} for g in golds}
    hit_one = hit_all = 0
    for retrieval in retrievals:
        true_ids = gold_by_id[retrieval["claim_id"]]
        predicted = set(retrieval["doc_ids"])
        hit_one += bool(predicted & true_ids) or not true_ids
        hit_all += predicted.issuperset(true_ids)
    total = len(retrievals)
    return {"hit_one": safe_divide(hit_one, total), "hit_all": safe_divide(hit_all, total)}


def label_pairs(golds: list[dict], label_preds: list[dict]) -> tuple[list[str], list[str]]:
    """(true, predicted) official labels per predicted (claim, doc).

    Port of the pairing in verisci `label_prediction.py`: a doc without gold evidence
    is NOT_ENOUGH_INFO; claims with no predictions are skipped.
    """
    check_same_claims([g["id"] for g in golds], [p["claim_id"] for p in label_preds])
    true_labels, pred_labels = [], []
    for gold_row, pred in zip(golds, label_preds):
        for doc_id, doc_pred in pred["labels"].items():
            gold_labels = {e["label"] for e in gold_row["evidence"].get(doc_id, [])}
            if len(gold_labels) > 1:
                raise ValueError("Currently support only one label per doc")
            true_labels.append(gold_labels.pop() if gold_labels else "NOT_ENOUGH_INFO")
            pred_labels.append(doc_pred["label"])
    return true_labels, pred_labels
