"""Build training examples for the two models from validated SciFact claims.

Rationale selector: one example per (claim, sentence of a cited abstract),
labelled 1 if the sentence is in any gold evidence set, else 0.

Label predictor: one example per gold evidence set for SUPPORTS / CONTRADICTS.
NEI documents have no gold evidence, so we sample 1-3 sentences from the cited
abstract. If NEI examples had empty evidence, the model could learn the shortcut
"no evidence text means NEI" and fail when the selector does return sentences.
How many sentences to sample follows the length distribution of real (gold)
evidence (D-015); otherwise "longer evidence means NEI" would be a shortcut too.
"""

import random
from collections import Counter

from vericite.data.scifact import Abstract, Claim
from vericite.labels import NOT_ENOUGH_INFO

MAX_NEI_SENTENCES = 3


def rationale_examples(claims: list[Claim], corpus: dict[int, Abstract]) -> list[dict]:
    examples = []
    for claim in claims:
        for doc in claim.cited_docs:
            evidence = {index for evidence_set in doc.evidence_sets for index in evidence_set}
            for index, sentence in enumerate(corpus[doc.doc_id].sentences):
                examples.append(
                    {
                        "claim_id": claim.id,
                        "doc_id": doc.doc_id,
                        "sentence_index": index,
                        "claim": claim.text,
                        "sentence": sentence,
                        "is_evidence": int(index in evidence),
                    }
                )
    return examples


def evidence_size_weights(claims: list[Claim]) -> dict[int, int]:
    """Count gold evidence sets by size (1, 2 or 3; longer sets count as 3)."""
    sizes = Counter(
        min(len(evidence_set), MAX_NEI_SENTENCES)
        for claim in claims
        for doc in claim.cited_docs
        for evidence_set in doc.evidence_sets
    )
    weights = {size: sizes[size] for size in range(1, MAX_NEI_SENTENCES + 1)}
    if weights[1] == 0:
        raise ValueError("need at least one 1-sentence gold evidence set to sample NEI sizes")
    return weights


def draw_nei_size(sentence_count: int, rng: random.Random, size_weights: dict[int, int]) -> int:
    """How many sentences an NEI example gets: 1-3, odds = gold evidence lengths (D-015)."""
    if sentence_count < 1:
        raise ValueError("cannot sample evidence from an abstract with no sentences")
    sizes = [size for size in size_weights if size <= sentence_count]
    return rng.choices(sizes, weights=[size_weights[size] for size in sizes])[0]


def sample_nei_sentences(
    sentence_count: int, rng: random.Random, size_weights: dict[int, int]
) -> list[int]:
    """Pick 1-3 distinct sentence indices, in reading order. Never empty."""
    k = draw_nei_size(sentence_count, rng, size_weights)
    return sorted(rng.sample(range(sentence_count), k))


def hard_nei_sentences(claim: str, sentences: tuple[str, ...], k: int) -> list[int]:
    """The k sentences of the abstract most similar to the claim (BM25), in reading order.

    These look like evidence but, for an NEI abstract, do not establish the claim — the
    "hard NEI" case (P-12, D-035). Sentences sharing no word with the claim score 0;
    ties are broken by position, so the result is deterministic and never empty.
    """
    from vericite.retrieval.bm25 import BM25

    scores = BM25(dict(enumerate(sentences))).scores(claim)
    ranked = sorted(range(len(sentences)), key=lambda i: (-scores.get(i, 0.0), i))
    return sorted(ranked[:k])


def label_examples(
    claims: list[Claim],
    corpus: dict[int, Abstract],
    seed: int,
    nei_size_weights: dict[int, int],
    nei_strategy: str = "random",
) -> list[dict]:
    """`nei_strategy`: "random" (Phase 2 rule) or "hard" (claim-similar sentences, D-035)."""
    if nei_strategy not in ("random", "hard"):
        raise ValueError(f"unknown NEI strategy {nei_strategy!r}")
    rng = random.Random(seed)
    examples = []
    for claim in claims:
        for doc in claim.cited_docs:
            sentences = corpus[doc.doc_id].sentences
            if doc.label == NOT_ENOUGH_INFO and nei_strategy == "hard":
                index_sets = [hard_nei_sentences(claim.text, sentences, draw_nei_size(len(sentences), rng, nei_size_weights))]
            elif doc.label == NOT_ENOUGH_INFO:
                index_sets = [sample_nei_sentences(len(sentences), rng, nei_size_weights)]
            else:
                index_sets = [list(evidence_set) for evidence_set in doc.evidence_sets]
            for indices in index_sets:
                examples.append(
                    {
                        "claim_id": claim.id,
                        "doc_id": doc.doc_id,
                        "claim": claim.text,
                        "evidence_indices": indices,
                        "evidence": " ".join(sentences[i] for i in indices),
                        "label": doc.label,
                        "evidence_is_sampled": doc.label == NOT_ENOUGH_INFO,
                        **({"nei_strategy": nei_strategy} if doc.label == NOT_ENOUGH_INFO and nei_strategy == "hard" else {}),
                    }
                )
    return examples
