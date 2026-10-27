import random
from pathlib import Path

import pytest

from vericite.data.examples import (
    evidence_size_weights,
    hard_nei_sentences,
    label_examples,
    rationale_examples,
    sample_nei_sentences,
)
from vericite.data.scifact import load_claims, load_corpus
from vericite.labels import NOT_ENOUGH_INFO

FIXTURES = Path(__file__).resolve().parent / "fixtures" / "scifact"
ALL_SIZES = {1: 1, 2: 1, 3: 1}  # equal odds, to exercise every size


@pytest.fixture
def data():
    corpus = load_corpus(FIXTURES / "corpus.jsonl")
    return load_claims(FIXTURES / "claims.jsonl", corpus), corpus


def test_rationale_examples_cover_every_sentence_with_gold_flags(data):
    claims, corpus = data
    examples = rationale_examples(claims, corpus)

    # claim 1: 4 sentences; claim 2: 4 sentences; claim 3: 2 + 3 sentences
    assert len(examples) == 13
    flags = {(e["claim_id"], e["doc_id"], e["sentence_index"]): e["is_evidence"] for e in examples}
    assert [flags[(1, 101, i)] for i in range(4)] == [0, 0, 1, 0]
    assert [flags[(2, 101, i)] for i in range(4)] == [1, 0, 1, 0]  # union of both evidence sets
    assert sum(flags[(3, d, i)] for d, n in ((102, 2), (103, 3)) for i in range(n)) == 0


def test_label_examples_use_each_gold_evidence_set(data):
    claims, corpus = data
    examples = [e for e in label_examples(claims, corpus, 0, ALL_SIZES) if e["claim_id"] == 2]

    assert [e["evidence_indices"] for e in examples] == [[2], [0, 2]]
    assert examples[0]["evidence"] == corpus[101].sentences[2]
    assert not any(e["evidence_is_sampled"] for e in examples)


def test_nei_examples_have_sampled_non_empty_evidence(data):
    claims, corpus = data
    nei = [e for e in label_examples(claims, corpus, 0, ALL_SIZES) if e["label"] == NOT_ENOUGH_INFO]

    assert len(nei) == 2  # one per cited NEI doc
    for example in nei:
        sentences = corpus[example["doc_id"]].sentences
        assert 1 <= len(example["evidence_indices"]) <= 3
        assert example["evidence"].strip()
        assert all(0 <= i < len(sentences) for i in example["evidence_indices"])
        assert example["evidence_is_sampled"]


@pytest.mark.parametrize("sentence_count", [1, 2, 3, 4, 25])
def test_nei_sampler_never_returns_empty_or_too_many(sentence_count):
    rng = random.Random(0)
    for _ in range(200):
        indices = sample_nei_sentences(sentence_count, rng, ALL_SIZES)
        assert 1 <= len(indices) <= min(3, sentence_count)
        assert indices == sorted(set(indices))
        assert all(0 <= i < sentence_count for i in indices)


def test_nei_sampler_rejects_empty_abstract():
    with pytest.raises(ValueError):
        sample_nei_sentences(0, random.Random(0), ALL_SIZES)


def test_label_examples_are_deterministic_for_a_seed(data):
    claims, corpus = data

    assert label_examples(claims, corpus, 7, ALL_SIZES) == label_examples(claims, corpus, 7, ALL_SIZES)


def test_size_weights_count_gold_sets_and_cap_at_three(data):
    claims, _ = data

    # fixture gold sets: claim 1 -> [2]; claim 2 -> [2] and [0, 2]
    assert evidence_size_weights(claims) == {1: 2, 2: 1, 3: 0}


def test_size_weights_need_a_one_sentence_set():
    with pytest.raises(ValueError):
        evidence_size_weights([])


def test_nei_sizes_follow_the_weights():
    rng = random.Random(0)
    sizes = [len(sample_nei_sentences(10, rng, {1: 9, 2: 1, 3: 0})) for _ in range(2000)]

    assert 3 not in sizes  # zero weight is never drawn
    assert 0.85 < sizes.count(1) / len(sizes) < 0.95  # about 90 %


def test_nei_size_never_exceeds_abstract_length():
    rng = random.Random(0)

    assert all(sample_nei_sentences(1, rng, {1: 1, 2: 0, 3: 50}) == [0] for _ in range(100))


# --- hard NEI (P-12, D-035) --------------------------------------------------------

def test_hard_nei_picks_the_claim_most_similar_sentences_in_reading_order():
    sentences = ("We surveyed nurses.", "Shift work raised blood pressure.", "Weather was mild.", "Blood pressure was measured daily.")

    assert hard_nei_sentences("shift work and blood pressure", sentences, 2) == [1, 3]
    assert hard_nei_sentences("shift work and blood pressure", sentences, 1) == [1]


def test_hard_nei_is_never_empty_even_without_shared_words():
    assert hard_nei_sentences("quantum chromodynamics", ("a b", "c d", "e f"), 2) == [0, 1]


def test_hard_strategy_changes_only_nei_examples(data):
    claims, corpus = data
    random_version = label_examples(claims, corpus, 0, ALL_SIZES)
    hard_version = label_examples(claims, corpus, 0, ALL_SIZES, nei_strategy="hard")

    assert [e for e in hard_version if e["label"] != NOT_ENOUGH_INFO] == [e for e in random_version if e["label"] != NOT_ENOUGH_INFO]
    for example in (e for e in hard_version if e["label"] == NOT_ENOUGH_INFO):
        assert 1 <= len(example["evidence_indices"]) <= 3 and example["evidence"].strip()
        assert example["nei_strategy"] == "hard"


def test_unknown_nei_strategy_is_rejected(data):
    claims, corpus = data
    with pytest.raises(ValueError, match="unknown NEI strategy"):
        label_examples(claims, corpus, 0, ALL_SIZES, nei_strategy="clever")
