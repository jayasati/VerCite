"""Checksum logic only; these tests never use the network."""

import hashlib

import pytest

from vericite.data.download import SOURCES, Source, check_checksum, sha256_of


def test_sha256_matches_hashlib(tmp_path):
    path = tmp_path / "file.bin"
    path.write_bytes(b"vericite")

    assert sha256_of(path) == hashlib.sha256(b"vericite").hexdigest()


def test_checksum_mismatch_stops(tmp_path):
    path = tmp_path / "file.bin"
    path.write_bytes(b"changed upstream")
    source = Source("x", "https://example.invalid", "file.bin", "0" * 64)

    with pytest.raises(ValueError, match="mismatch"):
        check_checksum(source, path)


def test_every_source_has_a_pinned_checksum():
    assert all(source.sha256 and len(source.sha256) == 64 for source in SOURCES)
