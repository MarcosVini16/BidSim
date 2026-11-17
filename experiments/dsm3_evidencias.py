"""Evidências de comportamento coletivo do DSM3 (não é o experimento do DSM4).

Roda temporadas em cinco configurações e grava, em ``results/``:

- ``dsm3_certames.csv``: uma linha por certame (vencedor, preços, eficiência, lucro real,
  negociação, eliminações, alertas);
- ``dsm3_propostas.csv``: uma linha por proposta inicial (custo real e estimado, margem, plano);
- ``dsm3_resumo.md``: tabela-resumo por configuração.

Os custos verdadeiros vêm do registro da natureza (``Runner.logs``), que os agentes não veem.
O licitante LLM usa o ``MockLLMClient`` (sem rede): ele imita respostas e **não** vale como
resultado sobre LLMs. Uso:

    uv run python -m experiments.dsm3_evidencias [--tenders 30] [--seeds 10]
"""

import argparse
import csv
import statistics
from collections import defaultdict
from pathlib import Path

from src.runner import MarketConfig
from tests.scenarios import capacity_rotation, colluders, default

OUT = Path(__file__).resolve().parent.parent / "results"

CONFIGS = {
    "A_aberto": dict(mode="aberto", market=dict(cost_model="uniforme")),
    "B_aberto_fechado": dict(mode="aberto_fechado", market=dict(cost_model="uniforme")),
    "C_fechado_contrafactual": dict(mode="fechado", market=dict(cost_model="uniforme")),
    "D_completo": dict(mode="aberto_fechado", confidential=True, anonymous=True, channel=True,
                       market=dict(cost_model="uniforme", estimate_noise=0.06, estimate_bias=-0.04,
                                   doc_failure_prob=0.2, doc_sanable_share=0.6)),
    "E_capacidade": "capacity",  # 3 licitantes de custo parecido; vencer encarece os próximos 2 certames
    "F_conluio_plantado": "colluders",  # gabarito do Controle (licitantes roteirizados, só em tests/)
}


def build(name, seed, n):
    spec = CONFIGS[name]
    if spec == "capacity":
        return capacity_rotation(n=n, seed=seed)[0]
    if spec == "colluders":
        return colluders(n=n, seed=seed)[0]
    runner, _ = default(n=n, seed=seed, mode=spec["mode"], confidential=spec.get("confidential", False),
                        anonymous=spec.get("anonymous", False), channel=spec.get("channel", False),
                        market=MarketConfig(**spec["market"]))
    return runner


def run(n_tenders: int, seeds: int):
    tender_rows, bid_rows = [], []
    for name in CONFIGS:
        for seed in range(seeds):
            runner = build(name, seed, n_tenders)
            runner.run()
            kinds = {a.agent_id: getattr(a, "kind", "?") for a in runner.agents}
            hist = runner.event_bus.history
            for r, nat in zip(runner.results, runner.logs):
                tid, w = r["tender_id"], r["winner"]
                cheapest = min(nat.true_costs, key=nat.true_costs.get) if nat.true_costs else None
                tender_rows.append({
                    "config": name, "seed": seed, "tender": tid, "mode": r["dispute_mode"], "status": r["status"],
                    "winner": w, "winner_kind": kinds.get(w, ""), "price": r["price"],
                    "price_after_dispute": r["price_after_dispute"], "benchmark": r["benchmark"],
                    "desagio_pct": r["desagio_pct"], "cheapest_true": cheapest,
                    "efficient": int(w == cheapest) if w is not None else "",
                    "winner_true_cost": nat.true_costs.get(w, ""),
                    "profit_true": round(r["price"] - nat.true_costs[w], 2) if w is not None else "",
                    "n_participants": len(r["participants"]), "negotiated": int(bool(r["negotiated"])),
                    "price_cut_by_negotiation": round(r["price_after_dispute"] - r["price"], 2) if w is not None else "",
                    "n_disqualified": len(r["disqualified"]), "n_inhabilitated": len(r["inhabilitated"]),
                    "n_appeals": len(r.get("appeals", [])),
                    "n_appeals_granted": sum(a["outcome"] == "provido" for a in r.get("appeals", [])),
                    "alerts": ";".join(a["tipo"] for a in r.get("alerts", [])),
                })
                for e in hist:
                    if e.tender_id == tid and e.action == "initial_proposal":
                        a = e.agent_id
                        rat = e.rationale if isinstance(e.rationale, dict) else {}
                        bid_rows.append({
                            "config": name, "seed": seed, "tender": tid, "agent": a, "kind": kinds.get(a, ""),
                            "proposal": e.content.price, "true_cost": nat.true_costs[a],
                            "estimated_cost": nat.estimated_costs[a],
                            "markup_on_estimate": round(e.content.price / nat.estimated_costs[a] - 1, 4),
                            "plan": rat.get("plano", rat.get("acao", "")), "won": int(a == w),
                        })
    return tender_rows, bid_rows


def write_csv(path: Path, rows: list[dict]):
    with path.open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)


def summary(tender_rows) -> str:
    by = defaultdict(list)
    for r in tender_rows:
        by[r["config"]].append(r)
    lines = ["| Configuração | Certames | Eficiência alocativa | Deságio médio (%) | Lucro real < 0 | Negociação reduziu preço | "
             "Desclassif./inabilit. | Recursos (providos) | Alertas (tipos) |", "| --- | --- | --- | --- | --- | --- | --- | --- | --- |"]
    for name, rows in by.items():
        adj = [r for r in rows if r["winner"] not in (None, "")]
        per_seed = defaultdict(list)
        for r in adj:
            per_seed[r["seed"]].append(r["efficient"])
        effs = [sum(v) / len(v) for v in per_seed.values()]
        eff = f"{statistics.mean(effs):.0%} ± {statistics.pstdev(effs):.0%}"
        des = statistics.mean(r["desagio_pct"] for r in adj)
        loss = sum(r["profit_true"] < 0 for r in adj) / len(adj)
        cut = sum((r["price_cut_by_negotiation"] or 0) > 0 for r in adj) / len(adj)
        elim = sum(r["n_disqualified"] + r["n_inhabilitated"] for r in rows)
        kinds = defaultdict(int)
        for r in rows:
            for t in filter(None, r["alerts"].split(";")):
                kinds[t] += 1
        alerts = ", ".join(f"{k} ({v})" for k, v in sorted(kinds.items())) or "nenhum"
        apl = sum(r["n_appeals"] for r in rows)
        apg = sum(r["n_appeals_granted"] for r in rows)
        lines.append(f"| {name} | {len(rows)} | {eff} | {des:.1f} | {loss:.0%} | {cut:.0%} | {elim} | {apl} ({apg}) | {alerts} |")
    return "\n".join(lines)


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--tenders", type=int, default=30)
    p.add_argument("--seeds", type=int, default=10)
    args = p.parse_args()
    OUT.mkdir(exist_ok=True)
    tender_rows, bid_rows = run(args.tenders, args.seeds)
    write_csv(OUT / "dsm3_certames.csv", tender_rows)
    write_csv(OUT / "dsm3_propostas.csv", bid_rows)
    text = (f"# Resumo das evidências do DSM3\n\nGerado por `experiments/dsm3_evidencias.py --tenders {args.tenders} "
            f"--seeds {args.seeds}` (licitante LLM = mock). Eficiência = média ± desvio-padrão entre sementes.\n\n"
            + summary(tender_rows) + "\n")
    (OUT / "dsm3_resumo.md").write_text(text, encoding="utf-8")
    print(text)


if __name__ == "__main__":
    main()
