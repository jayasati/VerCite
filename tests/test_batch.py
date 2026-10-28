"""Folder check (D-070): synthetic reports, fake pipeline, fake HTTP layer; no models, no network."""

import csv
import io
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

from vericite.app.batch import COLUMNS, check_folder, output_stem, report_files, reference_outcomes
from vericite.lookup.resolve import Resolver
from vericite.report.check import unavailable_models
from tests.test_check_report import ABSTRACTS, MODELS_OK, REPORT, FakePipeline
from tests.test_lookup import client_with, ok, paper, status

REPO_ROOT = Path(__file__).resolve().parent.parent
SECOND = """# Second synthetic report

Drug X lowered systolic blood pressure in adults [1]. Drug X is sold in shops [2].

## References

1. Doe, J. (2020). "A synthetic randomised trial of Drug X in adults". https://doi.org/10.1234/fake.1101
2. Roe, A. (2021). "An invented paper". https://doi.org/10.1234/fake.9999
"""


def make_folder(tmp_path: Path) -> Path:
    folder = tmp_path / "reports"
    folder.mkdir()
    shutil.copy(REPORT, folder / "first.md")
    (folder / "second.md").write_text(SECOND, encoding="utf-8")
    (folder / "second.txt").write_text(SECOND, encoding="utf-8")  # same name, other type
    (folder / "empty.txt").write_bytes(b"")
    (folder / "paper.pdf").write_bytes(b"%PDF-1.4")  # not a supported type: skipped, not an error
    (folder / "notes.json").write_text("{}", encoding="utf-8")
    return folder


def offline_resolver():
    return Resolver(None, None, json.loads(ABSTRACTS.read_text(encoding="utf-8")), offline=True)


def read_summary(output: Path) -> list[dict]:
    return list(csv.DictReader(io.StringIO((output / "summary.csv").read_bytes().decode("utf-8-sig"))))


def test_only_supported_files_are_checked(tmp_path):
    folder = make_folder(tmp_path)
    assert [p.name for p in report_files(folder)] == ["empty.txt", "first.md", "second.md", "second.txt"]
    assert output_stem(folder / "second.md") != output_stem(folder / "second.txt")


def test_folder_check_writes_reports_and_summary(tmp_path):
    folder, output = make_folder(tmp_path), tmp_path / "out"
    progress = []
    rows = check_folder(folder, output, offline_resolver(), FakePipeline(), MODELS_OK, progress=progress.append)
    assert progress == ["[1/4] empty.txt", "[2/4] first.md", "[3/4] second.md", "[4/4] second.txt"]
    for stem in ("first_md_vericite", "second_md_vericite", "second_txt_vericite"):
        for ext in ("html", "md", "csv", "json"):
            assert (output / f"{stem}.{ext}").is_file()
    assert not list(output.glob("empty_*"))
    by_file = {r["file"]: r for r in read_summary(output)}
    assert tuple(read_summary(output)[0]) == COLUMNS
    assert by_file["empty.txt"]["status"] == "not checked: The file is empty. (empty_file)"
    first = by_file["first.md"]
    assert (first["status"], first["sentence_reference_pairs"], first["SUPPORTS"], first["CONTRADICTS"]) == \
        ("checked", "8", "2", "1")
    # reference 5 has no DOI or title: cited, but cannot be looked up
    outcomes = tuple(first[c] for c in ("refs_cited", "refs_found_with_abstract", "refs_no_abstract", "refs_need_review"))
    assert outcomes == ("5", "3", "1", "1")
    assert by_file["TOTAL"]["status"] == "3 of 4 checked"
    assert by_file["TOTAL"]["sentence_reference_pairs"] == str(8 + 2 + 2)
    assert "not** accuracy" in (output / "summary.md").read_text(encoding="utf-8")
    assert len(rows) == 4


def test_reference_outcomes_and_one_lookup_per_doi(tmp_path):
    folder, output = make_folder(tmp_path), tmp_path / "out"
    routes = {"/paper/DOI:10.1234/fake.1101": ok(paper("P1", "A synthetic randomised trial of Drug X in adults",
                                                       doi="10.1234/fake.1101")),
              "/paper/DOI:10.1234/fake.9999": status(404), "/paper/search": ok({"total": 0, "data": []}),
              "/paper/DOI:": ok(paper("PX", "Graph neural networks for traffic"))}
    client, transport, _ = client_with(routes)
    check_folder(folder, output, Resolver(client, None), FakePipeline(), MODELS_OK, progress=lambda _: None)
    by_file = {r["file"]: r for r in read_summary(output)}
    second = by_file["second.md"]
    assert (second["refs_found_with_abstract"], second["refs_not_found"]) == ("1", "1")
    assert by_file["first.md"]["refs_wrong_paper"] == "3"  # the catch-all route returns an unrelated paper
    asked = [url for url, _ in transport.calls if "fake.1101" in url]
    assert len(asked) == 1  # cited by all three reports, looked up once


def test_without_models_no_verdicts(tmp_path):
    folder, output = make_folder(tmp_path), tmp_path / "out"
    check_folder(folder, output, offline_resolver(), None, unavailable_models("test"), progress=lambda _: None)
    first = {r["file"]: r for r in read_summary(output)}["first.md"]
    assert first["status"] == "checked without models (no verdicts)"
    assert (first["SUPPORTS"], first["VERIFICATION_ERROR"]) == ("0", "6")


def test_reference_outcome_categories():
    from types import SimpleNamespace as NS
    resolutions = [NS(status="RESOLVED", reason=None), NS(status="CITATION_NOT_FOUND", reason="doi_not_found"),
                   NS(status="NEEDS_REVIEW", reason="title_mismatch"), NS(status="NEEDS_REVIEW", reason="ambiguous_match"),
                   NS(status="ABSTRACT_UNAVAILABLE", reason="no_abstract_published"),
                   NS(status="ABSTRACT_UNAVAILABLE", reason="rate_limited")]
    assert reference_outcomes(NS(resolutions=resolutions)) == {
        "refs_cited": 6, "refs_found_with_abstract": 1, "refs_not_found": 1, "refs_wrong_paper": 1,
        "refs_need_review": 1, "refs_no_abstract": 1, "refs_lookup_failed": 1}


def run_cli(*args, env=None):
    return subprocess.run([sys.executable, "-m", "vericite", *args], cwd=REPO_ROOT, capture_output=True, text=True,
                          encoding="utf-8", env={**os.environ, **(env or {})})


def test_cli_folder_check_offline_without_models(tmp_path):
    folder, output = make_folder(tmp_path), tmp_path / "out"
    result = run_cli("check-folder", str(folder), "--offline", "--abstracts", str(ABSTRACTS), "--device", "cpu",
                     "--output-dir", str(output),
                     env={"VERICITE_CHECKPOINT_DIR": str(tmp_path / "none"), "VERICITE_DATA_DIR": str(tmp_path / "data")})
    assert result.returncode == 3, result.stderr
    assert "3 of 4 reports checked" in result.stdout and "models are not installed" in result.stderr
    assert (output / "summary.csv").is_file() and (output / "first_md_vericite.html").is_file()


def test_cli_folder_without_reports(tmp_path):
    result = run_cli("check-folder", str(tmp_path))
    assert result.returncode == 2 and "no .txt, .md or .docx reports" in result.stderr
