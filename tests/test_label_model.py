"""Label predictor code on a TINY random DeBERTa (CPU, offline): plumbing, not quality."""

import pytest
import torch

from conftest import build_tiny_model
from vericite.config import load_settings
from vericite.data.examples import label_examples
from vericite.evaluation.label_inputs import oracle_label_inputs, selected_label_inputs
from vericite.label_experiment import pipeline_rows, predict_labels, weights_fingerprint
from vericite.labels import CONTRADICTS, ID_TO_LABEL, LABEL_TO_ID, LABELS, NLI_TO_LABEL, NOT_ENOUGH_INFO, SUPPORTS
from vericite.models.label import (
    LabelPredictor,
    check_label_order,
    encode,
    label_probabilities,
    load_for_training,
    save_checkpoint,
    use_canonical_names,
)
from vericite.models.pretrained import pretrained_dir
from vericite.train_label import check_training_examples, evaluate, label_logits, make_loader
from vericite.train_rationale import train_steps
from vericite.training_utils import make_optimizer

NLI_ID2LABEL = {0: "entailment", 1: "neutral", 2: "contradiction"}  # verified in D-021
CONFIG = {"max_length": 48, "batch_size": 2, "gradient_accumulation_steps": 1, "learning_rate": 1e-3,
          "weight_decay": 0.0, "warmup_ratio": 0.0, "max_grad_norm": 1.0, "log_every_steps": 1, "eval_batch_size": 4}


@pytest.fixture(scope="module")
def examples(fixture_corpus_and_claims):
    corpus, claims = fixture_corpus_and_claims
    return label_examples(claims, corpus, seed=0, nei_size_weights={1: 1, 2: 1, 3: 1})


def nli_model(tokenizer):
    return build_tiny_model(tokenizer, num_labels=3, id2label=NLI_ID2LABEL)


# --- the canonical label mapping -------------------------------------------------

def test_mapping_is_one_to_one_over_exactly_the_three_labels():
    assert set(LABEL_TO_ID) == set(LABELS)
    assert sorted(LABEL_TO_ID.values()) == [0, 1, 2]
    assert all(ID_TO_LABEL[LABEL_TO_ID[label]] == label for label in LABELS)


def test_mapping_keeps_the_meaning_of_the_pretrained_nli_head():
    assert {i: NLI_TO_LABEL[name] for i, name in NLI_ID2LABEL.items()} == ID_TO_LABEL
    assert ID_TO_LABEL == {0: SUPPORTS, 1: NOT_ENOUGH_INFO, 2: CONTRADICTS}
    check_label_order(NLI_ID2LABEL)


def test_swapped_label_order_is_rejected():
    with pytest.raises(ValueError, match="does not match"):
        check_label_order({0: "contradiction", 1: "neutral", 2: "entailment"})


def test_real_pretrained_config_matches_mapping_if_downloaded():
    import json

    config_path = pretrained_dir(load_settings()) / "config.json"
    if not config_path.exists():
        pytest.skip("pretrained checkpoint not downloaded on this machine")
    check_label_order(json.loads(config_path.read_text(encoding="utf-8"))["id2label"])


# --- inputs ------------------------------------------------------------------------

def test_input_is_evidence_then_claim(tiny_tokenizer):
    batch = encode(tiny_tokenizer, ["a b"], ["c d e"], max_length=48)

    assert tiny_tokenizer.convert_ids_to_tokens(batch["input_ids"][0]) == ["[CLS]", "c", "d", "e", "[SEP]", "a", "b", "[SEP]"]


def test_truncation_cuts_evidence_never_the_claim(tiny_tokenizer):
    tokens = tiny_tokenizer.convert_ids_to_tokens(encode(tiny_tokenizer, ["a b"], ["c d e f g h " * 4], max_length=10)["input_ids"][0])

    assert len(tokens) == 10 and tokens[-3:] == ["a", "b", "[SEP]"]


def test_empty_evidence_is_rejected(tiny_tokenizer):
    with pytest.raises(ValueError, match="empty evidence"):
        encode(tiny_tokenizer, ["a b"], ["   "], max_length=48)
    predictor = LabelPredictor(nli_model(tiny_tokenizer), tiny_tokenizer, max_length=48)
    with pytest.raises(ValueError, match="1-3"):
        predictor.predict("a b", [])
    with pytest.raises(ValueError, match="1-3"):
        predictor.predict("a b", ["c", "d", "e", "f"])


def test_training_examples_are_checked(examples):
    check_training_examples(examples)
    nei = next(e for e in examples if e["label"] == NOT_ENOUGH_INFO)
    with pytest.raises(ValueError, match="empty evidence"):
        check_training_examples([{**nei, "evidence_indices": [], "evidence": ""}])
    with pytest.raises(ValueError, match="1-3 sampled"):
        check_training_examples([{**nei, "evidence_indices": [0, 1, 2, 3]}])
    with pytest.raises(ValueError, match="unknown label"):
        check_training_examples([{**nei, "label": "MAYBE"}])


# --- outputs, training, saving ------------------------------------------------------

def test_probabilities_have_three_columns_that_sum_to_one(tiny_tokenizer):
    model = nli_model(tiny_tokenizer)
    rows = label_probabilities(model, tiny_tokenizer, ["a b", "c"], ["c d", "e f"], 48, 4, "cpu")

    assert len(rows) == 2 and all(len(row) == 3 for row in rows)
    assert all(sum(row) == pytest.approx(1.0) for row in rows)


def test_pretrained_head_is_kept_and_renamed(tiny_tokenizer, tmp_path):
    original = nli_model(tiny_tokenizer)
    original.save_pretrained(tmp_path)
    tiny_tokenizer.save_pretrained(tmp_path)

    model, _, new_parameters = load_for_training(tmp_path)
    assert new_parameters == []
    assert torch.equal(model.classifier.weight, original.classifier.weight)
    assert model.config.id2label == ID_TO_LABEL
    assert model.classifier.weight.dtype == torch.float32


def test_training_steps_on_fixture_keep_loss_finite(tiny_tokenizer, examples):
    model = nli_model(tiny_tokenizer)
    before = model.classifier.weight.detach().clone()
    optimizer, scheduler = make_optimizer(model, CONFIG, total_steps=3)
    logged = []

    train_steps(model, make_loader(examples, tiny_tokenizer, CONFIG, True, 0), torch.nn.CrossEntropyLoss(), optimizer,
                scheduler, CONFIG, "cpu", max_steps=3, on_log=logged.append, logits_fn=label_logits)

    assert len(logged) == 3 and all(torch.isfinite(torch.tensor(e["loss"])) for e in logged)
    assert not torch.equal(before, model.classifier.weight)


def test_validation_uses_official_label_metrics(tiny_tokenizer, examples, fixture_corpus_and_claims):
    corpus, _ = fixture_corpus_and_claims
    inputs = oracle_label_inputs(examples, corpus)
    result = evaluate(nli_model(tiny_tokenizer), tiny_tokenizer, inputs, CONFIG, "cpu")

    assert result["metrics"]["n"] == len(inputs) == 4
    assert {"accuracy", "macro_f1", "per_class", "confusion_matrix"} <= set(result["metrics"])
    assert set(result["predicted"]) <= set(LABELS)


def test_checkpoint_reload_gives_identical_probabilities_and_only_three_labels(tiny_tokenizer, tmp_path):
    model = nli_model(tiny_tokenizer)
    use_canonical_names(model)
    save_checkpoint(model, tiny_tokenizer, tmp_path, {"max_length": 48})

    reloaded = LabelPredictor.load(tmp_path)
    first = LabelPredictor(model, tiny_tokenizer, 48).predict("a b", ["c d"])
    again = reloaded.predict("a b", ["c d"])
    assert set(again["probabilities"]) == set(LABELS)
    assert again["label"] in LABELS and again["label"] == first["label"]
    assert again["probabilities"] == pytest.approx(first["probabilities"], abs=1e-6)


# --- the two evaluation modes and the pipeline -------------------------------------

def test_selected_mode_without_evidence_answers_nei_without_calling_the_model(fixture_corpus_and_claims, examples):
    corpus, _ = fixture_corpus_and_claims
    gold = oracle_label_inputs(examples, corpus)
    selected = selected_label_inputs(gold, [{"claim_id": c, "evidence": {}} for c in (1, 2, 3)], corpus)

    class MustNotBeCalled(torch.nn.Module):
        def forward(self, **_):
            raise AssertionError("model called for an input without evidence")

    assert all(not x["evidence_indices"] for x in selected)
    assert predict_labels(MustNotBeCalled(), None, selected, 48, "cpu") == [NOT_ENOUGH_INFO] * len(selected)


def test_gold_and_selected_modes_keep_pairs_and_true_labels_aligned(fixture_corpus_and_claims, examples):
    corpus, _ = fixture_corpus_and_claims
    gold = oracle_label_inputs(examples, corpus)
    rationale_rows = [{"claim_id": 1, "evidence": {"101": [3, 2]}}]
    selected = selected_label_inputs(gold, rationale_rows, corpus)

    assert [(x["claim_id"], x["doc_id"], x["label"]) for x in gold] == [(x["claim_id"], x["doc_id"], x["label"]) for x in selected]
    first = next(x for x in selected if x["claim_id"] == 1)
    assert first["evidence_indices"] == [2, 3]  # abstract order for the model input


def test_pipeline_rows_omit_nei_and_use_official_labels():
    inputs = [{"claim_id": 1, "doc_id": 5, "evidence_indices": [2]}, {"claim_id": 1, "doc_id": 6, "evidence_indices": [0]},
              {"claim_id": 2, "doc_id": 7, "evidence_indices": [1, 4]}]
    rationale_rows = [{"claim_id": 1, "evidence": {"5": [2], "6": [0]}}, {"claim_id": 2, "evidence": {"7": [4, 1]}}]

    rows = pipeline_rows(inputs, [SUPPORTS, NOT_ENOUGH_INFO, CONTRADICTS], rationale_rows, [1, 2])
    assert rows == [{"id": 1, "evidence": {"5": {"sentences": [2], "label": "SUPPORT"}}},
                    {"id": 2, "evidence": {"7": {"sentences": [4, 1], "label": "CONTRADICT"}}}]


def test_nli_transfer_inference_leaves_weights_unchanged(tiny_tokenizer):
    model = nli_model(tiny_tokenizer)
    before = weights_fingerprint(model)
    label_probabilities(model, tiny_tokenizer, ["a b"], ["c d"], 48, 4, "cpu")

    assert weights_fingerprint(model) == before
