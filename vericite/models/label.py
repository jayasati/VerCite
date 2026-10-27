"""The label predictor: (claim, evidence sentences) -> SUPPORTS / CONTRADICTS / NEI.

Model: the D-021 NLI checkpoint, loaded in fp32, KEEPING its pretrained 3-way output
layer (D-022). Its outputs already mean entailment / neutral / contradiction, which the
canonical mapping in vericite/labels.py turns into SUPPORTS / NEI / CONTRADICTS.

Input text (D-021): [CLS] evidence sentences, in abstract order [SEP] claim [SEP]
Truncation cuts the evidence, never the claim. Empty evidence is rejected: when the
selector finds nothing, the pipeline answers NEI without calling this model.
"""

import json
from pathlib import Path

import torch
from transformers import AutoModelForSequenceClassification, AutoTokenizer

from vericite.labels import ID_TO_LABEL, LABEL_TO_ID, NLI_TO_LABEL

MAX_EVIDENCE_SENTENCES = 3


def check_evidence(evidence: str) -> None:
    if not evidence or not evidence.strip():
        raise ValueError("empty evidence: the label predictor needs at least one sentence")


def encode(tokenizer, claims: list[str], evidences: list[str], max_length: int):
    for evidence in evidences:
        check_evidence(evidence)
    return tokenizer(evidences, claims, truncation="only_first", max_length=max_length, padding=True, return_tensors="pt")


def check_label_order(id2label: dict) -> None:
    """Fail loudly if a checkpoint's outputs are not in the canonical order."""
    names = {int(index): name for index, name in id2label.items()}
    translated = {index: NLI_TO_LABEL.get(name.lower(), name) for index, name in names.items()}
    if translated != ID_TO_LABEL:
        raise ValueError(f"checkpoint label order {names} does not match the canonical mapping {ID_TO_LABEL}")


def use_canonical_names(model) -> None:
    check_label_order(model.config.id2label)
    model.config.id2label = dict(ID_TO_LABEL)
    model.config.label2id = dict(LABEL_TO_ID)


def load_for_training(pretrained_dir: Path):
    """Load in 32-bit, keep the 3-way head. Returns (model, tokenizer, newly initialised names)."""
    model, info = AutoModelForSequenceClassification.from_pretrained(pretrained_dir, dtype=torch.float32, output_loading_info=True)
    if model.config.num_labels != 3:
        raise ValueError("expected a 3-way classification head")
    use_canonical_names(model)
    new_parameters = sorted({name for name, *_ in info["mismatched_keys"]} | set(info["missing_keys"]))
    return model, AutoTokenizer.from_pretrained(pretrained_dir), new_parameters


@torch.no_grad()
def label_probabilities(model, tokenizer, claims, evidences, max_length: int, batch_size: int, device) -> list[list[float]]:
    """Rows of 3 probabilities in id order (see ID_TO_LABEL); each row sums to 1."""
    model.eval()
    rows = []
    for start in range(0, len(claims), batch_size):
        batch = encode(tokenizer, claims[start:start + batch_size], evidences[start:start + batch_size], max_length)
        logits = model(**batch.to(device)).logits
        rows.extend(torch.softmax(logits.float(), dim=-1).cpu().tolist())
    return rows


def best_label(probabilities: list[float]) -> str:
    return ID_TO_LABEL[max(range(len(probabilities)), key=probabilities.__getitem__)]


def save_checkpoint(model, tokenizer, out_dir: Path, metadata: dict) -> None:
    out_dir.mkdir(parents=True, exist_ok=True)
    model.save_pretrained(out_dir)
    tokenizer.save_pretrained(out_dir)
    (out_dir / "vericite_label.json").write_text(json.dumps(metadata, indent=2) + "\n", encoding="utf-8")


class LabelPredictor:
    """Inference: a verdict for a claim from 1-3 evidence sentences."""

    def __init__(self, model, tokenizer, max_length: int, device="cpu", batch_size: int = 32):
        check_label_order(model.config.id2label)
        self.model = model.to(device).eval()
        self.tokenizer = tokenizer
        self.max_length = max_length
        self.device = device
        self.batch_size = batch_size

    @classmethod
    def load(cls, checkpoint_dir: Path, device="cpu") -> "LabelPredictor":
        metadata = json.loads((Path(checkpoint_dir) / "vericite_label.json").read_text(encoding="utf-8"))
        model = AutoModelForSequenceClassification.from_pretrained(checkpoint_dir, dtype=torch.float32)
        return cls(model, AutoTokenizer.from_pretrained(checkpoint_dir), metadata["max_length"], device)

    def predict(self, claim: str, evidence_sentences: list[str]) -> dict:
        """{"label", "probabilities": {SUPPORTS, CONTRADICTS, NEI}}. Sentences in abstract order."""
        if not 1 <= len(evidence_sentences) <= MAX_EVIDENCE_SENTENCES:
            raise ValueError(f"need 1-{MAX_EVIDENCE_SENTENCES} evidence sentences, got {len(evidence_sentences)}")
        row = label_probabilities(self.model, self.tokenizer, [claim], [" ".join(evidence_sentences)],
                                  self.max_length, self.batch_size, self.device)[0]
        return {"label": best_label(row), "probabilities": {ID_TO_LABEL[i]: p for i, p in enumerate(row)}}
