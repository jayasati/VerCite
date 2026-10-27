"""Deciding whether a returned paper is the cited one (D-054, thresholds in D-057).

All checks are local: the reference's year and author names are never sent anywhere.

Title similarity = difflib ratio of the two normalised titles (lower case, accents and
punctuation removed, spaces collapsed): 1.0 identical, about 0.9 for one changed word in a
ten-word title, below 0.75 for different titles.
"""

import re
import unicodedata
from dataclasses import dataclass
from difflib import SequenceMatcher

PLAUSIBLE = 0.90  # a candidate this close could be the cited paper
CONFIDENT = 0.97  # close enough to accept on its own (with year and authors agreeing)
WEAK = 0.75  # below this a candidate is unrelated and ignored
YEAR_TOLERANCE = 1  # online-first vs print year
DOI_TITLE_WORD_OVERLAP = 0.5  # for a DOI hit, share of the returned title's words found in the reference

YEAR = re.compile(r"\b(19\d{2}|20\d{2})\b")


def normalize_title(title: str) -> str:
    text = unicodedata.normalize("NFKD", title or "")
    text = "".join(ch for ch in text if not unicodedata.combining(ch)).lower()
    return " ".join(re.sub(r"[^a-z0-9]+", " ", text).split())


def title_similarity(a: str, b: str) -> float:
    return SequenceMatcher(None, normalize_title(a), normalize_title(b)).ratio()


def reference_year(reference_text: str) -> int | None:
    match = YEAR.search(reference_text)
    return int(match.group(1)) if match else None


def author_surnames(paper: dict) -> list[str]:
    names = [a.get("name", "") for a in paper.get("authors") or [] if isinstance(a, dict)]
    return [normalize_title(name).split()[-1] for name in names if normalize_title(name)]


def authors_agree(paper: dict, reference_text: str) -> bool | None:
    """True if any returned author surname (3+ letters) appears in the reference; None if unknown."""
    surnames = [s for s in author_surnames(paper) if len(s) >= 3]
    if not surnames:
        return None
    words = set(normalize_title(reference_text).split())
    return any(surname in words for surname in surnames)


def years_conflict(paper: dict, reference_text: str) -> bool:
    paper_year, cited_year = paper.get("year"), reference_year(reference_text)
    return isinstance(paper_year, int) and cited_year is not None and abs(paper_year - cited_year) > YEAR_TOLERANCE


@dataclass(frozen=True)
class Candidate:
    paper: dict
    similarity: float
    authors_match: bool | None
    year_conflict: bool

    @property
    def plausible(self) -> bool:
        return self.similarity >= PLAUSIBLE and not self.year_conflict

    @property
    def confident(self) -> bool:
        return self.plausible and self.similarity >= CONFIDENT and self.authors_match is not False

    def summary(self) -> dict:
        return {"title": self.paper.get("title"), "year": self.paper.get("year"),
                "doi": (self.paper.get("externalIds") or {}).get("DOI"), "provider_paper_id": self.paper.get("paperId"),
                "title_similarity": round(self.similarity, 3), "authors_match": self.authors_match,
                "year_conflict": self.year_conflict}


def assess(paper: dict, cited_title: str, reference_text: str) -> Candidate:
    return Candidate(paper, title_similarity(paper.get("title") or "", cited_title),
                     authors_agree(paper, reference_text), years_conflict(paper, reference_text))


@dataclass(frozen=True)
class TitleDecision:
    outcome: str  # "resolved" | "ambiguous" | "not_found"
    paper: dict | None
    candidates: tuple[dict, ...]
    papers: tuple[dict, ...] = ()  # full provider records behind `candidates`, same order (for a user's choice, D-063)


def decide_title_match(papers: list[dict], cited_title: str, reference_text: str) -> TitleDecision:
    """Exactly one confident and no other plausible candidate -> resolved; several plausible, or
    only weak ones -> ambiguous (for review, never auto-picked); none even weakly similar -> not_found."""
    candidates = sorted((assess(p, cited_title, reference_text) for p in papers), key=lambda c: -c.similarity)
    plausible = [c for c in candidates if c.plausible]
    if len(plausible) == 1 and plausible[0].confident:
        return TitleDecision("resolved", plausible[0].paper, (plausible[0].summary(),))
    if plausible:
        return TitleDecision("ambiguous", None, tuple(c.summary() for c in plausible), tuple(c.paper for c in plausible))
    weak = [c for c in candidates if c.similarity >= WEAK]
    if weak:
        return TitleDecision("ambiguous", None, tuple(c.summary() for c in weak), tuple(c.paper for c in weak))
    return TitleDecision("not_found", None, ())


def doi_paper_matches_reference(paper: dict, cited_title: str | None, reference_text: str) -> bool:
    """Is the paper a DOI points to plausibly the one the reference describes?

    With a reliable cited title: title similarity >= WEAK. Without one: at least half of the
    returned title's longer words (4+ letters) appear in the reference text."""
    returned = paper.get("title") or ""
    if not returned:
        return True  # nothing to compare; the DOI itself is the identifier
    if cited_title:
        return title_similarity(returned, cited_title) >= WEAK
    words = [w for w in normalize_title(returned).split() if len(w) >= 4]
    if not words:
        return True
    reference_words = set(normalize_title(reference_text).split())
    return sum(w in reference_words for w in words) / len(words) >= DOI_TITLE_WORD_OVERLAP
