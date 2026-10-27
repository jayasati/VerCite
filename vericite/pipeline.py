"""The VeriCite pipeline: one claim + one abstract's sentences -> verdict with evidence.

    1. score every sentence with the rationale selector (Phase 4)
    2. keep sentences scoring >= the selector's validation-tuned threshold, best 3 at most
    3. none kept -> NEI, reason "no_evidence_selected", no evidence, no label-model call
    4. otherwise the label predictor (Phase 5) reads the kept sentences in reading order

Plain Python; no framework. Deterministic: models run in eval mode with no sampling.
"""

from dataclasses import dataclass, field
from pathlib import Path

from vericite.evaluation.rationale_threshold import select_sentences
from vericite.labels import ID_TO_LABEL, NOT_ENOUGH_INFO
from vericite.models.label import LabelPredictor, best_label, label_probabilities
from vericite.models.rationale import EvidenceSelector

EVIDENCE_SELECTED = "evidence_selected"
NO_EVIDENCE_SELECTED = "no_evidence_selected"


class PipelineLoadError(RuntimeError):
    """A model checkpoint is missing or cannot be loaded."""


@dataclass(frozen=True)
class Evidence:
    sentence_id: int  # 0-based position in the abstract
    text: str
    selector_score: float


@dataclass(frozen=True)
class VerificationResult:
    label: str
    reason: str
    evidence: tuple[Evidence, ...] = field(default_factory=tuple)  # reading order
    probabilities: dict | None = None  # None when no evidence was selected

    def to_dict(self) -> dict:
        return {
            "label": self.label, "reason": self.reason, "probabilities": self.probabilities,
            "evidence_sentence_ids": [e.sentence_id for e in self.evidence],
            "evidence_text": [e.text for e in self.evidence],
            "selector_scores": [e.selector_score for e in self.evidence],
        }


def check_inputs(claim, sentences) -> None:
    if not isinstance(claim, str) or not claim.strip():
        raise ValueError("claim must be a non-empty string")
    if not isinstance(sentences, (list, tuple)) or not sentences:
        raise ValueError("sentences must be a non-empty list of strings")
    for index, sentence in enumerate(sentences):
        if not isinstance(sentence, str) or not sentence.strip():
            raise ValueError(f"sentence {index} must be a non-empty string")


class VeriCitePipeline:
    def __init__(self, selector: EvidenceSelector, label_predictor: LabelPredictor):
        self.selector = selector
        self.label_predictor = label_predictor

    @classmethod
    def load(cls, selector_dir: Path, label_dir: Path, device="cpu") -> "VeriCitePipeline":
        # Any failure (missing files, corrupted weights, bad metadata, device problems) is
        # reported as PipelineLoadError naming the model; the original error is chained.
        try:
            selector = EvidenceSelector.load(selector_dir, device=device)
        except Exception as error:
            raise PipelineLoadError(f"cannot load rationale selector from {selector_dir}: {error}") from error
        try:
            label_predictor = LabelPredictor.load(label_dir, device=device)
        except Exception as error:
            raise PipelineLoadError(f"cannot load label predictor from {label_dir}: {error}") from error
        return cls(selector, label_predictor)

    def verify(self, claim: str, sentences: list[str]) -> VerificationResult:
        check_inputs(claim, sentences)
        scores = self.selector.scores(claim, list(sentences))
        chosen = sorted(select_sentences(list(enumerate(scores)), self.selector.threshold))
        if not chosen:
            return VerificationResult(label=NOT_ENOUGH_INFO, reason=NO_EVIDENCE_SELECTED)
        evidence = tuple(Evidence(i, sentences[i], scores[i]) for i in chosen)
        row = label_probabilities(self.label_predictor.model, self.label_predictor.tokenizer, [claim],
                                  [" ".join(e.text for e in evidence)], self.label_predictor.max_length,
                                  self.label_predictor.batch_size, self.label_predictor.device)[0]
        # LabelPredictor checked on load that the model's outputs follow ID_TO_LABEL.
        return VerificationResult(label=best_label(row), reason=EVIDENCE_SELECTED, evidence=evidence,
                                  probabilities={ID_TO_LABEL[i]: p for i, p in enumerate(row)})
