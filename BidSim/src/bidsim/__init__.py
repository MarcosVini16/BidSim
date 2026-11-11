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


def build_demo(n_tenders: int, seed: int, llm_spec: str | None, log_path: str | None, reflect: bool,
               cost_noise: float = 0.05):
    from src.agents.bdi_bidder import BDIBidder
    from src.agents.bidder import Bidder
    from src.agents.llm_bidder import LLMBidder
    from src.agents.llm_client import make_llm_client
    from src.env.tender import TenderConfig
    from src.runner import Runner

    rng = random.Random(seed)
    config = TenderConfig(benchmark_price=1000.0, minimum_decrement=10.0)
    runner = Runner(n_tenders=n_tenders, config=config, log_path=log_path, seed=seed, cost_noise=cost_noise)
    bus = runner.event_bus
    costs = [round(rng.uniform(700, 900), 2) for _ in range(5)]
    client = make_llm_client(llm_spec, seed=seed)
    agents = [
        Bidder(1, costs[0], 0.25, 0.05, bus),
        Bidder(2, costs[1], 0.25, 0.05, bus),
        BDIBidder(3, costs[2], 0.25, 0.05, bus),
        BDIBidder(4, costs[3], 0.25, 0.05, bus),
        LLMBidder(5, costs[4], 0.25, 0.05, bus, client=client, reflect=reflect),
    ]
    for a in agents:
        runner.register_agent(a)
    return runner, agents


def main() -> None:
    parser = argparse.ArgumentParser(description="BidSim — simulação multiagente de pregão eletrônico")
    parser.add_argument("--tenders", type=int, default=10, help="número de certames em série")
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--llm", default=None, help="mock | anthropic[:modelo] | openai[:modelo] | ollama[:modelo] (padrão: $BIDSIM_LLM; senão anthropic se houver ANTHROPIC_API_KEY; senão mock)")
    parser.add_argument("--cost-noise", type=float, default=0.05, help="choque de custo por certame (fração, ex.: 0.05)")
    parser.add_argument("--reflect", action="store_true", help="LLM escreve uma lição ao fim de cada certame")
    parser.add_argument("--log", default=None, help="caminho da ata JSONL (padrão: logs/ata_<data>.jsonl)")
    args = parser.parse_args()

    log_path = args.log or os.path.join("logs", f"ata_{datetime.now():%Y%m%d_%H%M%S}.jsonl")
    runner, agents = build_demo(args.tenders, args.seed, args.llm, log_path, args.reflect, args.cost_noise)

    print(f"LLM do licitante 5: {agents[-1].client.model_name}")
    print("Licitantes:")
    for a in agents:
        print(f"  {a.agent_id}: {a.kind:<8} custo base={a.base_cost:8.2f}")
    print()
    print(f"{'certame':>7} {'vencedor':>9} {'tipo':>8} {'preço':>9} {'deságio%':>9}  custo do vencedor")
    kinds = {a.agent_id: a.kind for a in agents}
    by_id = {a.agent_id: a for a in agents}
    for i in range(1, args.tenders + 1):
        r = runner.run_tender(i)
        w = r["winner"]
        wc = f"{by_id[w].cost:.2f}" if w else "-"
        print(f"{r['tender_id']:>7} {str(w):>9} {kinds.get(w, '-'):>8} {r['price'] or 0:>9.2f} {r['desagio_pct']:>9.2f}  {wc}")

    print("\nDesempenho acumulado:")
    by_kind = defaultdict(lambda: [0, 0.0])
    for a in agents:
        print(f"  {a.agent_id} ({a.kind}): vitórias={a.wins:<3} lucro={a.profit:9.2f}")
        by_kind[a.kind][0] += a.wins
        by_kind[a.kind][1] += a.profit
    for k, (w, p) in by_kind.items():
        print(f"  [{k}] vitórias={w} lucro={p:.2f}")
    print(f"\nAta gravada em {log_path} ({len(runner.event_bus.history)} eventos)")
