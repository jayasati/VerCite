"""Non-neural baselines that later models must beat (D-019).

- Majority class: always predict the most common training label.
- TF-IDF rationale selector: two features per (claim, sentence) — TF-IDF cosine
  similarity and word overlap — fed to logistic regression.
- TF-IDF label classifier: bag of words/bigrams of "claim [SEP] evidence" fed to
  logistic regression. It cannot model how claim and evidence relate, which is why
  it is only a baseline.
All run on CPU in seconds.
"""

from collections import Counter

import numpy as np
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import LogisticRegression

from vericite.retrieval.bm25 import tokenize

MAX_EVIDENCE_SENTENCES = 3


def majority_label(labels: list[str]) -> str:
    counts = Counter(labels)
    return max(sorted(counts), key=lambda label: counts[label])  # ties: alphabetical first


def word_overlap(claim: str, sentence: str) -> float:
    """Jaccard overlap of the two word sets (0 = nothing shared, 1 = identical)."""
    a, b = set(tokenize(claim)), set(tokenize(sentence))
    return len(a & b) / len(a | b) if a | b else 0.0


def select_sentences(scored: list[tuple[int, float]], threshold: float) -> list[int]:
    """Keep sentences scoring >= threshold, best first, at most three."""
    kept = sorted((item for item in scored if item[1] >= threshold), key=lambda item: (-item[1], item[0]))
    return [index for index, _ in kept[:MAX_EVIDENCE_SENTENCES]]


class TfidfRationaleSelector:
    def __init__(self) -> None:
        self.vectorizer = TfidfVectorizer(sublinear_tf=True)
        self.model = LogisticRegression(class_weight="balanced", max_iter=1000)

    def features(self, claims: list[str], sentences: list[str]) -> np.ndarray:
        claim_vectors = self.vectorizer.transform(claims)
        sentence_vectors = self.vectorizer.transform(sentences)
        # Rows are L2-normalised by TfidfVectorizer, so the row-wise dot product is the cosine.
        cosine = np.asarray(claim_vectors.multiply(sentence_vectors).sum(axis=1)).ravel()
        overlap = [word_overlap(c, s) for c, s in zip(claims, sentences)]
        return np.column_stack([cosine, overlap])

    def fit(self, examples: list[dict]) -> "TfidfRationaleSelector":
        claims = [e["claim"] for e in examples]
        sentences = [e["sentence"] for e in examples]
        self.vectorizer.fit(claims + sentences)
        self.model.fit(self.features(claims, sentences), [e["is_evidence"] for e in examples])
        return self

    def probabilities(self, examples: list[dict]) -> list[float]:
        features = self.features([e["claim"] for e in examples], [e["sentence"] for e in examples])
        return self.model.predict_proba(features)[:, 1].tolist()


def label_input(claim: str, evidence: str) -> str:
    return f"{claim} [SEP] {evidence}"


class TfidfLabelClassifier:
    def __init__(self) -> None:
        self.vectorizer = TfidfVectorizer(ngram_range=(1, 2), sublinear_tf=True)
        self.model = LogisticRegression(class_weight="balanced", max_iter=2000)

    def fit(self, texts: list[str], labels: list[str]) -> "TfidfLabelClassifier":
        self.model.fit(self.vectorizer.fit_transform(texts), labels)
        return self

    def predict(self, texts: list[str]) -> list[str]:
        return self.model.predict(self.vectorizer.transform(texts)).tolist()
