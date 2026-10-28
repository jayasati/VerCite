"""Temperature scaling for the label predictor's scores (D-069). Pure Python; no retraining.

Temperature scaling divides the model's logits by one number T before the softmax. T > 1 makes the
scores less extreme, T < 1 more extreme; the highest label never changes, so **verdicts are unchanged**.
The Phase 6 outputs store softmax probabilities p; log(p) equals the logits up to a constant per row,
and softmax ignores that constant, so softmax(log(p) / T) is exactly temperature scaling.

Fitted only on development data (D-005, D-037): SciFact validation pairs where a claim is checked
against its **cited** paper and the selector chose evidence (Phase 6 setting A) — how the app is used.
Checked out-of-fold (5 folds grouped by claim) and on HealthVer dev pairs with selected evidence
(never used for fitting). SciFact dev and HealthVer test are not opened.

Disclosure (D-069): the pool fixed in advance was A + B (B = BM25-retrieved, mostly uncited abstracts).
It passed the rule but gave T = 10.6, squeezing every confidence into about 33-60 %. After seeing that,
the team chose pool A (T = 2.6), which also did better on HealthVer dev. Both results are written to
the metrics file; the final held-out evaluation tests the chosen T independently.

ECE (expected calibration error): sort predictions into 10 equal-width bins by their top score;
ECE = sum over bins of (bin size / n) * |accuracy in bin - mean top score in bin|. 0 is perfect.
"""

import json
import math
import random
from datetime import datetime, timezone
from pathlib import Path

from vericite.config import REPO_ROOT, Settings
from vericite.labels import LABELS

PHASE6_PREDICTIONS = Path("experiments") / "phase6_pipeline_evaluation" / "predictions.jsonl"
OUT_NAME = "calibration_label_predictor"
CONFIG_FILE = Path("configs") / "calibration.json"
BINS = 10
FOLDS = 5
SEED = 42
MIN_PROBABILITY = 1e-12  # log(0) guard for stored probabilities
BETA_RANGE = (0.02, 20.0)  # search range for 1/T


def scaled(probabilities: dict, temperature: float) -> dict:
    """softmax(log p / T), in the same label order."""
    logits = {label: math.log(max(p, MIN_PROBABILITY)) / temperature for label, p in probabilities.items()}
    top = max(logits.values())
    exps = {label: math.exp(value - top) for label, value in logits.items()}
    total = sum(exps.values())
    return {label: value / total for label, value in exps.items()}


def log_probability(probabilities: dict, label: str, temperature: float) -> float:
    """log softmax(log p / T)[label], computed in log space (log-sum-exp). Clamping the *output*
    instead made the loss flat for small T, and the search then drifted to the edge (TEST_LOG run 152)."""
    logits = {name: math.log(max(p, MIN_PROBABILITY)) / temperature for name, p in probabilities.items()}
    top = max(logits.values())
    return logits[label] - top - math.log(sum(math.exp(value - top) for value in logits.values()))


def nll(examples: list[dict], temperature: float) -> float:
    """Mean negative log-likelihood of the true label (convex in 1/T)."""
    return -sum(log_probability(e["probabilities"], e["true"], temperature) for e in examples) / len(examples)


def fit_temperature(examples: list[dict]) -> float:
    """T that minimises NLL. NLL is convex in beta = 1/T, so a golden-section search is enough."""
    low, high = BETA_RANGE
    ratio = (math.sqrt(5) - 1) / 2
    a, b = high - ratio * (high - low), low + ratio * (high - low)
    for _ in range(80):
        if nll(examples, 1 / a) < nll(examples, 1 / b):
            high, b = b, a
            a = high - ratio * (high - low)
        else:
            low, a = a, b
            b = low + ratio * (high - low)
    return 1 / ((low + high) / 2)


def reliability(examples: list[dict], temperature: float = 1.0) -> dict:
    """ECE, Brier score, accuracy, mean confidence and the per-bin table for a reliability diagram."""
    bins = [{"count": 0, "correct": 0, "confidence": 0.0} for _ in range(BINS)]
    brier = 0.0
    for e in examples:
        probs = scaled(e["probabilities"], temperature)
        label, confidence = max(probs.items(), key=lambda item: item[1])
        b = bins[min(int(confidence * BINS), BINS - 1)]
        b["count"] += 1
        b["correct"] += label == e["true"]
        b["confidence"] += confidence
        brier += sum((probs[name] - (name == e["true"])) ** 2 for name in LABELS)
    n = len(examples)
    table = [{"bin": f"{i / BINS:.1f}-{(i + 1) / BINS:.1f}", "count": b["count"],
              "accuracy": b["correct"] / b["count"] if b["count"] else None,
              "mean_confidence": b["confidence"] / b["count"] if b["count"] else None} for i, b in enumerate(bins)]
    ece = sum(row["count"] / n * abs(row["accuracy"] - row["mean_confidence"]) for row in table if row["count"])
    return {"n": n, "ece": ece, "brier": brier / n, "nll": nll(examples, temperature),
            "accuracy": sum(b["correct"] for b in bins) / n,
            "mean_confidence": sum(b["confidence"] for b in bins) / n, "bins": table}


def grouped_folds(examples: list[dict], folds: int = FOLDS, seed: int = SEED) -> list[list[int]]:
    """Indices per fold; all pairs of one claim stay in the same fold."""
    claims = sorted({e["group"] for e in examples})
    random.Random(seed).shuffle(claims)
    fold_of = {claim: i % folds for i, claim in enumerate(claims)}
    return [[i for i, e in enumerate(examples) if fold_of[e["group"]] == f] for f in range(folds)]


def cross_validated(examples: list[dict]) -> dict:
    """Out-of-fold check: each fold scaled with a T fitted on the other folds."""
    scaled_rows, temperatures = [], []
    for held_out in grouped_folds(examples):
        held = set(held_out)
        temperature = fit_temperature([e for i, e in enumerate(examples) if i not in held])
        temperatures.append(temperature)
        scaled_rows += [{**examples[i], "probabilities": scaled(examples[i]["probabilities"], temperature)} for i in held_out]
    return {"raw": reliability(examples), "calibrated": reliability(scaled_rows), "fold_temperatures": temperatures}


def load_examples(predictions_file: Path) -> dict[str, list[dict]]:
    """Phase 6 rows with selected evidence:
    "cited"            SciFact validation, claim vs its cited paper (setting A) — the fitting pool
    "cited_and_bm25"   A + B de-duplicated — the pool fixed in advance (kept for disclosure)
    "healthver_dev"    HealthVer dev pipeline rows — never used for fitting
    """
    pools, seen = {"cited": [], "cited_and_bm25": [], "healthver_dev": []}, set()
    for line in predictions_file.read_text(encoding="utf-8").splitlines():
        row = json.loads(line)
        if row["setting"].startswith(("A_scifact_validation", "B_scifact_validation")) and row.get("probabilities"):
            example = {"probabilities": row["probabilities"], "true": row["true"], "group": row["claim_id"]}
            if row["setting"].startswith("A_"):
                pools["cited"].append(example)
            key = (row["claim_id"], row["doc_id"])
            if key not in seen:
                seen.add(key)
                pools["cited_and_bm25"].append(example)
        elif row["setting"] == "C_healthver_dev" and row["pipeline"].get("probabilities"):
            pools["healthver_dev"].append({"probabilities": row["pipeline"]["probabilities"], "true": row["true"],
                                           "group": row["healthver_id"]})
    return pools


def study(pool: list[dict], healthver: list[dict]) -> dict:
    temperature = fit_temperature(pool)
    cv = cross_validated(pool)
    healthver_raw, healthver_calibrated = reliability(healthver), reliability(healthver, temperature)
    return {"n": len(pool), "temperature": temperature, "passes_rule": decide(cv, healthver_raw, healthver_calibrated),
            "scifact_validation_5fold_grouped_by_claim": cv,
            "healthver_dev_selected_evidence": {"raw": healthver_raw, "calibrated": healthver_calibrated}}


def decide(cv: dict, healthver_raw: dict, healthver_calibrated: dict) -> bool:
    """Rule fixed before the numbers were seen (D-069): show calibrated confidence only if the
    out-of-fold ECE improves and HealthVer dev ECE does not get worse."""
    return cv["calibrated"]["ece"] < cv["raw"]["ece"] and healthver_calibrated["ece"] <= healthver_raw["ece"]


def run_calibration(settings: Settings, label_sha256: str | None = None) -> dict:
    pools = load_examples(settings.reports_dir / PHASE6_PREDICTIONS)
    chosen = study(pools["cited"], pools["healthver_dev"])
    pre_registered = study(pools["cited_and_bm25"], pools["healthver_dev"])
    if label_sha256 is None:
        label_sha256 = json.loads((settings.reports_dir / PHASE6_PREDICTIONS.parent / "config.json").read_text(
            encoding="utf-8"))["checkpoints"]["label_predictor"]["model_sha256"]
    result = {
        "method": "temperature scaling of the label predictor (one T for all labels)",
        "temperature": chosen["temperature"], "use_in_app": chosen["passes_rule"], "label_sha256": label_sha256,
        "fitted_on": f"SciFact validation, claim vs its cited paper, pairs with selected evidence (Phase 6 setting A), n={chosen['n']}",
        "chosen_pool_cited": chosen,
        "pre_registered_pool_cited_and_bm25": pre_registered,
        "disclosure": "The A+B pool was fixed in advance; it passed the rule but gave T~10.6 (all confidences ~33-60%). "
                      "The team chose pool A after seeing this (D-069); Phase 13 tests it on held-out data.",
        "not_used": "official SciFact dev and HealthVer test (locked until the final evaluation, D-005/D-037)",
        "created_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
    }
    out = settings.reports_dir / "experiments" / OUT_NAME
    out.mkdir(parents=True, exist_ok=True)
    (out / "metrics.json").write_text(json.dumps(result, indent=2), encoding="utf-8")
    summary = {key: result[key] for key in ("method", "temperature", "use_in_app", "label_sha256", "fitted_on",
                                            "disclosure", "created_at")}
    cv, healthver = chosen["scifact_validation_5fold_grouped_by_claim"], chosen["healthver_dev_selected_evidence"]
    summary["ece"] = {"scifact_validation_out_of_fold": {"raw": cv["raw"]["ece"], "calibrated": cv["calibrated"]["ece"]},
                      "healthver_dev": {"raw": healthver["raw"]["ece"], "calibrated": healthver["calibrated"]["ece"]}}
    summary["accuracy"] = {"scifact_validation_cited": cv["raw"]["accuracy"], "healthver_dev": healthver["raw"]["accuracy"]}
    (REPO_ROOT / CONFIG_FILE).write_text(json.dumps(summary, indent=2) + "\n", encoding="utf-8")
    return {**summary, "output_dir": str(out), "config_file": str(CONFIG_FILE)}


def load_calibration(label_sha256: str | None, path: Path | None = None) -> dict | None:
    """The committed calibration, only if it belongs to the loaded label model and passed the rule."""
    path = path or REPO_ROOT / CONFIG_FILE
    if not label_sha256 or not path.is_file():
        return None
    data = json.loads(path.read_text(encoding="utf-8"))
    if data.get("label_sha256") != label_sha256 or not data.get("use_in_app"):
        return None
    return data
