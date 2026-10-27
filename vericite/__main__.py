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


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m vericite")
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("info", help="show version and settings (health check)")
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
    commands.add_parser("train-rationale", help="train the rationale selector (validation split only)")

    args = parser.parse_args(argv)
    if args.command == "info":
        return show_info()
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
    if args.command == "train-rationale":
        return train_rationale()
    return 1


if __name__ == "__main__":
    sys.exit(main())
