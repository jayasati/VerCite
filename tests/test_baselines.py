"""Baselines on tiny synthetic data, CPU only (no GPU, no real dataset)."""

from vericite.baselines import (
    TfidfLabelClassifier,
    TfidfRationaleSelector,
    label_input,
    majority_label,
    select_sentences,
    word_overlap,
)


def test_majority_label_and_deterministic_tie():
    assert majority_label(["NEI", "SUPPORTS", "SUPPORTS"]) == "SUPPORTS"
    assert majority_label(["SUPPORTS", "CONTRADICTS"]) == "CONTRADICTS"  # tie -> alphabetical


def test_word_overlap():
    assert word_overlap("drug x lowers pressure", "drug x lowers pressure") == 1.0
    assert word_overlap("drug x", "vitamin y") == 0.0


def test_select_sentences_threshold_order_and_cap():
    scored = [(0, 0.2), (1, 0.9), (2, 0.6), (3, 0.7), (4, 0.65)]

    assert select_sentences(scored, threshold=0.5) == [1, 3, 4]  # best first, max 3
    assert select_sentences(scored, threshold=0.95) == []


def rationale_examples() -> list[dict]:
    claim = "drug x lowers blood pressure"
    evidence = ["drug x lowered blood pressure by 8 mmhg", "blood pressure fell with drug x"]
    noise = ["participants were adults", "the study ran for twelve weeks", "no adverse events occurred"]
    return [{"claim": claim, "sentence": s, "is_evidence": 1} for s in evidence] + [
        {"claim": claim, "sentence": s, "is_evidence": 0} for s in noise
    ]


def test_rationale_selector_scores_overlapping_sentence_higher():
    selector = TfidfRationaleSelector().fit(rationale_examples())
    test = [
        {"claim": "drug x lowers blood pressure", "sentence": "drug x reduced blood pressure"},
        {"claim": "drug x lowers blood pressure", "sentence": "the weather was mild"},
    ]

    relevant, irrelevant = selector.probabilities(test)
    assert relevant > irrelevant


def test_label_classifier_fits_and_predicts_known_labels():
    texts = [label_input("x lowers bp", "x lowered bp"), label_input("x raises bp", "x lowered bp"),
             label_input("y helps sleep", "y was studied in children")] * 3
    labels = ["SUPPORTS", "CONTRADICTS", "NEI"] * 3
    classifier = TfidfLabelClassifier().fit(texts, labels)

    assert set(classifier.predict(texts)) <= {"SUPPORTS", "CONTRADICTS", "NEI"}
    assert classifier.predict([texts[2]]) == ["NEI"]
