"""Evaluate the combined system — VeriCite's model, then the OpenAI second check — on development data (D-075).

    python -m vericite evaluate-ai-check [--healthver-sample 500]

Data (development only; SciFact dev and HealthVer test stay locked, D-005/D-037):
- SciFact validation: every claim with every **cited** abstract (Phase 6 setting A; 187 pairs) — as in the app.
- HealthVer dev: a fixed random sample (seed 42) of claim + evidence-snippet pairs, the snippet split into sentences.

For every pair: the Phase 5 model through the Phase 6 pipeline (as in the app), the calibrated confidence and the
consistency warning, then the OpenAI judge on the same claim and sentences. The replacement rule is the app's own
`judge.decide`. Reported for: the model alone, model + AI on all pairs ("all", the app default), model + AI on doubtful
pairs only ("doubtful"), and the AI alone (falling back to the model when it failed) — label accuracy and macro-F1 per
claim–abstract pair, plus how many verdicts the AI fixed and broke.

Every AI answer is saved in answers.jsonl as soon as it arrives, so an interrupted run resumes without paying twice.
"""

import hashlib
import json
import random
from pathlib import Path
from types import SimpleNamespace

import torch

from vericite.calibration import load_calibration, scaled
from vericite.config import Settings
from vericite.consistency import NONSIGNIFICANT, consistency_warning
from vericite.data.healthver import load_healthver
from vericite.data.scifact import load_corpus
from vericite.evaluation.classification import label_metrics
from vericite.judge import FOUND, decide, default_judge, is_doubtful
from vericite.labels import LABELS, NOT_ENOUGH_INFO
from vericite.pipeline import VeriCitePipeline
from vericite.pipeline_experiment import LABEL_MODEL, SELECTOR, gold_label, sha256_of
from vericite.text import split_sentences

OUT_NAME = "ai_second_check_development"
HEALTHVER_SAMPLE = 500
SEED = 42


def read_jsonl(path: Path) -> list[dict]:
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]


def items(settings: Settings, healthver_sample: int) -> list[dict]:
    """(dataset, id, claim, sentences, true label) for every development pair evaluated."""
    scifact = settings.data_dir / "raw" / "scifact" / "data"
    corpus = load_corpus(scifact / "corpus.jsonl")
    validation_ids = json.loads((settings.data_dir / "processed" / "scifact" / "split.json").read_text(encoding="utf-8"))[
        "validation_claim_ids"]
    rows = {row["id"]: row for row in read_jsonl(scifact / "claims_train.jsonl")}
    out = [{"dataset": "scifact_validation", "id": f"{claim_id}-{doc_id}", "claim": rows[claim_id]["claim"],
            "sentences": list(corpus[doc_id].sentences), "true": gold_label(rows[claim_id], doc_id)}
           for claim_id in validation_ids for doc_id in rows[claim_id]["cited_doc_ids"]]
    pairs = load_healthver(settings.data_dir / "raw" / "healthver" / "healthver_dev.csv")
    for pair in sorted(random.Random(SEED).sample(pairs, min(healthver_sample, len(pairs))), key=lambda p: p.id):
        out.append({"dataset": "healthver_dev_sample", "id": pair.id, "claim": pair.claim,
                    "sentences": split_sentences(pair.evidence), "true": pair.label})
    return out


def answer_key(claim: str, sentences: list[str]) -> str:
    return hashlib.sha256(json.dumps([claim, sentences]).encode("utf-8")).hexdigest()


def load_answers(path: Path) -> dict:
    return {row["key"]: row for row in read_jsonl(path)} if path.is_file() else {}


def run_model(pipeline, item: dict, temperature: float | None) -> dict:
    result = pipeline.verify(item["claim"], item["sentences"])
    evidence = [e.text for e in result.evidence]
    calibrated = scaled(result.probabilities, temperature) if result.probabilities and temperature else None
    row = SimpleNamespace(status="VERIFIED", verdict=result.label, calibrated_scores=calibrated,
                          consistency_warning=consistency_warning(item["claim"], result.label, evidence))
    return {"model": result.label, "reason": result.reason, "doubtful": is_doubtful(row),
            "warning": row.consistency_warning, "nonsignificant_evidence": bool(NONSIGNIFICANT.search(" ".join(evidence)))}


def outcome_counts(true, model, combined) -> dict:
    changed = [(t, m, c) for t, m, c in zip(true, model, combined) if m != c]
    return {"changed": len(changed), "fixed": sum(m != t and c == t for t, m, c in changed),
            "broke": sum(m == t and c != t for t, m, c in changed),
            "changed_wrong_to_wrong": sum(m != t and c != t for t, m, c in changed)}


def summarize(results: list[dict]) -> dict:
    true = [r["true"] for r in results]
    model = [r["model"] for r in results]
    ai_alone = [r["ai_label"] or r["model"] for r in results]
    all_scope = [r["final_all"] for r in results]
    doubtful_scope = [r["final_doubtful"] for r in results]
    answered = [r for r in results if r["ai_label"]]
    disagree = [r for r in answered if r["ai_label"] != r["model"]]
    blocked = [r for r in disagree if not r["quotes_found"]]

    def metrics(pred):
        m = label_metrics(true, pred, LABELS, NOT_ENOUGH_INFO)
        return {"accuracy": m["accuracy"], "macro_f1": m["macro_f1"],
                "f1": {label: m["per_class"][label]["f1"] for label in LABELS}, "confusion_matrix": m["confusion_matrix"]}

    return {
        "pairs": len(results), "true_label_counts": {label: true.count(label) for label in LABELS},
        "model_alone": metrics(model), "model_plus_ai_all": metrics(all_scope),
        "model_plus_ai_doubtful": metrics(doubtful_scope), "ai_alone": metrics(ai_alone),
        "changes_all": outcome_counts(true, model, all_scope), "changes_doubtful": outcome_counts(true, model, doubtful_scope),
        "ai_answered": len(answered), "ai_failed": len(results) - len(answered),
        "ai_disagreed": len(disagree), "ai_quotes_found_when_answering": sum(r["quotes_found"] for r in answered),
        "blocked_by_quote_check": len(blocked),
        "blocked_where_ai_was_right": sum(r["ai_label"] == r["true"] for r in blocked),
        "blocked_where_model_was_right": sum(r["model"] == r["true"] for r in blocked),
        "doubtful_pairs": sum(r["doubtful"] for r in results),
        "with_nonsignificant_evidence": {
            "pairs": sum(r["nonsignificant_evidence"] for r in results),
            "model_correct": sum(r["nonsignificant_evidence"] and r["model"] == r["true"] for r in results),
            "combined_all_correct": sum(r["nonsignificant_evidence"] and r["final_all"] == r["true"] for r in results)},
    }


def run_ai_check_evaluation(settings: Settings, healthver_sample: int = HEALTHVER_SAMPLE, progress=print) -> dict:
    judge = default_judge()
    if judge is None:
        raise SystemExit("OPENAI_API_KEY is not set in .env (or is blank in the environment)")
    out = settings.reports_dir / "experiments" / OUT_NAME
    out.mkdir(parents=True, exist_ok=True)
    answers_path = out / "answers.jsonl"
    answers = load_answers(answers_path)

    device = "cuda" if torch.cuda.is_available() else "cpu"
    finetuned = settings.checkpoint_dir / "finetuned"
    pipeline = VeriCitePipeline.load(finetuned / SELECTOR, finetuned / LABEL_MODEL, device=device)
    label_sha = sha256_of(finetuned / LABEL_MODEL / "model.safetensors")
    calibration = load_calibration(label_sha)
    temperature = calibration["temperature"] if calibration else None

    results = []
    all_items = items(settings, healthver_sample)
    for number, item in enumerate(all_items, start=1):
        model = run_model(pipeline, item, temperature)
        key = answer_key(item["claim"], item["sentences"])
        if key not in answers:
            response = judge.judge(item["claim"], item["sentences"])
            answers[key] = {"key": key, "outcome": "answered" if response.outcome == FOUND else response.reason,
                            "detail": response.detail, "answer": response.data if response.outcome == FOUND else None}
            with answers_path.open("a", encoding="utf-8") as file:
                file.write(json.dumps(answers[key]) + "\n")
        answer = answers[key]["answer"]
        final_all, _, found = decide(model["model"], answer, item["sentences"])
        final_doubtful = final_all if model["doubtful"] else model["model"]
        results.append({"dataset": item["dataset"], "id": item["id"], "true": item["true"], **model,
                        "ai_label": answer["label"] if answer else None, "ai_outcome": answers[key]["outcome"],
                        "quotes_found": found, "final_all": final_all, "final_doubtful": final_doubtful})
        if number % 25 == 0 or number == len(all_items):
            progress(f"{number}/{len(all_items)} pairs")

    with (out / "predictions.jsonl").open("w", encoding="utf-8") as file:
        for row in results:
            file.write(json.dumps(row) + "\n")
    metrics = {dataset: summarize([r for r in results if r["dataset"] == dataset])
               for dataset in ("scifact_validation", "healthver_dev_sample")}
    metrics["setup"] = {"judge_model": judge.model, "label_model": LABEL_MODEL, "label_sha256": label_sha,
                        "temperature": temperature, "healthver_sample": healthver_sample, "seed": SEED,
                        "device": device, "rule": "judge.decide (D-073); scope all = every pair; doubtful = judge.is_doubtful",
                        "not_used": "SciFact dev and HealthVer test (locked, D-005/D-037)"}
    (out / "metrics.json").write_text(json.dumps(metrics, indent=2) + "\n", encoding="utf-8")
    short = {dataset: {name: {"accuracy": round(m[name]["accuracy"], 3), "macro_f1": round(m[name]["macro_f1"], 3)}
                       for name in ("model_alone", "model_plus_ai_all", "model_plus_ai_doubtful", "ai_alone")}
             | {"changes_all": m["changes_all"], "blocked_by_quote_check": m["blocked_by_quote_check"],
                "ai_failed": m["ai_failed"]}
             for dataset, m in metrics.items() if dataset != "setup"}
    return {**short, "output_dir": str(out)}
