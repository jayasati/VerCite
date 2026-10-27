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


def sample_nei_sentences(
    sentence_count: int, rng: random.Random, size_weights: dict[int, int]
) -> list[int]:
    """Pick 1-3 distinct sentence indices, in reading order. Never empty."""
    if sentence_count < 1:
        raise ValueError("cannot sample evidence from an abstract with no sentences")
    sizes = [size for size in size_weights if size <= sentence_count]
    k = rng.choices(sizes, weights=[size_weights[size] for size in sizes])[0]
    return sorted(rng.sample(range(sentence_count), k))


def label_examples(
    claims: list[Claim],
    corpus: dict[int, Abstract],
    seed: int,
    nei_size_weights: dict[int, int],
) -> list[dict]:
    rng = random.Random(seed)
    examples = []
    for claim in claims:
        for doc in claim.cited_docs:
            sentences = corpus[doc.doc_id].sentences
            if doc.label == NOT_ENOUGH_INFO:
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
                    }
                )
    return examples
