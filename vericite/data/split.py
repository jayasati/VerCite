"""Split official SciFact train into our train and validation sets without leakage.

SciFact often writes several claims from the same cited paper (for example a claim
and its negation). If those claims landed on both sides of the split, validation
would partly test memorised abstracts. So we first group claims that share any
cited document (directly or through a chain of claims), then split whole groups.
"""

import random

from vericite.data.scifact import Claim


def group_claims(claims: list[Claim]) -> list[list[Claim]]:
    """Group claims connected through shared cited documents (union-find)."""
    parent = list(range(len(claims)))

    def root(i: int) -> int:
        while parent[i] != i:
            parent[i] = parent[parent[i]]
            i = parent[i]
        return i

    first_claim_citing = {}
    for i, claim in enumerate(claims):
        for doc in claim.cited_docs:
            j = first_claim_citing.setdefault(doc.doc_id, i)
            parent[root(i)] = root(j)

    groups: dict[int, list[Claim]] = {}
    for i, claim in enumerate(claims):
        groups.setdefault(root(i), []).append(claim)
    # Sort so the result never depends on input order or dict ordering.
    return sorted(groups.values(), key=lambda group: min(c.id for c in group))


def split_train_validation(
    claims: list[Claim], validation_fraction: float, seed: int
) -> tuple[list[Claim], list[Claim]]:
    """Shuffle groups with a fixed seed, fill validation to about the target size."""
    groups = group_claims(claims)
    random.Random(seed).shuffle(groups)

    target = round(len(claims) * validation_fraction)
    train, validation = [], []
    for group in groups:
        (validation if len(validation) < target else train).extend(group)
    return sorted(train, key=lambda c: c.id), sorted(validation, key=lambda c: c.id)


def doc_ids(claims: list[Claim]) -> set[int]:
    return {doc.doc_id for claim in claims for doc in claim.cited_docs}


def check_no_leakage(train: list[Claim], validation: list[Claim]) -> None:
    shared_claims = {c.id for c in train} & {c.id for c in validation}
    shared_docs = doc_ids(train) & doc_ids(validation)
    if shared_claims or shared_docs:
        raise AssertionError(
            f"split leakage: {len(shared_claims)} shared claims, {len(shared_docs)} shared docs"
        )
