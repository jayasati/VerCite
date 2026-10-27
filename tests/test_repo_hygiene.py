"""No source, test, config or doc file may be hidden by .gitignore.

Regression test for the Phase 5 finding: an unanchored `models/` rule ignored the code
folder `vericite/models/`, so the Phase 4 commit silently lacked the model code (D-033).
"""

import shutil
import subprocess
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parent.parent
SOURCE_GLOBS = ["vericite/**/*.py", "tests/**/*.py", "scripts/**/*.py", "configs/**/*", "docs/**/*",
                "annotation/**/*", "tests/fixtures/**/*", "*.md", "*.txt", "*.toml"]
NUL = "\x00"


def git_ignored(paths: list[str], *extra: str) -> list[str]:
    """Paths git would ignore. NUL-separated bytes stop Windows adding a carriage return to each path."""
    result = subprocess.run(["git", "check-ignore", "-z", "--stdin", *extra], cwd=REPO_ROOT,
                            input=NUL.join(paths).encode(), capture_output=True)
    return [path for path in result.stdout.decode().split(NUL) if path]


def git_available() -> bool:
    return shutil.which("git") is not None and (REPO_ROOT / ".git").exists()


@pytest.mark.skipif(not git_available(), reason="needs git and a repository")
def test_no_source_file_is_git_ignored():
    files = sorted({str(p.relative_to(REPO_ROOT)).replace("\\", "/")
                    for pattern in SOURCE_GLOBS for p in REPO_ROOT.glob(pattern)
                    if p.is_file() and "__pycache__" not in p.parts})
    ignored = git_ignored(files)
    assert files and ignored == [], f"git ignores source files: {ignored}"


@pytest.mark.skipif(not git_available(), reason="needs git and a repository")
def test_weights_and_data_folders_stay_ignored():
    paths = ["checkpoints/finetuned/x/model.safetensors", "data/raw/x.jsonl", "data/processed/x.jsonl",
             "reports/generated/x.json", ".venv/x.py", ".env"]
    assert sorted(git_ignored(paths, "--no-index")) == sorted(paths)
