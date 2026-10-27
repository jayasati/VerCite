"""Label-prediction metrics: accuracy, per-class P/R/F1, macro-F1, confusion matrix.

Matches the numbers printed by allenai/scifact `verisci/evaluate/label_prediction.py`,
which uses scikit-learn with its default zero-division behaviour (0/0 counts as 0).
Written with the standard library so the metric itself has no dependencies.
"""

from vericite.evaluation.scifact_metrics import safe_divide

#: The official script's class order: CONTRADICT, NOT_ENOUGH_INFO, SUPPORT.
OFFICIAL_LABEL_ORDER = ("CONTRADICT", "NOT_ENOUGH_INFO", "SUPPORT")


def per_class_scores(true: list[str], pred: list[str], label: str) -> dict:
    true_positive = sum(t == label and p == label for t, p in zip(true, pred))
    precision = safe_divide(true_positive, sum(p == label for p in pred))
    recall = safe_divide(true_positive, sum(t == label for t in true))
    f1 = safe_divide(2 * precision * recall, precision + recall)
    return {"precision": precision, "recall": recall, "f1": f1}


def confusion_matrix(true: list[str], pred: list[str], labels: tuple[str, ...]) -> list[list[int]]:
    """Rows = true label, columns = predicted label, both in `labels` order."""
    return [[sum(t == row and p == col for t, p in zip(true, pred)) for col in labels] for row in labels]


def label_metrics(true: list[str], pred: list[str], labels: tuple[str, ...], nei_label: str) -> dict:
    if len(true) != len(pred) or not true:
        raise ValueError("need the same, non-zero number of true and predicted labels")
    per_class = {label: per_class_scores(true, pred, label) for label in labels}
    with_evidence = [label for label in labels if label != nei_label]
    return {
        "accuracy": sum(t == p for t, p in zip(true, pred)) / len(true),
        "macro_f1": sum(s["f1"] for s in per_class.values()) / len(labels),
        "macro_f1_without_nei": sum(per_class[label]["f1"] for label in with_evidence) / len(with_evidence),
        "per_class": per_class,
        "labels_order": list(labels),
        "confusion_matrix": confusion_matrix(true, pred, labels),
        "n": len(true),
    }
