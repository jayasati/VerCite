"""Train the label predictor (Phase 5). Same structure as vericite/train_rationale.py.

`python -m vericite smoke-label`  tiny end-to-end check on real data; keeps no weights.
`python -m vericite train-label`  trains on train_label.jsonl; picks the best epoch by
validation macro-F1 in gold-evidence mode; writes
  checkpoints/finetuned/<experiment>/          model + tokenizer + vericite_label.json
  reports/generated/experiments/<experiment>/  config, train log, metrics, predictions
The official dev split is never opened.
"""

import json
import random
import shutil
import tempfile
import time
from pathlib import Path

import torch
from torch.utils.data import DataLoader

from vericite.config import REPO_ROOT, Settings
from vericite.data.prepare import write_jsonl
from vericite.data.scifact import load_corpus, read_jsonl
from vericite.evaluation.classification import label_metrics
from vericite.evaluation.label_inputs import oracle_label_inputs
from vericite.labels import LABEL_TO_ID, LABELS, NOT_ENOUGH_INFO
from vericite.models.label import (
    LabelPredictor,
    best_label,
    encode,
    label_probabilities,
    load_for_training,
    save_checkpoint,
)
from vericite.models.pretrained import PRETRAINED_NAME, PRETRAINED_REVISION, WEIGHTS_SHA256, fetch_pretrained, refuse_pretrained_target
from vericite.train_rationale import train_steps
from vericite.training_utils import folder_size, load_config, make_optimizer, set_seed

DEFAULT_CONFIG = REPO_ROOT / "configs" / "label_predictor.json"


def label_logits(model, batch) -> torch.Tensor:
    return model(**batch).logits


def check_training_examples(examples: list[dict]) -> None:
    """Phase 2 rules: known labels, never empty evidence, NEI = 1-3 sampled sentences.

    HealthVer examples (source "healthver", D-071) are annotated snippets, NEI included: the
    sampled-sentence rule (D-015) is about SciFact, where NEI evidence had to be constructed."""
    for example in examples:
        if example["label"] not in LABEL_TO_ID:
            raise ValueError(f"unknown label {example['label']!r}")
        if not example["evidence"].strip():
            raise ValueError(f"empty evidence for claim {example['claim_id']}, doc {example['doc_id']}")
        if example.get("source") == "healthver":
            continue
        if not example["evidence_indices"]:
            raise ValueError(f"empty evidence for claim {example['claim_id']}, doc {example['doc_id']}")
        if example["label"] == NOT_ENOUGH_INFO and not (1 <= len(example["evidence_indices"]) <= 3 and example["evidence_is_sampled"]):
            raise ValueError(f"NEI example without 1-3 sampled sentences: claim {example['claim_id']}")


def make_loader(examples, tokenizer, config, shuffle: bool, seed: int) -> DataLoader:
    def collate(batch):
        encoded = encode(tokenizer, [e["claim"] for e in batch], [e["evidence"] for e in batch], config["max_length"])
        encoded["labels"] = torch.tensor([LABEL_TO_ID[e["label"]] for e in batch])
        return encoded

    return DataLoader(examples, batch_size=config["batch_size"], shuffle=shuffle, collate_fn=collate,
                      generator=torch.Generator().manual_seed(seed))


def prepare_model(pretrained_dir: Path, config: dict, device):
    model, tokenizer, new_parameters = load_for_training(pretrained_dir)
    frozen = 0
    if config["freeze_embeddings"]:
        for parameter in model.base_model.embeddings.parameters():
            parameter.requires_grad = False
            frozen += parameter.numel()
    if config["gradient_checkpointing"]:
        model.gradient_checkpointing_enable()
    model.to(device)
    info = {"new_parameters": new_parameters, "frozen_parameters": frozen,
            "trainable_parameters": sum(p.numel() for p in model.parameters() if p.requires_grad),
            "total_parameters": sum(p.numel() for p in model.parameters())}
    return model, tokenizer, info


def evaluate(model, tokenizer, inputs: list[dict], config, device) -> dict:
    """Label metrics (official definitions) on (claim, abstract) inputs."""
    rows = label_probabilities(model, tokenizer, [x["claim"] for x in inputs], [x["evidence"] for x in inputs],
                               config["max_length"], config["eval_batch_size"], device)
    predicted = [best_label(row) for row in rows]
    return {"metrics": label_metrics([x["label"] for x in inputs], predicted, LABELS, NOT_ENOUGH_INFO),
            "probabilities": rows, "predicted": predicted}


def load_data(settings: Settings, train_file: str = "train_label.jsonl"):
    processed = settings.data_dir / "processed" / "scifact"
    corpus = load_corpus(settings.data_dir / "raw" / "scifact" / "data" / "corpus.jsonl")
    train_examples = read_jsonl(processed / train_file)
    check_training_examples(train_examples)
    validation_inputs = oracle_label_inputs(read_jsonl(processed / "validation_label.jsonl"), corpus)
    return train_examples, validation_inputs, corpus


def make_loss(config: dict, device):
    if config["class_weights"] is not None:
        raise ValueError("class weights are not approved for this run (configs/label_predictor.json notes)")
    return torch.nn.CrossEntropyLoss()


def train(settings: Settings, config_path: Path = DEFAULT_CONFIG) -> dict:
    config = load_config(config_path)
    name = config["experiment_name"]
    checkpoint_dir = settings.checkpoint_dir / "finetuned" / name
    refuse_pretrained_target(checkpoint_dir, settings)
    out = settings.reports_dir / "experiments" / name
    out.mkdir(parents=True, exist_ok=True)
    device = torch.device("cuda" if torch.cuda.is_available() else "cpu")

    set_seed(config["seed"])
    train_examples, validation_inputs, _ = load_data(settings, config.get("train_file", "train_label.jsonl"))
    model, tokenizer, model_info = prepare_model(fetch_pretrained(settings), config, device)
    loss_fn = make_loss(config, device)
    loader = make_loader(train_examples, tokenizer, config, shuffle=True, seed=config["seed"])
    steps_per_epoch = len(loader) // config["gradient_accumulation_steps"]
    optimizer, scheduler = make_optimizer(model, config, steps_per_epoch * config["epochs"])

    resolved = {**config, "device": torch.cuda.get_device_name(0) if device.type == "cuda" else "cpu",
                "torch": torch.__version__, "pretrained_sha256": WEIGHTS_SHA256, "steps_per_epoch": steps_per_epoch,
                "train_label_counts": {label: sum(e["label"] == label for e in train_examples) for label in LABELS},
                **model_info}
    (out / "config.json").write_text(json.dumps(resolved, indent=2) + "\n", encoding="utf-8")
    log_path = out / "train_log.jsonl"
    log_path.write_text("", encoding="utf-8")

    def log(entry: dict) -> None:
        if device.type == "cuda":
            entry["gpu_peak_mib"] = torch.cuda.max_memory_reserved() // 2**20
        with log_path.open("a", encoding="utf-8") as file:
            file.write(json.dumps(entry) + "\n")
        print(json.dumps(entry), flush=True)

    best, epochs, started = None, [], time.perf_counter()
    for epoch in range(1, config["epochs"] + 1):
        train_steps(model, loader, loss_fn, optimizer, scheduler, config, device,
                    on_log=lambda e, epoch=epoch: log({"epoch": epoch, **e}), logits_fn=label_logits)
        result = evaluate(model, tokenizer, validation_inputs, config, device)
        m = result["metrics"]
        summary = {"epoch": epoch, "accuracy": m["accuracy"], "macro_f1": m["macro_f1"],
                   "f1": {label: m["per_class"][label]["f1"] for label in LABELS},
                   "elapsed_minutes": round((time.perf_counter() - started) / 60, 2)}
        epochs.append(summary)
        log({"validation": summary})
        if best is None or m["macro_f1"] > best["result"]["metrics"]["macro_f1"]:
            best = {"epoch": epoch, "result": result}
            save_checkpoint(model, tokenizer, checkpoint_dir, {
                "max_length": config["max_length"], "epoch": epoch, "label_to_id": LABEL_TO_ID,
                "pretrained": PRETRAINED_NAME, "pretrained_revision": PRETRAINED_REVISION,
                "pretrained_sha256": WEIGHTS_SHA256, "seed": config["seed"],
                "selected_on": "validation macro-F1, gold-evidence mode (from official train)",
            })

    write_jsonl(out / "validation_gold_evidence_predictions.jsonl", [
        {"claim_id": x["claim_id"], "doc_id": x["doc_id"], "true": x["label"], "predicted": p, "probabilities": row}
        for x, p, row in zip(validation_inputs, best["result"]["predicted"], best["result"]["probabilities"])
    ])
    metrics = {"best_epoch": best["epoch"], "validation_gold_evidence": best["result"]["metrics"], "per_epoch": epochs,
               "training_minutes": round((time.perf_counter() - started) / 60, 2),
               "checkpoint_dir": str(checkpoint_dir), "checkpoint_bytes": folder_size(checkpoint_dir)}
    (out / "metrics.json").write_text(json.dumps(metrics, indent=2) + "\n", encoding="utf-8")
    return metrics


def smoke(settings: Settings, config_path: Path = DEFAULT_CONFIG, steps: int = 6) -> dict:
    """Real model + real data, a few steps: memory on the longest inputs, finite loss,
    validation metric, save -> reload -> identical probabilities. Keeps no weights."""
    config = load_config(config_path)
    device = torch.device("cuda" if torch.cuda.is_available() else "cpu")
    set_seed(config["seed"])
    train_examples, validation_inputs, _ = load_data(settings)
    model, tokenizer, model_info = prepare_model(fetch_pretrained(settings), config, device)
    loss_fn = make_loss(config, device)
    per_step = config["batch_size"] * config["gradient_accumulation_steps"]
    optimizer, scheduler = make_optimizer(model, config, steps + 3)

    lengths = [len(x) for x in tokenizer([e["evidence"] for e in train_examples], [e["claim"] for e in train_examples])["input_ids"]]
    longest = [train_examples[i] for i in sorted(range(len(lengths)), key=lambda i: -lengths[i])[: per_step * 3]]
    if device.type == "cuda":
        torch.cuda.reset_peak_memory_stats()
    train_steps(model, make_loader(longest, tokenizer, config, False, 0), loss_fn, optimizer, scheduler, config, device,
                logits_fn=label_logits)
    peak_longest = torch.cuda.max_memory_reserved() // 2**20 if device.type == "cuda" else None

    losses = []
    sample = random.Random(config["seed"]).sample(train_examples, per_step * steps)
    train_steps(model, make_loader(sample, tokenizer, config, True, config["seed"]), loss_fn, optimizer, scheduler,
                {**config, "log_every_steps": 1}, device, on_log=losses.append, logits_fn=label_logits)
    subset = validation_inputs[:40]
    result = evaluate(model, tokenizer, subset, config, device)

    folder = Path(tempfile.mkdtemp(prefix="vericite_label_smoke_"))
    try:
        save_checkpoint(model, tokenizer, folder, {"max_length": config["max_length"]})
        reloaded = LabelPredictor.load(folder, device=device)
        again = label_probabilities(reloaded.model, reloaded.tokenizer, [x["claim"] for x in subset],
                                    [x["evidence"] for x in subset], config["max_length"], config["eval_batch_size"], device)
        difference = max(abs(a - b) for r1, r2 in zip(result["probabilities"], again) for a, b in zip(r1, r2))
        labels_after_reload = dict(reloaded.model.config.id2label)
        checkpoint_bytes = folder_size(folder)
    finally:
        shutil.rmtree(folder, ignore_errors=True)
    return {
        "longest_input_tokens": max(lengths), "peak_gpu_mib_on_longest_inputs": peak_longest,
        "peak_gpu_mib_overall": torch.cuda.max_memory_reserved() // 2**20 if device.type == "cuda" else None,
        "optimizer_steps": len(losses), "losses": [round(e["loss"], 4) for e in losses],
        "validation_inputs_scored": len(subset), "metric_keys": sorted(result["metrics"]),
        "probability_rows_sum_to_one": all(abs(sum(row) - 1) < 1e-5 for row in result["probabilities"]),
        "reload_max_abs_probability_difference": difference, "labels_after_reload": labels_after_reload,
        "checkpoint_bytes": checkpoint_bytes, "checkpoint_deleted": not folder.exists(),
        "new_parameters": model_info["new_parameters"],
    }
