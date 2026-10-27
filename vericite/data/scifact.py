"""Load and validate SciFact (https://github.com/allenai/scifact).

Real file format (inspected 2026-10-27, see docs/DATA.md):

corpus.jsonl  {"doc_id": int, "title": str, "abstract": [sentence, ...], "structured": bool}
claims_*.jsonl {"id": int, "claim": str, "cited_doc_ids": [int, ...],
               "evidence": {"<doc_id as str>": [{"sentences": [int, ...], "label": "SUPPORT"}]}}

A cited document with no entry in "evidence" means NOT ENOUGH INFO for that claim.
claims_test.jsonl has only "id" and "claim" (labels are not public).
"""

import json
from dataclasses import dataclass
from pathlib import Path

from vericite.labels import CONTRADICTS, NOT_ENOUGH_INFO, SUPPORTS

RAW_LABELS = {"SUPPORT": SUPPORTS, "CONTRADICT": CONTRADICTS}


class DataError(ValueError):
    """The dataset files do not match the format we expect."""


@dataclass(frozen=True)
class Abstract:
    doc_id: int
    title: str
    sentences: tuple[str, ...]


@dataclass(frozen=True)
class CitedDoc:
    doc_id: int
    label: str  # SUPPORTS, CONTRADICTS or NEI
    evidence_sets: tuple[tuple[int, ...], ...]  # each set alone justifies the label; empty for NEI


@dataclass(frozen=True)
class Claim:
    id: int
    text: str
    cited_docs: tuple[CitedDoc, ...]


def read_jsonl(path: Path) -> list[dict]:
    with Path(path).open(encoding="utf-8") as file:
        return [json.loads(line) for line in file if line.strip()]


def load_corpus(path: Path) -> dict[int, Abstract]:
    corpus = {}
    for row in read_jsonl(path):
        doc_id = row["doc_id"]
        if doc_id in corpus:
            raise DataError(f"duplicate doc_id {doc_id} in corpus")
        if not row["abstract"]:
            raise DataError(f"doc {doc_id} has an empty abstract")
        corpus[doc_id] = Abstract(doc_id, row["title"], tuple(row["abstract"]))
    return corpus


def parse_cited_doc(claim_id: int, doc_id: int, raw_sets: list[dict]) -> CitedDoc:
    if not raw_sets:
        return CitedDoc(doc_id, NOT_ENOUGH_INFO, ())
    labels = {raw["label"] for raw in raw_sets}
    unknown = labels - RAW_LABELS.keys()
    if unknown:
        raise DataError(f"claim {claim_id}, doc {doc_id}: unknown label(s) {sorted(unknown)}")
    if len(labels) > 1:
        raise DataError(f"claim {claim_id}, doc {doc_id}: evidence sets disagree on the label")
    evidence_sets = tuple(tuple(raw["sentences"]) for raw in raw_sets)
    if any(not sentences for sentences in evidence_sets):
        raise DataError(f"claim {claim_id}, doc {doc_id}: empty evidence set")
    return CitedDoc(doc_id, RAW_LABELS[labels.pop()], evidence_sets)


def parse_claim(row: dict) -> Claim:
    claim_id = row["id"]
    evidence = {int(doc_id): sets for doc_id, sets in row["evidence"].items()}
    not_cited = evidence.keys() - set(row["cited_doc_ids"])
    if not_cited:
        raise DataError(f"claim {claim_id}: evidence for uncited doc(s) {sorted(not_cited)}")
    cited_docs = tuple(
        parse_cited_doc(claim_id, doc_id, evidence.get(doc_id, []))
        for doc_id in row["cited_doc_ids"]
    )
    return Claim(claim_id, row["claim"], cited_docs)


def check_references(claim: Claim, corpus: dict[int, Abstract]) -> None:
    for doc in claim.cited_docs:
        if doc.doc_id not in corpus:
            raise DataError(f"claim {claim.id}: cited doc {doc.doc_id} is not in the corpus")
        sentence_count = len(corpus[doc.doc_id].sentences)
        for evidence_set in doc.evidence_sets:
            for index in evidence_set:
                if not 0 <= index < sentence_count:
                    raise DataError(
                        f"claim {claim.id}, doc {doc.doc_id}: sentence {index} out of range "
                        f"(abstract has {sentence_count})"
                    )


def load_claims(path: Path, corpus: dict[int, Abstract]) -> list[Claim]:
    """Load a labelled claims file and check every reference against the corpus."""
    claims = [parse_claim(row) for row in read_jsonl(path)]
    seen = set()
    for claim in claims:
        if claim.id in seen:
            raise DataError(f"duplicate claim id {claim.id}")
        seen.add(claim.id)
        check_references(claim, corpus)
    return claims
