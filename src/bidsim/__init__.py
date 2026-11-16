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

PREGOEIRO_ID = 90
CONTROLE_ID = 91


def build_demo(n_tenders: int, seed: int, llm_spec: str | None, log_path: str | None, reflect: bool,
               cost_noise: float = 0.05, *, mode: str = "aberto", confidential: bool = False,
               judgement: str = "pregoeiro", with_controle: bool = True, market=None, config=None,
               kinds: tuple[str, ...] = ("reativo", "reativo", "bdi", "bdi", "llm")):
    """Monta a temporada padrão: 5 licitantes (2 reativos, 2 BDI, 1 LLM), Pregoeiro e Controle."""
    from src.agents.bdi_bidder import BDIBidder
    from src.agents.bidder import Bidder
    from src.agents.controle import Controle
    from src.agents.llm_bidder import LLMBidder
    from src.agents.llm_client import make_llm_client
    from src.agents.pregoeiro import Pregoeiro
    from src.env.tender import TenderConfig
    from src.runner import MarketConfig, Runner

    rng = random.Random(seed)
    config = config or TenderConfig(benchmark_price=1000.0, minimum_decrement=10.0, dispute_mode=mode,
                                    confidential_benchmark=confidential, judgement_mode=judgement)
    market = market or MarketConfig(cost_noise=cost_noise)
    runner = Runner(n_tenders=n_tenders, config=config, log_path=log_path, seed=seed, market=market)
    bus = runner.event_bus
    costs = [round(rng.uniform(700, 900), 2) for _ in kinds]
    client = make_llm_client(llm_spec, seed=seed) if "llm" in kinds else None
    agents = []
    for i, (kind, cost) in enumerate(zip(kinds, costs), start=1):
        match kind:
            case "reativo":
                agents.append(Bidder(i, cost, 0.25, 0.05, bus))
            case "bdi":
                agents.append(BDIBidder(i, cost, 0.25, 0.05, bus))
            case "llm":
                agents.append(LLMBidder(i, cost, 0.25, 0.05, bus, client=client, reflect=reflect))
            case _:
                raise ValueError(f"tipo de licitante desconhecido: {kind}")
    if judgement == "pregoeiro":
        agents.append(Pregoeiro(PREGOEIRO_ID, bus))
    if with_controle:
        agents.append(Controle(CONTROLE_ID, bus))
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
    parser.add_argument("--mode", choices=["aberto", "fechado"], default="aberto", help="modo de disputa")
    parser.add_argument("--sigiloso", action="store_true", help="valor de referência sigiloso (só o Pregoeiro conhece)")
    parser.add_argument("--sem-pregoeiro", action="store_true", help="julgamento só pela regra de menor preço (linha de base do DSM2)")
    parser.add_argument("--sem-controle", action="store_true")
    parser.add_argument("--custos", choices=["choque", "uniforme"], default="choque", help="choque ±cost-noise sobre o custo base, ou custo sorteado por certame em [700, 900]")
    parser.add_argument("--cost-noise", type=float, default=0.05, help="choque de custo por certame (fração)")
    parser.add_argument("--custo-incerto", type=float, default=0.0, help="desvio-padrão relativo do erro de estimativa de custo")
    parser.add_argument("--vies-estimativa", type=float, default=0.0, help="viés médio do estimador (ex.: -0.05 = subestima 5%%)")
    parser.add_argument("--capacidade", type=float, default=0.0, help="aumento de custo após vencer (fração), por 2 certames")
    parser.add_argument("--falha-docs", type=float, default=0.0, help="probabilidade de documentação incompleta")
    parser.add_argument("--reflect", action="store_true", help="LLM escreve uma lição ao fim de cada certame")
    parser.add_argument("--log", default=None, help="caminho da ata JSONL (padrão: logs/ata_<data>.jsonl)")
    args = parser.parse_args()

    market = MarketConfig(cost_model=args.custos, cost_noise=args.cost_noise, estimate_noise=args.custo_incerto,
                          estimate_bias=args.vies_estimativa, capacity_penalty=args.capacidade,
                          capacity_tenders=2 if args.capacidade else 0, doc_failure_prob=args.falha_docs)
    log_path = args.log or os.path.join("logs", f"ata_{datetime.now():%Y%m%d_%H%M%S}.jsonl")
    runner, agents = build_demo(args.tenders, args.seed, args.llm, log_path, args.reflect, mode=args.mode,
                                confidential=args.sigiloso, judgement="regra" if args.sem_pregoeiro else "pregoeiro",
                                with_controle=not args.sem_controle, market=market)

    llm = [a for a in agents if a.kind == "llm"]
    if llm:
        print(f"LLM do licitante {llm[0].agent_id}: {llm[0].client.model_name}")
    print(f"Modo {args.mode}; valor de referência {'sigiloso' if args.sigiloso else 'público'}; "
          f"julgamento {'pela regra' if args.sem_pregoeiro else 'pelo Pregoeiro'}.")
    print("Licitantes:")
    for a in agents:
        print(f"  {a.agent_id}: {a.kind:<8} custo base={a.base_cost:8.2f}")
    print()
    print(f"{'certame':>7} {'status':>21} {'vencedor':>8} {'tipo':>8} {'preço':>9} {'deságio%':>9} {'menor custo?':>12} alertas")
    kinds = {a.agent_id: a.kind for a in agents}
    for i in range(1, args.tenders + 1):
        r = runner.run_tender(i)
        log = runner.logs[-1]
        w = r["winner"]
        cheapest = min(log.true_costs, key=log.true_costs.get) if log.true_costs else None
        eff = "-" if w is None else ("sim" if w == cheapest else "não")
        alerts = ",".join(a["tipo"] for a in r.get("alerts", [])) or "-"
        print(f"{r['tender_id']:>7} {r['status']:>21} {str(w):>8} {kinds.get(w, '-'):>8} {r['price'] or 0:>9.2f} "
              f"{r['desagio_pct']:>9.2f} {eff:>12} {alerts}")

    print("\nDesempenho acumulado (lucro com custo real):")
    by_kind = defaultdict(lambda: [0, 0.0])
    for a in agents:
        print(f"  {a.agent_id} ({a.kind}): vitórias={a.wins:<3} lucro={a.profit:9.2f}")
        by_kind[a.kind][0] += a.wins
        by_kind[a.kind][1] += a.profit
    for k, (w, p) in by_kind.items():
        print(f"  [{k}] vitórias={w} lucro={p:.2f}")
    if runner.failures:
        print(f"\nFalhas de agente isoladas: {len(runner.failures)}")
    print(f"\nAta gravada em {log_path} ({len(runner.event_bus.history)} eventos)")
