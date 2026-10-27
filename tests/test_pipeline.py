"""The two-model pipeline on TINY random models (CPU, offline, deterministic)."""

import pytest

from conftest import build_tiny_model
from vericite.labels import LABELS, NOT_ENOUGH_INFO
from vericite.models.label import LabelPredictor, save_checkpoint as save_label, use_canonical_names
from vericite.models.rationale import EvidenceSelector, save_checkpoint as save_selector
from vericite.pipeline import NO_EVIDENCE_SELECTED, PipelineLoadError, VeriCitePipeline

NLI_ID2LABEL = {0: "entailment", 1: "neutral", 2: "contradiction"}
SENTENCES = ["a b c", "d e f", "g h a", "b c d", "e f g"]


def make_pipeline(tokenizer, threshold: float) -> VeriCitePipeline:
    selector = EvidenceSelector(build_tiny_model(tokenizer, num_labels=1), tokenizer, threshold=threshold, max_length=48)
    labeller = build_tiny_model(tokenizer, num_labels=3, id2label=NLI_ID2LABEL)
    use_canonical_names(labeller)
    return VeriCitePipeline(selector, LabelPredictor(labeller, tokenizer, max_length=48))


class CountingModel:
    """Wraps a model and counts calls, to prove the label predictor is (not) used."""

    def __init__(self, model):
        self.model, self.calls = model, 0

    def __call__(self, **batch):
        self.calls += 1
        return self.model(**batch)

    def __getattr__(self, name):
        return getattr(self.model, name)


def test_no_evidence_selected_returns_nei_without_calling_the_label_predictor(tiny_tokenizer):
    pipeline = make_pipeline(tiny_tokenizer, threshold=1.01)
    counter = CountingModel(pipeline.label_predictor.model)
    pipeline.label_predictor.model = counter

    result = pipeline.verify("a b", SENTENCES)
    assert result.label == NOT_ENOUGH_INFO and result.reason == NO_EVIDENCE_SELECTED
    assert result.evidence == () and result.probabilities is None
    assert counter.calls == 0


def test_one_sentence_abstract_gives_one_evidence_sentence(tiny_tokenizer):
    result = make_pipeline(tiny_tokenizer, threshold=0.0).verify("a b", ["c d e"])

    assert [e.sentence_id for e in result.evidence] == [0]
    assert result.label in LABELS and sum(result.probabilities.values()) == pytest.approx(1.0)
    assert set(result.probabilities) == set(LABELS)


def test_at_most_three_evidence_sentences_in_reading_order(tiny_tokenizer):
    result = make_pipeline(tiny_tokenizer, threshold=0.0).verify("a b", SENTENCES)
    ids = [e.sentence_id for e in result.evidence]

    assert len(ids) == 3 and ids == sorted(ids)
    assert [e.text for e in result.evidence] == [SENTENCES[i] for i in ids]
    assert result.to_dict()["evidence_sentence_ids"] == ids


def test_results_are_deterministic(tiny_tokenizer):
    pipeline = make_pipeline(tiny_tokenizer, threshold=0.0)

    assert pipeline.verify("a b", SENTENCES) == pipeline.verify("a b", SENTENCES)


@pytest.mark.parametrize("claim, sentences", [
    ("", ["a b"]), ("   ", ["a b"]), (None, ["a b"]), ("a b", []), ("a b", "not a list"),
    ("a b", ["c d", ""]), ("a b", ["c d", 7]),
])
def test_malformed_input_is_rejected(tiny_tokenizer, claim, sentences):
    with pytest.raises(ValueError):
        make_pipeline(tiny_tokenizer, threshold=0.0).verify(claim, sentences)


def test_missing_checkpoint_raises_a_clear_load_error(tmp_path):
    with pytest.raises(PipelineLoadError, match="rationale selector"):
        VeriCitePipeline.load(tmp_path / "no_selector", tmp_path / "no_label")


def test_missing_label_checkpoint_is_named(tiny_tokenizer, tmp_path):
    save_selector(build_tiny_model(tiny_tokenizer, num_labels=1), tiny_tokenizer, tmp_path / "selector",
                  {"threshold": 0.5, "max_length": 48})
    with pytest.raises(PipelineLoadError, match="label predictor"):
        VeriCitePipeline.load(tmp_path / "selector", tmp_path / "no_label")


def test_saved_pipeline_reloads_with_identical_results(tiny_tokenizer, tmp_path):
    pipeline = make_pipeline(tiny_tokenizer, threshold=0.0)
    save_selector(pipeline.selector.model, tiny_tokenizer, tmp_path / "selector", {"threshold": 0.0, "max_length": 48})
    save_label(pipeline.label_predictor.model, tiny_tokenizer, tmp_path / "label", {"max_length": 48})

    reloaded = VeriCitePipeline.load(tmp_path / "selector", tmp_path / "label")
    first, again = pipeline.verify("a b", SENTENCES), reloaded.verify("a b", SENTENCES)
    assert first.label == again.label and [e.sentence_id for e in first.evidence] == [e.sentence_id for e in again.evidence]
    assert again.probabilities == pytest.approx(first.probabilities, abs=1e-6)


def test_corrupted_checkpoint_raises_a_clear_load_error(tiny_tokenizer, tmp_path):
    # D1 (Phase 6 review): corrupted weights used to raise a raw SafetensorError.
    pipeline = make_pipeline(tiny_tokenizer, threshold=0.0)
    save_selector(pipeline.selector.model, tiny_tokenizer, tmp_path / "selector", {"threshold": 0.0, "max_length": 48})
    save_label(pipeline.label_predictor.model, tiny_tokenizer, tmp_path / "label", {"max_length": 48})
    (tmp_path / "selector" / "model.safetensors").write_bytes(b"\x00\x01 not a safetensors file " * 64)

    with pytest.raises(PipelineLoadError, match="rationale selector") as raised:
        VeriCitePipeline.load(tmp_path / "selector", tmp_path / "label")
    assert raised.value.__cause__ is not None  # the original error is kept for debugging
