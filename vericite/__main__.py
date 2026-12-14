"""Command line entry point: `python -m vericite <command>`.

Phase 1 has one command, `info`, which acts as the project's health check: it shows
the version and resolved settings and confirms no heavy ML library was imported.
"""

import argparse
import sys
from pathlib import Path

from vericite import __version__
from vericite.config import load_settings

HEAVY_MODULES = ("torch", "transformers")


def show_info() -> int:
    settings = load_settings()
    print(f"VeriCite {__version__} (Python {sys.version.split()[0]})")
    for name in ("data_dir", "checkpoint_dir", "reports_dir"):
        path = getattr(settings, name)
        status = "exists" if path.exists() else "not created yet"
        print(f"  {name:<15} {path}  [{status}]")
    print(f"  {'seed':<15} {settings.seed}")

    loaded = [name for name in HEAVY_MODULES if name in sys.modules]
    print(f"  heavy ML modules loaded: {', '.join(loaded) if loaded else 'none'}")
    return 0


def download() -> int:
    # Imported here so `info` stays fast and never touches the network code.
    from vericite.data.download import download_all

    download_all(load_settings().data_dir / "raw")
    return 0


def prepare() -> int:
    import json

    from vericite.data.prepare import prepare as run_prepare

    stats = run_prepare(load_settings())
    print(json.dumps(stats, indent=2))
    return 0


def baselines() -> int:
    import json

    from vericite.baseline_experiment import run_baselines

    result = run_baselines(load_settings())
    summary = {k: v for k, v in result["metrics"].items() if k != "rationale_threshold_sweep"}
    print(json.dumps(summary, indent=2))
    print(f"written to {result['output_dir']}")
    return 0


def gate() -> int:
    import json

    from vericite.train_rationale import gate as run_gate

    print(json.dumps(run_gate(load_settings()), indent=2))
    return 0


def smoke() -> int:
    import json

    from vericite.train_rationale import smoke as run_smoke

    print(json.dumps(run_smoke(load_settings()), indent=2))
    return 0


def train_rationale() -> int:
    import json

    from vericite.train_rationale import train

    metrics = train(load_settings())
    print(json.dumps({k: v for k, v in metrics.items() if k != "threshold_sweep_best_epoch"}, indent=2))
    return 0


def run_json(module: str, function: str, drop: tuple = (), **kwargs) -> int:
    import importlib
    import json

    result = getattr(importlib.import_module(module), function)(load_settings(), **kwargs)
    print(json.dumps({k: v for k, v in result.items() if k not in drop}, indent=2))
    return 0


def extract_report(path: Path, map_citations: bool = False) -> int:
    """Print a report's extracted blocks (or, with map_citations, its citation mapping) as
    JSON, or a readable error (exit code 2)."""
    import json

    from vericite.report.extract import ExtractionError, extract_upload
    from vericite.report.mapping import map_citations as build_mapping

    # Windows consoles and pipes default to cp1252, which cannot print e.g. Greek letters.
    for stream in (sys.stdout, sys.stderr):
        stream.reconfigure(encoding="utf-8", errors="replace")
    try:
        document = extract_upload(path.name, path.read_bytes())
    except ExtractionError as error:
        print(f"{error.code}: {error}", file=sys.stderr)
        return 2
    except OSError as error:
        print(f"cannot_read: {error}", file=sys.stderr)
        return 2
    result = build_mapping(document) if map_citations else document
    print(json.dumps(result.to_dict(), indent=2, ensure_ascii=False))
    return 0


def lookup_report(path: Path, offline: bool = False, abstracts: Path | None = None, refresh: bool = False) -> int:
    """Map citations, then resolve each cited reference to a paper and abstract (Phase 10).

    Sends only DOIs or extracted titles to Semantic Scholar (D-054). --offline uses only the
    cache and the --abstracts file; --refresh ignores cached answers (and overwrites them)."""
    import json

    from vericite.lookup.cache import PaperCache, cache_path
    from vericite.lookup.resolve import Resolver, load_offline_abstracts, lookup_mapping
    from vericite.lookup.pubmed import PubMedClient
    from vericite.lookup.semantic_scholar import default_client
    from vericite.report.extract import ExtractionError, extract_upload
    from vericite.report.mapping import map_citations

    for stream in (sys.stdout, sys.stderr):
        stream.reconfigure(encoding="utf-8", errors="replace")
    try:
        document = extract_upload(path.name, path.read_bytes())
        offline_abstracts = load_offline_abstracts(abstracts) if abstracts else None
    except ExtractionError as error:
        print(f"{error.code}: {error}", file=sys.stderr)
        return 2
    except (OSError, ValueError) as error:
        print(f"cannot_read: {error}", file=sys.stderr)
        return 2
    cache = PaperCache(cache_path(load_settings().data_dir))
    resolver = Resolver(None if offline else default_client(), cache, offline_abstracts, offline=offline, refresh=refresh,
                        pubmed=None if offline else PubMedClient())
    mapping, _ = lookup_mapping(map_citations(document), resolver)
    print(json.dumps(mapping.to_dict(), indent=2, ensure_ascii=False))
    return 0


def check_report_command(path: Path, offline: bool, abstracts: Path | None, refresh: bool,
                         device: str, output: Path | None, ai_judge: bool = False) -> int:
    """Phase 11: read, map, look up and verify a report; JSON to stdout or --output.

    Exit 0 = done; 2 = file could not be read; 3 = done but models not installed (no verdicts)."""
    import json

    from vericite.lookup.cache import PaperCache, cache_path
    from vericite.lookup.resolve import Resolver, load_offline_abstracts
    from vericite.lookup.pubmed import PubMedClient
    from vericite.lookup.semantic_scholar import default_client
    from vericite.report.check import check_mapping, default_device, load_models
    from vericite.report.extract import ExtractionError, extract_upload
    from vericite.report.mapping import map_citations

    for stream in (sys.stdout, sys.stderr):
        stream.reconfigure(encoding="utf-8", errors="replace")
    try:
        mapping = map_citations(extract_upload(path.name, path.read_bytes()))
        offline_abstracts = load_offline_abstracts(abstracts) if abstracts else None
    except ExtractionError as error:
        print(f"{error.code}: {error}", file=sys.stderr)
        return 2
    except (OSError, ValueError) as error:
        print(f"cannot_read: {error}", file=sys.stderr)
        return 2
    settings = load_settings()
    resolver = Resolver(None if offline else default_client(), PaperCache(cache_path(settings.data_dir)),
                        offline_abstracts, offline=offline, refresh=refresh,
                        pubmed=None if offline else PubMedClient())
    pipeline, models = load_models(settings.checkpoint_dir, device or default_device())
    if not models.available:
        print(f"{models.detail['error']}: {models.detail['cause']}", file=sys.stderr)
    progress = lambda done, total: print(f"\rverified {done} pair(s)", end="", file=sys.stderr, flush=True)
    check = check_mapping(mapping, resolver, pipeline, models, progress=progress)
    check = with_ai_judge(check, ai_judge and models.available and not offline)
    print(file=sys.stderr)
    text = json.dumps(check.to_dict(), indent=2, ensure_ascii=False)
    if output:
        output.write_text(text + "\n", encoding="utf-8")
        print(f"written to {output}", file=sys.stderr)
    else:
        print(text)
    return 0 if models.available else 3


def app_command(port: int, dry_run: bool = False) -> int:
    """Start the local Streamlit app (Phase 12, D-061): localhost only, no usage statistics."""
    import subprocess

    from vericite.config import REPO_ROOT

    command = [sys.executable, "-m", "streamlit", "run", str(REPO_ROOT / "vericite" / "app" / "streamlit_app.py"),
               "--server.address", "127.0.0.1", "--server.port", str(port), "--browser.gatherUsageStats", "false"]
    if dry_run:
        print(" ".join(command))
        return 0
    try:
        import streamlit  # noqa: F401
    except ImportError:
        print("Streamlit is not installed: python -m pip install -r requirements.txt", file=sys.stderr)
        return 2
    print(f"VeriCite app: http://localhost:{port}  (Ctrl+C to stop)")
    return subprocess.call(command, cwd=REPO_ROOT)


def judge_or_none(wanted: bool):
    """The OpenAI judge when asked for (D-073); a clear message when no key is configured."""
    if not wanted:
        return None
    from vericite.app import logic

    judge = logic.make_judge()
    if judge is None:
        print("--ai-judge needs OPENAI_API_KEY in .env; continuing without it", file=sys.stderr)
    return judge


def with_ai_judge(check, wanted: bool):
    judge = judge_or_none(wanted)
    if judge is None:
        return check
    from vericite.app import logic

    return logic.run_ai_judge(check, judge, lambda done, total: print(f"\rAI second check {done}/{total}", end="",
                                                                      file=sys.stderr, flush=True),
                              scope=cli_scope())


def cli_scope() -> str:
    """--ai-judge is an explicit request: the .env scope, or 'all' when .env says 'off' (D-074)."""
    from vericite.app import logic

    scope = logic.ai_check_scope()
    return "all" if scope == "off" else scope


def check_folder_command(folder: Path, offline: bool, abstracts: Path | None, refresh: bool,
                         device: str | None, output_dir: Path | None, ai_judge: bool = False) -> int:
    """D-070: every .txt/.md/.docx in a folder, one model load. Exit 0 done, 2 bad folder/abstracts
    file or no reports, 3 done but models not installed (no verdicts)."""
    from vericite.app import logic
    from vericite.app.batch import check_folder, report_files
    from vericite.report.check import default_device

    for stream in (sys.stdout, sys.stderr):
        stream.reconfigure(encoding="utf-8", errors="replace")
    if not folder.is_dir() or not report_files(folder):
        print(f"no .txt, .md or .docx reports found in {folder}", file=sys.stderr)
        return 2
    settings = load_settings()
    try:
        resolver = logic.make_resolver(settings.data_dir, offline, abstracts.read_bytes() if abstracts else None, refresh)
    except (OSError, ValueError) as error:
        print(f"cannot_read: {error}", file=sys.stderr)
        return 2
    pipeline, models = logic.load_pipeline(settings.checkpoint_dir, device or default_device())
    if not models.available:
        print(f"{models.detail['error']}: {models.detail['cause']}", file=sys.stderr)
    output_dir = output_dir or settings.reports_dir / "batch" / folder.resolve().name
    judge = judge_or_none(ai_judge and models.available and not offline)
    rows = check_folder(folder, output_dir, resolver, pipeline, models, progress=lambda text: print(text, file=sys.stderr),
                        judge=judge, judge_scope=cli_scope())
    print(f"{sum(r['status'].startswith('checked') for r in rows)} of {len(rows)} reports checked; "
          f"results and summary.csv / summary.md in {output_dir}")
    return 0 if models.available else 3


def clear_paper_cache() -> int:
    from vericite.lookup.cache import cache_path, clear_cache

    data_dir = load_settings().data_dir
    print(f"deleted {cache_path(data_dir)}" if clear_cache(data_dir) else "no cache file to delete")
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m vericite")
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("info", help="show version and settings (health check)")
    extract_parser = commands.add_parser("extract", help="read a report file (.txt/.md/.docx) and print its text blocks as JSON")
    extract_parser.add_argument("file", type=Path)
    parse_parser = commands.add_parser("parse-report", help="map cited sentences to numbered references (no network, no models)")
    parse_parser.add_argument("file", type=Path)
    lookup_parser = commands.add_parser("lookup-report", help="map citations, then find each cited paper and its abstract (Semantic Scholar; no models)")
    lookup_parser.add_argument("file", type=Path)
    lookup_parser.add_argument("--offline", action="store_true", help="no network: use only the cache and --abstracts")
    lookup_parser.add_argument("--abstracts", type=Path, help="JSON {doi: {title, abstract, year}} you supply")
    lookup_parser.add_argument("--refresh", action="store_true", help="ignore cached answers and fetch again")
    check_parser = commands.add_parser("check-report", help="read, map, look up and verify a report with the Phase 6 models (JSON)")
    check_parser.add_argument("file", type=Path)
    check_parser.add_argument("--offline", action="store_true", help="no network: use only the cache and --abstracts")
    check_parser.add_argument("--abstracts", type=Path, help="JSON {doi: {title, abstract, year}} you supply")
    check_parser.add_argument("--refresh", action="store_true", help="ignore cached answers and fetch again")
    check_parser.add_argument("--device", choices=("cpu", "cuda"), help="default: cuda if available, else cpu")
    check_parser.add_argument("--output", type=Path, help="write the JSON here instead of printing it")
    check_parser.add_argument("--ai-judge", action="store_true",
                              help="D-073: send doubtful rows (sentence + abstract) to OpenAI; it may replace the verdict")
    app_parser = commands.add_parser("app", help="start the local VeriCite app in your browser (Streamlit, localhost only)")
    app_parser.add_argument("--port", type=int, default=8501)
    app_parser.add_argument("--dry-run", action="store_true", help="print the Streamlit command instead of running it")
    folder_parser = commands.add_parser("check-folder", help="check every .txt/.md/.docx report in a folder; HTML per report + summary table")
    folder_parser.add_argument("folder", type=Path)
    folder_parser.add_argument("--offline", action="store_true", help="no network: use only the cache and --abstracts")
    folder_parser.add_argument("--abstracts", type=Path, help="JSON {doi: {title, abstract, year}} you supply")
    folder_parser.add_argument("--refresh", action="store_true", help="ignore cached answers and fetch again")
    folder_parser.add_argument("--device", choices=("cpu", "cuda"), help="default: cuda if available, else cpu")
    folder_parser.add_argument("--output-dir", type=Path, help="default: reports/generated/batch/<folder name>")
    folder_parser.add_argument("--ai-judge", action="store_true",
                               help="D-073: send doubtful rows (sentence + abstract) to OpenAI; it may replace the verdict")
    commands.add_parser("clear-cache", help="delete the local paper cache (data/cache/papers.sqlite)")
    commands.add_parser("download", help="download SciFact and HealthVer into data/raw")
    commands.add_parser("prepare", help="validate raw data, split, build examples")
    commands.add_parser("baselines", help="run non-neural baselines + BM25 on the validation split")
    commands.add_parser("gate", help="measure GPU memory/speed for the rationale selector (D-003); keeps no weights")
    commands.add_parser("smoke-rationale", help="tiny end-to-end check of the rationale selector; keeps no weights")
    commands.add_parser("build-hard-nei", help="write train_label_hard_nei.jsonl (train split only, D-035)")
    commands.add_parser("smoke-label", help="tiny end-to-end check of the label predictor; keeps no weights")
    train_label = commands.add_parser("train-label", help="train the label predictor (validation split only)")
    train_label.add_argument("--config", type=Path, help="default: configs/label_predictor.json")
    evaluate_label = commands.add_parser("evaluate-label", help="Phase 5 comparison: gold vs selected evidence, NLI-transfer vs fine-tuned")
    evaluate_label.add_argument("--label-model", help="folder name under checkpoints/finetuned/")
    evaluate_label.add_argument("--name", help="output folder name under reports/generated/experiments/")
    commands.add_parser("evaluate-pipeline", help="Phase 6: two-model pipeline on validation (oracle + BM25) and HealthVer dev")
    commands.add_parser("build-mixed-label-data", help="D-071: SciFact train + HealthVer train label examples in one file")
    healthver_dev = commands.add_parser("evaluate-healthver-dev", help="D-071: Phase 6 HealthVer dev settings for any label model")
    healthver_dev.add_argument("--label-model", required=True, help="folder name under checkpoints/finetuned/")
    ai_eval = commands.add_parser("evaluate-ai-check", help="D-075: model vs model + OpenAI second check on development data (uses the API)")
    ai_eval.add_argument("--healthver-sample", type=int, default=500)
    commands.add_parser("calibrate", help="fit temperature scaling on validation outputs of Phase 6; writes configs/calibration.json (D-069)")
    commands.add_parser("train-rationale", help="train the rationale selector (validation split only)")

    args = parser.parse_args(argv)
    if args.command == "info":
        return show_info()
    if args.command == "extract":
        return extract_report(args.file)
    if args.command == "parse-report":
        return extract_report(args.file, map_citations=True)
    if args.command == "lookup-report":
        return lookup_report(args.file, args.offline, args.abstracts, args.refresh)
    if args.command == "check-report":
        return check_report_command(args.file, args.offline, args.abstracts, args.refresh, args.device, args.output,
                                    args.ai_judge)
    if args.command == "app":
        return app_command(args.port, args.dry_run)
    if args.command == "check-folder":
        return check_folder_command(args.folder, args.offline, args.abstracts, args.refresh, args.device, args.output_dir,
                                    args.ai_judge)
    if args.command == "clear-cache":
        return clear_paper_cache()
    if args.command == "download":
        return download()
    if args.command == "prepare":
        return prepare()
    if args.command == "baselines":
        return baselines()
    if args.command == "gate":
        return gate()
    if args.command == "smoke-rationale":
        return smoke()
    if args.command == "build-hard-nei":
        return run_json("vericite.data.prepare", "build_hard_nei")
    if args.command == "smoke-label":
        return run_json("vericite.train_label", "smoke")
    if args.command == "train-label":
        return run_json("vericite.train_label", "train", **({"config_path": args.config} if args.config else {}))
    if args.command == "evaluate-label":
        options = {"label_model": args.label_model, "name": args.name}
        return run_json("vericite.label_experiment", "run_label_evaluation", **{k: v for k, v in options.items() if v})
    if args.command == "evaluate-pipeline":
        return run_json("vericite.pipeline_experiment", "run_pipeline_evaluation")
    if args.command == "build-mixed-label-data":
        return run_json("vericite.label_retraining", "build_mixed_label_data")
    if args.command == "evaluate-healthver-dev":
        return run_json("vericite.label_retraining", "evaluate_healthver_dev", label_model=args.label_model)
    if args.command == "evaluate-ai-check":
        return run_json("vericite.ai_check_evaluation", "run_ai_check_evaluation", healthver_sample=args.healthver_sample)
    if args.command == "calibrate":
        return run_json("vericite.calibration", "run_calibration")
    if args.command == "train-rationale":
        return train_rationale()
    return 1


if __name__ == "__main__":
    sys.exit(main())
