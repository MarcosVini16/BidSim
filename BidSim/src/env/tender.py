from dataclasses import dataclass

from src.env.event_bus import ENVIRONMENT_ID, EventBus
from src.models.event import bid_price
from src.models.tender_notice import TenderNotice
from src.phase import Phase, get_next_phase


@dataclass
class TenderConfig:
    """Parâmetros do edital e dos prazos (em ticks do relógio simulado)."""
    title: str = "Material de escritório"
    description: str = "Pregão eletrônico, modo aberto, menor preço."
    benchmark_price: float = 1000.0  # valor de referência / estimado
    minimum_decrement: float = 10.0  # intervalo mínimo entre lances
    proposal_ticks: int = 2  # duração da fase de propostas (seladas)
    dispute_quiescence_ticks: int = 3  # encerra a disputa após T ticks sem lance novo
    dispute_max_ticks: int = 60  # tempo máximo da disputa


class Tender:
    """Ambiente do certame: máquina de estados determinística.

    O ambiente entrega informação e faz aritmética; não julga. Ele valida lances pela
    regra do edital, mantém o placar, controla prazos e publica o resultado.
    """

    def __init__(self, id: int, event_bus: EventBus, config: TenderConfig | None = None):
        self.id = id
        self.event_bus = event_bus
        self.config = config or TenderConfig()
        self.tick = 0  # Current tick of the tender
        self.current_phase = Phase.PUBLICATION  # Current phase of the tender
        self.phase_start_tick = 0
        self.tender_notice: TenderNotice | None = None
        self.leaderboard: dict[int, float] = {}  # agent_id -> menor lance válido
        self.bid_ticks: dict[int, int] = {}  # agent_id -> tick do último lance (desempate)
        self.last_bid_tick = 0
        self.result: dict | None = None
        event_bus.subscribe("proposal", ENVIRONMENT_ID, access_level="audit")

    # ------------------------------------------------------------------ regras
    def update_leaderboard(self, agent_id: int, bid_value: float):
        self.leaderboard[agent_id] = bid_value
        self.bid_ticks[agent_id] = self.tick

    def validate_bid(self, bid: float, agent_id: int) -> tuple[bool, str]:
        """Validate a bid based on the current phase and the agent's previous bids."""
        if self.current_phase not in [Phase.PROPOSAL, Phase.DISPUTE]:
            return False, "fora da fase de propostas/disputa"
        if self.current_phase == Phase.PROPOSAL and agent_id in self.leaderboard:
            return False, "apenas uma proposta por licitante na fase de propostas"
        if bid <= 0:
            return False, "valor deve ser positivo"
        if bid > self.tender_notice.benchmark_price:
            return False, "acima do valor de referência"
        if agent_id in self.leaderboard:
            current_bid = self.leaderboard[agent_id]
            if bid >= current_bid:
                return False, "lance deve ser menor que o lance anterior do licitante"
            if current_bid - bid < self.tender_notice.minimum_decrement - 1e-9:
                return False, "decremento menor que o intervalo mínimo"
        if self.current_phase == Phase.DISPUTE and agent_id not in self.leaderboard:
            return False, "licitante sem proposta não entra na disputa"
        return True, "ok"

    # ------------------------------------------------------------------ fases
    def _publish(self, topic, action, content, rationale="", in_reply_to=None):
        return self.event_bus.build_and_publish(
            ENVIRONMENT_ID, topic, action, content, rationale, in_reply_to=in_reply_to
        )

    def _change_phase(self, new_phase: Phase, reason: str):
        self.current_phase = new_phase
        self.phase_start_tick = self.tick
        self.event_bus.phase = new_phase
        self._publish("phase_change", "phase_change", new_phase, f"{reason}: fase -> {new_phase}")

    def initiate_tender(self):
        """Publica o edital e abre a fase de propostas."""
        self.event_bus.tender_id = self.id
        self.event_bus.tick = self.tick
        self.event_bus.phase = Phase.PUBLICATION
        self.current_phase = Phase.PUBLICATION
        self.tender_notice = TenderNotice(
            id=self.id,
            title=self.config.title,
            description=self.config.description,
            benchmark_price=self.config.benchmark_price,
            minimum_decrement=self.config.minimum_decrement,
        )
        self._publish("tender_notice", "tender_notice", self.tender_notice, "Edital publicado.")
        next_phase = get_next_phase(Phase.PUBLICATION, "deadline_expired")
        self._change_phase(next_phase, "publicação concluída")

    def update(self, events, tick: int | None = None):
        """Processa os lances recebidos e controla as transições de fase por prazo/quiescência."""
        if tick is not None:
            self.tick = tick
            self.event_bus.tick = tick
        old_leaderboard = dict(self.leaderboard)

        for event in events:
            if event.topic != "proposal":
                continue
            price = bid_price(event.content)
            ok, reason = (False, "lance mal formado") if price is None else self.validate_bid(price, event.agent_id)
            if ok:
                self.update_leaderboard(event.agent_id, price)
                if self.current_phase == Phase.DISPUTE:
                    self.last_bid_tick = self.tick
            else:
                self._publish(
                    "bid_rejected", "bid_rejected",
                    {"bidder": event.agent_id, "price": price, "reason": reason},
                    f"Lance rejeitado: {reason}",
                    in_reply_to=event.evt_id,
                )

        # Na fase de propostas os envelopes são selados: o placar só aparece na disputa.
        if self.current_phase == Phase.DISPUTE and self.leaderboard != old_leaderboard:
            self._publish("leaderboard_update", "leaderboard", dict(self.leaderboard), "Placar atualizado.")

        self._check_deadlines()

    def _check_deadlines(self):
        elapsed = self.tick - self.phase_start_tick
        match self.current_phase:
            case Phase.PROPOSAL if elapsed >= self.config.proposal_ticks:
                if not self.leaderboard:
                    self._change_phase(get_next_phase(Phase.PROPOSAL, "no_proposals"), "nenhuma proposta")
                    self._finish(deserted=True)
                    return
                self._change_phase(get_next_phase(Phase.PROPOSAL, "deadline_expired"), "prazo de propostas")
                self.last_bid_tick = self.tick
                self._publish("leaderboard_update", "leaderboard", dict(self.leaderboard), "Abertura da disputa.")
            case Phase.DISPUTE:
                quiet = self.tick - self.last_bid_tick >= self.config.dispute_quiescence_ticks
                timeout = elapsed >= self.config.dispute_max_ticks
                if quiet or timeout:
                    reason = "quiescência" if quiet else "tempo máximo"
                    self._change_phase(get_next_phase(Phase.DISPUTE, "deadline_expired"), reason)
                    self._judge()
            case _:
                pass

    def _judge(self):
        """Julgamento simplificado: regra de menor preço (desempate pelo lance mais antigo)."""
        self._finish(deserted=False)
        self._change_phase(get_next_phase(Phase.JUDGEMENT, "judgement_complete"), "julgamento concluído")

    def _finish(self, deserted: bool):
        benchmark = self.tender_notice.benchmark_price
        if deserted or not self.leaderboard:
            self.result = {
                "tender_id": self.id, "status": "deserto", "winner": None, "price": None,
                "benchmark": benchmark, "desagio_pct": 0.0, "final_bids": {}, "participants": [],
            }
        else:
            winner = min(self.leaderboard, key=lambda a: (self.leaderboard[a], self.bid_ticks[a]))
            price = self.leaderboard[winner]
            self.result = {
                "tender_id": self.id,
                "status": "adjudicado",
                "winner": winner,
                "price": price,
                "benchmark": benchmark,
                "desagio_pct": round(100 * (benchmark - price) / benchmark, 2),
                "final_bids": dict(self.leaderboard),
                "participants": sorted(self.leaderboard),
            }
        self._publish("tender_result", "tender_result", self.result, "Resultado pela regra de menor preço.")
