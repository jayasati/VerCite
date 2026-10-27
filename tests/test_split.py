import pytest

from vericite.data.scifact import Claim, CitedDoc
from vericite.data.split import check_no_leakage, group_claims, split_train_validation
from vericite.labels import NOT_ENOUGH_INFO


def make_claim(claim_id: int, *doc_ids: int) -> Claim:
    return Claim(claim_id, f"claim {claim_id}", tuple(CitedDoc(d, NOT_ENOUGH_INFO, ()) for d in doc_ids))


def many_claims() -> list[Claim]:
    # 60 claims; every third pair shares a doc, and claims 0-2 are chained through docs.
    claims = [make_claim(i, 1000 + i) for i in range(60)]
    claims += [make_claim(100 + i, 1000 + i) for i in range(0, 60, 3)]
    claims += [make_claim(200, 1000, 1001), make_claim(201, 1001, 1002)]
    return claims


def test_claims_sharing_docs_are_grouped_including_chains():
    groups = group_claims(many_claims())
    group_of = {claim.id: tuple(sorted(c.id for c in group)) for group in groups for claim in group}

    assert group_of[0] == group_of[100] == group_of[200] == group_of[1] == group_of[201] == group_of[2]
    assert group_of[4] == (4,)


def test_split_is_deterministic_for_a_seed():
    first = split_train_validation(many_claims(), 0.2, seed=42)
    second = split_train_validation(list(reversed(many_claims())), 0.2, seed=42)

    assert [c.id for c in first[1]] == [c.id for c in second[1]]


def test_different_seeds_give_different_splits():
    a = split_train_validation(many_claims(), 0.2, seed=1)[1]
    b = split_train_validation(many_claims(), 0.2, seed=2)[1]

    assert [c.id for c in a] != [c.id for c in b]


def test_split_has_no_shared_claims_or_docs_and_keeps_everything():
    claims = many_claims()
    train, validation = split_train_validation(claims, 0.2, seed=42)

    check_no_leakage(train, validation)
    assert len(train) + len(validation) == len(claims)
    assert abs(len(validation) - round(0.2 * len(claims))) <= 6  # whole groups only


def test_leakage_check_detects_a_shared_doc():
    with pytest.raises(AssertionError, match="leakage"):
        check_no_leakage([make_claim(1, 50)], [make_claim(2, 50)])
