"""Utilitários de teste: ambiente mínimo com portas registradas."""

from src.env.event_bus import EventBus
from src.env.tender import Tender, TenderConfig
from src.models.acts import Bid, Role


class Env:
    """Barramento + certame + portas, para dirigir o ambiente tick a tick nos testes."""

    def __init__(self, bidders=(1, 2), pregoeiro: int | None = None, controle: int | None = None,
                 observer: int = 99, **config):
        self.bus = EventBus()
        self.ports = {b: self.bus.register(b, Role.BIDDER) for b in bidders}
        if pregoeiro is not None:
            self.ports[pregoeiro] = self.bus.register(pregoeiro, Role.PREGOEIRO)
            for t in ("ranking", "judgement", "act_rejected"):
                self.ports[pregoeiro].subscribe(t)
        if controle is not None:
            self.ports[controle] = self.bus.register(controle, Role.CONTROLE)
        for b in bidders:
            for t in ("bid_rejected", "act_rejected", "judgement", "leaderboard_update", "tender_result"):
                self.ports[b].subscribe(t)
        self.obs = self.bus.register(observer, Role.CONTROLE)
        for t in ("tender_result", "bid_rejected", "act_rejected", "incident", "proposal", "judgement"):
            self.obs.subscribe(t, "audit")
        defaults = dict(proposal_ticks=1, dispute_quiescence_ticks=2, judgement_max_ticks=6, control_max_ticks=1)
        defaults.update(config)
        self.config = TenderConfig(**defaults)
        self.tender = Tender(1, self.bus, self.config)
        self.tender.initiate_tender()
        self.tick = 0

    def bid(self, agent_id, price, act=None):
        act = act or ("initial_proposal" if self.tender.current_phase == "proposal" else "lower_bid")
        return self.ports[agent_id].publish(act, Bid(price=price) if isinstance(price, (int, float)) and not isinstance(price, bool) and price == price and price not in (float("inf"), float("-inf")) and price > 0 else {"price": price})

    def step(self, n=1):
        for _ in range(n):
            self.tick += 1
            self.bus.tick = self.tick
            self.tender.update(self.bus.drain_inbox(0), self.tick)

    def observed(self, action=None):
        return [e for e in self.bus.drain_inbox(99) if action is None or e.action == action]

    def run_to(self, phase, limit=100):
        for _ in range(limit):
            if self.tender.current_phase == phase:
                return
            self.step()
        raise AssertionError(f"não chegou a {phase}")
