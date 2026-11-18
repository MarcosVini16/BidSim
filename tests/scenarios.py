"""Cenários nomeados e reprodutíveis (semente fixa), usados pelos testes e2e e de falha."""

from src.agents.auctioneer import Auctioneer
from src.agents.auditor import Auditor
from src.agents.bdi_bidder import BDIBidder
from src.agents.bidder import Bidder
from src.bidsim import AUCTIONEER_ID, AUDITOR_ID, build_demo
from src.env.tender import TenderConfig
from src.runner import MarketConfig, Runner
from tests.doubles import ScriptedColluder


def default(n=6, seed=11, channel=False, anonymous=False, appeals=True, **kw):
    """Temporada padrão (2 reativos, 2 BDI, 1 LLM mock + Pregoeiro + Controle)."""
    if kw.get("config") is None:
        kw["config"] = TenderConfig(dispute_mode=kw.get("mode", "aberto"), confidential_benchmark=kw.get("confidential", False),
                                    judgement_mode=kw.get("judgement", "auctioneer"), communication_channel=channel,
                                    anonymous_board=anonymous, appeals=appeals)
    runner, bidders = build_demo(n, seed, "mock", None, False, **kw)
    return runner, bidders


def custom(bidders_spec, n, seed=5, market=None, auditor=True, auctioneer=True, log_path=None, **cfg):
    """``bidders_spec``: lista de (classe, custo) ou fábrica ``f(bus) -> agente``."""
    cfg.setdefault("benchmark_price", 1000.0)
    runner = Runner(n_tenders=n, config=TenderConfig(**cfg), seed=seed, market=market or MarketConfig(), log_path=log_path)
    bus = runner.event_bus
    agents = []
    for i, spec in enumerate(bidders_spec, start=1):
        if callable(spec) and not isinstance(spec, tuple):
            agents.append(spec(i, bus))
        else:
            cls, cost = spec
            agents.append(cls(i, cost, 0.25, 0.05, bus))
    if auctioneer:
        agents.append(Auctioneer(AUCTIONEER_ID, bus))
    if auditor:
        agents.append(Auditor(AUDITOR_ID, bus))
    for a in agents:
        runner.register_agent(a)
    return runner, agents


def colluders(n=14, seed=3):
    group = [1, 2, 3]
    spec = [lambda i, bus, c=c: ScriptedColluder(i, c, bus, group) for c in (780.0, 790.0, 800.0)]
    return custom(spec, n, seed)


def capacity_rotation(n=14, seed=3):
    market = MarketConfig(capacity_penalty=0.15, capacity_tenders=2)
    return custom([(Bidder, 780.0), (Bidder, 790.0), (BDIBidder, 800.0)], n, seed, market=market)
