"""Command line entry point: `python -m vericite <command>`.

Phase 1 has one command, `info`, which acts as the project's health check: it shows
the version and resolved settings and confirms no heavy ML library was imported.
"""

import argparse
import sys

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


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m vericite")
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("info", help="show version and settings (health check)")
    commands.add_parser("download", help="download SciFact and HealthVer into data/raw")
    commands.add_parser("prepare", help="validate raw data, split, build examples")
    commands.add_parser("baselines", help="run non-neural baselines + BM25 on the validation split")

    args = parser.parse_args(argv)
    if args.command == "info":
        return show_info()
    if args.command == "download":
        return download()
    if args.command == "prepare":
        return prepare()
    if args.command == "baselines":
        return baselines()
    return 1


if __name__ == "__main__":
    sys.exit(main())
