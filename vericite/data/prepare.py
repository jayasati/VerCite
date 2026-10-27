"""`python -m vericite prepare`: validate raw data, split, build examples, print counts.

Reads from <data_dir>/raw, writes to <data_dir>/processed/scifact. The official
SciFact dev split (our final held-out set) is only integrity-checked and counted
here: no examples are built from it and no label counts are printed for it.
"""

import json
from collections import Counter
from pathlib import Path

from vericite.config import Settings
from vericite.data.examples import evidence_size_weights, label_examples, rationale_examples
from vericite.data.healthver import load_healthver
from vericite.data.scifact import load_claims, load_corpus, read_jsonl
from vericite.data.split import check_no_leakage, split_train_validation
from vericite.labels import NOT_ENOUGH_INFO

VALIDATION_FRACTION = 0.2


def write_jsonl(path: Path, rows: list[dict]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="\n") as file:
        for row in rows:
            file.write(json.dumps(row, ensure_ascii=False) + "\n")


def label_counts(claims) -> Counter:
    return Counter(doc.label for claim in claims for doc in claim.cited_docs)


def prepare(settings: Settings) -> dict:
    raw = settings.data_dir / "raw"
    scifact = raw / "scifact" / "data"
    out = settings.data_dir / "processed" / "scifact"

    corpus = load_corpus(scifact / "corpus.jsonl")
    official_train = load_claims(scifact / "claims_train.jsonl", corpus)
    held_out_dev = load_claims(scifact / "claims_dev.jsonl", corpus)  # integrity check only
    test_rows = read_jsonl(scifact / "claims_test.jsonl")

    train, validation = split_train_validation(official_train, VALIDATION_FRACTION, settings.seed)
    check_no_leakage(train, validation)

    stats = {
        "corpus_abstracts": len(corpus),
        "official_train_claims": len(official_train),
        "held_out_dev_claims": len(held_out_dev),
        "test_claims_unlabelled": len(test_rows),
        "test_rows_with_labels": sum(1 for row in test_rows if "evidence" in row),
        "seed": settings.seed,
        "validation_fraction": VALIDATION_FRACTION,
    }
    # NEI evidence lengths copy the gold lengths of OUR train split only (D-015),
    # so validation data never shapes how training examples are built.
    nei_size_weights = evidence_size_weights(train)
    stats["nei_size_weights_from_train"] = nei_size_weights
    for name, claims, seed_offset in (("train", train, 0), ("validation", validation, 1)):
        rationale = rationale_examples(claims, corpus)
        labels = label_examples(claims, corpus, settings.seed + seed_offset, nei_size_weights)
        if any(not example["evidence_indices"] for example in labels):
            raise AssertionError(f"{name}: a label example has empty evidence")
        write_jsonl(out / f"{name}_rationale.jsonl", rationale)
        write_jsonl(out / f"{name}_label.jsonl", labels)
        stats[name] = {
            "claims": len(claims),
            "cited_docs": sum(len(c.cited_docs) for c in claims),
            "claim_doc_labels": dict(label_counts(claims)),
            "rationale_examples": len(rationale),
            "rationale_positive": sum(e["is_evidence"] for e in rationale),
            "label_examples": dict(Counter(e["label"] for e in labels)),
            "empty_evidence_label_examples": sum(1 for e in labels if not e["evidence_indices"]),
            "evidence_sizes_by_label": {
                label: dict(sorted(Counter(len(e["evidence_indices"]) for e in labels if e["label"] == label).items()))
                for label in sorted({e["label"] for e in labels})
            },
        }

    split_record = {
        "seed": settings.seed,
        "validation_fraction": VALIDATION_FRACTION,
        "train_claim_ids": [c.id for c in train],
        "validation_claim_ids": [c.id for c in validation],
    }
    (out / "split.json").write_text(json.dumps(split_record, indent=1) + "\n", encoding="utf-8")

    healthver_dir = raw / "healthver"
    stats["healthver"] = {}
    for split in ("train", "dev", "test"):
        pairs = load_healthver(healthver_dir / f"healthver_{split}.csv")
        stats["healthver"][split] = {"pairs": len(pairs), "labels": dict(Counter(p.label for p in pairs))}

    (out / "stats.json").write_text(json.dumps(stats, indent=2) + "\n", encoding="utf-8")
    return stats


HARD_NEI_FILE = "train_label_hard_nei.jsonl"


def build_hard_nei(settings: Settings) -> dict:
    """Write train_label_hard_nei.jsonl: our TRAIN split only, NEI evidence = the claim's most
    similar abstract sentences (D-035). Validation files and the original train file are not touched."""
    scifact = settings.data_dir / "raw" / "scifact" / "data"
    out = settings.data_dir / "processed" / "scifact"
    corpus = load_corpus(scifact / "corpus.jsonl")
    train_ids = set(json.loads((out / "split.json").read_text(encoding="utf-8"))["train_claim_ids"])
    train = [c for c in load_claims(scifact / "claims_train.jsonl", corpus) if c.id in train_ids]

    examples = label_examples(train, corpus, settings.seed, evidence_size_weights(train), nei_strategy="hard")
    if any(not example["evidence_indices"] for example in examples):
        raise AssertionError("a hard-NEI example has empty evidence")
    write_jsonl(out / HARD_NEI_FILE, examples)

    random_nei = {(e["claim_id"], e["doc_id"]): e["evidence_indices"]
                  for e in read_jsonl(out / "train_label.jsonl") if e["label"] == NOT_ENOUGH_INFO}
    hard_nei = [e for e in examples if e["label"] == NOT_ENOUGH_INFO]
    return {
        "file": str(out / HARD_NEI_FILE), "claims": len(train), "examples": len(examples),
        "labels": dict(Counter(e["label"] for e in examples)),
        "nei_sizes": dict(sorted(Counter(len(e["evidence_indices"]) for e in hard_nei).items())),
        "nei_same_sentences_as_random_version": sum(random_nei[(e["claim_id"], e["doc_id"])] == e["evidence_indices"] for e in hard_nei),
        "empty_evidence": 0,
    }
