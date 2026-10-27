"""Metric port checked against hand calculations in tests/fixtures/eval_toy/README.md."""

import json
from pathlib import Path

import pytest

from vericite.evaluation.classification import OFFICIAL_LABEL_ORDER, label_metrics
from vericite.evaluation.scifact_metrics import (
    count_correct_sentences,
    label_pairs,
    pipeline_metrics,
    rationale_selection_metrics,
    retrieval_hits,
)

TOY = Path(__file__).resolve().parent / "fixtures" / "eval_toy"


def load(name: str) -> list[dict]:
    return [json.loads(line) for line in (TOY / name).read_text(encoding="utf-8").splitlines() if line]


def test_pipeline_metrics_match_hand_calculation():
    metrics = pipeline_metrics(load("gold.jsonl"), load("pipeline_preds.jsonl"))

    expected = {
        "abstract_label_only_precision": 3 / 6,
        "abstract_label_only_recall": 3 / 7,
        "abstract_label_only_f1": 6 / 13,
        "abstract_rationalized_precision": 2 / 6,
        "abstract_rationalized_recall": 2 / 7,
        "abstract_rationalized_f1": 4 / 13,
        "sentence_selection_precision": 7 / 15,
        "sentence_selection_recall": 7 / 12,
        "sentence_selection_f1": 14 / 27,
        "sentence_label_precision": 6 / 15,
        "sentence_label_recall": 6 / 12,
        "sentence_label_f1": 4 / 9,
    }
    assert metrics == pytest.approx(expected)


def test_official_documentation_example_alone():
    # allenai/scifact doc/evaluation.md: abstract P = R = F1 = 1/2; sentence P 1/5, R 1/4, F1 2/9.
    metrics = pipeline_metrics(load("gold.jsonl")[:1], load("pipeline_preds.jsonl")[:1])

    assert metrics["abstract_rationalized_precision"] == pytest.approx(1 / 2)
    assert metrics["abstract_rationalized_recall"] == pytest.approx(1 / 2)
    assert metrics["abstract_rationalized_f1"] == pytest.approx(1 / 2)
    assert metrics["sentence_selection_precision"] == pytest.approx(1 / 5)
    assert metrics["sentence_selection_recall"] == pytest.approx(1 / 4)
    assert metrics["sentence_selection_f1"] == pytest.approx(2 / 9)


def test_partial_evidence_set_earns_no_sentence_credit():
    assert count_correct_sentences([{0, 1}, {11}], {1, 11, 13}) == 1  # only 11 counts
    assert count_correct_sentences([{0, 1}], {0, 1}) == 2


def test_abstract_cap_cuts_a_correct_fourth_sentence():
    gold = [{"id": 1, "evidence": {"5": [{"sentences": [9], "label": "SUPPORT"}]}}]
    late = [{"id": 1, "evidence": {"5": {"sentences": [1, 2, 3, 9], "label": "SUPPORT"}}}]
    early = [{"id": 1, "evidence": {"5": {"sentences": [9, 1, 2, 3], "label": "SUPPORT"}}}]

    assert pipeline_metrics(gold, late)["abstract_rationalized_f1"] == 0
    assert pipeline_metrics(gold, early)["abstract_rationalized_f1"] == 1


def test_all_nei_predictions_give_zero_not_an_error():
    gold = load("gold.jsonl")
    nothing = [{"id": g["id"], "evidence": {}} for g in gold]

    metrics = pipeline_metrics(gold, nothing)
    assert all(value == 0 for value in metrics.values())


def test_claims_must_match_gold_order():
    gold = load("gold.jsonl")
    with pytest.raises(ValueError, match="do not match"):
        pipeline_metrics(gold, list(reversed(load("pipeline_preds.jsonl"))))


def test_nei_is_not_an_allowed_pipeline_label():
    gold = [{"id": 1, "evidence": {}}]
    pred = [{"id": 1, "evidence": {"5": {"sentences": [0], "label": "NEI"}}}]
    with pytest.raises(ValueError, match="Unallowed label"):
        pipeline_metrics(gold, pred)


def test_conflicting_gold_labels_are_rejected():
    gold = [{"id": 1, "evidence": {"5": [{"sentences": [0], "label": "SUPPORT"}, {"sentences": [1], "label": "CONTRADICT"}]}}]
    with pytest.raises(ValueError, match="Conflicting"):
        pipeline_metrics(gold, [{"id": 1, "evidence": {}}])


def test_rationale_selection_matches_hand_calculation():
    metrics = rationale_selection_metrics(load("gold.jsonl"), load("rationale_preds.jsonl"))

    assert metrics == pytest.approx(
        {"rationale_selection_precision": 7 / 15, "rationale_selection_recall": 7 / 12, "rationale_selection_f1": 14 / 27}
    )


def test_label_metrics_match_hand_calculation():
    true, pred = label_pairs(load("gold.jsonl"), load("label_preds.jsonl"))
    metrics = label_metrics(true, pred, OFFICIAL_LABEL_ORDER, "NOT_ENOUGH_INFO")

    assert metrics["n"] == 6
    assert metrics["accuracy"] == pytest.approx(0.5)
    assert metrics["macro_f1"] == pytest.approx(47 / 90)
    assert metrics["macro_f1_without_nei"] == pytest.approx(0.45)
    assert metrics["per_class"]["SUPPORT"] == pytest.approx({"precision": 1 / 3, "recall": 1 / 2, "f1": 0.4})
    assert metrics["confusion_matrix"] == [[1, 0, 1], [0, 1, 1], [1, 0, 1]]


def test_never_predicted_class_scores_zero_not_an_error():
    metrics = label_metrics(["A", "B"], ["A", "A"], ("A", "B"), "B")

    assert metrics["per_class"]["B"] == {"precision": 0.0, "recall": 0.0, "f1": 0.0}


def test_retrieval_hits_match_hand_calculation():
    assert retrieval_hits(load("gold.jsonl"), load("retrieval_preds.jsonl")) == pytest.approx(
        {"hit_one": 5 / 7, "hit_all": 4 / 7}
    )
