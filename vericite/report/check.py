"""Report check (Phase 11): resolved claim-reference rows -> frozen Phase 6 pipeline -> ReportCheck.

    parsed report (Phase 8-9 ReportMapping)
      -> lookup_mapping (Phase 10)        paper + abstract per reference, or a status
      -> verify_rows (this module)        VeriCitePipeline.verify(claim, abstract sentences) per row
      -> ReportCheck                      PRODUCT_SPEC §7, JSON via to_dict()

The model only sees rows whose status is still None after lookup: one claim sentence (markers
removed) and the sentences of ONE retrieved abstract. Every other row keeps its status and has
no verdict. Model logic is not re-implemented here (D-046): verdict, evidence and scores are
copied from `VerificationResult.to_dict()`.
"""

import subprocess
from dataclasses import asdict, dataclass, field, replace
from datetime import datetime, timezone
from pathlib import Path

from vericite import __version__
from vericite.lookup.resolve import Resolver, lookup_mapping
from vericite.report.schema import ReportMapping

VERIFIED = "VERIFIED"
VERIFICATION_ERROR = "VERIFICATION_ERROR"
SCORE_NOTE = ("scores are the label model's raw softmax outputs for the selected evidence; "
              "they are NOT calibrated and are NOT a probability that the claim is true")
MODELS_NOT_INSTALLED = "models are not installed or cannot be loaded; no verdicts were produced"


@dataclass(frozen=True)
class ModelStatus:
    available: bool
    detail: dict  # checkpoints, sha256, threshold, max_length when available; else the error


@dataclass(frozen=True)
class ReportCheck:
    report_filename: str
    file_type: str
    checked_at: str
    vericite_version: str
    git_commit: str | None
    models: ModelStatus
    score_note: str
    warnings: tuple
    extraction_warnings: tuple
    references: tuple
    rows: tuple
    resolutions: tuple
    model_calls: int  # distinct (claim, abstract) inputs actually sent to the pipeline

    def counts(self) -> dict:
        statuses, verdicts = {}, {}
        for row in self.rows:
            key = row.status or "UNVERIFIED"
            statuses[key] = statuses.get(key, 0) + 1
            if row.verdict:
                verdicts[row.verdict] = verdicts.get(row.verdict, 0) + 1
        return {"status": statuses, "verdict": verdicts}

    def to_dict(self) -> dict:
        return {**asdict(self), "counts": self.counts()}


# --- model loading ------------------------------------------------------------------------

def load_models(checkpoint_dir: Path, device: str):
    """(pipeline or None, ModelStatus). Uses the exact Phase 6 checkpoints; never a substitute."""
    try:  # torch/transformers missing counts as "models not installed"
        from vericite.pipeline import PipelineLoadError, VeriCitePipeline
        from vericite.pipeline_experiment import LABEL_MODEL, SELECTOR, sha256_of
    except ImportError as error:
        return None, unavailable_models(f"cannot import the model code: {error}")

    selector_dir, label_dir = checkpoint_dir / "finetuned" / SELECTOR, checkpoint_dir / "finetuned" / LABEL_MODEL
    try:
        pipeline = VeriCitePipeline.load(selector_dir, label_dir, device=device)
    except PipelineLoadError as error:
        return None, unavailable_models(str(error))
    return pipeline, ModelStatus(True, {
        "selector_checkpoint": SELECTOR, "selector_sha256": sha256_of(selector_dir / "model.safetensors"),
        "label_checkpoint": LABEL_MODEL, "label_sha256": sha256_of(label_dir / "model.safetensors"),
        "threshold": pipeline.selector.threshold, "max_evidence_sentences": 3,
        "selector_max_length": pipeline.selector.max_length,
        "label_max_length": pipeline.label_predictor.max_length, "device": device})


def unavailable_models(reason: str) -> ModelStatus:
    return ModelStatus(False, {"error": MODELS_NOT_INSTALLED, "cause": reason})


# --- inference per row --------------------------------------------------------------------

def verdict_fields(result: dict) -> dict:
    """Map VerificationResult.to_dict() onto the §7 row fields, values unchanged."""
    evidence = tuple({"sentence_id": i, "text": t, "selector_score": s}
                     for i, t, s in zip(result["evidence_sentence_ids"], result["evidence_text"], result["selector_scores"]))
    return {"status": VERIFIED, "review_reason": None, "verdict": result["label"],
            "verdict_reason": result["reason"], "evidence": evidence, "scores": result["probabilities"]}


def error_fields(reason: str) -> dict:
    return {"status": VERIFICATION_ERROR, "review_reason": reason, "verdict": None,
            "verdict_reason": None, "evidence": (), "scores": None}


def model_input(row, abstracts: dict) -> tuple[str, tuple[str, ...]] | None:
    """(claim, sentences of this row's ONE abstract), or None if the input is invalid."""
    claim = (row.claim_text_for_model or "").strip()
    sentences = abstracts.get(row.reference_number, ())
    if not claim or not sentences or any(not s.strip() for s in sentences):
        return None
    return claim, sentences


def verify_rows(mapping: ReportMapping, pipeline, progress=None) -> tuple[tuple, int]:
    """Run the pipeline on rows still awaiting verification (status None); others unchanged.

    Identical (claim, abstract sentences) inputs are verified once and the result is shared;
    the key is the full input, so different abstracts or claims are never merged.
    """
    abstracts = {r.reference_number: r.abstract_sentences for r in mapping.resolutions}
    pending = [row for row in mapping.rows if row.status is None]
    done: dict[tuple, dict] = {}
    rows = []
    for row in mapping.rows:
        if row.status is not None:
            rows.append(row)
            continue
        key = model_input(row, abstracts)
        if pipeline is None:
            fields = error_fields("model_unavailable")
        elif key is None:
            fields = error_fields("invalid_input")
        else:
            if key not in done:
                try:
                    done[key] = verdict_fields(pipeline.verify(key[0], list(key[1])).to_dict())
                except Exception as error:  # one bad pair must not stop the report
                    done[key] = error_fields(f"unexpected_error ({type(error).__name__})")
                if progress:
                    progress(len(done), len(pending))
            fields = done[key]
        rows.append(replace(row, **fields))
    return tuple(rows), len(done)


# --- orchestration --------------------------------------------------------------------------

def git_commit() -> str | None:
    try:
        result = subprocess.run(["git", "rev-parse", "--short", "HEAD"], capture_output=True, text=True,
                                timeout=5, cwd=Path(__file__).resolve().parent)
    except (OSError, subprocess.SubprocessError):
        return None
    return (result.stdout.strip() or None) if result.returncode == 0 else None


def check_mapping(mapping: ReportMapping, resolver: Resolver, pipeline, models: ModelStatus,
                  progress=None, clock=lambda: datetime.now(timezone.utc)) -> ReportCheck:
    """The single orchestrator: parsed report -> paper lookup -> verification -> ReportCheck."""
    looked_up, _ = lookup_mapping(mapping, resolver)
    rows, calls = verify_rows(looked_up, pipeline if models.available else None, progress)
    return ReportCheck(
        report_filename=mapping.report_filename, file_type=mapping.file_type,
        checked_at=clock().isoformat(timespec="seconds"), vericite_version=__version__, git_commit=git_commit(),
        models=models, score_note=SCORE_NOTE, warnings=mapping.warnings,
        extraction_warnings=mapping.extraction_warnings, references=mapping.references, rows=rows,
        resolutions=looked_up.resolutions, model_calls=calls)
