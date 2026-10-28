"""Temperature scaling and calibration metrics (D-069): synthetic numbers only, no model, no data files."""

import json
import math
import random

import pytest

from vericite.calibration import (cross_validated, decide, fit_temperature, grouped_folds, load_calibration,
                                  reliability, scaled)

LABELS = ("SUPPORTS", "NEI", "CONTRADICTS")


def example(p_true: float, true: str = "SUPPORTS", predicted: str = "SUPPORTS", group: int = 0) -> dict:
    """A row whose top label `predicted` has probability p_true; the rest is split evenly."""
    rest = [label for label in LABELS if label != predicted]
    probabilities = {predicted: p_true, rest[0]: (1 - p_true) / 2, rest[1]: (1 - p_true) / 2}
    return {"probabilities": probabilities, "true": true, "group": group}


def test_temperature_one_changes_nothing_and_verdicts_never_change():
    probabilities = {"SUPPORTS": 0.7, "NEI": 0.2, "CONTRADICTS": 0.1}
    assert scaled(probabilities, 1.0) == pytest.approx(probabilities)
    for temperature in (0.3, 2.0, 7.0):
        new = scaled(probabilities, temperature)
        assert max(new, key=new.get) == "SUPPORTS" and sum(new.values()) == pytest.approx(1.0)
    assert scaled(probabilities, 3.0)["SUPPORTS"] < 0.7 < scaled(probabilities, 0.5)["SUPPORTS"]


def test_fit_recovers_overconfidence():
    # always 99% sure but right only 70% of the time -> T > 1 (softer scores) and lower NLL/ECE
    rng = random.Random(0)
    rows = [example(0.99, true="SUPPORTS" if rng.random() < 0.7 else "NEI", group=i) for i in range(400)]
    temperature = fit_temperature(rows)
    assert temperature > 1.5
    assert reliability(rows, temperature)["ece"] < reliability(rows)["ece"]
    assert reliability(rows, temperature)["nll"] < reliability(rows)["nll"]


def test_well_calibrated_scores_keep_temperature_near_one():
    rng = random.Random(1)
    rows = []
    for i in range(3000):
        p = rng.uniform(0.4, 0.95)
        rows.append(example(p, true="SUPPORTS" if rng.random() < p else rng.choice(["NEI", "CONTRADICTS"]), group=i))
    assert fit_temperature(rows) == pytest.approx(1.0, abs=0.15)


def test_ece_by_hand():
    # two rows in the 0.9-1.0 bin (confidence 0.95, one right) and one in 0.6-0.7 (0.65, right)
    rows = [example(0.95), example(0.95, true="NEI"), example(0.65)]
    result = reliability(rows)
    assert result["ece"] == pytest.approx(2 / 3 * abs(0.5 - 0.95) + 1 / 3 * abs(1.0 - 0.65))
    assert result["accuracy"] == pytest.approx(2 / 3)
    nine = next(b for b in result["bins"] if b["bin"] == "0.9-1.0")
    assert (nine["count"], nine["accuracy"]) == (2, 0.5)


def test_folds_keep_each_claim_together():
    rows = [example(0.8, group=g) for g in range(30) for _ in range(3)]
    folds = grouped_folds(rows)
    assert sorted(i for fold in folds for i in fold) == list(range(len(rows)))
    for fold in folds:
        groups = {rows[i]["group"] for i in fold}
        assert all(rows[i]["group"] in groups for i in fold)
        others = {rows[i]["group"] for f in folds if f is not fold for i in f}
        assert not groups & others


def test_cross_validation_reports_out_of_fold_numbers():
    rng = random.Random(2)
    rows = [example(0.99, true="SUPPORTS" if rng.random() < 0.6 else "NEI", group=i // 2) for i in range(300)]
    result = cross_validated(rows)
    assert len(result["fold_temperatures"]) == 5 and result["calibrated"]["n"] == result["raw"]["n"] == 300
    assert result["calibrated"]["ece"] < result["raw"]["ece"]


def test_decision_rule():
    better, worse = {"ece": 0.05}, {"ece": 0.10}
    assert decide({"raw": worse, "calibrated": better}, worse, better) is True
    assert decide({"raw": worse, "calibrated": better}, better, worse) is False  # HealthVer got worse
    assert decide({"raw": better, "calibrated": worse}, worse, better) is False  # cross-validation got worse


def test_calibration_is_used_only_for_the_same_model_and_only_if_approved(tmp_path):
    path = tmp_path / "calibration.json"
    path.write_text(json.dumps({"temperature": 1.7, "label_sha256": "abc", "use_in_app": True}), encoding="utf-8")
    assert load_calibration("abc", path)["temperature"] == 1.7
    assert load_calibration("other", path) is None
    assert load_calibration(None, path) is None
    path.write_text(json.dumps({"temperature": 1.7, "label_sha256": "abc", "use_in_app": False}), encoding="utf-8")
    assert load_calibration("abc", path) is None
    assert load_calibration("abc", tmp_path / "missing.json") is None
