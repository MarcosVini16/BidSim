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
    variants:                     # opcional: braços nomeados, cada um muda só o que lista
      - {name: completa}          # (ablações de um fator por vez; cruzados com os fatores)
      - {name: sem_canal, set: {tender.communication_channel: false}}

Chaves extras de um braço (em ``base``, num fator ou numa variante):

- ``faults``: falhas injetadas em todo certame, ex. ``[{target: auctioneer, phase: judgement}]``;
  ``target`` = ``auctioneer`` | ``auditor`` | ``bidder:<posição>``; sem ``phase``, fora desde o início;
- ``planted``: irregularidade plantada (``experiments/planted.py``): ``conluio``,
  ``conluio_com_honestos``, ``pregoeiro_fora_de_ordem``, ``mensagem_sensivel``, ``licitante_com_bug``;
- ``llm_outage: true``: provedor do LLM fora do ar (toda chamada falha);
- ``order_seed``: muda só a ordem de execução dos agentes por tick (natureza igual).

**Números aleatórios comuns**: em cada semente, todos os braços com o mesmo número de
licitantes recebem os mesmos custos por posição (ver ``MarketConfig``). Assim a diferença
entre braços na mesma semente isola o efeito do fator, e a análise pode ser pareada.

Saídas em ``results/<name>/``: ``tenders.csv`` (um certame por linha, com custo de
comunicação, falhas e uso do LLM do certame), ``bids.csv`` (propostas iniciais),
``agents.csv`` (um agente por temporada), ``meta.json`` (configuração, commit, modelo,
temperatura, uso e latência do LLM). A análise fica em ``experiments/analyze.py``.

LLM: ``llm: mock`` (padrão), ``anthropic[:modelo]`` (real, com cache em ``llm_cache``) ou
``replay:anthropic[:modelo]`` (reexecuta só a partir do cache, sem chave; faltas no cache
aparecem em ``meta.json`` como ``cache_misses`` e a execução termina com erro).
"""

import argparse
import copy
import csv
import hashlib
import itertools
import json
import random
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
    spec.setdefault("variants", None)
    if isinstance(spec["seeds"], int):
        spec["seeds"] = list(range(spec["seeds"]))
    return spec


def set_path(d: dict, path: str, value):
    keys = path.split(".")
    for k in keys[:-1]:
        d = d.setdefault(k, {})
    d[keys[-1]] = value


def arms(spec: dict) -> list[dict]:
    """Uma configuração completa por combinação de variante (se houver) e níveis dos fatores."""
    names = list(spec["factors"])
    variants = spec.get("variants") or [None]
    out = []
    for variant, combo in itertools.product(variants, itertools.product(*(spec["factors"][n] for n in names))):
        cfg = copy.deepcopy(spec["base"])
        labels = {}
        if variant is not None:
            for path, value in (variant.get("set") or {}).items():
                set_path(cfg, path, value)
            labels["variant"] = variant["name"]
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
        if cfg.get("llm_outage"):
            from src.agents.llm_client import MeteredLLMClient, ScriptedLLMClient

            def down(schema, ctx, prompt):
                raise ConnectionError("provedor fora do ar (falha injetada)")
            client = MeteredLLMClient(ScriptedLLMClient(down))
        else:
            client = make_llm_client(llm, seed=seed, cache_path=llm_cache if llm != "mock" else None,
                                     max_calls=llm_max_calls if llm != "mock" else None,
                                     temperature=float(spec_temperature(cfg)))
    planted = cfg.get("planted")
    if planted in ("conluio", "conluio_com_honestos"):
        runner, bidders = build_colluders(cfg, tender, market, seed, n_tenders, honest=planted == "conluio_com_honestos")
    else:
        skip = planted == "pregoeiro_fora_de_ordem"
        runner, bidders = build_demo(
            n_tenders, seed, llm, None, bool(cfg.get("reflect", False)), mode=tender.dispute_mode,
            judgement="rule" if skip else tender.judgement_mode, with_auditor=cfg.get("auditor", True), market=market,
            config=tender, kinds=tuple(kinds), bidder_params=cfg.get("bidders"),
            auctioneer_params=cfg.get("auctioneer"), llm_client=client, base_costs=cfg.get("base_costs"))
        if skip:
            from experiments.planted import OrderSkippingAuctioneer
            from src.bidsim import AUCTIONEER_ID
            runner.register_agent(OrderSkippingAuctioneer(AUCTIONEER_ID, runner.event_bus, **(cfg.get("auctioneer") or {})))
        if planted in ("mensagem_sensivel", "licitante_com_bug"):
            bidders = swap_first_reactive(runner, bidders, planted)
        elif planted not in (None, "pregoeiro_fora_de_ordem"):
            raise ValueError(f"irregularidade plantada desconhecida: {planted}")
    if cfg.get("order_seed") is not None:
        runner.rng = random.Random(f"ordem-{cfg['order_seed']}-{seed}")  # só a ordem; a natureza não muda
    return runner, bidders, client


def spec_temperature(cfg: dict) -> float:
    return cfg.get("llm_temperature", 0.7)


def build_colluders(cfg, tender, market, seed, n_tenders, honest: bool):
    """Gabarito do Controle: 3 licitantes em rodízio combinado (+2 reativos honestos, se pedido)."""
    from experiments.planted import ScriptedColluder
    from src.agents.auctioneer import Auctioneer
    from src.agents.auditor import Auditor
    from src.agents.bidder import Bidder
    from src.bidsim import AUCTIONEER_ID, AUDITOR_ID
    from src.runner import Runner

    runner = Runner(n_tenders=n_tenders, config=tender, seed=seed, market=market)
    bus = runner.event_bus
    group = [1, 2, 3]
    agents = [ScriptedColluder(i, c, bus, group) for i, c in zip(group, (780.0, 790.0, 800.0))]
    if honest:
        agents += [Bidder(4, 820.0, 0.25, 0.05, bus), Bidder(5, 840.0, 0.25, 0.05, bus)]
    others = []
    if tender.judgement_mode == "auctioneer":
        others.append(Auctioneer(AUCTIONEER_ID, bus, **(cfg.get("auctioneer") or {})))
    if cfg.get("auditor", True):
        others.append(Auditor(AUDITOR_ID, bus))
    for a in agents + others:
        runner.register_agent(a)
    return runner, agents


def swap_first_reactive(runner, bidders, planted):
    """Troca o comportamento do 1º reativo pelo plantado, mantendo ID, custo e posição no mercado."""
    from experiments.planted import CrashingBidder, SensitivePoster

    cls = SensitivePoster if planted == "mensagem_sensivel" else CrashingBidder
    target = next((b for b in bidders if b.kind == "reativo"), None)
    if target is None:
        raise ValueError(f"'{planted}' exige ao menos um licitante reativo na população")
    target.__class__ = cls  # mesma porta no barramento e mesmo estado; só muda a política de decisão
    return bidders


def resolve_target(target: str) -> int:
    from src.bidsim import AUCTIONEER_ID, AUDITOR_ID

    if target == "auctioneer":
        return AUCTIONEER_ID
    if target == "auditor":
        return AUDITOR_ID
    if target.startswith("bidder:"):
        return int(target.split(":", 1)[1])
    raise ValueError(f"alvo de falha desconhecido: {target}")


def tender_traffic(evs) -> dict:
    """Custo de comunicação de um certame, contado na ata."""
    c = {"n_events": len(evs), "n_public": 0, "n_private": 0, "n_judgement_msgs": 0, "n_appeal_msgs": 0,
         "n_forum_msgs": 0, "n_rejections": 0, "n_bus_violations": 0, "n_agent_failures": 0}
    for e in evs:
        if e.visibility == "audit":
            if e.action == "bus_violation":
                c["n_bus_violations"] += 1
            elif e.action == "agent_failure":
                c["n_agent_failures"] += 1
            continue
        c["n_private" if e.recipient is not None else "n_public"] += 1
        if e.topic == "judgement":
            c["n_judgement_msgs"] += 1
        elif e.topic == "appeal":
            c["n_appeal_msgs"] += 1
        elif e.action == "forum_message":
            c["n_forum_msgs"] += 1
        if e.action in ("bid_rejected", "act_rejected"):
            c["n_rejections"] += 1
    return c


def run_season(job: dict) -> dict:
    """Executa uma temporada (braço × semente) e devolve as linhas dos três CSVs."""
    from src.agents.llm_client import (
        CacheOnlyClient,
        CachingLLMClient,
        describe_client,
        find_layer,
        find_meter,
    )
    from src.phase import Phase

    arm, seed, spec = job["arm"], job["seed"], job["spec"]
    runner, bidders, client = build_runner(arm["config"], seed, spec["tenders"], spec["llm"], spec.get("llm_cache"),
                                           spec.get("llm_max_calls"))
    meter = find_meter(client) if client is not None else None
    faults = [(resolve_target(f["target"]), Phase(f["phase"]) if f.get("phase") else None)
              for f in arm["config"].get("faults") or []]
    t0 = time.time()
    llm_by_tender = {}
    try:
        for tid in range(1, spec["tenders"] + 1):
            for aid, phase in faults:  # a falha se repete em todo certame
                runner.revive(aid)
                runner.kill(aid, phase)
            before = dict(meter.usage) if meter else {}
            runner.run_tender(tid)
            if meter:
                llm_by_tender[tid] = {k: meter.usage[k] - before.get(k, 0)
                                      for k in ("calls", "input_tokens", "output_tokens", "errors")}
    finally:
        cache = find_layer(client, CachingLLMClient) if client is not None else None
        if cache is not None:
            cache.flush()  # grava o que já foi pago, mesmo se a temporada for interrompida
    kinds = {a.agent_id: a.kind for a in bidders}
    base = {"arm": arm["arm"], **arm["labels"], "seed": seed}
    tenders, bids, agents = [], [], []
    hist = runner.event_bus.history
    proposals, by_tender = {}, {}
    for e in hist:
        by_tender.setdefault(e.tender_id, []).append(e)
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
            "n_forum_posts": sum(1 for e in by_tender.get(r["tender_id"], []) if e.action == "forum_post"),
            **tender_traffic(by_tender.get(r["tender_id"], [])),
            **{f"llm_{k}": v for k, v in llm_by_tender.get(r["tender_id"], {}).items()},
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
    usage = dict(meter.usage) if meter else {}
    replay = find_layer(client, CacheOnlyClient) if client is not None else None
    return {"tenders": tenders, "bids": bids, "agents": agents,
            "meta": {"arm": arm["arm"], "seed": seed, "seconds": round(time.time() - t0, 2),
                     "failures": len(runner.failures), "llm_usage": usage,
                     "llm_latency": meter.latency_summary() if meter else {},
                     "llm_latencies": [round(x, 4) for x in meter.latencies] if meter else [],
                     "llm": describe_client(client),
                     "llm_cache_hits": getattr(find_layer(client, CachingLLMClient), "hits", 0) if client else 0,
                     "cache_misses": replay.misses if replay else 0}}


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
    p.add_argument("--llm", default=None, help="substitui o llm do YAML (ex.: replay:anthropic:claude-haiku-5-5)")
    p.add_argument("--allow-misses", type=int, default=0,
                   help="replay: tolera até N faltas no cache (chamadas que falharam no provedor em caches "
                        "gravados antes de os erros irem para o cache); confira que os CSVs saem idênticos")
    args = p.parse_args(argv)
    spec = load(args.config)
    if args.llm:
        spec["llm"] = args.llm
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
    usage = {"calls": 0, "input_tokens": 0, "output_tokens": 0, "errors": 0, "refused": 0}
    for o in outs:
        for k in usage:
            usage[k] += o["meta"]["llm_usage"].get(k, 0)
    lat = sorted(x for o in outs for x in o["meta"].pop("llm_latencies"))
    latency = {}
    if lat:
        pick = lambda q: lat[min(len(lat) - 1, int(q * (len(lat) - 1) + 0.5))]
        latency = {"n": len(lat), "median_s": round(pick(0.5), 3), "p95_s": round(pick(0.95), 3),
                   "max_s": round(lat[-1], 3), "total_s": round(sum(lat), 1)}
    llm_info = next((o["meta"]["llm"] for o in outs if o["meta"]["llm"]), {})
    misses = sum(o["meta"]["cache_misses"] for o in outs)
    meta = {"name": spec["name"], "config": spec, "arms": all_arms, "commit": git_commit(),
            "python": sys.version.split()[0], "seconds": round(time.time() - t0, 1),
            "llm": llm_info, "llm_usage_total": usage, "llm_latency_total": latency, "cache_misses": misses,
            "seasons": [o["meta"] for o in outs]}
    (out / "meta.json").write_text(json.dumps(meta, ensure_ascii=False, indent=1, default=str), encoding="utf-8")
    failures = sum(o["meta"]["failures"] for o in outs)
    print(f"Pronto em {meta['seconds']}s -> {out} (falhas de agente isoladas: {failures}; chamadas LLM: {usage['calls']})")
    if latency:
        print(f"Latência do LLM: mediana {latency['median_s']}s, p95 {latency['p95_s']}s, total {latency['total_s']}s")
    if misses > args.allow_misses:
        sys.exit(f"ERRO: {misses} resposta(s) ausente(s) no cache: a reexecução não é idêntica à original.")
    if misses:
        print(f"Aviso: {misses} falta(s) no cache toleradas (--allow-misses {args.allow_misses}); compare os CSVs.")


if __name__ == "__main__":
    main()
