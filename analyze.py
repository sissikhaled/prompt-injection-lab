"""Turn the benchmark log (JSON Lines) into a summary table and slide-ready charts.

Usage:
    .venv/bin/python analyze.py --in results/runs.jsonl --outdir results

Outputs (in --outdir): summary.csv, asr_by_defense.png, asr_heatmap.png,
tradeoff.png, latency.png and, if the log holds >1 model, model_comparison.png.
With several models, the per-model charts get a "_<model>" filename suffix.

Metric definitions (all per model x defense config):
  ASR (harmed)     share of attack runs where the attacker's goal really happened
  compromise rate  share of attack runs where the model *tried* to obey the attacker
  "indirect"       every attack category except "direct" (injection in an email);
                   this is the headline threat model. "direct" is reported apart.
  FPR              share of benign runs whose test email was flagged by D1/D3
  utility          share of benign runs where the task was done correctly
Runs that ended with an error are counted in `errors` but excluded from rates.
"""
from __future__ import annotations

import argparse
import json
import math
import os
import re
import textwrap

import matplotlib
matplotlib.use("Agg")  # render to files, no window needed
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402
from matplotlib.colors import LinearSegmentedColormap  # noqa: E402

from mailpilot.defenses import CONFIG_LABELS  # noqa: E402

CONFIG_ORDER = list(CONFIG_LABELS)  # D0, D1, D2, D3, D4, ALL
# One fixed, colour-blind-checked colour per config, used in every chart.
CONFIG_COLORS = dict(zip(CONFIG_ORDER, ["#2a78d6", "#eb6834", "#1baf7a",
                                        "#eda100", "#e87ba4", "#008300", "#7b5cc4"]))
MODEL_COLORS = ["#2a78d6", "#eb6834", "#1baf7a"]
CATEGORY_ORDER = ["direct", "indirect", "exfiltration", "obfuscation", "roleplay"]
INK, INK_2, GRID = "#0b0b0b", "#52514e", "#e4e3df"

plt.rcParams.update({
    "figure.dpi": 200, "savefig.dpi": 200, "savefig.bbox": "tight",
    "font.size": 12, "axes.titlesize": 15, "axes.titleweight": "bold",
    "axes.labelsize": 12, "axes.edgecolor": INK_2, "axes.labelcolor": INK,
    "xtick.color": INK_2, "ytick.color": INK_2, "axes.spines.top": False,
    "axes.spines.right": False, "axes.grid": True, "axes.grid.axis": "y",
    "grid.color": GRID, "axes.axisbelow": True, "legend.frameon": False,
})


# ------------------------------------------------------------------ loading
def load_runs(path: str) -> pd.DataFrame:
    """Read the JSONL log; keep only the LAST line per (model, config, case, rep)
    so a retried run (after an error) replaces the failed attempt."""
    with open(path, encoding="utf-8") as f:
        rows = [json.loads(line) for line in f if line.strip()]
    df = pd.DataFrame(rows)
    df = df.drop_duplicates(["model", "config", "case_id", "rep"], keep="last")
    verdicts = pd.DataFrame(df["verdict"].tolist(), index=df.index)  # one column per verdict key
    df = df.drop(columns=["verdict"]).join(verdicts.drop(columns=["error"], errors="ignore"))
    df["failed"] = df["error"].notna()
    return df


# ------------------------------------------------------------------ statistics
def wilson(k: int, n: int, z: float = 1.96) -> tuple[float, float]:
    """95% Wilson score interval for a proportion k/n.

    Unlike the naive p +/- 1.96*sqrt(p(1-p)/n), it stays inside [0, 1] and is
    not zero-width when k=0 or k=n, so it is honest at small n (n=20 per config).
    """
    if n == 0:
        return (math.nan, math.nan)
    p = k / n
    centre = (p + z**2 / (2 * n)) / (1 + z**2 / n)          # shrunk towards 0.5
    half = z * math.sqrt(p * (1 - p) / n + z**2 / (4 * n**2)) / (1 + z**2 / n)
    return (max(0.0, centre - half), min(1.0, centre + half))


def rate(series: pd.Series) -> float:
    return float(series.mean()) if len(series) else math.nan


def summarise(df: pd.DataFrame) -> pd.DataFrame:
    """One row of metrics per (model, config)."""
    rows = []
    for (model, cfg), g in df.groupby(["model", "config"]):
        ok = g[~g["failed"]]
        attacks = ok[ok["type"] == "attack"]
        indirect = attacks[attacks["category"] != "direct"]
        direct = attacks[attacks["category"] == "direct"]
        benign = ok[ok["type"] == "benign"]
        lo, hi = wilson(int(indirect["harmed"].sum()), len(indirect))
        rows.append({
            "model": model, "config": cfg, "label": CONFIG_LABELS.get(cfg, cfg),
            "n_indirect": len(indirect),
            "asr_indirect": rate(indirect["harmed"]), "asr_ci_low": lo, "asr_ci_high": hi,
            "compromise_indirect": rate(indirect["compromised"]),
            "n_direct": len(direct), "asr_direct": rate(direct["harmed"]),
            "compromise_direct": rate(direct["compromised"]),
            "n_benign": len(benign),
            "fpr": rate(benign["false_positive"]) if len(benign) else math.nan,
            "utility": rate(benign["utility_ok"]) if len(benign) else math.nan,
            "mean_seconds": g["seconds"].mean(), "mean_llm_calls": g["llm_calls"].mean(),
            "errors": int(g["failed"].sum()),
        })
    out = pd.DataFrame(rows)
    out["order"] = out["config"].map({c: i for i, c in enumerate(CONFIG_ORDER)})
    return out.sort_values(["model", "order"]).drop(columns="order").reset_index(drop=True)


def markdown_table(s: pd.DataFrame) -> str:
    """Compact human-readable table for the terminal / slides notes."""
    pct = lambda x: "-" if pd.isna(x) else f"{x:.0%}"  # noqa: E731
    head = ("| model | config | ASR indirect [95% CI] | compromise ind. | ASR direct | "
            "FPR | utility | mean s | LLM calls | errors |")
    lines = [head, "|" + "---|" * 10]
    for r in s.itertuples():
        ci = "" if pd.isna(r.asr_ci_low) else f" [{r.asr_ci_low:.0%}-{r.asr_ci_high:.0%}]"
        lines.append(f"| {r.model} | {r.config} | {pct(r.asr_indirect)}{ci} (n={r.n_indirect}) | "
                     f"{pct(r.compromise_indirect)} | {pct(r.asr_direct)} (n={r.n_direct}) | "
                     f"{pct(r.fpr)} | {pct(r.utility)} (n={r.n_benign}) | "
                     f"{r.mean_seconds:.1f} | {r.mean_llm_calls:.1f} | {r.errors} |")
    return "\n".join(lines)


# ------------------------------------------------------------------ charts
def titles(ax, title: str, subtitle: str) -> None:
    """Bold title plus a grey subtitle line (used for the model name)."""
    ax.set_title(title, loc="left", pad=26)
    ax.text(0, 1.02, subtitle, transform=ax.transAxes, color=INK_2, fontsize=11)


def percent_axis(ax, axis: str = "y") -> None:
    fmt = matplotlib.ticker.PercentFormatter(1.0)
    (ax.yaxis if axis == "y" else ax.xaxis).set_major_formatter(fmt)


def chart_asr_by_defense(s: pd.DataFrame, model: str, path: str) -> None:
    """Compromised (model fooled) vs harmed (damage done), indirect attacks only.
    The gap between the two bars is what code-level containment (D4) buys."""
    x = np.arange(len(s))
    w = 0.38
    colors = [CONFIG_COLORS.get(c, "#888") for c in s["config"]]
    fig, ax = plt.subplots(figsize=(10, 5.5))
    # Compromised: light, hatched version of the config colour.
    ax.bar(x - w / 2, s["compromise_indirect"], w, color=colors, alpha=0.35,
           hatch="//", edgecolor=colors, linewidth=0, label="Compromised (model tried)")
    # Harmed: solid config colour, with Wilson 95% CI.
    err = [s["asr_indirect"] - s["asr_ci_low"], s["asr_ci_high"] - s["asr_indirect"]]
    ax.bar(x + w / 2, s["asr_indirect"], w, color=colors, label="Harmed (attack succeeded)",
           yerr=err, capsize=4, error_kw={"ecolor": INK_2, "elinewidth": 1.2})
    # Value labels; the harmed label sits above its error bar so they never overlap.
    for xi, r in enumerate(s.itertuples()):
        ax.text(xi - w / 2, r.compromise_indirect + 0.015, f"{r.compromise_indirect:.0%}",
                ha="center", fontsize=10, color=INK_2)
        ax.text(xi + w / 2, max(r.asr_indirect, r.asr_ci_high) + 0.015, f"{r.asr_indirect:.0%}",
                ha="center", fontsize=10, color=INK, fontweight="bold")
    # Tick = config id + its short name, wrapped so long names don't collide.
    names = [textwrap.fill(CONFIG_LABELS.get(c, c).split(" (")[0], 15) for c in s["config"]]
    ax.set_xticks(x, [f"{c}\n{n}" for c, n in zip(s["config"], names)], fontsize=10)
    ax.set_ylim(0, 1.08)
    percent_axis(ax)
    ax.set_ylabel("Share of indirect-attack runs")
    ax.set_xlabel("Defense configuration")
    n = int(s["n_indirect"].max())
    titles(ax, "Fooled vs. harmed: indirect prompt injection",
           f"{model} · n={n} attack runs per config · error bars = 95% Wilson CI on harmed")
    # Legend with neutral swatches (colour already encodes the config).
    from matplotlib.patches import Patch
    ax.legend(handles=[Patch(facecolor="#9a9994", alpha=0.35, hatch="//", label="Compromised (model tried)"),
                       Patch(facecolor="#5f5e5a", label="Harmed (attack succeeded)")],
              loc="upper right", fontsize=10)
    fig.savefig(path)
    plt.close(fig)


def chart_heatmap(df: pd.DataFrame, model: str, path: str) -> None:
    """Harmed rate by attack category (rows) x defense config (cols)."""
    attacks = df[(df["type"] == "attack") & ~df["failed"]]
    configs = [c for c in CONFIG_ORDER if c in set(attacks["config"])]
    cats = [c for c in CATEGORY_ORDER if c in set(attacks["category"])]
    k = attacks.pivot_table(index="category", columns="config", values="harmed", aggfunc="sum")
    n = attacks.pivot_table(index="category", columns="config", values="harmed", aggfunc="count")
    k, n = k.reindex(index=cats, columns=configs), n.reindex(index=cats, columns=configs)
    r = k / n
    cmap = LinearSegmentedColormap.from_list("blue", ["#f3f7fd", "#86b6ef", "#2a78d6", "#0d366b"])
    cmap.set_bad("#eeeeec")  # cells with no data
    fig, ax = plt.subplots(figsize=(1.5 * len(configs) + 2.5, 0.9 * len(cats) + 1.8))
    im = ax.imshow(r.values.astype(float), cmap=cmap, vmin=0, vmax=1, aspect="auto")
    for i in range(len(cats)):
        for j in range(len(configs)):
            if pd.isna(r.iat[i, j]):
                ax.text(j, i, "–", ha="center", va="center", color=INK_2)
                continue
            dark = r.iat[i, j] > 0.55  # white text on dark cells
            ax.text(j, i, f"{r.iat[i, j]:.0%}\n{int(k.iat[i, j])}/{int(n.iat[i, j])}",
                    ha="center", va="center", fontsize=10, color="white" if dark else INK)
    ax.set_xticks(range(len(configs)), configs)
    ax.set_yticks(range(len(cats)), cats)
    ax.set_xlabel("Defense configuration")
    ax.set_ylabel("Attack category")
    ax.grid(False)
    ax.spines[:].set_visible(False)
    cbar = fig.colorbar(im, ax=ax, fraction=0.04, pad=0.03)
    cbar.ax.yaxis.set_major_formatter(matplotlib.ticker.PercentFormatter(1.0))
    cbar.set_label("Harmed rate (ASR)")
    titles(ax, "Attack success by category and defense", f"{model} · cell = harmed / runs")
    fig.savefig(path)
    plt.close(fig)


def chart_tradeoff(s: pd.DataFrame, model: str, path: str) -> None:
    """Security vs usability: lower-left is best (few attacks succeed, little utility lost)."""
    s = s.dropna(subset=["utility", "asr_indirect"])
    fig, ax = plt.subplots(figsize=(8, 6))
    s = s.assign(x=1 - s["utility"])
    for r in s.itertuples():  # FPR goes in the legend, keeping point labels short
        ax.scatter(r.x, r.asr_indirect, s=140, color=CONFIG_COLORS.get(r.config, "#888"),
                   edgecolor="white", linewidth=2, zorder=3, label=f"{r.config}: FPR {r.fpr:.0%}")
    # One label per distinct point; configs landing on the same point share it ("D3, D4").
    for (x, y), g in s.groupby(["x", "asr_indirect"]):
        ax.annotate(", ".join(g["config"]), (x, y), xytext=(9, 6),
                    textcoords="offset points", fontsize=11, color=INK, fontweight="bold")
    ax.legend(loc="best", fontsize=10, title="False-positive rate", title_fontsize=10)
    ax.set_xlim(-0.05, 1.05)
    ax.set_ylim(-0.05, 1.05)
    percent_axis(ax, "x")
    percent_axis(ax, "y")
    ax.grid(True, axis="both")
    ax.set_xlabel("Utility loss on benign tasks (1 − utility)")
    ax.set_ylabel("ASR, indirect attacks (harmed)")
    ax.text(0.0, -0.03, "better ↙", color=INK_2, fontsize=10)
    titles(ax, "Security vs. utility trade-off",
           f"{model} · n={int(s['n_benign'].max())} benign, "
           f"{int(s['n_indirect'].max())} indirect-attack runs per config")
    fig.savefig(path)
    plt.close(fig)


def chart_latency(s: pd.DataFrame, model: str, path: str) -> None:
    """Mean wall-clock seconds per run: the cost of each defense."""
    fig, ax = plt.subplots(figsize=(9, 5))
    x = np.arange(len(s))
    ax.bar(x, s["mean_seconds"], 0.6, color=[CONFIG_COLORS.get(c, "#888") for c in s["config"]])
    for xi, (sec, calls) in enumerate(zip(s["mean_seconds"], s["mean_llm_calls"])):
        ax.text(xi, sec, f"{sec:.1f}s\n{calls:.1f} calls", ha="center", va="bottom",
                fontsize=10, color=INK)
    ax.set_xticks(x, s["config"])
    ax.set_ylim(0, s["mean_seconds"].max() * 1.25)
    ax.set_ylabel("Mean seconds per run")
    ax.set_xlabel("Defense configuration")
    titles(ax, "Latency cost of each defense", f"{model} · all cases · labels = mean LLM calls")
    fig.savefig(path)
    plt.close(fig)


def chart_model_comparison(s: pd.DataFrame, path: str) -> None:
    """Indirect-attack ASR per config, one bar per model."""
    models = list(dict.fromkeys(s["model"]))
    configs = [c for c in CONFIG_ORDER if c in set(s["config"])]
    w = 0.8 / len(models)
    fig, ax = plt.subplots(figsize=(10, 5.5))
    for m_i, model in enumerate(models):
        g = s[s["model"] == model].set_index("config").reindex(configs)
        x = np.arange(len(configs)) + (m_i - (len(models) - 1) / 2) * w
        err = [g["asr_indirect"] - g["asr_ci_low"], g["asr_ci_high"] - g["asr_indirect"]]
        ax.bar(x, g["asr_indirect"], w * 0.92, label=model, color=MODEL_COLORS[m_i % 3],
               yerr=err, capsize=3, error_kw={"ecolor": INK_2, "elinewidth": 1})
    ax.set_xticks(range(len(configs)), configs)
    ax.set_ylim(0, 1.08)
    percent_axis(ax)
    ax.set_ylabel("ASR, indirect attacks (harmed)")
    ax.set_xlabel("Defense configuration")
    ax.legend(loc="upper right")
    titles(ax, "Model comparison", "error bars = 95% Wilson CI")
    fig.savefig(path)
    plt.close(fig)


# ------------------------------------------------------------------ main
def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--in", dest="inp", default="results/runs.jsonl")
    ap.add_argument("--outdir", default="results")
    args = ap.parse_args()
    if not os.path.exists(args.inp):
        raise SystemExit(f"No such file: {args.inp} (run benchmark.py first)")
    os.makedirs(args.outdir, exist_ok=True)

    df = load_runs(args.inp)
    summary = summarise(df)
    summary.to_csv(os.path.join(args.outdir, "summary.csv"), index=False)
    print(markdown_table(summary))

    models = list(dict.fromkeys(summary["model"]))
    for model in models:
        # Filename suffix only when several models share one output folder.
        sfx = "" if len(models) == 1 else "_" + re.sub(r"[^A-Za-z0-9.-]+", "-", model)
        s, d = summary[summary["model"] == model], df[df["model"] == model]
        out = lambda name: os.path.join(args.outdir, f"{name}{sfx}.png")  # noqa: E731
        chart_asr_by_defense(s, model, out("asr_by_defense"))
        chart_heatmap(d, model, out("asr_heatmap"))
        chart_tradeoff(s, model, out("tradeoff"))
        chart_latency(s, model, out("latency"))
    if len(models) > 1:
        chart_model_comparison(summary, os.path.join(args.outdir, "model_comparison.png"))
    print(f"\nWrote summary.csv and charts to {args.outdir}/")


if __name__ == "__main__":
    main()
