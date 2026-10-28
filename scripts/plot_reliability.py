"""Reliability diagram for the label predictor's scores, raw vs temperature-scaled (D-069).

    python scripts/plot_reliability.py

Reads reports/generated/experiments/calibration_label_predictor/metrics.json and writes
reliability_label_predictor.png / .svg / .csv into reports/generated/figures/. Two panels with the
same axes: SciFact validation (cited papers, out-of-fold) and HealthVer dev (never used for fitting).
A perfectly calibrated model lies on the dashed diagonal: among predictions made with 80 % confidence,
80 % are right. Points show bins with at least one prediction; the number next to a point is its count.

Style follows the project's chart rules (see plot_threshold_sweep.py): one y-axis per panel, 2px
lines, markers with a surface ring, a legend plus distinct marker shapes, text in ink colours.
"""

import csv
import json
import sys
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

REPO_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO_ROOT))
from vericite.calibration import OUT_NAME  # noqa: E402
from vericite.config import load_settings  # noqa: E402

SURFACE, INK, INK_SECONDARY, MUTED, GRID, AXIS = "#fcfcfb", "#0b0b0b", "#52514e", "#898781", "#e1e0d9", "#c3c2b7"
SERIES = [("raw", "Raw scores", "#2a78d6", "o"), ("calibrated", "Temperature-scaled", "#eb6834", "s")]


def panels(metrics: dict) -> list[tuple[str, dict]]:
    chosen = metrics["chosen_pool_cited"]
    return [("SciFact validation, cited papers (out-of-fold)", chosen["scifact_validation_5fold_grouped_by_claim"]),
            ("HealthVer dev (not used for fitting)", chosen["healthver_dev_selected_evidence"])]


def write_table(metrics: dict, path: Path) -> None:
    with path.open("w", newline="", encoding="utf-8") as file:
        writer = csv.writer(file)
        writer.writerow(["data", "scores", "bin", "count", "accuracy", "mean_confidence", "ece"])
        for title, block in panels(metrics):
            for key, *_ in SERIES:
                for row in block[key]["bins"]:
                    writer.writerow([title, key, row["bin"], row["count"],
                                     "" if row["accuracy"] is None else f"{row['accuracy']:.4f}",
                                     "" if row["mean_confidence"] is None else f"{row['mean_confidence']:.4f}",
                                     f"{block[key]['ece']:.4f}"])


def plot(metrics: dict, out_stem: Path) -> None:
    plt.rcParams.update({"font.family": "DejaVu Sans", "font.size": 10})
    fig, axes = plt.subplots(1, 2, figsize=(10.4, 4.8), dpi=200, facecolor=SURFACE, sharey=True)
    for ax, (title, block) in zip(axes, panels(metrics)):
        ax.set_facecolor(SURFACE)
        ax.plot([0, 1], [0, 1], color=MUTED, linewidth=1.2, linestyle=(0, (4, 3)), label="Perfect calibration", zorder=1)
        for key, label, colour, marker in SERIES:
            rows = [r for r in block[key]["bins"] if r["count"]]
            x, y = [r["mean_confidence"] for r in rows], [r["accuracy"] for r in rows]
            ax.plot(x, y, color=colour, linewidth=2, marker=marker, markersize=7, markerfacecolor=colour,
                    markeredgecolor=SURFACE, markeredgewidth=1.5, solid_joinstyle="round",
                    label=f"{label} (ECE {block[key]['ece']:.3f})", zorder=3)
            for r, xi, yi in zip(rows, x, y):
                ax.annotate(str(r["count"]), xy=(xi, yi), xytext=(5, -10), textcoords="offset points",
                            fontsize=7, color=INK_SECONDARY)
        ax.set_title(title, color=INK, fontsize=10, loc="left")
        ax.set_xlabel("Model confidence (top score)", color=INK_SECONDARY)
        ax.set_xlim(0, 1.02)
        ax.set_ylim(0, 1.02)
        ax.grid(color=GRID, linewidth=0.8)
        for side in ("top", "right"):
            ax.spines[side].set_visible(False)
        for side in ("left", "bottom"):
            ax.spines[side].set_color(AXIS)
        ax.tick_params(colors=INK_SECONDARY)
        ax.legend(frameon=False, loc="upper left", labelcolor=INK, fontsize=8)
    axes[0].set_ylabel("Share of predictions that were right", color=INK_SECONDARY)
    fig.suptitle(f"Label predictor calibration — temperature T = {metrics['temperature']:.2f} "
                 "(fitted on SciFact validation, cited papers)", color=INK, fontsize=11, x=0.01, ha="left")
    fig.tight_layout()
    for ext in ("png", "svg"):
        fig.savefig(out_stem.with_suffix(f".{ext}"), facecolor=SURFACE)
    plt.close(fig)


def main() -> None:
    settings = load_settings()
    metrics = json.loads((settings.reports_dir / "experiments" / OUT_NAME / "metrics.json").read_text(encoding="utf-8"))
    figures = settings.reports_dir / "figures"
    figures.mkdir(parents=True, exist_ok=True)
    stem = figures / "reliability_label_predictor"
    write_table(metrics, stem.with_suffix(".csv"))
    plot(metrics, stem)
    print(f"written {stem}.png, .svg, .csv")


if __name__ == "__main__":
    main()
