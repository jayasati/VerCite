"""The rationale selector: (claim, one abstract sentence) -> probability it is evidence.

Model: DeBERTa-v3-base starting from the NLI checkpoint (D-021). Its pretrained body
and pooler are kept; the 3-way NLI output layer is replaced by ONE new, randomly
initialised output (a logit). sigmoid(logit) is the evidence probability. Trained with
binary cross-entropy (D-024).

Input text follows the checkpoint's NLI format (D-021):
    [CLS] sentence (premise) [SEP] claim (hypothesis) [SEP]
Truncation cuts the sentence, never the claim.
"""

import json
from pathlib import Path

import torch
from transformers import AutoModelForSequenceClassification, AutoTokenizer

from vericite.evaluation.rationale_threshold import select_sentences


def encode_pairs(tokenizer, claims: list[str], sentences: list[str], max_length: int):
    return tokenizer(
        sentences, claims, truncation="only_first", max_length=max_length, padding=True, return_tensors="pt"
    )


def load_for_training(pretrained_dir: Path):
    """Load the checkpoint in 32-bit with a new single-logit head.

    Returns (model, tokenizer, names of parameters that were newly initialised).
    """
    model, info = AutoModelForSequenceClassification.from_pretrained(
        pretrained_dir, num_labels=1, ignore_mismatched_sizes=True, dtype=torch.float32, output_loading_info=True
    )
    new_parameters = sorted({name for name, *_ in info["mismatched_keys"]} | set(info["missing_keys"]))
    return model, AutoTokenizer.from_pretrained(pretrained_dir), new_parameters


def freeze_embeddings(model) -> int:
    """Stop training the word/position embeddings; returns how many weights were frozen."""
    frozen = 0
    for parameter in model.base_model.embeddings.parameters():
        parameter.requires_grad = False
        frozen += parameter.numel()
    return frozen


def evidence_logits(model, batch) -> torch.Tensor:
    """Shape (batch_size,): one logit per (claim, sentence) pair."""
    return model(**batch).logits.squeeze(-1)


@torch.no_grad()
def predict_probabilities(model, tokenizer, claims, sentences, max_length: int, batch_size: int, device) -> list[float]:
    model.eval()
    probabilities = []
    for start in range(0, len(claims), batch_size):
        batch = encode_pairs(tokenizer, claims[start:start + batch_size], sentences[start:start + batch_size], max_length)
        logits = evidence_logits(model, batch.to(device))
        probabilities.extend(torch.sigmoid(logits).float().cpu().tolist())
    return probabilities


def save_checkpoint(model, tokenizer, out_dir: Path, metadata: dict) -> None:
    out_dir.mkdir(parents=True, exist_ok=True)
    model.save_pretrained(out_dir)
    tokenizer.save_pretrained(out_dir)
    (out_dir / "vericite_selector.json").write_text(json.dumps(metadata, indent=2) + "\n", encoding="utf-8")


class EvidenceSelector:
    """Inference: pick at most three evidence sentences for a claim from one abstract."""

    def __init__(self, model, tokenizer, threshold: float, max_length: int, device="cpu", batch_size: int = 32):
        self.model = model.to(device).eval()
        self.tokenizer = tokenizer
        self.threshold = threshold
        self.max_length = max_length
        self.device = device
        self.batch_size = batch_size

    @classmethod
    def load(cls, checkpoint_dir: Path, device="cpu") -> "EvidenceSelector":
        metadata = json.loads((Path(checkpoint_dir) / "vericite_selector.json").read_text(encoding="utf-8"))
        model = AutoModelForSequenceClassification.from_pretrained(checkpoint_dir, dtype=torch.float32)
        tokenizer = AutoTokenizer.from_pretrained(checkpoint_dir)
        return cls(model, tokenizer, metadata["threshold"], metadata["max_length"], device)

    def scores(self, claim: str, sentences: list[str]) -> list[float]:
        return predict_probabilities(
            self.model, self.tokenizer, [claim] * len(sentences), sentences, self.max_length, self.batch_size, self.device
        )

    def select(self, claim: str, sentences: list[str]) -> list[dict]:
        """Selected sentences, best first: [{"index", "sentence", "probability"}], at most 3."""
        probabilities = self.scores(claim, sentences)
        chosen = select_sentences(list(enumerate(probabilities)), self.threshold)
        return [{"index": i, "sentence": sentences[i], "probability": probabilities[i]} for i in chosen]
