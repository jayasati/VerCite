"""Project settings, read from environment variables and an optional `.env` file.

Priority, highest first:
1. real environment variables,
2. values in `<repo root>/.env`,
3. the defaults below.
Relative paths are resolved from the repository root, so commands behave the same
whichever folder they are started from.
"""

import os
from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent

DEFAULTS = {
    "VERICITE_DATA_DIR": "data",
    "VERICITE_CHECKPOINT_DIR": "checkpoints",
    "VERICITE_REPORTS_DIR": "reports/generated",
    "VERICITE_SEED": "42",
}


@dataclass(frozen=True)
class Settings:
    data_dir: Path
    checkpoint_dir: Path
    reports_dir: Path
    seed: int


def read_env_file(path: Path) -> dict[str, str]:
    """Read simple KEY=VALUE lines. Blank lines and lines starting with # are skipped."""
    if not path.is_file():
        return {}
    values = {}
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        values[key.strip()] = value.strip().strip('"').strip("'")
    return values


def resolve_path(value: str, root: Path) -> Path:
    path = Path(value)
    return path if path.is_absolute() else root / path


def load_settings(
    environ: Mapping[str, str] | None = None,
    env_file: Path | None = None,
    root: Path = REPO_ROOT,
) -> Settings:
    """Build Settings. Arguments exist so tests can pass their own values."""
    environ = os.environ if environ is None else environ
    env_file = root / ".env" if env_file is None else env_file

    merged = {**DEFAULTS, **read_env_file(env_file)}
    merged.update({key: environ[key] for key in DEFAULTS if key in environ})

    return Settings(
        data_dir=resolve_path(merged["VERICITE_DATA_DIR"], root),
        checkpoint_dir=resolve_path(merged["VERICITE_CHECKPOINT_DIR"], root),
        reports_dir=resolve_path(merged["VERICITE_REPORTS_DIR"], root),
        seed=int(merged["VERICITE_SEED"]),
    )
