"""Compara duas execuções do mesmo desenho (ex.: E6 com LLM real × com mock), pareando por
braço (rótulos dos fatores) e semente.

    uv run python -m experiments.compare results/dsm4/e6_llm_mock results/dsm4/e6_llm_real \\
        --labels mock real --out results/dsm4/e6_comparacao

As duas execuções usam os mesmos custos por semente (números aleatórios comuns), então a
diferença por semente isola o efeito do que mudou entre elas. Gera ``comparison.csv``,
``by_kind.csv`` (participação nas vitórias e margem sobre o custo estimado, por tipo) e
``comparison.md``.
"""

import argparse
import csv
import json
import random
import statistics
from collections import defaultdict
from pathlib import Path

from experiments.analyze import METRICS, cohen_dz, fmt, holm, mean_ci, paired_test, read, season_metrics


def load(folder: Path):
    meta = json.loads((folder / "meta.json").read_text(encoding="utf-8"))
    labels = {a["arm"]: json.dumps(a["labels"], sort_keys=True, ensure_ascii=False) for a in meta["arms"]}
    by_season = defaultdict(list)
    for r in read(folder / "tenders.csv"):
        by_season[(labels[r["arm"]], int(r["seed"]))].append(r)
    bids = defaultdict(list)
    for b in read(folder / "bids.csv"):
        bids[(labels[b["arm"]], int(b["seed"]), b["kind"])].append(float(b["markup_on_estimate"]))
    agents = defaultdict(lambda: defaultdict(float))
    for a in read(folder / "agents.csv"):
        agents[(labels[a["arm"]], int(a["seed"]))][a["kind"]] += int(a["wins"])
    return meta, {k: season_metrics(v) for k, v in by_season.items()}, bids, agents


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("a")
    ap.add_argument("b")
    ap.add_argument("--labels", nargs=2, default=["a", "b"])
    ap.add_argument("--out", required=True)
    args = ap.parse_args(argv)
    la, lb = args.labels
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    meta_a, sa, bids_a, ag_a = load(Path(args.a))
    meta_b, sb, bids_b, ag_b = load(Path(args.b))
    arms = sorted({k for k, _ in sa} & {k for k, _ in sb})
    rng = random.Random(0)

    rows = []
    for arm in arms:
        seeds = sorted({s for k, s in sa if k == arm} & {s for k, s in sb if k == arm})
        for m in METRICS:
            va = [sa[(arm, s)][m] for s in seeds]
            vb = [sb[(arm, s)][m] for s in seeds]
            diffs = [y - x for x, y in zip(va, vb)]
            mean, lo, hi, p = paired_test(diffs, rng)
            rows.append({"arm": arm, "metric": m, f"mean_{la}": mean_ci(va)[0], f"mean_{lb}": mean_ci(vb)[0],
                         "diff_b_minus_a": mean, "ci_lo": lo, "ci_hi": hi, "p_permutation": p,
                         "p_holm": float("nan"), "cohen_dz": cohen_dz(diffs), "n_seeds": len(seeds)})
    for m in METRICS:
        fam = [r for r in rows if r["metric"] == m]
        for r, ph in zip(fam, holm([r["p_permutation"] for r in fam])):
            r["p_holm"] = ph

    kinds = []
    for arm in arms:
        seeds = sorted({s for k, s in sa if k == arm} & {s for k, s in sb if k == arm})
        for kind in sorted({k for (a, _, k) in bids_a if a == arm} | {k for (a, _, k) in bids_b if a == arm}):
            row = {"arm": arm, "kind": kind}
            for label, bids, ag in ((la, bids_a, ag_a), (lb, bids_b, ag_b)):
                mk = [statistics.mean(bids[(arm, s, kind)]) for s in seeds if bids.get((arm, s, kind))]
                share = [ag[(arm, s)][kind] / sum(ag[(arm, s)].values()) for s in seeds if sum(ag[(arm, s)].values())]
                m, _, lo, hi = mean_ci(mk)
                sm, _, slo, shi = mean_ci(share)
                row.update({f"markup_{label}": m, f"markup_{label}_ci_lo": lo, f"markup_{label}_ci_hi": hi,
                            f"win_share_{label}": sm, f"win_share_{label}_ci_lo": slo, f"win_share_{label}_ci_hi": shi})
            kinds.append(row)

    for name, data in (("comparison.csv", rows), ("by_kind.csv", kinds)):
        with (out / name).open("w", newline="", encoding="utf-8") as fh:
            w = csv.DictWriter(fh, fieldnames=list(data[0]))
            w.writeheader()
            w.writerows(data)

    md = [f"# Comparação pareada: {la} × {lb}", "",
          f"{la}: `{meta_a['name']}` (LLM = {meta_a['config']['llm']}); {lb}: `{meta_b['name']}` "
          f"(LLM = {meta_b['config']['llm']}). Diferença = {lb} − {la}, pareada por semente; IC 95% por bootstrap; "
          "p por permutação de sinais, ajustado por Holm dentro de cada métrica.", ""]
    for arm in arms:
        md += [f"## Braço {arm}", "", f"| métrica | {la} | {lb} | diferença | IC 95% | p (Holm) | dz |",
               "| --- | --- | --- | --- | --- | --- | --- |"]
        for r in rows:
            if r["arm"] == arm and r["metric"] in ("efficiency", "discount_pct", "winner_profit", "loss_rate",
                                                   "appeals_per_tender", "events_per_tender", "llm_calls_per_tender"):
                md.append(f"| {r['metric']} | {fmt(r[f'mean_{la}'])} | {fmt(r[f'mean_{lb}'])} | {fmt(r['diff_b_minus_a'])} | "
                          f"[{fmt(r['ci_lo'])}; {fmt(r['ci_hi'])}] | {fmt(r['p_holm'])} | {fmt(r['cohen_dz'], 2)} |")
        md += ["", f"| tipo | margem média sobre o custo estimado ({la}) | ({lb}) | vitórias ({la}) | ({lb}) |",
               "| --- | --- | --- | --- | --- |"]
        for k in kinds:
            if k["arm"] == arm:
                md.append(f"| {k['kind']} | {fmt(k[f'markup_{la}'])} [{fmt(k[f'markup_{la}_ci_lo'])}; {fmt(k[f'markup_{la}_ci_hi'])}] | "
                          f"{fmt(k[f'markup_{lb}'])} [{fmt(k[f'markup_{lb}_ci_lo'])}; {fmt(k[f'markup_{lb}_ci_hi'])}] | "
                          f"{fmt(k[f'win_share_{la}'], 2)} | {fmt(k[f'win_share_{lb}'], 2)} |")
        md.append("")
    (out / "comparison.md").write_text("\n".join(md) + "\n", encoding="utf-8")
    print("\n".join(md))


if __name__ == "__main__":
    main()
