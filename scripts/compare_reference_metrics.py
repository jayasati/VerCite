"""Run the official SciFact evaluators and our port on the toy fixtures; compare outputs.

The reference code is not part of this repository. To reproduce:

    git clone https://github.com/allenai/scifact            # commit 68b98a5 used
    git clone https://github.com/allenai/scifact-evaluator  # commit 66feffc used
    py -3.11 -m venv <refenv>; <refenv>/Scripts/python -m pip install jsonlines pandas "scikit-learn==1.5.2"
    (SciFact pins scikit-learn 0.22.2, which has no Python 3.11 wheels; 1.5.2 is used
    because label_prediction.py calls `.round()` on f1_score's result, which newer
    versions return as a plain float.)
    python scripts/compare_reference_metrics.py --scifact <path> --evaluator <path> --reference-python <refenv python>

Only the toy fixtures in tests/fixtures/eval_toy are used, never real SciFact data.
Exit code 0 means every compared number matched.
"""

import argparse
import ast
import json
import re
import subprocess
import sys
import tempfile
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO_ROOT))

from vericite.evaluation.classification import OFFICIAL_LABEL_ORDER, label_metrics  # noqa: E402
from vericite.evaluation.scifact_metrics import (  # noqa: E402
    label_pairs,
    pipeline_metrics,
    rationale_selection_metrics,
    retrieval_hits,
)

TOY = REPO_ROOT / "tests" / "fixtures" / "eval_toy"
TOLERANCE = 1e-9


def load(name: str) -> list[dict]:
    return [json.loads(line) for line in (TOY / name).read_text(encoding="utf-8").splitlines() if line]


def run(python: str, script: Path, *args: str) -> str:
    command = [python, str(script), *args]
    print("$ " + " ".join(command))
    result = subprocess.run(command, capture_output=True, text=True, cwd=script.parent)
    print(result.stdout.rstrip())
    if result.returncode != 0:
        raise SystemExit(f"reference script failed:\n{result.stderr}")
    return result.stdout


def compare(rows: list[tuple[str, float, float]], tolerance: float) -> bool:
    all_match = True
    for name, reference, ours in rows:
        match = abs(reference - ours) <= tolerance
        all_match &= match
        print(f"  {'OK ' if match else 'BAD'} {name:<40} reference={reference!r:<22} ours={ours!r}")
    return all_match


def numbers_after(label: str, text: str) -> list[float]:
    line = next(line for line in text.splitlines() if line.startswith(label))
    return [float(x) for x in re.findall(r"\d+\.\d+|\d+", line[len(label):])]


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--scifact", type=Path, required=True)
    parser.add_argument("--evaluator", type=Path, required=True)
    parser.add_argument("--reference-python", required=True)
    args = parser.parse_args()
    python = args.reference_python
    gold, corpus = str(TOY / "gold.jsonl"), str(TOY / "corpus.jsonl")
    ok = True

    print("\n== 1. Pipeline metrics (scifact-evaluator/evaluator/eval.py)")
    with tempfile.TemporaryDirectory() as tmp:
        out = Path(tmp) / "metrics.json"
        run(python, args.evaluator / "evaluator" / "eval.py", "--labels_file", gold,
            "--preds_file", str(TOY / "pipeline_preds.jsonl"), "--metrics_output_file", str(out), "--verbose")
        reference = json.loads(out.read_text())
    ours = pipeline_metrics(load("gold.jsonl"), load("pipeline_preds.jsonl"))
    if set(reference) != set(ours):
        print(f"  BAD metric names differ: {sorted(set(reference) ^ set(ours))}")
        ok = False
    ok &= compare([(k, reference[k], ours[k]) for k in sorted(reference)], TOLERANCE)

    print("\n== 2. Rationale selection (scifact/verisci/evaluate/rationale_selection.py)")
    text = run(python, args.scifact / "verisci" / "evaluate" / "rationale_selection.py", "--corpus", corpus,
               "--dataset", gold, "--rationale-selection", str(TOY / "rationale_preds.jsonl"))
    reference = ast.literal_eval(text.strip().splitlines()[-1])
    ours = rationale_selection_metrics(load("gold.jsonl"), load("rationale_preds.jsonl"))
    ok &= compare([(k, reference[k], ours[f"rationale_selection_{k}"]) for k in ("precision", "recall", "f1")], TOLERANCE)

    print("\n== 3. Label prediction (scifact/verisci/evaluate/label_prediction.py; prints 4 decimals)")
    text = run(python, args.scifact / "verisci" / "evaluate" / "label_prediction.py", "--corpus", corpus,
               "--dataset", gold, "--label-prediction", str(TOY / "label_preds.jsonl"))
    ours = label_metrics(*label_pairs(load("gold.jsonl"), load("label_preds.jsonl")), OFFICIAL_LABEL_ORDER, "NOT_ENOUGH_INFO")
    rows = [
        ("accuracy", numbers_after("Accuracy", text)[0], round(ours["accuracy"], 4)),
        ("macro_f1", numbers_after("Macro F1:", text)[0], round(ours["macro_f1"], 4)),
        ("macro_f1_without_nei", numbers_after("Macro F1 w/o NEI:", text)[0], round(ours["macro_f1_without_nei"], 4)),
    ]
    for metric, label in (("f1", "F1:"), ("precision", "Precision:"), ("recall", "Recall:")):
        for value, cls in zip(numbers_after(label, text), OFFICIAL_LABEL_ORDER):
            rows.append((f"{metric}[{cls}]", value, round(ours["per_class"][cls][metric], 4)))
    ok &= compare(rows, 1e-4)
    matrix_lines = text.split("Confusion Matrix:")[1].strip().splitlines()
    reference_matrix = [[int(x) for x in re.findall(r"\d+", line)] for line in matrix_lines]
    matrix_match = reference_matrix == ours["confusion_matrix"]
    ok &= matrix_match
    print(f"  {'OK ' if matrix_match else 'BAD'} confusion_matrix reference={reference_matrix} ours={ours['confusion_matrix']}")

    print("\n== 4. Abstract retrieval (scifact/verisci/evaluate/abstract_retrieval.py; prints 4 decimals)")
    text = run(python, args.scifact / "verisci" / "evaluate" / "abstract_retrieval.py", "--dataset", gold,
               "--abstract-retrieval", str(TOY / "retrieval_preds.jsonl"))
    ours = retrieval_hits(load("gold.jsonl"), load("retrieval_preds.jsonl"))
    ok &= compare([
        ("hit_one", numbers_after("Hit one:", text)[0], round(ours["hit_one"], 4)),
        ("hit_all", numbers_after("Hit all:", text)[0], round(ours["hit_all"], 4)),
    ], 1e-4)

    print("\nALL MATCH" if ok else "\nMISMATCH FOUND")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
