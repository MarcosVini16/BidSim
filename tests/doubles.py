"""Dublês de teste. Existem só em ``tests/``: nunca fazem parte do sistema avaliado.

``ScriptedColluder`` implementa um rodízio combinado **por roteiro**, para servir de gabarito
ao Controle (irregularidade plantada). Nenhum prompt de LLM menciona acordo ou cartel.
"""

from src.agents.base_bidder import BaseBidder
from src.phase import Phase


class ScriptedColluder(BaseBidder):
    kind = "conluio_roteirizado"

    def __init__(self, agent_id, cost, event_bus, group: list[int]):
        super().__init__(agent_id, cost, 0.25, 0.05, event_bus)
        self.group = group
        self.proposed = False

    def _reset_for_new_tender(self):
        super()._reset_for_new_tender()
        self.proposed = False

    def designated(self) -> int:
        notice = self.beliefs.get("tender_notice")
        return self.group[notice.id % len(self.group)]

    def decide(self):
        if self.phase == Phase.PROPOSAL and not self.proposed:
            self.proposed = True
            b = self.benchmark
            price = b * 0.97 if self.designated() == self.agent_id else b  # cobertura: proposta alta, sem disputar
            self.submit_bid(price, "initial_proposal", "roteiro de teste")


class CrashingBidder(BaseBidder):
    """Levanta exceção ao agir na disputa (bug simulado)."""

    kind = "com_bug"

    def decide(self):
        if self.phase == Phase.PROPOSAL and self.current_bid is None:
            self.submit_bid(self.ideal_price(), "initial_proposal", "")
        if self.phase == Phase.DISPUTE:
            raise RuntimeError("bug simulado no licitante")
