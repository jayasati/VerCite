"""Evaluation inputs for label prediction: one per (claim, cited abstract).

This is the unit the official SciFact `label_prediction.py` scores (D-020).
- gold-evidence mode: the union of the gold evidence sets (NEI: its sampled sentences);
- selected-evidence mode: the sentences the rationale selector picked.
Evidence sentences are always given in abstract order.
"""


def oracle_label_inputs(label_rows: list[dict], corpus) -> list[dict]:
    """Gold-evidence inputs built from the processed label examples of one split."""
    grouped = {}
    for row in label_rows:
        key = (row["claim_id"], row["doc_id"])
        entry = grouped.setdefault(key, {"claim": row["claim"], "label": row["label"], "indices": set()})
        entry["indices"].update(row["evidence_indices"])
    inputs = []
    for (claim_id, doc_id), entry in grouped.items():
        indices = sorted(entry["indices"])
        sentences = corpus[doc_id].sentences
        inputs.append({
            "claim_id": claim_id, "doc_id": doc_id, "claim": entry["claim"], "label": entry["label"],
            "evidence_indices": indices, "evidence": " ".join(sentences[i] for i in indices),
        })
    return inputs


def selected_label_inputs(gold_inputs: list[dict], rationale_rows: list[dict], corpus) -> list[dict]:
    """Same (claim, abstract) pairs and true labels, but with the selector's sentences.

    `evidence_indices` is empty when the selector picked nothing; the pipeline then
    predicts NEI without calling the label predictor.
    """
    selected = {(row["claim_id"], int(doc_id)): sorted(indices)
                for row in rationale_rows for doc_id, indices in row["evidence"].items()}
    inputs = []
    for item in gold_inputs:
        indices = selected.get((item["claim_id"], item["doc_id"]), [])
        sentences = corpus[item["doc_id"]].sentences
        inputs.append({**item, "evidence_indices": indices, "evidence": " ".join(sentences[i] for i in indices)})
    return inputs
