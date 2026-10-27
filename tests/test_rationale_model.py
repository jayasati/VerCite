"""Rationale selector code on a TINY random DeBERTa and a tiny tokenizer (CPU, offline).

These tests check the plumbing (formatting, shapes, thresholding, training step,
saving/loading), not model quality.
"""

from pathlib import Path

import pytest
import torch
from tokenizers import Tokenizer, models, pre_tokenizers, processors
from transformers import DebertaV2Config, DebertaV2ForSequenceClassification, PreTrainedTokenizerFast

from vericite.config import load_settings
from vericite.data.examples import rationale_examples
from vericite.data.scifact import load_claims, load_corpus, read_jsonl
from vericite.models.pretrained import refuse_pretrained_target
from vericite.models.rationale import EvidenceSelector, encode_pairs, evidence_logits, load_for_training, save_checkpoint
from vericite.train_rationale import evaluate, make_loader, make_optimizer, positive_weight, train_steps

FIXTURES = Path(__file__).resolve().parent / "fixtures" / "scifact"
CONFIG = {"max_length": 32, "batch_size": 2, "gradient_accumulation_steps": 1, "learning_rate": 1e-3,
          "weight_decay": 0.0, "warmup_ratio": 0.0, "max_grad_norm": 1.0, "log_every_steps": 1, "eval_batch_size": 4}


@pytest.fixture(scope="module")
def data():
    corpus = load_corpus(FIXTURES / "corpus.jsonl")
    claims = load_claims(FIXTURES / "claims.jsonl", corpus)
    return rationale_examples(claims, corpus), read_jsonl(FIXTURES / "claims.jsonl")


@pytest.fixture(scope="module")
def tokenizer(data):
    examples, _ = data
    whitespace = pre_tokenizers.Whitespace()
    words = sorted({w for e in examples for text in (e["claim"], e["sentence"], "a b c d e f g h")
                    for w, _ in whitespace.pre_tokenize_str(text)})
    vocab = {"[PAD]": 0, "[CLS]": 1, "[SEP]": 2, "[UNK]": 3, **{w: i + 4 for i, w in enumerate(words)}}
    backend = Tokenizer(models.WordLevel(vocab, unk_token="[UNK]"))
    backend.pre_tokenizer = whitespace
    backend.post_processor = processors.TemplateProcessing(
        single="[CLS] $A [SEP]", pair="[CLS] $A [SEP] $B [SEP]", special_tokens=[("[CLS]", 1), ("[SEP]", 2)]
    )
    return PreTrainedTokenizerFast(tokenizer_object=backend, cls_token="[CLS]", sep_token="[SEP]",
                                   pad_token="[PAD]", unk_token="[UNK]")


def tiny_model(tokenizer, num_labels=1):
    torch.manual_seed(0)
    config = DebertaV2Config(vocab_size=len(tokenizer), hidden_size=32, num_hidden_layers=2, num_attention_heads=2,
                             intermediate_size=64, max_position_embeddings=64, pooler_hidden_size=32,
                             num_labels=num_labels, pad_token_id=0)
    return DebertaV2ForSequenceClassification(config)


def test_input_puts_sentence_first_and_claim_second(tokenizer):
    batch = encode_pairs(tokenizer, ["a b"], ["c d e"], max_length=32)

    assert tokenizer.convert_ids_to_tokens(batch["input_ids"][0]) == ["[CLS]", "c", "d", "e", "[SEP]", "a", "b", "[SEP]"]


def test_truncation_cuts_the_sentence_never_the_claim(tokenizer):
    batch = encode_pairs(tokenizer, ["a b"], ["c d e f g h c d e f g h"], max_length=8)
    tokens = tokenizer.convert_ids_to_tokens(batch["input_ids"][0])

    assert len(tokens) == 8
    assert tokens[-3:] == ["a", "b", "[SEP]"]


def test_one_logit_per_pair_and_probabilities_in_range(tokenizer):
    model = tiny_model(tokenizer).eval()
    batch = encode_pairs(tokenizer, ["a b", "c", "d e f"], ["c d", "e", "f g h"], max_length=32)

    logits = evidence_logits(model, batch)
    assert logits.shape == (3,)
    assert torch.all((torch.sigmoid(logits) >= 0) & (torch.sigmoid(logits) <= 1))


def test_positive_weight_balances_classes():
    examples = [{"is_evidence": 1}] + [{"is_evidence": 0}] * 7

    assert positive_weight(examples) == 7.0


def test_training_steps_change_weights_and_keep_loss_finite(tokenizer, data):
    examples, _ = data
    model = tiny_model(tokenizer)
    before = model.classifier.weight.detach().clone()
    loss_fn = torch.nn.BCEWithLogitsLoss(pos_weight=torch.tensor(positive_weight(examples)))
    optimizer, scheduler = make_optimizer(model, CONFIG, total_steps=3)
    logged = []

    steps = train_steps(model, make_loader(examples, tokenizer, CONFIG, True, 0), loss_fn, optimizer, scheduler,
                        CONFIG, "cpu", max_steps=3, on_log=logged.append)

    assert steps == 3 and len(logged) == 3
    assert all(torch.isfinite(torch.tensor(entry["loss"])) for entry in logged)
    assert not torch.equal(before, model.classifier.weight)


def test_validation_evaluation_runs_with_official_metric(tokenizer, data):
    examples, gold_rows = data
    result = evaluate(tiny_model(tokenizer), tokenizer, examples, gold_rows, [r["id"] for r in gold_rows], CONFIG, "cpu")

    assert 0.05 <= result["threshold"] <= 0.95
    assert set(result["metrics"]) >= {"rationale_selection_precision", "rationale_selection_recall", "rationale_selection_f1"}
    assert len(result["probabilities"]) == len(examples)


def test_selector_returns_at_most_three_best_first(tokenizer):
    selector = EvidenceSelector(tiny_model(tokenizer), tokenizer, threshold=0.0, max_length=32)
    sentences = ["a b", "c d", "e f", "g h", "a c"]

    chosen = selector.select("a b c", sentences)
    probabilities = [c["probability"] for c in chosen]
    assert len(chosen) == 3
    assert probabilities == sorted(probabilities, reverse=True)
    assert EvidenceSelector(selector.model, tokenizer, threshold=1.01, max_length=32).select("a b c", sentences) == []


def test_scores_are_reproducible(tokenizer):
    selector = EvidenceSelector(tiny_model(tokenizer), tokenizer, threshold=0.5, max_length=32)

    assert selector.scores("a b", ["c d", "e f"]) == selector.scores("a b", ["c d", "e f"])


def test_saved_checkpoint_reloads_with_identical_scores(tokenizer, tmp_path):
    selector = EvidenceSelector(tiny_model(tokenizer), tokenizer, threshold=0.4, max_length=32)
    save_checkpoint(selector.model, tokenizer, tmp_path, {"threshold": 0.4, "max_length": 32})

    reloaded = EvidenceSelector.load(tmp_path)
    assert reloaded.threshold == 0.4
    assert reloaded.scores("a b", ["c d", "e f"]) == pytest.approx(selector.scores("a b", ["c d", "e f"]), abs=1e-6)


def test_new_head_is_the_only_newly_initialised_part(tokenizer, tmp_path):
    three_way = tiny_model(tokenizer, num_labels=3)
    three_way.save_pretrained(tmp_path)
    tokenizer.save_pretrained(tmp_path)

    model, _, new_parameters = load_for_training(tmp_path)
    assert new_parameters == ["classifier.bias", "classifier.weight"]
    assert model.classifier.out_features == 1
    assert torch.equal(model.pooler.dense.weight, three_way.pooler.dense.weight)
    assert model.deberta.encoder.layer[0].output.dense.weight.dtype == torch.float32


def test_refuses_to_save_into_pretrained_folder():
    settings = load_settings()
    with pytest.raises(ValueError, match="refusing"):
        refuse_pretrained_target(settings.checkpoint_dir / "pretrained" / "anything", settings)
    refuse_pretrained_target(settings.checkpoint_dir / "finetuned" / "anything", settings)
