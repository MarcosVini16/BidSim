"""Análise dos resultados de ``experiments/run.py``.

    uv run python -m experiments.analyze results/<nome> [--figures]

A unidade de análise é a **temporada** (braço × semente): as métricas de cada certame são
agregadas por semente e só então comparadas entre braços. Assim os certames de uma mesma
temporada, que não são independentes (os agentes aprendem), não inflam a amostra.

Gera em ``results/<nome>/``:

- ``summary.csv`` / ``summary.md``: média, desvio e IC 95% (t de Student) por braço;
- ``by_kind.csv``: participação nas vitórias e lucro por agente, por tipo de licitante;
- ``comparisons.csv``: para cada fator, diferença **pareada por semente** entre níveis
  (demais fatores fixos), com IC 95% por bootstrap, p-valor por permutação de sinais,
  p ajustado por Holm (família = mesma métrica no experimento) e d de Cohen pareado (dz).
  O pareamento é válido porque os braços usam números aleatórios comuns. Com ``variants``
  no YAML, cada variante é comparada só com a primeira (a referência, ex. "completa");
- ``effects.csv``: num fatorial em que todos os fatores têm 2 níveis, efeitos principais e
  interações de 2ª ordem como contrastes por semente, com IC 95% por bootstrap;
- ``pooled.csv``: proporções raras sobre todos os certames do braço (prejuízo, alertas,
  falhas de agente), com IC de Wilson.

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
    "events_per_tender": "eventos na ata por certame (custo total de comunicação)",
    "private_msgs_per_tender": "mensagens privadas por certame (conversas de julgamento e recurso, avisos)",
    "rejections_per_tender": "atos recusados pelo ambiente por certame",
    "agent_failures_per_tender": "agentes isolados por falha, por certame",
    "negotiation_cut": "redução média de preço obtida pelo Pregoeiro na negociação (R$)",
    "llm_calls_per_tender": "chamadas ao LLM por certame",
    "llm_tokens_per_tender": "tokens (entrada + saída) do LLM por certame",
}


def wilson(k: int, n: int, z: float = 1.96) -> tuple[float, float, float]:
    """Proporção e IC 95% de Wilson (bom para proporções raras e amostras pequenas)."""
    if n == 0:
        return float("nan"), float("nan"), float("nan")
    p = k / n
    den = 1 + z * z / n
    mid = (p + z * z / (2 * n)) / den
    half = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / den
    return p, max(0.0, mid - half), min(1.0, mid + half)


def holm(pvals: list[float]) -> list[float]:
    """p-valores ajustados por Holm-Bonferroni (NaN fica NaN)."""
    idx = sorted((i for i, p in enumerate(pvals) if not math.isnan(p)), key=lambda i: pvals[i])
    out = [float("nan")] * len(pvals)
    m, running = len(idx), 0.0
    for rank, i in enumerate(idx):
        running = max(running, min(1.0, (m - rank) * pvals[i]))
        out[i] = running
    return out


def cohen_dz(diffs: list[float]) -> float:
    diffs = [d for d in diffs if d is not None and not math.isnan(d)]
    if len(diffs) < 2:
        return float("nan")
    sd = statistics.stdev(diffs)
    return statistics.mean(diffs) / sd if sd > 0 else float("nan")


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
        "events_per_tender": sum(num(r.get("n_events") or 0) for r in rows) / n,
        "private_msgs_per_tender": sum(num(r.get("n_private") or 0) for r in rows) / n,
        "rejections_per_tender": sum(num(r.get("n_rejections") or 0) for r in rows) / n,
        "agent_failures_per_tender": sum(num(r.get("n_agent_failures") or 0) for r in rows) / n,
        "negotiation_cut": statistics.mean(num(r["price_cut_by_negotiation"]) for r in adj) if adj else float("nan"),
        "llm_calls_per_tender": sum(num(r.get("llm_calls") or 0) for r in rows) / n,
        "llm_tokens_per_tender": sum(num(r.get("llm_input_tokens") or 0) + num(r.get("llm_output_tokens") or 0)
                                     for r in rows) / n,
    }


def paired_test(diffs: list[float], rng: random.Random, n_boot: int = 4000,
                n_perm: int = 10000) -> tuple[float, float, float, float]:
    """Média das diferenças, IC 95% por bootstrap e p-valor bilateral por permutação de sinais.

    Até 14 sementes, a permutação é exata; acima disso, ``n_perm`` sorteios de sinais.
    (Somas simples em vez de ``statistics.mean``: com centenas de comparações, a diferença
    de velocidade é de duas ordens de grandeza.)
    """
    diffs = [d for d in diffs if d is not None and not math.isnan(d)]
    n = len(diffs)
    if n < 2:
        return (diffs[0] if diffs else float("nan")), float("nan"), float("nan"), float("nan")
    m = sum(diffs) / n
    boots = sorted(sum(rng.choices(diffs, k=n)) / n for _ in range(n_boot))
    lo, hi = boots[int(0.025 * n_boot)], boots[int(0.975 * n_boot) - 1]
    obs = abs(m) * n - 1e-9
    if n <= 14:  # permutação exata
        stats = [abs(sum(sg * d for sg, d in zip(signs, diffs))) for signs in itertools.product((1, -1), repeat=n)]
    else:
        stats = []
        for _ in range(n_perm):
            bits = rng.getrandbits(n)
            stats.append(abs(sum(d if (bits >> i) & 1 else -d for i, d in enumerate(diffs))))
    p = sum(st >= obs for st in stats) / len(stats)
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
    has_variants = bool(meta["config"].get("variants"))
    factors = (["variant"] if has_variants else []) + list(meta["config"]["factors"])
    reference = meta["config"]["variants"][0]["name"] if has_variants else None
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
            if f == "variant":  # cada variante contra a referência (1ª variante do YAML)
                pairs = [((reference, levels[reference]), (lv, a)) for lv, a in levels.items() if lv != reference
                         and reference in levels]
            else:
                pairs = list(itertools.combinations(sorted(levels.items()), 2))
            for (la, aa), (lb, ab) in pairs:
                for m in METRICS:
                    diffs = [season[(ab, s)][m] - season[(aa, s)][m] for s in seeds if (aa, s) in season and (ab, s) in season]
                    mean, lo, hi, p = paired_test(diffs, rng)
                    comps.append({"factor": f, "fixed": "; ".join(f"{g}={v}" for g, v in zip(others, key)) or "—",
                                  "level_a": la, "level_b": lb, "metric": m, "diff_b_minus_a": mean,
                                  "ci_lo": lo, "ci_hi": hi, "p_permutation": p, "p_holm": float("nan"),
                                  "cohen_dz": cohen_dz(diffs), "n_seeds": len(diffs)})
    for m in METRICS:  # Holm dentro de cada família (mesma métrica no experimento)
        fam = [c for c in comps if c["metric"] == m]
        for c, ph in zip(fam, holm([c["p_permutation"] for c in fam])):
            c["p_holm"] = ph

    # ---- fatorial 2^k: efeitos principais e interações de 2ª ordem
    effects = []
    two_level = [f for f in factors if f != "variant" and len({arm_labels[a][f] for a in arms}) == 2]
    if len(two_level) >= 2 and len(two_level) == len([f for f in factors if f != "variant"]):
        lv = {f: sorted({arm_labels[a][f] for a in arms}) for f in two_level}
        sign = {(a, f): (1 if arm_labels[a][f] == lv[f][1] else -1) for a in arms for f in two_level}
        terms = [(f,) for f in two_level] + list(itertools.combinations(two_level, 2))
        for term in terms:
            for m in ("efficiency", "discount_pct", "winner_profit", "loss_rate", "appeals_per_tender"):
                per_seed = []
                for s in seeds:
                    vals = [(math.prod(sign[(a, f)] for f in term), season[(a, s)][m]) for a in arms if (a, s) in season]
                    vals = [(w, v) for w, v in vals if not math.isnan(v)]
                    if len(vals) == len(arms):
                        per_seed.append(2 * sum(w * v for w, v in vals) / len(vals))
                mean, lo, hi, p = paired_test(per_seed, rng)
                effects.append({"term": " × ".join(term), "levels": " · ".join(f"{f}: {lv[f][0]}→{lv[f][1]}" for f in term),
                                "metric": m, "effect": mean, "ci_lo": lo, "ci_hi": hi, "p_permutation": p,
                                "n_seeds": len(per_seed)})

    # ---- proporções raras sobre todos os certames do braço (IC de Wilson)
    pooled = []
    for arm in arms:
        rows = [r for (a, _), rs in by_season.items() if a == arm for r in rs]
        adj = [r for r in rows if r["winner"] not in ("", "None")]
        losses = sum(num(r["profit_true"]) < 0 for r in adj)
        alerted = sum(bool(r["alerts"]) for r in rows)
        failed = sum(num(r.get("n_agent_failures") or 0) > 0 for r in rows)
        row = {"arm": arm, **arm_labels[arm], "n_tenders": len(rows)}
        for name, k, n in (("loss", losses, len(adj)), ("tender_with_alert", alerted, len(rows)),
                           ("tender_with_agent_failure", failed, len(rows))):
            p, lo, hi = wilson(k, n)
            row.update({f"{name}_k": k, f"{name}_n": n, f"{name}_rate": p, f"{name}_ci_lo": lo, f"{name}_ci_hi": hi})
        pooled.append(row)

    for name, rows in (("summary.csv", summary), ("by_kind.csv", by_kind), ("comparisons.csv", comps),
                       ("effects.csv", effects), ("pooled.csv", pooled)):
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
              "| fator | demais fatores | a | b | métrica | diferença | IC 95% | p | p (Holm) | dz |",
              "| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |"]
    for c in comps:
        if c["metric"] in ("efficiency", "discount_pct"):
            lines.append(f"| {c['factor']} | {c['fixed']} | {c['level_a']} | {c['level_b']} | {c['metric']} | "
                         f"{fmt(c['diff_b_minus_a'])} | [{fmt(c['ci_lo'])}; {fmt(c['ci_hi'])}] | {fmt(c['p_permutation'])} | "
                         f"{fmt(c['p_holm'])} | {fmt(c['cohen_dz'], 2)} |")
    if effects:
        lines += ["", "## Fatorial: efeitos principais e interações (contraste por semente)", "",
                  "| termo | níveis | métrica | efeito | IC 95% | p |", "| --- | --- | --- | --- | --- | --- |"]
        for e in effects:
            lines.append(f"| {e['term']} | {e['levels']} | {e['metric']} | {fmt(e['effect'])} | "
                         f"[{fmt(e['ci_lo'])}; {fmt(e['ci_hi'])}] | {fmt(e['p_permutation'])} |")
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
