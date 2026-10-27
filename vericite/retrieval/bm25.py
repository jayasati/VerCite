"""Okapi BM25 over abstracts, standard library only.

score(doc, query) = sum over query terms t of
    idf(t) * tf(t, doc) * (k1 + 1) / (tf(t, doc) + k1 * (1 - b + b * len(doc) / avg_len))
with idf(t) = ln(1 + (N - df(t) + 0.5) / (df(t) + 0.5)), which is never negative.
k1 controls how fast repeated words stop adding score; b controls how much long
documents are penalised. k1 = 1.2 and b = 0.75 are the textbook defaults (D-020).
"""

import math
import re
from collections import Counter

TOKEN = re.compile(r"[a-z0-9]+")


def tokenize(text: str) -> list[str]:
    return TOKEN.findall(text.lower())


class BM25:
    def __init__(self, documents: dict[int, str], k1: float = 1.2, b: float = 0.75):
        self.k1, self.b = k1, b
        self.doc_ids = list(documents)
        term_counts = [Counter(tokenize(text)) for text in documents.values()]
        self.lengths = [sum(counts.values()) for counts in term_counts]
        self.average_length = sum(self.lengths) / len(self.lengths)

        # Inverted index: term -> [(document position, term frequency), ...]
        self.postings: dict[str, list[tuple[int, int]]] = {}
        for position, counts in enumerate(term_counts):
            for term, frequency in counts.items():
                self.postings.setdefault(term, []).append((position, frequency))
        n = len(self.doc_ids)
        self.idf = {
            term: math.log(1 + (n - len(posting) + 0.5) / (len(posting) + 0.5))
            for term, posting in self.postings.items()
        }

    def scores(self, query: str) -> dict[int, float]:
        """Score every document that shares at least one word with the query."""
        totals: dict[int, float] = {}
        for term in set(tokenize(query)):
            for position, frequency in self.postings.get(term, []):
                length_norm = 1 - self.b + self.b * self.lengths[position] / self.average_length
                gain = frequency * (self.k1 + 1) / (frequency + self.k1 * length_norm)
                totals[position] = totals.get(position, 0.0) + self.idf[term] * gain
        return totals

    def search(self, query: str, k: int) -> list[tuple[int, float]]:
        """Top-k (doc_id, score); ties broken by doc id so results are deterministic."""
        ranked = sorted(
            ((self.doc_ids[position], score) for position, score in self.scores(query).items()),
            key=lambda item: (-item[1], item[0]),
        )
        return ranked[:k]


def abstract_text(title: str, sentences: tuple[str, ...]) -> str:
    return title + " " + " ".join(sentences)
