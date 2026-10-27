import math

import pytest

from vericite.retrieval.bm25 import BM25, tokenize

DOCS = {
    1: "Drug X lowers blood pressure in adults.",
    2: "Vitamin Y and height in children.",
    3: "Blood pressure, blood pressure and more blood pressure in a long study of many adults over years.",
    4: "Sleep in shift workers.",
}


def test_tokenize_lowercases_and_drops_punctuation():
    assert tokenize("Drug-X lowers BP, by 8mmHg!") == ["drug", "x", "lowers", "bp", "by", "8mmhg"]


def test_relevant_document_ranks_first():
    index = BM25(DOCS)

    assert [doc_id for doc_id, _ in index.search("does drug x lower blood pressure", k=2)][0] == 1


def test_documents_without_query_words_are_not_returned():
    index = BM25(DOCS)

    assert [doc_id for doc_id, _ in index.search("vitamin", k=10)] == [2]
    assert index.search("quantum chromodynamics", k=10) == []


def test_score_matches_formula_for_one_term():
    index = BM25(DOCS, k1=1.2, b=0.75)
    lengths = {doc_id: len(tokenize(text)) for doc_id, text in DOCS.items()}
    average = sum(lengths.values()) / 4
    idf = math.log(1 + (4 - 1 + 0.5) / (1 + 0.5))  # "vitamin" appears in 1 of 4 docs
    expected = idf * 1 * 2.2 / (1 + 1.2 * (1 - 0.75 + 0.75 * lengths[2] / average))

    assert index.search("vitamin", k=1)[0][1] == pytest.approx(expected)


def test_ties_are_broken_by_doc_id():
    index = BM25({7: "same words", 3: "same words", 5: "same words"})

    assert [doc_id for doc_id, _ in index.search("same", k=3)] == [3, 5, 7]
