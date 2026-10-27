import json
from pathlib import Path

import pytest

from vericite.data.scifact import DataError, load_claims, load_corpus, parse_claim
from vericite.labels import CONTRADICTS, NOT_ENOUGH_INFO, SUPPORTS

FIXTURES = Path(__file__).resolve().parent / "fixtures" / "scifact"


@pytest.fixture
def corpus():
    return load_corpus(FIXTURES / "corpus.jsonl")


def write_claims(tmp_path, rows):
    path = tmp_path / "claims.jsonl"
    path.write_text("\n".join(json.dumps(row) for row in rows), encoding="utf-8")
    return path


def test_fixture_loads_with_labels_and_evidence(corpus):
    claims = load_claims(FIXTURES / "claims.jsonl", corpus)

    assert [c.id for c in claims] == [1, 2, 3]
    assert len(corpus) == 3 and corpus[101].sentences[2].startswith("Drug X reduced")
    assert claims[0].cited_docs[0].label == SUPPORTS
    assert claims[0].cited_docs[0].evidence_sets == ((2,),)
    assert claims[1].cited_docs[0].label == CONTRADICTS
    assert claims[1].cited_docs[0].evidence_sets == ((2,), (0, 2))


def test_cited_doc_without_evidence_is_nei(corpus):
    claims = load_claims(FIXTURES / "claims.jsonl", corpus)

    nei_docs = claims[2].cited_docs
    assert [d.doc_id for d in nei_docs] == [102, 103]
    assert all(d.label == NOT_ENOUGH_INFO and d.evidence_sets == () for d in nei_docs)


def test_cited_doc_missing_from_corpus_is_rejected(tmp_path, corpus):
    path = write_claims(tmp_path, [{"id": 9, "claim": "c", "evidence": {}, "cited_doc_ids": [999]}])

    with pytest.raises(DataError, match="not in the corpus"):
        load_claims(path, corpus)


def test_sentence_index_out_of_range_is_rejected(tmp_path, corpus):
    row = {
        "id": 9,
        "claim": "c",
        "evidence": {"102": [{"sentences": [5], "label": "SUPPORT"}]},
        "cited_doc_ids": [102],
    }

    with pytest.raises(DataError, match="out of range"):
        load_claims(write_claims(tmp_path, [row]), corpus)


def test_duplicate_claim_id_is_rejected(tmp_path, corpus):
    row = {"id": 9, "claim": "c", "evidence": {}, "cited_doc_ids": [102]}

    with pytest.raises(DataError, match="duplicate claim id"):
        load_claims(write_claims(tmp_path, [row, row]), corpus)


def test_evidence_for_uncited_doc_is_rejected():
    row = {
        "id": 9,
        "claim": "c",
        "evidence": {"103": [{"sentences": [0], "label": "SUPPORT"}]},
        "cited_doc_ids": [102],
    }

    with pytest.raises(DataError, match="uncited"):
        parse_claim(row)


def test_unknown_raw_label_is_rejected():
    row = {
        "id": 9,
        "claim": "c",
        "evidence": {"102": [{"sentences": [0], "label": "MAYBE"}]},
        "cited_doc_ids": [102],
    }

    with pytest.raises(DataError, match="unknown label"):
        parse_claim(row)


def test_duplicate_doc_id_in_corpus_is_rejected(tmp_path):
    line = json.dumps({"doc_id": 1, "title": "t", "abstract": ["s"], "structured": False})
    path = tmp_path / "corpus.jsonl"
    path.write_text(f"{line}\n{line}\n", encoding="utf-8")

    with pytest.raises(DataError, match="duplicate doc_id"):
        load_corpus(path)
