"""Phase 9 output: references, claim-reference rows and warnings (PRODUCT_SPEC §7, subset).

Fields filled by later phases (paper, abstract, verdict, scores) are present but empty, so
the shape stays stable: `retrieval_status` is "not_attempted" until paper lookup runs.

`status` at this stage:
  None            mapped to exactly one numbered reference; waiting for paper lookup
  "NEEDS_REVIEW"  could not be mapped safely (see `review_reason`)
  "UNCITED"       a sentence with no citation; listed, never fact-checked
After paper lookup (Phase 10) a mapped row may also become "CITATION_NOT_FOUND",
"ABSTRACT_UNAVAILABLE" or "NEEDS_REVIEW"; None then means "paper and abstract found, ready
for verification".
"""

from dataclasses import asdict, dataclass, field

NEEDS_REVIEW = "NEEDS_REVIEW"
UNCITED = "UNCITED"


@dataclass(frozen=True)
class Location:
    paragraph: int  # Block.index from Phase 8
    sentence: int  # sentence number inside that block, from 0
    char_start: int  # offsets in the block's normalized_text
    char_end: int
    page: int | None = None  # no supported format has pages (D-049)


@dataclass(frozen=True)
class ReferenceEntry:
    number: int
    raw_text: str  # exactly as written (continuation lines joined with "\n")
    doi: str | None  # as written, e.g. "10.1234/FAKE.0004"
    doi_normalized: str | None  # lower case, for lookup
    title: str | None  # only when reliably detected, else None
    title_source: str | None  # "quoted" | "italic" | "after_year" | None
    block: int  # Block.index where the entry starts
    line: int  # line number inside that block


@dataclass(frozen=True)
class Warning:
    code: str
    detail: str


@dataclass(frozen=True)
class ClaimCitationResult:
    row_id: str
    location: Location
    claim_sentence: str  # the sentence as written, markers kept
    claim_text_for_model: str | None  # markers removed; None for UNCITED
    citation_marker: str | None  # exactly as written, e.g. "[1-3]"
    reference_number: int | None
    bibliography_text: str | None
    reference_doi: str | None
    status: str | None
    review_reason: str | None = None
    paper: dict | None = None  # Phase 10
    retrieval_status: str = "not_attempted"  # Phase 10
    abstract_provenance: dict | None = None  # Phase 10
    verdict: str | None = None  # Phase 11
    verdict_reason: str | None = None
    evidence: tuple = ()
    scores: dict | None = None  # raw label-model softmax, unchanged (D-046)
    calibrated_scores: dict | None = None  # temperature-scaled scores (D-069), only with an approved calibration
    consistency_warning: str | None = None  # D-072 rule code when the wording suggests the verdict was misread
    model_verdict: str | None = None  # D-073: the model's verdict when the AI judge replaced it
    ai_judgement: dict | None = None  # D-073: the AI judge's answer for a doubtful row (used or not)


@dataclass(frozen=True)
class ReportMapping:
    report_filename: str
    file_type: str
    references: tuple[ReferenceEntry, ...]
    rows: tuple[ClaimCitationResult, ...]
    warnings: tuple[Warning, ...] = field(default_factory=tuple)
    extraction_warnings: tuple[str, ...] = field(default_factory=tuple)
    resolutions: tuple = field(default_factory=tuple)  # Phase 10: one Resolution per looked-up reference

    def counts(self) -> dict:
        mapped = sum(r.status is None for r in self.rows)
        return {"mapped_pairs": mapped, "needs_review": sum(r.status == NEEDS_REVIEW for r in self.rows),
                "uncited_sentences": sum(r.status == UNCITED for r in self.rows), "references": len(self.references),
                **({"citation_not_found": sum(r.status == "CITATION_NOT_FOUND" for r in self.rows),
                    "abstract_unavailable": sum(r.status == "ABSTRACT_UNAVAILABLE" for r in self.rows)}
                   if self.resolutions else {})}

    def to_dict(self) -> dict:
        return {**asdict(self), "counts": self.counts()}
