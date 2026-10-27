import json
from pathlib import Path

from vericite.labels import LABELS, NOT_ENOUGH_INFO

FIXTURE = Path(__file__).resolve().parent / "fixtures" / "sample_claims.jsonl"


def load_fixture() -> list[dict]:
    with FIXTURE.open(encoding="utf-8") as file:
        return [json.loads(line) for line in file if line.strip()]


def test_fixture_has_one_example_per_label():
    examples = load_fixture()

    assert sorted(example["label"] for example in examples) == sorted(LABELS)
    assert len({example["id"] for example in examples}) == len(examples)


def test_evidence_indices_point_into_the_abstract():
    for example in load_fixture():
        for index in example["evidence_sentences"]:
            assert 0 <= index < len(example["abstract"])


def test_only_nei_examples_have_no_gold_evidence():
    for example in load_fixture():
        has_evidence = bool(example["evidence_sentences"])
        assert has_evidence == (example["label"] != NOT_ENOUGH_INFO)
