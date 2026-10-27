"""Plot precision, recall and F1 against the evidence threshold (validation split).

    python scripts/plot_threshold_sweep.py [experiment_dir]

Reads <experiment_dir>/metrics.json (threshold_sweep_best_epoch, threshold, best_epoch)
and writes threshold_sweep.png, threshold_sweep.svg and threshold_sweep.csv (the same
numbers as a table) into reports/generated/figures/.

Style follows the project's chart rules: one y-axis, 2px lines, >= 8px markers with
a surface ring, solid hairline grid, a legend plus direct labels and distinct marker
shapes so identity never depends on colour alone, text in ink colours (not series colours).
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
from vericite.config import load_settings  # noqa: E402

SURFACE, INK, INK_SECONDARY, MUTED, GRID, AXIS = "#fcfcfb", "#0b0b0b", "#52514e", "#898781", "#e1e0d9", "#c3c2b7"
SERIES = [  # (metric key, label, colour, marker) — validated categorical slots 1-3
    ("rationale_selection_precision", "Precision", "#2a78d6", "o"),
    ("rationale_selection_recall", "Recall", "#eb6834", "s"),
    ("rationale_selection_f1", "F1", "#1baf7a", "^"),
]


def load_sweep(experiment_dir: Path) -> tuple[list[dict], float, int]:
    metrics = json.loads((experiment_dir / "metrics.json").read_text(encoding="utf-8"))
    return metrics["threshold_sweep_best_epoch"], metrics["threshold"], metrics["best_epoch"]


def write_table(sweep: list[dict], path: Path) -> None:
    with path.open("w", newline="", encoding="utf-8") as file:
        writer = csv.writer(file)
        writer.writerow(["threshold", "precision", "recall", "f1"])
        for row in sweep:
            writer.writerow([row["threshold"]] + [f"{row[key]:.4f}" for key, *_ in SERIES])


def plot(sweep: list[dict], chosen: float, epoch: int, out_stem: Path) -> None:
    plt.rcParams.update({"font.family": "DejaVu Sans", "font.size": 10})
    fig, ax = plt.subplots(figsize=(7.2, 4.4), dpi=200, facecolor=SURFACE)
    ax.set_facecolor(SURFACE)
    thresholds = [row["threshold"] for row in sweep]

    for key, label, colour, marker in SERIES:
        values = [row[key] for row in sweep]
        ax.plot(thresholds, values, color=colour, linewidth=2, solid_joinstyle="round", solid_capstyle="round",
                marker=marker, markersize=6, markerfacecolor=colour, markeredgecolor=SURFACE, markeredgewidth=1.5,
                label=label, zorder=3)
        ax.annotate(label, xy=(thresholds[-1], values[-1]), xytext=(8, 0), textcoords="offset points",
                    va="center", color=INK_SECONDARY, fontsize=9)

    best = next(row for row in sweep if row["threshold"] == chosen)
    ax.axvline(chosen, color=AXIS, linewidth=1, zorder=1)
    ax.plot([chosen], [best["rationale_selection_f1"]], marker="^", markersize=10, color=SERIES[2][2],
            markeredgecolor=INK, markeredgewidth=1.2, zorder=4)
    ax.text(chosen + 0.012, 0.965, f"chosen threshold {chosen:.2f} (highest F1 = {best['rationale_selection_f1']:.3f})",
            color=INK, fontsize=9, va="top")

    ax.set_xlim(0, 1.0)
    ax.set_ylim(0, 1.0)
    ax.set_xticks([0, 0.2, 0.4, 0.6, 0.8, 1.0])
    ax.set_xlabel("Evidence threshold (sentence kept if score ≥ threshold; at most 3 per abstract)", color=INK_SECONDARY)
    ax.set_ylabel("Score", color=INK_SECONDARY)
    ax.grid(axis="y", color=GRID, linewidth=0.8, linestyle="-")
    ax.set_axisbelow(True)
    for side in ("top", "right", "left"):
        ax.spines[side].set_visible(False)
    ax.spines["bottom"].set_color(AXIS)
    ax.tick_params(colors=MUTED, length=0)
    ax.legend(loc="lower left", frameon=False, labelcolor=INK_SECONDARY, ncols=3)
    fig.suptitle("Rationale selector: threshold sweep", x=0.06, ha="left", color=INK, fontsize=12, fontweight="bold")
    ax.set_title(f"Our validation split (163 claims), epoch {epoch}; not the held-out test set",
                 loc="left", color=INK_SECONDARY, fontsize=9)
    fig.tight_layout()
    for suffix in (".png", ".svg"):
        fig.savefig(out_stem.with_suffix(suffix), facecolor=SURFACE)
    plt.close(fig)


def main() -> int:
    settings = load_settings()
    experiment_dir = Path(sys.argv[1]) if len(sys.argv) > 1 else settings.reports_dir / "experiments" / "phase4_rationale_selector_seed42"
    out_dir = settings.reports_dir / "figures"
    out_dir.mkdir(parents=True, exist_ok=True)
    sweep, chosen, epoch = load_sweep(experiment_dir)
    write_table(sweep, out_dir / "threshold_sweep.csv")
    plot(sweep, chosen, epoch, out_dir / "threshold_sweep")
    print(f"written: {out_dir / 'threshold_sweep.png'}, .svg, .csv")
    return 0


if __name__ == "__main__":
    sys.exit(main())
