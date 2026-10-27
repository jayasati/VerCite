"""Train the rationale selector (Phase 4).

`python -m vericite train-rationale [--config ...]` trains on train_rationale.jsonl,
evaluates on OUR validation split after each epoch (threshold tuned there), keeps the
best epoch by validation F1, and writes:
  checkpoints/finetuned/<experiment>/            model + tokenizer + vericite_selector.json
  reports/generated/experiments/<experiment>/    config, train log, metrics, predictions
`python -m vericite gate` measures memory and speed only (D-003) and keeps no weights.

The official dev split is never opened.
"""

import json
import random
import time
from pathlib import Path

import numpy as np
import torch
from torch.utils.data import DataLoader
from transformers import get_linear_schedule_with_warmup

from vericite.config import REPO_ROOT, Settings
from vericite.data.prepare import write_jsonl
from vericite.data.scifact import read_jsonl
from vericite.evaluation.rationale_threshold import rationale_predictions, tune_threshold
from vericite.models.pretrained import PRETRAINED_NAME, PRETRAINED_REVISION, WEIGHTS_SHA256, fetch_pretrained, refuse_pretrained_target
from vericite.models.rationale import (
    encode_pairs,
    evidence_logits,
    freeze_embeddings,
    load_for_training,
    predict_probabilities,
    save_checkpoint,
)

DEFAULT_CONFIG = REPO_ROOT / "configs" / "rationale_selector.json"


def load_config(path: Path) -> dict:
    return json.loads(Path(path).read_text(encoding="utf-8"))


def set_seed(seed: int) -> None:
    random.seed(seed)
    np.random.seed(seed)
    torch.manual_seed(seed)
    torch.cuda.manual_seed_all(seed)


def positive_weight(examples: list[dict]) -> float:
    """#negative / #positive, so both classes add equal total weight to the loss."""
    positives = sum(e["is_evidence"] for e in examples)
    if positives == 0:
        raise ValueError("no positive examples to weight")
    return (len(examples) - positives) / positives


def make_loader(examples, tokenizer, config, shuffle: bool, seed: int) -> DataLoader:
    def collate(batch):
        encoded = encode_pairs(tokenizer, [e["claim"] for e in batch], [e["sentence"] for e in batch], config["max_length"])
        encoded["labels"] = torch.tensor([float(e["is_evidence"]) for e in batch])
        return encoded

    generator = torch.Generator().manual_seed(seed)
    return DataLoader(examples, batch_size=config["batch_size"], shuffle=shuffle, collate_fn=collate, generator=generator)


def prepare_model(pretrained_dir: Path, config: dict, device):
    model, tokenizer, new_parameters = load_for_training(pretrained_dir)
    frozen = freeze_embeddings(model) if config["freeze_embeddings"] else 0
    if config["gradient_checkpointing"]:
        model.gradient_checkpointing_enable()
    model.to(device)
    trainable = sum(p.numel() for p in model.parameters() if p.requires_grad)
    total = sum(p.numel() for p in model.parameters())
    info = {"new_parameters": new_parameters, "frozen_parameters": frozen, "trainable_parameters": trainable, "total_parameters": total}
    return model, tokenizer, info


def make_optimizer(model, config: dict, total_steps: int):
    trainable = [p for p in model.parameters() if p.requires_grad]
    optimizer = torch.optim.AdamW(trainable, lr=config["learning_rate"], weight_decay=config["weight_decay"])
    scheduler = get_linear_schedule_with_warmup(optimizer, int(config["warmup_ratio"] * total_steps), total_steps)
    return optimizer, scheduler


def train_steps(model, loader, loss_fn, optimizer, scheduler, config, device, max_steps=None, on_log=None) -> int:
    """One pass over `loader` (or `max_steps` optimiser steps). Returns optimiser steps taken."""
    model.train()
    accumulation = config["gradient_accumulation_steps"]
    steps, running_loss, started = 0, 0.0, time.perf_counter()
    optimizer.zero_grad()
    for batch_number, batch in enumerate(loader, start=1):
        labels = batch.pop("labels").to(device)
        loss = loss_fn(evidence_logits(model, batch.to(device)), labels)
        if not torch.isfinite(loss):
            raise FloatingPointError(f"non-finite loss at batch {batch_number}")
        (loss / accumulation).backward()
        running_loss += loss.item()
        if batch_number % accumulation == 0:
            torch.nn.utils.clip_grad_norm_(model.parameters(), config["max_grad_norm"])
            optimizer.step()
            scheduler.step()
            optimizer.zero_grad()
            steps += 1
            if on_log and steps % config["log_every_steps"] == 0:
                on_log({"step": steps, "loss": running_loss / (config["log_every_steps"] * accumulation),
                        "lr": scheduler.get_last_lr()[0], "seconds": round(time.perf_counter() - started, 1)})
                running_loss = 0.0
            if max_steps and steps >= max_steps:
                break
    return steps


def evaluate(model, tokenizer, examples, gold_rows, claim_ids, config, device) -> dict:
    probabilities = predict_probabilities(
        model, tokenizer, [e["claim"] for e in examples], [e["sentence"] for e in examples],
        config["max_length"], config["eval_batch_size"], device,
    )
    threshold, sweep = tune_threshold(gold_rows, examples, probabilities, claim_ids)
    best = next(row for row in sweep if row["threshold"] == threshold)
    return {"threshold": threshold, "metrics": best, "sweep": sweep, "probabilities": probabilities}


def load_split(settings: Settings):
    processed = settings.data_dir / "processed" / "scifact"
    split = json.loads((processed / "split.json").read_text(encoding="utf-8"))
    claim_ids = split["validation_claim_ids"]
    rows_by_id = {row["id"]: row for row in read_jsonl(settings.data_dir / "raw" / "scifact" / "data" / "claims_train.jsonl")}
    return (
        read_jsonl(processed / "train_rationale.jsonl"),
        read_jsonl(processed / "validation_rationale.jsonl"),
        [rows_by_id[i] for i in claim_ids],
        claim_ids,
    )


def selection_size_counts(rows: list[dict]) -> dict:
    counts = {}
    for row in rows:
        for selected in row["evidence"].values():
            counts[len(selected)] = counts.get(len(selected), 0) + 1
    return dict(sorted(counts.items()))


def folder_size(path: Path) -> int:
    return sum(f.stat().st_size for f in path.rglob("*") if f.is_file())


def train(settings: Settings, config_path: Path = DEFAULT_CONFIG) -> dict:
    config = load_config(config_path)
    name = config["experiment_name"]
    checkpoint_dir = settings.checkpoint_dir / "finetuned" / name
    refuse_pretrained_target(checkpoint_dir, settings)
    out = settings.reports_dir / "experiments" / name
    out.mkdir(parents=True, exist_ok=True)
    device = torch.device("cuda" if torch.cuda.is_available() else "cpu")

    set_seed(config["seed"])
    train_examples, val_examples, gold_rows, claim_ids = load_split(settings)
    pretrained_dir = fetch_pretrained(settings)
    model, tokenizer, model_info = prepare_model(pretrained_dir, config, device)
    pos_weight = positive_weight(train_examples)
    loss_fn = torch.nn.BCEWithLogitsLoss(pos_weight=torch.tensor(pos_weight, device=device))

    loader = make_loader(train_examples, tokenizer, config, shuffle=True, seed=config["seed"])
    steps_per_epoch = len(loader) // config["gradient_accumulation_steps"]
    optimizer, scheduler = make_optimizer(model, config, steps_per_epoch * config["epochs"])

    resolved = {**config, "device": torch.cuda.get_device_name(0) if device.type == "cuda" else "cpu",
                "torch": torch.__version__, "pretrained_sha256": WEIGHTS_SHA256, "pos_weight": pos_weight,
                "steps_per_epoch": steps_per_epoch, **model_info}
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
                    on_log=lambda e, epoch=epoch: log({"epoch": epoch, **e}))
        result = evaluate(model, tokenizer, val_examples, gold_rows, claim_ids, config, device)
        summary = {"epoch": epoch, "threshold": result["threshold"], **result["metrics"],
                   "elapsed_minutes": round((time.perf_counter() - started) / 60, 1)}
        epochs.append(summary)
        log({"validation": summary})
        if best is None or summary["rationale_selection_f1"] > best["summary"]["rationale_selection_f1"]:
            best = {"summary": summary, "result": result}
            save_checkpoint(model, tokenizer, checkpoint_dir, {
                "threshold": result["threshold"], "max_length": config["max_length"], "epoch": epoch,
                "pretrained": PRETRAINED_NAME, "pretrained_revision": PRETRAINED_REVISION,
                "pretrained_sha256": WEIGHTS_SHA256, "seed": config["seed"],
                "selected_on": "validation split (from official train)",
            })

    rows = rationale_predictions(val_examples, best["result"]["probabilities"], claim_ids, best["result"]["threshold"])
    write_jsonl(out / "validation_rationale_predictions.jsonl", rows)
    write_jsonl(out / "validation_probabilities.jsonl", [
        {"claim_id": e["claim_id"], "doc_id": e["doc_id"], "sentence_index": e["sentence_index"], "probability": p}
        for e, p in zip(val_examples, best["result"]["probabilities"])
    ])
    metrics = {
        "best_epoch": best["summary"]["epoch"], "threshold": best["result"]["threshold"],
        "validation": best["result"]["metrics"], "per_epoch": epochs, "threshold_sweep_best_epoch": best["result"]["sweep"],
        "selected_sentences_per_abstract": selection_size_counts(rows),
        "training_minutes": round((time.perf_counter() - started) / 60, 1),
        "checkpoint_dir": str(checkpoint_dir), "checkpoint_bytes": folder_size(checkpoint_dir),
    }
    (out / "metrics.json").write_text(json.dumps(metrics, indent=2) + "\n", encoding="utf-8")
    return metrics


def smoke(settings: Settings, config_path: Path = DEFAULT_CONFIG, steps: int = 8, claims: int = 10) -> dict:
    """End-to-end check on a small real slice: train, validate, save, reload, rescore.

    Proves the plumbing works on the real model and data. Its scores mean nothing and
    the checkpoint is deleted afterwards.
    """
    import shutil
    import tempfile

    from vericite.models.rationale import EvidenceSelector

    config = load_config(config_path)
    device = torch.device("cuda" if torch.cuda.is_available() else "cpu")
    set_seed(config["seed"])
    train_examples, val_examples, gold_rows, claim_ids = load_split(settings)
    claim_ids, gold_rows = claim_ids[:claims], gold_rows[:claims]
    val_examples = [e for e in val_examples if e["claim_id"] in set(claim_ids)]
    per_step = config["batch_size"] * config["gradient_accumulation_steps"]
    train_slice = random.Random(config["seed"]).sample(train_examples, per_step * steps)

    model, tokenizer, model_info = prepare_model(fetch_pretrained(settings), config, device)
    loss_fn = torch.nn.BCEWithLogitsLoss(pos_weight=torch.tensor(positive_weight(train_examples), device=device))
    optimizer, scheduler = make_optimizer(model, config, steps)
    losses = []
    taken = train_steps(model, make_loader(train_slice, tokenizer, {**config, "log_every_steps": 1}, True, config["seed"]),
                        loss_fn, optimizer, scheduler, {**config, "log_every_steps": 1}, device, on_log=losses.append)
    result = evaluate(model, tokenizer, val_examples, gold_rows, claim_ids, config, device)

    folder = Path(tempfile.mkdtemp(prefix="vericite_smoke_"))
    try:
        save_checkpoint(model, tokenizer, folder, {"threshold": result["threshold"], "max_length": config["max_length"]})
        reloaded = EvidenceSelector.load(folder, device=device)
        sample = val_examples[:16]
        original = predict_probabilities(model, tokenizer, [e["claim"] for e in sample], [e["sentence"] for e in sample],
                                         config["max_length"], config["eval_batch_size"], device)
        again = predict_probabilities(reloaded.model, reloaded.tokenizer, [e["claim"] for e in sample],
                                      [e["sentence"] for e in sample], config["max_length"], config["eval_batch_size"], device)
        max_difference = max(abs(a - b) for a, b in zip(original, again))
        selection = reloaded.select(sample[0]["claim"], [e["sentence"] for e in val_examples if e["doc_id"] == sample[0]["doc_id"]
                                                         and e["claim_id"] == sample[0]["claim_id"]])
        checkpoint_bytes = folder_size(folder)
    finally:
        shutil.rmtree(folder, ignore_errors=True)
    return {
        "optimizer_steps": taken, "losses": [round(e["loss"], 4) for e in losses], "all_losses_finite": True,
        "validation_examples_scored": len(val_examples), "metric_keys": sorted(result["metrics"]),
        "reload_max_abs_score_difference": max_difference, "selected_sentences_example": len(selection),
        "checkpoint_bytes": checkpoint_bytes, "checkpoint_deleted": not folder.exists(), "new_parameters": model_info["new_parameters"],
        "peak_gpu_mib": torch.cuda.max_memory_reserved() // 2**20 if device.type == "cuda" else None,
    }


def gate(settings: Settings, config_path: Path = DEFAULT_CONFIG, measured_steps: int = 30) -> dict:
    """D-003 compute gate: peak memory on the LONGEST training inputs, speed on random ones."""
    if not torch.cuda.is_available():
        raise RuntimeError("no CUDA GPU available for the gate")
    config = load_config(config_path)
    device = torch.device("cuda")
    set_seed(config["seed"])
    train_examples, val_examples, _, _ = load_split(settings)
    model, tokenizer, model_info = prepare_model(fetch_pretrained(settings), config, device)
    loss_fn = torch.nn.BCEWithLogitsLoss(pos_weight=torch.tensor(positive_weight(train_examples), device=device))
    per_step = config["batch_size"] * config["gradient_accumulation_steps"]
    optimizer, scheduler = make_optimizer(model, config, 1000)

    lengths = [len(x) for x in tokenizer([e["sentence"] for e in train_examples], [e["claim"] for e in train_examples])["input_ids"]]
    longest = [train_examples[i] for i in sorted(range(len(lengths)), key=lambda i: -lengths[i])[: per_step * 3]]
    torch.cuda.reset_peak_memory_stats()
    train_steps(model, make_loader(longest, tokenizer, config, False, 0),
                loss_fn, optimizer, scheduler, config, device)
    peak_longest = torch.cuda.max_memory_reserved()

    sample = random.Random(config["seed"]).sample(train_examples, per_step * (measured_steps + 5))
    train_steps(model, make_loader(sample[: per_step * 5], tokenizer, config, False, 0), loss_fn, optimizer, scheduler, config, device)  # warm-up
    torch.cuda.synchronize()
    started = time.perf_counter()
    steps = train_steps(model, make_loader(sample[per_step * 5:], tokenizer, config, False, 0), loss_fn, optimizer, scheduler, config, device)
    torch.cuda.synchronize()
    seconds_per_step = (time.perf_counter() - started) / steps

    started = time.perf_counter()
    predict_probabilities(model, tokenizer, [e["claim"] for e in val_examples[:320]], [e["sentence"] for e in val_examples[:320]],
                          config["max_length"], config["eval_batch_size"], device)
    torch.cuda.synchronize()
    eval_seconds_per_example = (time.perf_counter() - started) / 320

    steps_per_epoch = len(train_examples) // per_step
    projected_minutes = (steps_per_epoch * seconds_per_step + len(val_examples) * eval_seconds_per_example) * config["epochs"] / 60
    free, total = torch.cuda.mem_get_info()
    result = {
        "device": torch.cuda.get_device_name(0), "torch": torch.__version__, "config": str(config_path),
        "precision": config["precision"], "freeze_embeddings": config["freeze_embeddings"],
        "gradient_checkpointing": config["gradient_checkpointing"], "batch_size": config["batch_size"],
        "gradient_accumulation_steps": config["gradient_accumulation_steps"], "max_length": config["max_length"],
        "longest_input_tokens": max(lengths), "peak_reserved_mib_on_longest_inputs": peak_longest // 2**20,
        "peak_reserved_mib_overall": torch.cuda.max_memory_reserved() // 2**20, "gpu_total_mib": total // 2**20,
        "measured_steps": steps, "seconds_per_optimizer_step": round(seconds_per_step, 3),
        "eval_seconds_per_example": round(eval_seconds_per_example, 4), "steps_per_epoch": steps_per_epoch,
        "epochs": config["epochs"], "projected_training_minutes": round(projected_minutes, 1), **model_info,
    }
    result["passes_d003"] = result["peak_reserved_mib_overall"] < 3.6 * 1024 and projected_minutes <= 180
    del model, optimizer
    torch.cuda.empty_cache()
    return result
