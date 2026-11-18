"""Runner de experimentos do BidSim: arquivo YAML -> braços (produto dos fatores) × sementes -> CSVs.

    uv run python -m experiments.run experiments/exemplo.yaml [--workers 4] [--dry-run]

Formato do YAML (ver ``experiments/exemplo.yaml``)::

    name: exemplo                 # pasta de saída: results/<name>/
    tenders: 30                   # certames por temporada
    seeds: 10                     # ou lista explícita [0, 1, 2]
    llm: mock                     # mock | anthropic[:modelo] | openai:... | ollama:...
    llm_cache: results/llm_cache.json   # cache persistente (só para provedor real)
    llm_max_calls: 5000           # teto de chamadas por temporada (provedor real)
    base:                         # valores fixos de todos os braços
      population: {reativo: 2, bdi: 2, llm: 1}
      tender: {dispute_mode: aberto_fechado}
      market: {cost_model: uniforme}
      auctioneer: {cure_defects: false}
      bidders: {bdi: {learning_rate: 0.5}}
    factors:                      # produto cartesiano; chave = caminho com pontos
      tender.dispute_mode: [aberto, aberto_fechado]
      population: [{reativo: 5}, {bdi: 5}]

**Números aleatórios comuns**: em cada semente, todos os braços com o mesmo número de
licitantes recebem os mesmos custos por posição (ver ``MarketConfig``). Assim a diferença
entre braços na mesma semente isola o efeito do fator, e a análise pode ser pareada.

Saídas em ``results/<name>/``: ``tenders.csv`` (um certame por linha), ``bids.csv``
(propostas iniciais), ``agents.csv`` (um agente por temporada), ``meta.json`` (configuração,
commit, uso de LLM). A análise fica em ``experiments/analyze.py``.
"""

import argparse
import copy
import csv
import hashlib
import itertools
import json
import subprocess
import sys
import time
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

KIND_ORDER = ("reativo", "bdi", "llm")


# ------------------------------------------------------------------ configuração
def load(path: str) -> dict:
    spec = yaml.safe_load(Path(path).read_text(encoding="utf-8"))
    spec.setdefault("tenders", 30)
    spec.setdefault("seeds", 10)
    spec.setdefault("llm", "mock")
    spec.setdefault("base", {})
    spec.setdefault("factors", {})
    if isinstance(spec["seeds"], int):
        spec["seeds"] = list(range(spec["seeds"]))
    return spec


def set_path(d: dict, path: str, value):
    keys = path.split(".")
    for k in keys[:-1]:
        d = d.setdefault(k, {})
    d[keys[-1]] = value


def arms(spec: dict) -> list[dict]:
    """Uma configuração completa por combinação de níveis dos fatores."""
    names = list(spec["factors"])
    out = []
    for combo in itertools.product(*(spec["factors"][n] for n in names)):
        cfg = copy.deepcopy(spec["base"])
        labels = {}
        for name, value in zip(names, combo):
            set_path(cfg, name, value)
            labels[name] = label(value)
        arm_id = hashlib.sha1(json.dumps(labels, sort_keys=True).encode()).hexdigest()[:8]
        out.append({"arm": arm_id, "labels": labels, "config": cfg})
    return out


def label(value) -> str:
    if isinstance(value, dict):
        return "+".join(f"{k}{v}" for k, v in value.items())
    return str(value)


def population_kinds(pop) -> list[str]:
    if isinstance(pop, list):
        return list(pop)
    pop = pop or {"reativo": 2, "bdi": 2, "llm": 1}
    unknown = set(pop) - set(KIND_ORDER)
    if unknown:
        raise ValueError(f"tipos desconhecidos na população: {unknown}")
    return [k for k in KIND_ORDER for _ in range(int(pop.get(k, 0)))]


# ------------------------------------------------------------------ execução de uma temporada
def build_runner(cfg: dict, seed: int, n_tenders: int, llm: str, llm_cache: str | None, llm_max_calls: int | None):
    from src.agents.llm_client import make_llm_client
    from src.bidsim import build_demo
    from src.env.tender import TenderConfig
    from src.runner import MarketConfig

    kinds = population_kinds(cfg.get("population"))
    tender = TenderConfig(**cfg.get("tender", {}))
    market_cfg = dict(cfg.get("market", {}))
    if "cost_range" in market_cfg:
        market_cfg["cost_range"] = tuple(market_cfg["cost_range"])
    market = MarketConfig(**market_cfg)
    client = None
    if "llm" in kinds:
        client = make_llm_client(llm, seed=seed, cache_path=llm_cache if llm != "mock" else None,
                                 max_calls=llm_max_calls if llm != "mock" else None)
    runner, bidders = build_demo(
        n_tenders, seed, llm, None, bool(cfg.get("reflect", False)), mode=tender.dispute_mode,
        judgement=tender.judgement_mode, with_auditor=cfg.get("auditor", True), market=market, config=tender,
        kinds=tuple(kinds), bidder_params=cfg.get("bidders"), auctioneer_params=cfg.get("auctioneer"), llm_client=client,
        base_costs=cfg.get("base_costs"))
    return runner, bidders, client


def run_season(job: dict) -> dict:
    """Executa uma temporada (braço × semente) e devolve as linhas dos três CSVs."""
    from src.agents.llm_client import find_meter

    arm, seed, spec = job["arm"], job["seed"], job["spec"]
    runner, bidders, client = build_runner(arm["config"], seed, spec["tenders"], spec["llm"], spec.get("llm_cache"),
                                           spec.get("llm_max_calls"))
    t0 = time.time()
    runner.run()
    kinds = {a.agent_id: a.kind for a in bidders}
    base = {"arm": arm["arm"], **arm["labels"], "seed": seed}
    tenders, bids, agents = [], [], []
    hist = runner.event_bus.history
    proposals = {}
    for e in hist:
        if e.action == "initial_proposal":
            proposals.setdefault(e.tender_id, []).append(e)
    for r, nat in zip(runner.results, runner.logs):
        w = r["winner"]
        cheapest = min(nat.true_costs, key=nat.true_costs.get) if nat.true_costs else None
        tenders.append({
            **base, "tender": r["tender_id"], "status": r["status"], "winner": w, "winner_kind": kinds.get(w, ""),
            "price": r["price"], "price_after_dispute": r["price_after_dispute"], "benchmark": r["benchmark"],
            "discount_pct": r["discount_pct"], "cheapest_true": cheapest,
            "cheapest_kind": kinds.get(cheapest, ""), "efficient": int(w == cheapest) if w is not None else "",
            "min_true_cost": min(nat.true_costs.values()) if nat.true_costs else "",
            "winner_true_cost": nat.true_costs.get(w, ""),
            "profit_true": round(r["price"] - nat.true_costs[w], 2) if w is not None else "",
            "n_participants": len(r["participants"]), "negotiated": int(bool(r["negotiated"])),
            "price_cut_by_negotiation": round(r["price_after_dispute"] - r["price"], 2) if w is not None else "",
            "n_disqualified": len(r["disqualified"]), "n_inhabilitated": len(r["inhabilitated"]),
            "n_appeals": len(r.get("appeals", [])),
            "n_appeals_granted": sum(a["outcome"] == "provido" for a in r.get("appeals", [])),
            "common_shock": nat.common_shock, "missing_acts": ";".join(r.get("missing_acts", [])),
            "alerts": ";".join(a["alert_type"] for a in r.get("alerts", [])),
            "n_forum_posts": sum(1 for e in hist if e.tender_id == r["tender_id"] and e.action == "forum_post"),
        })
        for e in proposals.get(r["tender_id"], []):
            a = e.agent_id
            rat = e.rationale if isinstance(e.rationale, dict) else {}
            bids.append({**base, "tender": r["tender_id"], "agent": a, "kind": kinds.get(a, ""),
                         "proposal": e.content.price, "true_cost": nat.true_costs[a],
                         "estimated_cost": nat.estimated_costs[a],
                         "markup_on_estimate": round(e.content.price / nat.estimated_costs[a] - 1, 4),
                         "plan": rat.get("plano", rat.get("acao", "")), "won": int(a == w)})
    for a in bidders:
        agents.append({**base, "agent": a.agent_id, "kind": a.kind, "wins": a.wins, "profit": round(a.profit, 2),
                       "appeals_filed": a.appeals_filed, "appeals_granted": a.appeals_granted,
                       "cost_bias": round(getattr(a, "cost_bias", 0.0), 4),
                       "llm_decisions": len(getattr(a, "decisions", []))})
    meter = find_meter(client) if client is not None else None
    usage = dict(meter.usage) if meter else {}
    return {"tenders": tenders, "bids": bids, "agents": agents,
            "meta": {"arm": arm["arm"], "seed": seed, "seconds": round(time.time() - t0, 2),
                     "failures": len(runner.failures), "llm_usage": usage,
                     "llm_cache_hits": getattr(client, "hits", 0)}}


def write_csv(path: Path, rows: list[dict]):
    if not rows:
        return
    fields = list(dict.fromkeys(k for r in rows for k in r))
    with path.open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=fields)
        w.writeheader()
        w.writerows(rows)


def git_commit() -> str:
    try:
        return subprocess.check_output(["git", "rev-parse", "--short", "HEAD"], cwd=ROOT, text=True).strip()
    except Exception:
        return "desconhecido"


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("config")
    p.add_argument("--workers", type=int, default=None, help="processos em paralelo (padrão: 1 com LLM real, 4 com mock)")
    p.add_argument("--out", default=None, help="pasta de saída (padrão: results/<name>)")
    p.add_argument("--dry-run", action="store_true", help="só lista os braços e o número de temporadas")
    args = p.parse_args(argv)
    spec = load(args.config)
    all_arms = arms(spec)
    jobs = [{"arm": a, "seed": s, "spec": spec} for a in all_arms for s in spec["seeds"]]
    print(f"{spec['name']}: {len(all_arms)} braço(s) × {len(spec['seeds'])} semente(s) × {spec['tenders']} certames "
          f"= {len(jobs) * spec['tenders']} certames; LLM = {spec['llm']}")
    for a in all_arms:
        print(f"  {a['arm']}  {a['labels']}")
    if args.dry_run:
        return
    workers = args.workers or (4 if spec["llm"] == "mock" else 1)
    if spec["llm"] != "mock" and workers > 1:
        print("Aviso: com LLM real use --workers 1 (o cache em disco não é compartilhado entre processos).")
    t0 = time.time()
    if workers > 1:
        with ProcessPoolExecutor(workers) as ex:
            outs = list(ex.map(run_season, jobs))
    else:
        outs = [run_season(j) for j in jobs]
    out = Path(args.out or ROOT / "results" / spec["name"])
    out.mkdir(parents=True, exist_ok=True)
    for key in ("tenders", "bids", "agents"):
        write_csv(out / f"{key}.csv", [row for o in outs for row in o[key]])
    usage = {"calls": 0, "input_tokens": 0, "output_tokens": 0}
    for o in outs:
        for k in usage:
            usage[k] += o["meta"]["llm_usage"].get(k, 0)
    meta = {"name": spec["name"], "config": spec, "arms": all_arms, "commit": git_commit(),
            "python": sys.version.split()[0], "seconds": round(time.time() - t0, 1),
            "llm_usage_total": usage, "seasons": [o["meta"] for o in outs]}
    (out / "meta.json").write_text(json.dumps(meta, ensure_ascii=False, indent=1, default=str), encoding="utf-8")
    failures = sum(o["meta"]["failures"] for o in outs)
    print(f"Pronto em {meta['seconds']}s -> {out} (falhas de agente isoladas: {failures}; chamadas LLM: {usage['calls']})")


if __name__ == "__main__":
    main()
