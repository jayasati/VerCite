"""Load HealthVer (https://github.com/sarrouti/HealthVer) for cross-domain evaluation.

Real file format (inspected 2026-10-27): CSV with columns
id, evidence, claim, label, topic_ip, question. Labels: Supports, Refutes, Neutral.
"evidence" is a text snippet; there are no sentence-level rationale annotations,
so HealthVer can test the label predictor but not the rationale selector.
It is never used for training (D-011).
"""

import csv
from dataclasses import dataclass
from pathlib import Path

from vericite.data.scifact import DataError
from vericite.labels import CONTRADICTS, NOT_ENOUGH_INFO, SUPPORTS

HEALTHVER_LABELS = {"Supports": SUPPORTS, "Refutes": CONTRADICTS, "Neutral": NOT_ENOUGH_INFO}
REQUIRED_COLUMNS = {"id", "evidence", "claim", "label"}


@dataclass(frozen=True)
class HealthVerPair:
    id: str
    claim: str
    evidence: str
    label: str  # mapped to SUPPORTS, CONTRADICTS or NEI


def map_label(raw_label: str) -> str:
    if raw_label not in HEALTHVER_LABELS:
        raise DataError(f"unknown HealthVer label {raw_label!r}")
    return HEALTHVER_LABELS[raw_label]


def load_healthver(path: Path) -> list[HealthVerPair]:
    with Path(path).open(encoding="utf-8", newline="") as file:
        reader = csv.DictReader(file)
        missing = REQUIRED_COLUMNS - set(reader.fieldnames or [])
        if missing:
            raise DataError(f"{path}: missing columns {sorted(missing)}")
        pairs = []
        for row in reader:
            if not row["evidence"].strip() or not row["claim"].strip():
                raise DataError(f"HealthVer row {row['id']}: empty claim or evidence")
            pairs.append(HealthVerPair(row["id"], row["claim"], row["evidence"], map_label(row["label"])))
    if len({pair.id for pair in pairs}) != len(pairs):
        raise DataError(f"{path}: duplicate ids")
    return pairs
