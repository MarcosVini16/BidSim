"""Ambiente do certame: máquina de estados determinística (protocolo ``certame``).

O ambiente entrega informação e faz aritmética; não julga. Ele:

- valida e registra lances (triagem de autenticidade, certame, fase, tick e remetente);
- controla prazos e muda de fase (só ele muda de fase);
- no julgamento, entrega a classificação ao Pregoeiro, acompanha as conversas pelo
  protocolo (``ConversationTracker``), aplica as reduções de preço negociadas e adjudica
  ao licitante que o Pregoeiro habilitar;
- se o Pregoeiro não concluir no prazo, adjudica pela regra de menor preço e registra os
  atos não praticados (certame com vício, que o Controle deve apontar);
- abre a fase de controle e encerra quando o Controle termina ou o prazo expira.
"""

import math
from dataclasses import dataclass
from typing import Literal

from src.env.event_bus import ENVIRONMENT_ID, EventBus
from src.models.acts import Role
from src.models.event import Event, bid_price
from src.models.tender_notice import TenderNotice
from src.phase import Phase, get_next_phase
from src.protocol import ConversationTracker, InvalidTransition, protocol

PRICE_EPS = 1e-6


@dataclass
class TenderConfig:
    """Parâmetros do edital e dos prazos (em ticks do relógio simulado)."""

    title: str = "Material de escritório"
    description: str = "Pregão eletrônico, menor preço."
    benchmark_price: float = 1000.0  # valor de referência (estimado)
    minimum_decrement: float = 10.0  # intervalo mínimo entre lances
    dispute_mode: Literal["aberto", "fechado"] = "aberto"
    confidential_benchmark: bool = False  # orçamento sigiloso (art. 24): só o Pregoeiro conhece
    exequibility_threshold: float = 0.75  # fração do valor de referência abaixo da qual há dilligência
    judgement_mode: Literal["pregoeiro", "regra"] = "pregoeiro"  # "regra" = linha de base do DSM2
    negotiation_rounds: int = 2
    reply_ticks: int = 3  # prazo de resposta nas conversas de julgamento
    proposal_ticks: int = 2
    dispute_quiescence_ticks: int = 3
    dispute_max_ticks: int = 60
    judgement_max_ticks: int = 40
    control_max_ticks: int = 5

    @property
    def threshold_price(self) -> float:
        return round(self.benchmark_price * self.exequibility_threshold, 2)


class Tender:
    def __init__(self, id: int, event_bus: EventBus, config: TenderConfig | None = None,
                 participants: list[int] | None = None):
        self.id = id
        self.event_bus = event_bus
        self.port = event_bus.env
        self.config = config or TenderConfig()
        # Licitantes credenciados neste certame (padrão: todos os registrados como licitante)
        self.participants = set(participants if participants is not None else event_bus.ids_with_role(Role.BIDDER))
        self.tick = 0
        self.current_phase = Phase.PUBLICATION
        self.phase_start_tick = 0
        self.tender_notice: TenderNotice | None = None
        self.leaderboard: dict[int, float] = {}  # menor lance válido de cada licitante
        self.bid_ticks: dict[int, int] = {}
        self.last_bid_tick = 0
        # julgamento
        self.ranking: list[int] = []
        self.prices: dict[int, float] = {}  # preço vigente (após negociação)
        self.targets: dict[str, float] = {}  # conversation_id -> preço-alvo pedido
        self.conversations = ConversationTracker()
        self.disqualified: dict[int, str] = {}
        self.inhabilitated: dict[int, str] = {}
        self.accepted: set[int] = set()
        self.negotiated: set[int] = set()
        self.alerts: list[dict] = []
        self.rejections: list[dict] = []
        self.result: dict | None = None
        for topic, level in [("proposal", "audit"), ("judgement", "audit"), ("judgement_decision", "audit"), ("control", "audit")]:
            self.port.subscribe(topic, level)

    # ================================================================ utilidades
    def _publish(self, act, content=None, rationale="", recipient=None, in_reply_to=None, conversation_id=None):
        return self.port.publish(act, content, rationale, recipient=recipient, in_reply_to=in_reply_to,
                                 conversation_id=conversation_id)

    def _change_phase(self, event: str, reason: str):
        new_phase = get_next_phase(self.current_phase, event)
        if new_phase == Phase.NULL:
            raise InvalidTransition("certame", str(self.current_phase), event)
        self.current_phase = new_phase
        self.phase_start_tick = self.tick
        self.event_bus.phase = new_phase
        self._publish("phase_change", new_phase, f"{reason}: fase -> {new_phase}")

    def _reject(self, event: Event, reason: str, act: str = "bid_rejected"):
        """Recusa um ato recebido: aviso privado ao remetente (se for agente registrado)."""
        self.rejections.append({"evt_id": event.evt_id, "agent_id": event.agent_id, "act": event.action, "reason": reason})
        content = {"bidder": event.agent_id, "act": event.action, "price": bid_price(event.content), "reason": reason}
        if self.event_bus.role_of(event.agent_id) in (Role.BIDDER, Role.PREGOEIRO) and event.agent_id != ENVIRONMENT_ID:
            if act == "bid_rejected" and self.event_bus.role_of(event.agent_id) != Role.BIDDER:
                act = "act_rejected"
            self._publish(act, content, f"Ato recusado: {reason}", recipient=event.agent_id, in_reply_to=event.evt_id)
        else:
            self.event_bus.incident("bus_violation", {"offender": event.agent_id, "act": event.action, "reason": reason},
                                    f"Ambiente recusou ato de remetente não credenciado: {reason}")

    def _authentic(self, event: Event) -> bool:
        """O evento existe na ata com o mesmo autor e ato (não foi forjado fora do barramento)."""
        h = self.event_bus.history
        return 0 <= event.evt_id < len(h) and h[event.evt_id].agent_id == event.agent_id and h[event.evt_id].action == event.action

    def _screen(self, event: Event, role: Role) -> str | None:
        """Triagem comum. Retorna o motivo da recusa ou None."""
        if not self._authentic(event):
            return "evento não consta da ata (forjado)"
        if event.tender_id != self.id:
            return f"mensagem de outro certame ({event.tender_id})"
        if event.tick > self.tick:
            return "tick futuro"
        if event.phase != str(self.current_phase):
            return f"evento da fase '{event.phase}' chegou na fase '{self.current_phase}'"
        if self.event_bus.role_of(event.agent_id) != role:
            return f"remetente {event.agent_id} não tem papel {role}"
        if role == Role.BIDDER and event.agent_id not in self.participants:
            return "licitante não credenciado neste certame"
        return None

    # ================================================================ regras de lance
    def update_leaderboard(self, agent_id: int, bid_value: float):
        self.leaderboard[agent_id] = bid_value
        self.bid_ticks[agent_id] = self.tick

    def validate_bid(self, bid: float, agent_id: int) -> tuple[bool, str]:
        if self.current_phase not in (Phase.PROPOSAL, Phase.DISPUTE):
            return False, "fora da fase de propostas/disputa"
        if not isinstance(bid, (int, float)) or isinstance(bid, bool) or not math.isfinite(bid) or bid <= 0:
            return False, "valor deve ser número finito e positivo"
        if self.current_phase == Phase.PROPOSAL and agent_id in self.leaderboard:
            return False, "apenas uma proposta por licitante na fase de propostas"
        if not self.config.confidential_benchmark and bid > self.tender_notice.benchmark_price + PRICE_EPS:
            return False, "acima do valor de referência"
        if self.current_phase == Phase.DISPUTE and agent_id not in self.leaderboard:
            return False, "licitante sem proposta não entra na disputa"
        if agent_id in self.leaderboard and self.current_phase == Phase.DISPUTE:
            current = self.leaderboard[agent_id]
            if bid >= current:
                return False, "lance deve ser menor que o lance anterior do licitante"
            if current - bid < self.tender_notice.minimum_decrement - 1e-9:
                return False, "decremento menor que o intervalo mínimo"
        return True, "ok"

    # ================================================================ ciclo
    def initiate_tender(self):
        self.event_bus.tender_id = self.id
        self.event_bus.tick = self.tick
        self.event_bus.phase = Phase.PUBLICATION
        self.current_phase = Phase.PUBLICATION
        c = self.config
        self.tender_notice = TenderNotice(
            id=self.id, title=c.title, description=c.description,
            benchmark_price=c.benchmark_price, minimum_decrement=c.minimum_decrement,
            dispute_mode=c.dispute_mode, confidential_benchmark=c.confidential_benchmark,
        )
        self._publish("tender_notice", self.tender_notice.public_view(), "Edital publicado.")
        self._change_phase("published", "publicação concluída")

    def update(self, events: list[Event], tick: int | None = None):
        if tick is not None:
            self.tick = tick
            self.event_bus.tick = tick
        old_board = dict(self.leaderboard)
        self._apply_conversation_timeouts()
        for event in events:
            match event.topic:
                case "proposal":
                    self._on_proposal(event)
                case "judgement":
                    self._on_judgement_act(event)
                case "judgement_decision":
                    self._on_decision(event)
                case "control":
                    self._on_control(event)
                case _:
                    pass
            if self.current_phase == Phase.CLOSED:
                return
        if self.current_phase == Phase.DISPUTE and self.leaderboard != old_board:
            self._publish("leaderboard", dict(self.leaderboard), "Placar atualizado.")
        self._apply_conversation_timeouts()
        self._check_deadlines()

    # ---------------------------------------------------------------- propostas e lances
    def _on_proposal(self, event: Event):
        reason = self._screen(event, Role.BIDDER)
        if reason is None:
            price = bid_price(event.content)
            if price is None:
                reason = "lance mal formado"
            else:
                ok, reason = self.validate_bid(price, event.agent_id)
                if ok:
                    self.update_leaderboard(event.agent_id, price)
                    if self.current_phase == Phase.DISPUTE:
                        self.last_bid_tick = self.tick
                    return
        self._reject(event, reason)

    # ---------------------------------------------------------------- julgamento
    def _open_judgement(self):
        self.ranking = sorted(self.leaderboard, key=lambda a: (self.leaderboard[a], self.bid_ticks[a]))
        self.prices = dict(self.leaderboard)
        if self.config.judgement_mode == "regra":
            self._adjudicate(self.ranking[0], "rule_judgement", "julgamento pela regra de menor preço (sem Pregoeiro)")
            return
        c = self.config
        for pid in self.event_bus.ids_with_role(Role.PREGOEIRO):
            self._publish("ranking", {
                "tender_id": self.id,
                "ranking": [[a, self.prices[a]] for a in self.ranking],
                "benchmark_price": c.benchmark_price,
                "threshold_price": c.threshold_price,
                "negotiation_rounds": c.negotiation_rounds,
                "reply_ticks": c.reply_ticks,
                "dispute_mode": c.dispute_mode,
            }, "Classificação entregue ao Pregoeiro.")

    def _remaining(self) -> list[int]:
        return [a for a in self.ranking if a not in self.disqualified and a not in self.inhabilitated]

    def _on_judgement_act(self, event: Event):
        if self.current_phase != Phase.JUDGEMENT:
            return self._reject(event, "ato de julgamento fora da fase de julgamento", "act_rejected")
        role = self.event_bus.role_of(event.agent_id)
        if role not in (Role.BIDDER, Role.PREGOEIRO):
            return self._reject(event, "papel sem ato de julgamento", "act_rejected")
        reason = self._screen(event, role)
        if reason:
            return self._reject(event, reason, "act_rejected")
        bidder = event.recipient if role == Role.PREGOEIRO else event.agent_id
        if role == Role.BIDDER and self.event_bus.role_of(event.recipient) != Role.PREGOEIRO:
            return self._reject(event, "resposta deve ser endereçada ao Pregoeiro", "act_rejected")
        if bidder not in self.ranking:
            return self._reject(event, f"licitante {bidder} não está na classificação", "act_rejected")
        conv = self.conversations.get(event.conversation_id)
        if role == Role.BIDDER and conv is not None:
            deadline = conv.last_tick + self.config.reply_ticks
            if event.tick >= deadline:
                return self._reject(event, "resposta após o prazo da conversa", "act_rejected")
        # regras de conteúdo antes de mudar o estado da conversa
        act, c = event.action, event.content
        current = self.prices.get(bidder)
        if act == "negotiation_request" and not (c.target_price < current - PRICE_EPS):
            return self._reject(event, "preço-alvo deve ser menor que o preço vigente", "act_rejected")
        if act == "counter_offer" and not (c.price < current - PRICE_EPS):
            return self._reject(event, "contraproposta deve reduzir o preço vigente", "act_rejected")
        if act == "accept_offer":
            target = self.targets.get(event.conversation_id)
            if target is None or abs(c.price - target) > 0.01:
                return self._reject(event, "aceite deve ser pelo preço-alvo pedido", "act_rejected")
        if bidder in self.disqualified or bidder in self.inhabilitated:
            return self._reject(event, "licitante já eliminado", "act_rejected")
        try:
            self.conversations.step(event.conversation_id, act, bidder, event.tick)
        except (InvalidTransition, ValueError) as exc:
            return self._reject(event, f"fora do protocolo: {exc}", "act_rejected")
        if act == "negotiation_request":
            self.targets[event.conversation_id] = c.target_price
            self.negotiated.add(bidder)
        elif act in ("counter_offer", "accept_offer"):
            self.prices[bidder] = round(c.price, 2)

    def _on_decision(self, event: Event):
        if self.current_phase != Phase.JUDGEMENT:
            return self._reject(event, "decisão fora da fase de julgamento", "act_rejected")
        reason = self._screen(event, Role.PREGOEIRO)
        if reason:
            return self._reject(event, reason, "act_rejected")
        act, c = event.action, event.content
        if act == "declare_failed":
            if self._remaining():
                return self._reject(event, "ainda há licitantes classificados não eliminados", "act_rejected")
            return self._fail(c.reason)
        bidder = c.bidder
        remaining = self._remaining()
        if bidder not in remaining:
            return self._reject(event, f"licitante {bidder} não está entre os classificados restantes", "act_rejected")
        if act in ("habilitate", "accept_proposal") and bidder != remaining[0]:
            return self._reject(event, "ordem de classificação não respeitada", "act_rejected")
        match act:
            case "accept_proposal":
                self.accepted.add(bidder)
            case "disqualify":
                self.disqualified[bidder] = c.reason
            case "inhabilitate" | "habilitate":
                conv = self.conversations.get(event.conversation_id)
                if conv is None or conv.protocol != "habilitacao" or conv.bidder != bidder:
                    return self._reject(event, "decisão de habilitação sem conversa de habilitação", "act_rejected")
                if act == "habilitate" and self.prices[bidder] > self.config.benchmark_price + PRICE_EPS:
                    return self._reject(event, "preço acima do valor de referência não pode ser adjudicado", "act_rejected")
                already = act == "inhabilitate" and conv.state == "inhabilitated"  # prazo esgotado
                if not already:
                    try:
                        self.conversations.step(event.conversation_id, act, bidder, event.tick)
                    except InvalidTransition as exc:
                        return self._reject(event, f"fora do protocolo: {exc}", "act_rejected")
                if act == "inhabilitate":
                    self.inhabilitated[bidder] = c.reason
                else:
                    self._adjudicate(bidder, "adjudicated", "licitante habilitado pelo Pregoeiro")

    def _apply_conversation_timeouts(self):
        for conv in self.conversations.conversations.values():
            spec = protocol(conv.protocol)
            if conv.state in spec.timeouts and spec.allows(conv.state, "timeout"):
                if self.tick >= conv.last_tick + self.config.reply_ticks:
                    conv.state = spec.next_state(conv.state, "timeout")
                    conv.acts.append("timeout")

    # ---------------------------------------------------------------- resultado
    def _base_result(self, status: str) -> dict:
        c = self.config
        return {
            "tender_id": self.id, "status": status, "dispute_mode": c.dispute_mode,
            "judgement_mode": c.judgement_mode, "winner": None, "price": None, "price_after_dispute": None,
            "benchmark": c.benchmark_price, "desagio_pct": 0.0,
            "final_bids": dict(self.leaderboard), "final_prices": dict(self.prices),
            "participants": sorted(self.leaderboard), "ranking": list(self.ranking),
            "disqualified": dict(self.disqualified), "inhabilitated": dict(self.inhabilitated),
            "negotiated": sorted(self.negotiated), "atos_nao_praticados": [],
        }

    def _adjudicate(self, winner: int, event: str, reason: str, flaws: list[str] | None = None):
        status = "adjudicado_com_vicio" if flaws else "adjudicado"
        r = self._base_result(status)
        price = self.prices[winner]
        r.update(winner=winner, price=price, price_after_dispute=self.leaderboard[winner],
                 desagio_pct=round(100 * (self.config.benchmark_price - price) / self.config.benchmark_price, 2),
                 atos_nao_praticados=flaws or [])
        self.result = r
        self._publish("tender_result", dict(r), f"Resultado: {reason}.")
        self._change_phase(event, reason)

    def _fail(self, reason: str):
        self.result = self._base_result("fracassado")
        self._publish("tender_result", dict(self.result), f"Certame fracassado: {reason}")
        self._change_phase("failed", "certame fracassado")

    def _judgement_timeout(self):
        remaining = self._remaining()
        if not remaining:
            self.result = self._base_result("fracassado")
            self.result["atos_nao_praticados"] = ["declaracao_de_fracasso"]
            self._publish("tender_result", dict(self.result), "Prazo de julgamento esgotado sem candidatos.")
            self._change_phase("judgement_timeout", "prazo de julgamento esgotado")
            return
        first = remaining[0]
        flaws = []
        if first not in self.negotiated:
            flaws.append("negociacao")
        if first not in self.accepted:
            flaws.append("aceitabilidade")
        flaws.append("habilitacao")
        if self.prices[first] > self.config.benchmark_price + PRICE_EPS:
            # Sem Pregoeiro não há quem negocie: preço acima da referência não pode ser adjudicado
            self.result = self._base_result("fracassado")
            self.result["atos_nao_praticados"] = flaws
            self._publish("tender_result", dict(self.result), "Prazo de julgamento esgotado; melhor preço acima da referência.")
            self._change_phase("judgement_timeout", "prazo de julgamento esgotado")
            return
        self._adjudicate(first, "judgement_timeout", "prazo de julgamento esgotado; adjudicado pela regra de menor preço", flaws)

    # ---------------------------------------------------------------- controle
    def _on_control(self, event: Event):
        if self.current_phase != Phase.CONTROL:
            return
        if self._screen(event, Role.CONTROLE):
            return
        if event.action == "alert":
            self.alerts.append({"evt_id": event.evt_id, **event.content.model_dump()})
        elif event.action == "audit_complete" and event.content.tender_id == self.id:
            self._close("audit_complete", "auditoria concluída", audited=True)

    def _close(self, event: str, reason: str, audited: bool):
        if self.result is not None:
            self.result["alerts"] = list(self.alerts)
            self.result["audited"] = audited
        self._change_phase(event, reason)

    # ---------------------------------------------------------------- prazos
    def _check_deadlines(self):
        elapsed = self.tick - self.phase_start_tick
        c = self.config
        match self.current_phase:
            case Phase.PROPOSAL if elapsed >= c.proposal_ticks:
                if not self.leaderboard:
                    self.result = self._base_result("deserto")
                    self._publish("tender_result", dict(self.result), "Nenhuma proposta: certame deserto.")
                    self._change_phase("no_proposals", "nenhuma proposta")
                    return
                if c.dispute_mode == "fechado":
                    self._change_phase("proposals_closed_sealed", "prazo de propostas (modo fechado)")
                    self._open_judgement()
                else:
                    self._change_phase("proposals_closed_open", "prazo de propostas")
                    self.last_bid_tick = self.tick
                    self._publish("leaderboard", dict(self.leaderboard), "Abertura da disputa.")
            case Phase.DISPUTE:
                quiet = self.tick - self.last_bid_tick >= c.dispute_quiescence_ticks
                if quiet or elapsed >= c.dispute_max_ticks:
                    self._change_phase("dispute_closed", "quiescência" if quiet else "tempo máximo")
                    self._open_judgement()
            case Phase.JUDGEMENT if elapsed >= c.judgement_max_ticks:
                self._judgement_timeout()
            case Phase.CONTROL if elapsed >= c.control_max_ticks:
                self._close("audit_timeout", "prazo de controle esgotado", audited=False)
            case _:
                pass
