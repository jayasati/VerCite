"""Download the raw datasets into `<data_dir>/raw/` and record what was fetched.

Each source has an expected SHA-256. If a download does not match, we stop instead
of silently training on different data. The expected values were recorded from the
first download (see docs/DATA_MANIFEST.md).
"""

import hashlib
import json
import tarfile
import urllib.request
from dataclasses import dataclass
from datetime import date
from pathlib import Path

HEALTHVER_COMMIT = "b5feab16b849e78164ef30ea4f41972ebebc42c8"
HEALTHVER_BASE = f"https://raw.githubusercontent.com/sarrouti/HealthVer/{HEALTHVER_COMMIT}/data"


@dataclass(frozen=True)
class Source:
    name: str
    url: str
    filename: str  # saved as <raw_dir>/<filename>
    sha256: str | None  # None only before the first download is recorded


SOURCES = (
    Source(
        "scifact",
        "https://scifact.s3-us-west-2.amazonaws.com/release/latest/data.tar.gz",
        "scifact/data.tar.gz",
        "11c621288d41ac144d29b13b0f8503b3820b7d6e8b1f6ff24dff335c196d76be",
    ),
    Source(
        "healthver-train",
        f"{HEALTHVER_BASE}/healthver_train.csv",
        "healthver/healthver_train.csv",
        "57668949f79d0f46e66d74df4b0bc9812cad4d5ad7c5dd03dfba008a608b3f2a",
    ),
    Source(
        "healthver-dev",
        f"{HEALTHVER_BASE}/healthver_dev.csv",
        "healthver/healthver_dev.csv",
        "6f8ea31cbcf2ea5a2d3c82d65587d66e96de4f70e72642bbf7f61fec6ef8a93a",
    ),
    Source(
        "healthver-test",
        f"{HEALTHVER_BASE}/healthver_test.csv",
        "healthver/healthver_test.csv",
        "cf457d2dcddd7a736408082d0037527884f7ca3bda06729e1da5ec9e3b135819",
    ),
)


def sha256_of(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as file:
        for block in iter(lambda: file.read(1 << 20), b""):
            digest.update(block)
    return digest.hexdigest()


def fetch(source: Source, raw_dir: Path) -> Path:
    """Download one file unless it is already present."""
    target = raw_dir / source.filename
    if target.exists():
        print(f"  {source.name}: already present, not downloading again")
        return target
    target.parent.mkdir(parents=True, exist_ok=True)
    print(f"  {source.name}: downloading {source.url}")
    partial = target.with_suffix(target.suffix + ".part")
    urllib.request.urlretrieve(source.url, partial)
    partial.replace(target)
    return target


def check_checksum(source: Source, path: Path) -> str:
    actual = sha256_of(path)
    if source.sha256 is not None and actual != source.sha256:
        raise ValueError(
            f"{source.name}: SHA-256 mismatch. Expected {source.sha256}, got {actual}. "
            f"The upstream file has changed; delete {path} only if the team agrees to "
            "switch versions."
        )
    return actual


def extract_tarball(path: Path) -> None:
    # filter="data" refuses absolute paths and links that escape the target folder.
    with tarfile.open(path) as archive:
        archive.extractall(path.parent, filter="data")


def download_all(raw_dir: Path) -> list[dict]:
    """Download every source, verify it, and write `<raw_dir>/manifest.json`."""
    records = []
    for source in SOURCES:
        path = fetch(source, raw_dir)
        checksum = check_checksum(source, path)
        if path.name.endswith(".tar.gz"):
            extract_tarball(path)
        records.append(
            {
                "name": source.name,
                "url": source.url,
                "file": source.filename,
                "bytes": path.stat().st_size,
                "sha256": checksum,
                "checksum_verified_against_expected": source.sha256 is not None,
                "recorded_on": date.today().isoformat(),
            }
        )
    manifest = raw_dir / "manifest.json"
    manifest.write_text(json.dumps(records, indent=2) + "\n", encoding="utf-8")
    print(f"  manifest written to {manifest}")
    return records
