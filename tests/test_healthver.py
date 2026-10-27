from pathlib import Path

import pytest

from vericite.data.healthver import load_healthver, map_label
from vericite.data.scifact import DataError
from vericite.labels import CONTRADICTS, NOT_ENOUGH_INFO, SUPPORTS

FIXTURE = Path(__file__).resolve().parent / "fixtures" / "healthver_sample.csv"


def test_labels_map_to_project_labels():
    assert map_label("Supports") == SUPPORTS
    assert map_label("Refutes") == CONTRADICTS
    assert map_label("Neutral") == NOT_ENOUGH_INFO


def test_unknown_label_is_rejected():
    with pytest.raises(DataError):
        map_label("supports")  # case matters: the real files use "Supports"


def test_fixture_loads():
    pairs = load_healthver(FIXTURE)

    assert [p.label for p in pairs] == [SUPPORTS, CONTRADICTS, NOT_ENOUGH_INFO]
    assert pairs[0].claim == "Drug X lowers blood pressure."


def test_missing_column_is_rejected(tmp_path):
    path = tmp_path / "bad.csv"
    path.write_text("id,claim,label\n1,c,Supports\n", encoding="utf-8")

    with pytest.raises(DataError, match="missing columns"):
        load_healthver(path)
