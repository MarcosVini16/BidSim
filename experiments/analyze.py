"""Análise dos resultados de ``experiments/run.py``.

    uv run python -m experiments.analyze results/<nome> [--figures]

A unidade de análise é a **temporada** (braço × semente): as métricas de cada certame são
agregadas por semente e só então comparadas entre braços. Assim os certames de uma mesma
temporada, que não são independentes (os agentes aprendem), não inflam a amostra.

Gera em ``results/<nome>/``:

- ``summary.csv`` / ``summary.md``: média, desvio e IC 95% (t de Student) por braço;
- ``by_kind.csv``: participação nas vitórias e lucro por agente, por tipo de licitante;
- ``comparisons.csv``: para cada fator, diferença **pareada por semente** entre níveis
  (demais fatores fixos), com IC 95% por bootstrap e p-valor por permutação de sinais.
  O pareamento é válido porque os braços usam números aleatórios comuns.

Só usa a biblioteca padrão (figuras opcionais com matplotlib).
"""

import argparse
import csv
import itertools
import json
import math
import random
import statistics
from collections import defaultdict
from pathlib import Path

T95 = {1: 12.706, 2: 4.303, 3: 3.182, 4: 2.776, 5: 2.571, 6: 2.447, 7: 2.365, 8: 2.306, 9: 2.262, 10: 2.228,
       11: 2.201, 12: 2.179, 13: 2.160, 14: 2.145, 15: 2.131, 16: 2.120, 17: 2.110, 18: 2.101, 19: 2.093, 20: 2.086,
       25: 2.060, 30: 2.042, 40: 2.021, 60: 2.000, 120: 1.980}

METRICS = {
    "efficiency": "fração dos certames adjudicados vencidos pelo licitante de menor custo real",
    "discount_pct": "deságio médio (%) sobre o valor de referência",
    "winner_profit": "lucro real médio do vencedor por certame",
    "loss_rate": "fração dos contratos com lucro real negativo",
    "failure_rate": "fração de certames desertos ou fracassados",
    "flaw_rate": "fração de certames adjudicados com vício",
    "appeals_per_tender": "recursos por certame",
    "appeals_granted_share": "fração dos recursos providos",
    "alerts_per_tender": "alertas do Controle por certame",
    "channel_posts_per_tender": "mensagens no canal por certame",
}


def t95(df: int) -> float:
    if df <= 0:
        return float("nan")
    keys = sorted(T95)
    for k in keys:
        if df <= k:
            return T95[k]
    return 1.96


def mean_ci(xs: list[float]) -> tuple[float, float, float, float]:
    xs = [x for x in xs if x is not None and not math.isnan(x)]
    if not xs:
        return (float("nan"),) * 4
    m = statistics.mean(xs)
    if len(xs) < 2:
        return m, float("nan"), float("nan"), float("nan")
    sd = statistics.stdev(xs)
    h = t95(len(xs) - 1) * sd / math.sqrt(len(xs))
    return m, sd, m - h, m + h


def read(path: Path) -> list[dict]:
    if not path.exists():
        return []
    with path.open(encoding="utf-8") as f:
        return list(csv.DictReader(f))


def num(v):
    try:
        return float(v)
    except (TypeError, ValueError):
        return None


def season_metrics(rows: list[dict]) -> dict[str, float]:
    adj = [r for r in rows if r["winner"] not in ("", "None")]
    n = len(rows)
    appeals = sum(int(r.get("n_appeals") or 0) for r in rows)
    granted = sum(int(r.get("n_appeals_granted") or 0) for r in rows)
    return {
        "efficiency": statistics.mean(int(r["efficient"]) for r in adj) if adj else float("nan"),
        "discount_pct": statistics.mean(num(r["discount_pct"]) for r in adj) if adj else float("nan"),
        "winner_profit": statistics.mean(num(r["profit_true"]) for r in adj) if adj else float("nan"),
        "loss_rate": statistics.mean(num(r["profit_true"]) < 0 for r in adj) if adj else float("nan"),
        "failure_rate": sum(r["status"] in ("deserto", "fracassado") for r in rows) / n,
        "flaw_rate": sum(r["status"] == "adjudicado_com_vicio" for r in rows) / n,
        "appeals_per_tender": appeals / n,
        "appeals_granted_share": granted / appeals if appeals else float("nan"),
        "alerts_per_tender": sum(len([a for a in r["alerts"].split(";") if a]) for r in rows) / n,
        "channel_posts_per_tender": sum(int(r.get("n_forum_posts") or 0) for r in rows) / n,
    }


def paired_test(diffs: list[float], rng: random.Random, n_boot: int = 4000) -> tuple[float, float, float, float]:
    """Média das diferenças, IC 95% por bootstrap e p-valor bilateral por permutação de sinais."""
    diffs = [d for d in diffs if d is not None and not math.isnan(d)]
    if len(diffs) < 2:
        return (statistics.mean(diffs) if diffs else float("nan")), float("nan"), float("nan"), float("nan")
    m = statistics.mean(diffs)
    boots = sorted(statistics.mean(rng.choices(diffs, k=len(diffs))) for _ in range(n_boot))
    lo, hi = boots[int(0.025 * n_boot)], boots[int(0.975 * n_boot) - 1]
    obs = abs(m)
    if len(diffs) <= 14:  # permutação exata
        signs = itertools.product((1, -1), repeat=len(diffs))
        stats = [abs(statistics.mean(s * d for s, d in zip(sg, diffs))) for sg in signs]
    else:
        stats = [abs(statistics.mean(d * rng.choice((1, -1)) for d in diffs)) for _ in range(10000)]
    p = sum(s >= obs - 1e-12 for s in stats) / len(stats)
    return m, lo, hi, p


def fmt(x, nd=3):
    return "—" if x is None or (isinstance(x, float) and math.isnan(x)) else f"{x:.{nd}f}"


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("folder")
    ap.add_argument("--figures", action="store_true")
    args = ap.parse_args(argv)
    folder = Path(args.folder)
    meta = json.loads((folder / "meta.json").read_text(encoding="utf-8"))
    factors = list(meta["config"]["factors"])
    tenders, agents = read(folder / "tenders.csv"), read(folder / "agents.csv")
    arm_labels = {a["arm"]: a["labels"] for a in meta["arms"]}

    by_season = defaultdict(list)
    for r in tenders:
        by_season[(r["arm"], int(r["seed"]))].append(r)
    season = {k: season_metrics(v) for k, v in by_season.items()}
    order = [a["arm"] for a in meta["arms"]]  # ordem do YAML (produto dos fatores)
    arms = [a for a in order if a in arm_labels]
    seeds = sorted({s for _, s in season})

    # ---- resumo por braço
    summary = []
    for arm in arms:
        row = {"arm": arm, **arm_labels[arm]}
        for m in METRICS:
            mean, sd, lo, hi = mean_ci([season[(arm, s)][m] for s in seeds if (arm, s) in season])
            row.update({f"{m}": mean, f"{m}_sd": sd, f"{m}_ci_lo": lo, f"{m}_ci_hi": hi})
        row["n_seeds"] = sum((arm, s) in season for s in seeds)
        summary.append(row)

    # ---- por tipo de licitante
    by_kind = []
    wins_tot = defaultdict(int)
    for a in agents:
        wins_tot[(a["arm"], a["seed"])] += int(a["wins"])
    acc = defaultdict(lambda: defaultdict(lambda: {"wins": 0, "profit": [], "n": 0}))
    for a in agents:
        cell = acc[(a["arm"], a["kind"])][a["seed"]]
        cell["wins"] += int(a["wins"])
        cell["profit"].append(float(a["profit"]))
        cell["n"] += 1
    for (arm, kind), per_seed in sorted(acc.items()):
        share = [c["wins"] / wins_tot[(arm, s)] if wins_tot[(arm, s)] else 0.0 for s, c in per_seed.items()]
        profit = [statistics.mean(c["profit"]) for c in per_seed.values()]
        sm, _, slo, shi = mean_ci(share)
        pm, _, plo, phi = mean_ci(profit)
        by_kind.append({"arm": arm, **arm_labels[arm], "kind": kind, "n_agents": next(iter(per_seed.values()))["n"],
                        "win_share": sm, "win_share_ci_lo": slo, "win_share_ci_hi": shi,
                        "profit_per_agent": pm, "profit_ci_lo": plo, "profit_ci_hi": phi})

    # ---- comparações pareadas por fator
    rng = random.Random(0)
    comps = []
    for f in factors:
        others = [g for g in factors if g != f]
        groups = defaultdict(dict)
        for arm in arms:
            key = tuple(arm_labels[arm][g] for g in others)
            groups[key][arm_labels[arm][f]] = arm
        for key, levels in groups.items():
            for (la, aa), (lb, ab) in itertools.combinations(sorted(levels.items()), 2):
                for m in METRICS:
                    diffs = [season[(ab, s)][m] - season[(aa, s)][m] for s in seeds if (aa, s) in season and (ab, s) in season]
                    mean, lo, hi, p = paired_test(diffs, rng)
                    comps.append({"factor": f, "fixed": "; ".join(f"{g}={v}" for g, v in zip(others, key)) or "—",
                                  "level_a": la, "level_b": lb, "metric": m, "diff_b_minus_a": mean,
                                  "ci_lo": lo, "ci_hi": hi, "p_permutation": p, "n_seeds": len(diffs)})

    for name, rows in (("summary.csv", summary), ("by_kind.csv", by_kind), ("comparisons.csv", comps)):
        if rows:
            with (folder / name).open("w", newline="", encoding="utf-8") as fh:
                w = csv.DictWriter(fh, fieldnames=list(rows[0]))
                w.writeheader()
                w.writerows(rows)

    # ---- markdown
    lines = [f"# Resultados: {meta['name']}", "",
             f"{len(arms)} braço(s) × {len(seeds)} semente(s) × {meta['config']['tenders']} certames; "
             f"LLM = {meta['config']['llm']}; commit {meta['commit']}. Média por temporada e IC 95% entre sementes.", "",
             "## Por braço", "", "| " + " | ".join(factors + ["eficiência", "deságio %", "lucro vencedor", "prejuízo",
                                                              "recursos/certame", "alertas/certame"]) + " |",
             "|" + " --- |" * (len(factors) + 6)]
    for r in summary:
        cells = [r[f] for f in factors]
        for m, nd in (("efficiency", 2), ("discount_pct", 1), ("winner_profit", 1), ("loss_rate", 2), ("appeals_per_tender", 2), ("alerts_per_tender", 2)):
            cells.append(f"{fmt(r[m], nd)} [{fmt(r[m + '_ci_lo'], nd)}; {fmt(r[m + '_ci_hi'], nd)}]")
        lines.append("| " + " | ".join(cells) + " |")
    lines += ["", "## Por tipo de licitante", "", "| " + " | ".join(factors + ["tipo", "nº", "participação nas vitórias", "lucro por agente"]) + " |",
              "|" + " --- |" * (len(factors) + 4)]
    for r in by_kind:
        lines.append("| " + " | ".join([r[f] for f in factors] + [r["kind"], str(r["n_agents"]),
                                       f"{fmt(r['win_share'], 2)} [{fmt(r['win_share_ci_lo'], 2)}; {fmt(r['win_share_ci_hi'], 2)}]",
                                       f"{fmt(r['profit_per_agent'], 1)} [{fmt(r['profit_ci_lo'], 1)}; {fmt(r['profit_ci_hi'], 1)}]"]) + " |")
    lines += ["", "## Comparações pareadas (b − a), eficiência e deságio", "",
              "| fator | demais fatores | a | b | métrica | diferença | IC 95% | p |", "| --- | --- | --- | --- | --- | --- | --- | --- |"]
    for c in comps:
        if c["metric"] in ("efficiency", "discount_pct"):
            lines.append(f"| {c['factor']} | {c['fixed']} | {c['level_a']} | {c['level_b']} | {c['metric']} | "
                         f"{fmt(c['diff_b_minus_a'])} | [{fmt(c['ci_lo'])}; {fmt(c['ci_hi'])}] | {fmt(c['p_permutation'])} |")
    lines += ["", "Métricas:", ""] + [f"- `{k}`: {v}" for k, v in METRICS.items()]
    (folder / "summary.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    print("\n".join(lines[:12 + len(summary)]))

    if args.figures:
        figures(folder, summary, factors)


def figures(folder: Path, summary: list[dict], factors: list[str]):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    for m, title in (("efficiency", "Eficiência alocativa por braço"), ("discount_pct", "Deságio médio (%) por braço")):
        fig, ax = plt.subplots(figsize=(7.5, 0.5 + 0.45 * len(summary)))
        labels = [" · ".join(r[f] for f in factors) or r["arm"] for r in summary]
        ys = range(len(summary))
        means = [r[m] for r in summary]
        err = [[r[m] - r[m + "_ci_lo"] for r in summary], [r[m + "_ci_hi"] - r[m] for r in summary]]
        ax.errorbar(means, list(ys), xerr=err, fmt="o", color="#2a78d6", elinewidth=2, capsize=0)
        ax.set_yticks(list(ys), labels, fontsize=8)
        ax.set_title(title + " · média e IC 95% entre sementes", loc="left", fontsize=10)
        for s in ("top", "right"):
            ax.spines[s].set_visible(False)
        ax.grid(axis="x", color="#e6e5df")
        fig.tight_layout()
        fig.savefig(folder / f"fig_{m}.png", dpi=150)
        plt.close(fig)


if __name__ == "__main__":
    main()
