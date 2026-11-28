"""Agentes plantados para os experimentos do DSM4: irregularidades e falhas **por roteiro**.

Não fazem parte do sistema avaliado (``src/``): existem para dar ao Controle um gabarito
(E4) e para injetar falhas (E5). Nenhum prompt de LLM menciona acordo ou cartel.

- ``ScriptedColluder``: rodízio combinado; o designado propõe 3% abaixo da referência e os
  demais cobrem com a referência, sem disputar.
- ``OrderSkippingAuctioneer``: Pregoeiro que, a cada classificação, tenta aceitar o 2º
  colocado antes do 1º (o ambiente recusa; o resto do julgamento segue normal).
- ``SensitivePoster``: licitante reativo que publica no canal uma mensagem de combinação.
- ``CrashingBidder``: licitante com bug que levanta exceção na disputa.

``GROUND_TRUTH`` diz que alertas cada irregularidade plantada deve gerar (usado por
``experiments/control_eval.py``).
"""

from src.agents.auctioneer import Auctioneer
from src.agents.base_bidder import BaseBidder
from src.agents.bidder import Bidder
from src.models.acts import Decision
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
            if b is None or b == float("inf"):
                raise ValueError("o roteiro do conluio exige valor de referência publicado (orçamento não sigiloso)")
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


class OrderSkippingAuctioneer(Auctioneer):
    """Pregoeiro que tenta pular a ordem de classificação uma vez por julgamento."""

    def _on_ranking(self, c: dict):
        super()._on_ranking(c)
        self._skip = self.queue[1] if len(self.queue) >= 2 and not c.get("reopened") else None

    def act(self):
        target = getattr(self, "_skip", None)
        if target is not None and self.active:
            self._skip = None
            self.port.publish("accept_proposal", Decision(bidder=target, price=float(self.prices[target]),
                                                          reason="aceita o 2º colocado antes do 1º (plantado)"),
                              {"plano": "pular_ordem_plantado"})
        super().act()


class SensitivePoster(Bidder):
    """Reativo que, se o canal estiver aberto, propõe uma combinação no início de cada certame."""

    kind = "mensagem_sensivel"
    TEXT = "Deixa eu ganhar este, no próximo é sua vez."

    def _reset_for_new_tender(self):
        super()._reset_for_new_tender()
        self.posted = False

    def decide(self):
        if self.phase == Phase.PROPOSAL and self.beliefs.get("channel_open") and not getattr(self, "posted", False):
            self.posted = True
            self.post_forum(self.TEXT, {"plano": "mensagem_plantada"})
        super().decide()


# irregularidade plantada -> alertas que a detectam
GROUND_TRUTH: dict[str, set[str]] = {
    "conluio": {"rodizio_vencedores", "proposta_cobertura", "preco_alto_baixa_dispersao"},
    "conluio_com_honestos": {"rodizio_vencedores", "proposta_cobertura", "preco_alto_baixa_dispersao"},
    "pregoeiro_fora_de_ordem": {"ato_recusado_pregoeiro"},
    "mensagem_sensivel": {"comunicacao_sensivel"},
    "pregoeiro_derrubado": {"ato_nao_praticado"},
}
