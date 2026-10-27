"""The pinned pretrained checkpoint (D-021) and the rule that it is never overwritten.

The checkpoint is downloaded once into checkpoints/pretrained/<name>@<revision>/,
its weights are checked against the recorded SHA-256, and its files are made
read-only. Fine-tuned models go under checkpoints/finetuned/ instead.
"""

import hashlib
import os
import stat
from pathlib import Path

from vericite.config import Settings

PRETRAINED_NAME = "MoritzLaurer/DeBERTa-v3-base-mnli-fever-anli"
PRETRAINED_REVISION = "6f5cf0a2b59cabb106aca4c287eed12e357e90eb"
WEIGHTS_SHA256 = "06d6fd89edd4f97816831626daafbdb0b029cf63bae8edc0bccab1d64e2e7707"
FILES = [
    "config.json",
    "model.safetensors",
    "spm.model",
    "tokenizer.json",
    "tokenizer_config.json",
    "special_tokens_map.json",
    "added_tokens.json",
]


def pretrained_root(settings: Settings) -> Path:
    return settings.checkpoint_dir / "pretrained"


def pretrained_dir(settings: Settings) -> Path:
    short_name = PRETRAINED_NAME.split("/")[-1]
    return pretrained_root(settings) / f"{short_name}@{PRETRAINED_REVISION[:7]}"


def sha256_of(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as file:
        for block in iter(lambda: file.read(1 << 20), b""):
            digest.update(block)
    return digest.hexdigest()


def fetch_pretrained(settings: Settings) -> Path:
    """Download (once) and verify the pinned checkpoint; return its folder."""
    target = pretrained_dir(settings)
    weights = target / "model.safetensors"
    if not weights.exists():
        from huggingface_hub import snapshot_download

        snapshot_download(PRETRAINED_NAME, revision=PRETRAINED_REVISION, allow_patterns=FILES, local_dir=target)
        for name in FILES:
            path = target / name
            path.chmod(path.stat().st_mode & ~(stat.S_IWUSR | stat.S_IWGRP | stat.S_IWOTH))
    actual = sha256_of(weights)
    if actual != WEIGHTS_SHA256:
        raise ValueError(f"pretrained weights SHA-256 mismatch: expected {WEIGHTS_SHA256}, got {actual}")
    return target


def refuse_pretrained_target(path: Path, settings: Settings) -> None:
    """Stop any attempt to save a model inside checkpoints/pretrained/."""
    root = os.path.normcase(str(pretrained_root(settings).resolve()))
    candidate = os.path.normcase(str(Path(path).resolve()))
    if candidate == root or candidate.startswith(root + os.sep):
        raise ValueError(f"refusing to write into the pretrained checkpoint folder: {path}")
