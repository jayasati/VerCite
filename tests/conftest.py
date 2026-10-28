"""Shared test helpers: a tiny word-level tokenizer and tiny random DeBERTa models.

They let model code be tested offline on CPU in seconds, without the real checkpoint.
"""

from pathlib import Path

import pytest

FIXTURES = Path(__file__).resolve().parent / "fixtures" / "scifact"


@pytest.fixture(autouse=True)
def no_real_openai_calls(monkeypatch):
    """No test may reach OpenAI with the real key from .env (D-074): the second check is off and the key
    is blank unless a test installs its own fake judge."""
    monkeypatch.setenv("VERICITE_AI_CHECK", "off")
    monkeypatch.setenv("OPENAI_API_KEY", "")
EXTRA_WORDS = "a b c d e f g h"


def build_tiny_tokenizer(texts: list[str]):
    from tokenizers import Tokenizer, models, pre_tokenizers, processors
    from transformers import PreTrainedTokenizerFast

    whitespace = pre_tokenizers.Whitespace()
    words = sorted({w for text in [*texts, EXTRA_WORDS] for w, _ in whitespace.pre_tokenize_str(text)})
    vocab = {"[PAD]": 0, "[CLS]": 1, "[SEP]": 2, "[UNK]": 3, **{w: i + 4 for i, w in enumerate(words)}}
    backend = Tokenizer(models.WordLevel(vocab, unk_token="[UNK]"))
    backend.pre_tokenizer = whitespace
    backend.post_processor = processors.TemplateProcessing(
        single="[CLS] $A [SEP]", pair="[CLS] $A [SEP] $B [SEP]", special_tokens=[("[CLS]", 1), ("[SEP]", 2)]
    )
    return PreTrainedTokenizerFast(tokenizer_object=backend, cls_token="[CLS]", sep_token="[SEP]",
                                   pad_token="[PAD]", unk_token="[UNK]")


def build_tiny_model(tokenizer, num_labels: int = 1, id2label: dict | None = None):
    import torch
    from transformers import DebertaV2Config, DebertaV2ForSequenceClassification

    torch.manual_seed(0)
    config = DebertaV2Config(vocab_size=len(tokenizer), hidden_size=32, num_hidden_layers=2, num_attention_heads=2,
                             intermediate_size=64, max_position_embeddings=64, pooler_hidden_size=32,
                             num_labels=num_labels, pad_token_id=0)
    if id2label is not None:
        config.id2label = dict(id2label)
        config.label2id = {name: index for index, name in id2label.items()}
    return DebertaV2ForSequenceClassification(config)


@pytest.fixture(scope="session")
def fixture_corpus_and_claims():
    from vericite.data.scifact import load_claims, load_corpus

    corpus = load_corpus(FIXTURES / "corpus.jsonl")
    return corpus, load_claims(FIXTURES / "claims.jsonl", corpus)


@pytest.fixture(scope="session")
def tiny_tokenizer(fixture_corpus_and_claims):
    corpus, claims = fixture_corpus_and_claims
    texts = [c.text for c in claims] + [s for a in corpus.values() for s in a.sentences]
    return build_tiny_tokenizer(texts)
