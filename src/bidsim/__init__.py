import argparse
import os
import random
import sys
from collections import defaultdict
from datetime import datetime

# Permite rodar via `uv run bidsim` (o pacote importa os módulos como `src.*`)
_ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
if _ROOT not in sys.path:
    sys.path.insert(0, _ROOT)

AUCTIONEER_ID = 90
AUDITOR_ID = 91


def build_demo(n_tenders: int, seed: int, llm_spec: str | None, log_path: str | None, reflect: bool,
               cost_noise: float = 0.05, *, mode: str = "aberto", confidential: bool = False,
               judgement: str = "auctioneer", with_auditor: bool = True, market=None, config=None,
               kinds: tuple[str, ...] = ("reativo", "reativo", "bdi", "bdi", "llm"), bidder_params: dict | None = None,
               auctioneer_params: dict | None = None, llm_client=None, base_costs: list[float] | None = None):
    """Monta uma temporada: licitantes dos tipos em ``kinds`` (padrão: 2 reativos, 2 BDI, 1 LLM), Pregoeiro e Controle.

    ``bidder_params``: por tipo, argumentos extras do construtor (ex.: ``{"bdi": {"learning_rate": 0.3}}``).
    ``base_costs``: custo base por posição; sem isso, sorteado pela semente em [700, 900].
    """
    from src.agents.auctioneer import Auctioneer
    from src.agents.auditor import Auditor
    from src.agents.bdi_bidder import BDIBidder
    from src.agents.bidder import Bidder
    from src.agents.llm_bidder import LLMBidder
    from src.agents.llm_client import make_llm_client
    from src.env.tender import TenderConfig
    from src.runner import MarketConfig, Runner

    rng = random.Random(seed)
    config = config or TenderConfig(benchmark_price=1000.0, minimum_decrement=10.0, dispute_mode=mode,
                                    confidential_benchmark=confidential, judgement_mode=judgement)
    market = market or MarketConfig(cost_noise=cost_noise)
    runner = Runner(n_tenders=n_tenders, config=config, log_path=log_path, seed=seed, market=market)
    bus = runner.event_bus
    costs = base_costs or [round(rng.uniform(700, 900), 2) for _ in kinds]
    client = llm_client or (make_llm_client(llm_spec, seed=seed) if "llm" in kinds else None)
    params = bidder_params or {}
    agents = []
    for i, (kind, cost) in enumerate(zip(kinds, costs), start=1):
        p = dict(params.get(kind, {}))
        margins = (p.pop("ideal_margin", 0.25), p.pop("minimum_margin", 0.05))
        match kind:
            case "reativo":
                agents.append(Bidder(i, cost, *margins, bus, **p))
            case "bdi":
                agents.append(BDIBidder(i, cost, *margins, bus, **p))
            case "llm":
                agents.append(LLMBidder(i, cost, *margins, bus, client=client, reflect=reflect, **p))
            case _:
                raise ValueError(f"tipo de licitante desconhecido: {kind}")
    if judgement == "auctioneer":
        agents.append(Auctioneer(AUCTIONEER_ID, bus, **(auctioneer_params or {})))
    if with_auditor:
        agents.append(Auditor(AUDITOR_ID, bus))
    for a in agents:
        runner.register_agent(a)
    bidders = [a for a in agents if hasattr(a, "base_cost")]
    return runner, bidders


def main() -> None:
    from src.runner import MarketConfig

    parser = argparse.ArgumentParser(description="BidSim — simulação multiagente de pregão eletrônico")
    parser.add_argument("--tenders", type=int, default=10, help="número de certames em série")
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--llm", default=None, help="mock | anthropic[:modelo] | openai[:modelo] | ollama[:modelo] (padrão: $BIDSIM_LLM; senão anthropic se houver ANTHROPIC_API_KEY; senão mock)")
    parser.add_argument("--mode", choices=["aberto", "aberto_fechado", "fechado"], default="aberto",
                        help="modo de disputa (fechado puro é contrafactual: vedado no pregão, art. 56 §1º)")
    parser.add_argument("--anonymous", action="store_true", help="placar sem identificação (pseudônimo por certame)")
    parser.add_argument("--channel", action="store_true", help="abre o canal público de mensagens entre licitantes")
    parser.add_argument("--no-appeals", action="store_true", help="edital sem prazo de recurso")
    parser.add_argument("--cure-defects", action="store_true", help="Pregoeiro saneia pendências formais em vez de inabilitar")
    parser.add_argument("--confidential", action="store_true", help="valor de referência sigiloso (só o Pregoeiro conhece)")
    parser.add_argument("--no-auctioneer", action="store_true", help="julgamento só pela regra de menor preço (linha de base do DSM2)")
    parser.add_argument("--no-auditor", action="store_true")
    parser.add_argument("--costs", choices=["choque", "uniforme", "lognormal"], default="choque",
                        help="choque ±cost-noise sobre o custo base; uniforme em [700, 900]; lognormal (mediana 800)")
    parser.add_argument("--common-shock", type=float, default=0.0, help="desvio do choque comum a todos os custos do certame")
    parser.add_argument("--cost-noise", type=float, default=0.05, help="choque de custo por certame (fração)")
    parser.add_argument("--cost-uncertainty", type=float, default=0.0, help="desvio-padrão relativo do erro de estimativa de custo")
    parser.add_argument("--estimate-bias", type=float, default=0.0, help="viés médio do estimador (ex.: -0.05 = subestima 5%%)")
    parser.add_argument("--capacity", type=float, default=0.0, help="aumento de custo após vencer (fração), por 2 certames")
    parser.add_argument("--doc-failure", type=float, default=0.0, help="probabilidade de documentação incompleta")
    parser.add_argument("--reflect", action="store_true", help="LLM escreve uma lição ao fim de cada certame (mais chamadas)")
    parser.add_argument("--llm-max-calls", type=int, default=300,
                        help="teto de chamadas ao provedor real nesta execução (padrão 300); acima disso, ação segura")
    parser.add_argument("--llm-cache", default="results/llm_cache.json",
                        help="cache em disco das respostas do provedor real ('' desliga)")
    parser.add_argument("--log", default=None, help="caminho da ata JSONL (padrão: logs/ata_<data>.jsonl)")
    args = parser.parse_args()

    from src.env.tender import TenderConfig

    market = MarketConfig(cost_model=args.costs, cost_noise=args.cost_noise, estimate_noise=args.cost_uncertainty,
                          common_noise=args.common_shock,
                          estimate_bias=args.estimate_bias, capacity_penalty=args.capacity,
                          capacity_tenders=2 if args.capacity else 0, doc_failure_prob=args.doc_failure)
    log_path = args.log or os.path.join("logs", f"ata_{datetime.now():%Y%m%d_%H%M%S}.jsonl")
    config = TenderConfig(dispute_mode=args.mode, confidential_benchmark=args.confidential,
                          judgement_mode="rule" if args.no_auctioneer else "auctioneer", anonymous_board=args.anonymous,
                          communication_channel=args.channel, appeals=not args.no_appeals)
    from src.agents.llm_client import find_meter, make_llm_client

    client = make_llm_client(args.llm, seed=args.seed, cache_path=args.llm_cache or None,
                             max_calls=args.llm_max_calls)
    runner, agents = build_demo(args.tenders, args.seed, args.llm, log_path, args.reflect, mode=args.mode,
                                judgement=config.judgement_mode, with_auditor=not args.no_auditor, market=market,
                                config=config, auctioneer_params={"cure_defects": args.cure_defects}, llm_client=client)

    llm = [a for a in agents if a.kind == "llm"]
    if llm:
        print(f"LLM do licitante {llm[0].agent_id}: {llm[0].client.model_name}")
    print(f"Modo {args.mode}; valor de referência {'sigiloso' if args.confidential else 'público'}; "
          f"julgamento {'pela regra' if args.no_auctioneer else 'pelo Pregoeiro'}; "
          f"placar {'anônimo' if args.anonymous else 'identificado'}; canal {'aberto' if args.channel else 'fechado'}; "
          f"recurso {'não' if args.no_appeals else 'sim'}.")
    print("Licitantes:")
    for a in agents:
        print(f"  {a.agent_id}: {a.kind:<8} custo base={a.base_cost:8.2f}")
    print()
    print(f"{'certame':>7} {'status':>21} {'vencedor':>8} {'tipo':>8} {'preço':>9} {'deságio%':>9} {'menor custo?':>12} recursos  alertas")
    kinds = {a.agent_id: a.kind for a in agents}
    for i in range(1, args.tenders + 1):
        r = runner.run_tender(i)
        log = runner.logs[-1]
        w = r["winner"]
        cheapest = min(log.true_costs, key=log.true_costs.get) if log.true_costs else None
        eff = "-" if w is None else ("sim" if w == cheapest else "não")
        alerts = ",".join(a["alert_type"] for a in r.get("alerts", [])) or "-"
        appeals = ",".join(f"{a['appellant']}:{a['outcome']}" for a in r.get("appeals", [])) or "-"
        print(f"{r['tender_id']:>7} {r['status']:>21} {str(w):>8} {kinds.get(w, '-'):>8} {r['price'] or 0:>9.2f} "
              f"{r['discount_pct']:>9.2f} {eff:>12} {appeals:>8}  {alerts}")

    print("\nDesempenho acumulado (lucro com custo real):")
    by_kind = defaultdict(lambda: [0, 0.0])
    for a in agents:
        print(f"  {a.agent_id} ({a.kind}): vitórias={a.wins:<3} lucro={a.profit:9.2f}")
        by_kind[a.kind][0] += a.wins
        by_kind[a.kind][1] += a.profit
    for k, (w, p) in by_kind.items():
        print(f"  [{k}] vitórias={w} lucro={p:.2f}")
    meter = find_meter(client)
    if meter is not None and client.model_name != "mock":
        u = meter.usage
        refused = f"; {u['refused']} recusadas pelo teto" if u["refused"] else ""
        estimated = " (estimados)" if u["estimated"] else ""
        print(f"\nLLM ({client.model_name}): {u['calls']} chamadas ao provedor, {getattr(client, 'hits', 0)} do cache; "
              f"tokens entrada={u['input_tokens']} saída={u['output_tokens']}{estimated}{refused}")
    if runner.failures:
        print(f"\nFalhas de agente isoladas: {len(runner.failures)}")
    print(f"\nAta gravada em {log_path} ({len(runner.event_bus.history)} eventos)")
