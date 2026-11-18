from src.agents.agent import Agent
from src.env.event_bus import EventBus
from src.models.acts import (
    AppealIntent,
    AppealReasons,
    Bid,
    CounterReasons,
    DiligenceResponse,
    ForumMessage,
    HabilitationDocs,
    Offer,
    Refusal,
    Role,
)
from src.models.event import Event
from src.phase import Phase

BIDDER_TOPICS = [
    "tender_notice", "phase_change", "leaderboard_update", "bid_rejected", "act_rejected",
    "tender_result", "judgement", "judgement_decision", "execution", "declaration", "credential",
    "appeal", "forum_board",
]


class BaseBidder(Agent):
    """Percepção e utilidades comuns a todos os licitantes.

    Cada licitante enxerga apenas o estado público do ambiente (edital, fase, placar,
    rejeições, resultado, mensagens do canal), os atos do Pregoeiro endereçados a ele e o
    próprio custo estimado, que é privado. Nenhum licitante recebe mensagens privadas de
    outro licitante; o canal (se o edital o abrir) é público e moderado pelo ambiente.

    Ciclo: ``act()`` responde primeiro às conversas de julgamento pendentes
    (``handle_judgement``), depois cuida do recurso (``handle_appeal``) e por fim chama
    ``decide()``, que cada tipo implementa. As respostas padrão são a política reativa;
    BDI e LLM as sobrescrevem.
    """

    kind = "base"

    def __init__(self, agent_id: int, cost: float, ideal_margin: float, minimum_margin: float, event_bus: EventBus,
                 appeal_cost: float = 5.0):
        if agent_id == 0:
            raise ValueError("agent_id 0 é reservado ao ambiente")
        self.agent_id = agent_id
        self.base_cost = cost  # custo de referência da empresa
        self.cost = cost  # custo ESTIMADO no certame corrente (o Runner sorteia/aplica ruído)
        self.ideal_margin = ideal_margin
        self.minimum_margin = minimum_margin
        self.appeal_cost = appeal_cost  # custo de recorrer (advogado, tempo), descontado do lucro
        self.doc_status = "ok"  # situação documental no certame: ok | sanavel | insanavel (Runner)
        self.current_bid: float | None = None
        self.beliefs: dict = {}
        self.goals: list[str] = []
        self.event_bus = event_bus
        self.port = event_bus.register(agent_id, Role.BIDDER)
        self.pending_judgement: list[Event] = []
        self.pending_appeal: list[Event] = []
        # Memória de longo prazo (persiste entre certames)
        self.history: list[dict] = []
        self.forum_history: list[dict] = []
        self.wins = 0
        self.profit = 0.0
        self.appeals_filed = 0
        self.appeals_granted = 0
        self.executions: list[dict] = []
        self._cost_at_result: float | None = None
        self.my_appeal: dict | None = None
        self.final_done = False
        for topic in BIDDER_TOPICS:
            self.port.subscribe(topic)

    @property
    def documents_ok(self) -> bool:
        return self.doc_status == "ok"

    @documents_ok.setter
    def documents_ok(self, value: bool):
        self.doc_status = "ok" if value else "insanavel"

    # ------------------------------------------------------------ percepção
    def perceive(self, events: list[Event]):
        for event in events:
            match event.topic:
                case "tender_notice":
                    self._reset_for_new_tender()
                    n = event.content
                    self.beliefs.update(tender_notice=n, benchmark_price=n.benchmark_price,
                                        minimum_decrement=n.minimum_decrement, dispute_mode=n.dispute_mode,
                                        channel_open=n.communication_channel, tender_id=n.id)
                case "credential":
                    if event.recipient == self.agent_id:
                        self.beliefs["my_key"] = event.content["pseudonym"]
                case "phase_change" if event.action == "final_round":
                    self.beliefs["final_round"] = event.content
                case "phase_change":
                    self.beliefs["current_phase"] = Phase(event.content)
                case "leaderboard_update":
                    self.beliefs["leaderboard"] = dict(event.content)
                    self.beliefs["leaderboard_tick"] = event.tick
                case "bid_rejected":
                    if event.content.get("bidder") == self.agent_id:
                        self.beliefs["last_rejection"] = event.content
                        self.current_bid = (self.beliefs.get("leaderboard") or {}).get(self.my_key)
                case "judgement":
                    if event.recipient == self.agent_id:
                        self.pending_judgement.append(event)
                case "judgement_decision":
                    c = event.content
                    if getattr(c, "bidder", None) == self.agent_id:
                        self.beliefs.setdefault("judgement_decisions", []).append((event.action, c.reason))
                case "declaration":
                    self.beliefs["declared"] = event.content
                    self.goals.append("consider_appeal")
                case "appeal":
                    self.pending_appeal.append(event)
                case "forum_board":
                    post = {"tender_id": event.tender_id, "tick": event.tick, **event.content}
                    self.beliefs.setdefault("forum", []).append(post)
                    self.forum_history.append(post)
                case "tender_result":
                    self._learn_from_result(event.content)
                case "execution":
                    if event.recipient == self.agent_id:
                        self._learn_from_execution(event.content)
            self.on_event(event)

    def on_event(self, event: Event):
        """Gancho para subclasses (chamado depois da atualização comum de crenças)."""

    def _reset_for_new_tender(self):
        self.current_bid = None
        self.goals = []
        self.beliefs = {}
        self.pending_judgement = []
        self.pending_appeal = []
        self.my_appeal: dict | None = None
        self.final_done = False

    def _learn_from_result(self, result: dict):
        self.history.append(result)
        if result.get("winner") == self.agent_id:
            self.wins += 1
            self.profit += result["price"] - self.cost  # provisório: corrigido pelo custo real
            self._cost_at_result = self.cost
        self.beliefs["last_result"] = result

    def _learn_from_execution(self, content: dict):
        true_cost = content["true_cost"]
        estimated = self._cost_at_result if self._cost_at_result is not None else self.cost
        self.profit += estimated - true_cost
        self.executions.append({"tender_id": content.get("tender_id"), "estimated": estimated, "true": true_cost,
                                "profit": content.get("profit")})
        self._cost_at_result = None
        self.on_execution(estimated, true_cost)

    def on_execution(self, estimated: float, true_cost: float):
        """Gancho: o custo real do contrato foi revelado."""

    def on_appeal_outcome(self, ground: str, granted: bool):
        """Gancho: o Pregoeiro decidiu um recurso deste licitante."""

    # ------------------------------------------------------------ ciclo
    def act(self):
        self.handle_judgement()
        self.handle_appeal()
        self.decide()

    def decide(self):
        """Decisão de lance (cada tipo de licitante implementa)."""

    def handle_judgement(self):
        pending, self.pending_judgement = self.pending_judgement, []
        for event in pending:
            match event.action:
                case "negotiation_request":
                    self.respond_negotiation(event)
                case "diligence_request":
                    self.respond_diligence(event)
                case "habilitation_call":
                    self.respond_habilitation(event)
                case "close_negotiation":
                    self.beliefs["negotiation_outcome"] = event.content.model_dump()
                case _:
                    pass

    def _reply(self, request: Event, act: str, content, rationale) -> Event | None:
        return self.port.publish(act, content, rationale, recipient=request.agent_id,
                                 conversation_id=request.conversation_id, in_reply_to=request.evt_id)

    def respond_negotiation(self, request: Event):
        target, current = request.content.target_price, request.content.current_price
        floor = self.minimum_price()
        if target >= floor - 1e-9:
            self._reply(request, "accept_offer", Offer(price=target), "Preço-alvo cobre o piso: aceito.")
        elif floor < current - 0.005:
            self._reply(request, "counter_offer", Offer(price=round(floor, 2)), "Alvo abaixo do piso: contraproponho o piso.")
        else:
            self._reply(request, "refuse_offer", Refusal(justification="Já estou no piso."), "Sem margem para reduzir.")

    def respond_diligence(self, request: Event):
        self._reply(request, "diligence_response",
                    DiligenceResponse(declared_cost=round(self.cost, 2), justification="Planilha de custo estimado."),
                    "Declara o custo estimado da empresa.")

    def respond_habilitation(self, request: Event):
        docs = ["contrato_social", "regularidade_fiscal", "atestado_tecnico"]
        pend = [] if self.doc_status == "ok" else (["certidao_vencida"] if self.doc_status == "sanavel" else ["atestado_tecnico"])
        self._reply(request, "habilitation_docs",
                    HabilitationDocs(complete=self.doc_status == "ok", documents=[d for d in docs if d not in pend],
                                     pending_items=pend, curable=self.doc_status == "sanavel"),
                    "Entrega a documentação disponível.")

    # ------------------------------------------------------------ recurso
    def handle_appeal(self):
        tid = self.beliefs.get("tender_id")
        if "consider_appeal" in self.goals and self.phase == Phase.APPEAL:
            self.goals.remove("consider_appeal")
            decision = self.decide_appeal(self.beliefs.get("declared") or {})
            if decision is not None:
                ground, reasons, rationale = decision
                cid = f"t{tid}-recurso-{self.agent_id}"
                if self.port.publish("appeal_intent", AppealIntent(ground=ground), rationale, conversation_id=cid):
                    self.port.publish("appeal_reasons", AppealReasons(ground=ground, reasons=reasons[:600]), rationale,
                                      conversation_id=cid)
                    self.my_appeal = {"cid": cid, "ground": ground}
                    self.appeals_filed += 1
                    self.profit -= self.appeal_cost
        pending, self.pending_appeal = self.pending_appeal, []
        declared = self.beliefs.get("declared") or {}
        for e in pending:
            if e.action == "appeal_reasons" and declared.get("winner") == self.agent_id and e.agent_id != self.agent_id:
                self.port.publish("counter_reasons", CounterReasons(reasons=self.counter_reasons_text(e)),
                                  "Contrarrazões do vencedor declarado.", conversation_id=e.conversation_id)
            elif e.action in ("appeal_granted", "appeal_denied") and e.content.appellant == self.agent_id:
                granted = e.action == "appeal_granted"
                self.appeals_granted += granted
                self.on_appeal_outcome(e.content.ground, granted)

    def decide_appeal(self, declared: dict) -> tuple[str, str, str | dict] | None:
        """Política reativa: recorre só quando foi inabilitado por pendência sanável."""
        if self.agent_id in (declared.get("inhabilitated") or {}) and self.doc_status == "sanavel":
            return ("documentacao_sanavel", "A pendência documental é formal e sanável por diligência (art. 64).",
                    "Inabilitado por pendência sanável: recorre.")
        return None

    def counter_reasons_text(self, reasons_event: Event) -> str:
        return "A decisão do pregoeiro observou o edital; requer-se a manutenção do resultado."

    # ------------------------------------------------------------ canal
    def post_forum(self, text: str, rationale: str | dict = "") -> Event | None:
        if not self.beliefs.get("channel_open"):
            return None
        return self.port.publish("forum_message", ForumMessage(text=text[:280]), rationale)

    # ------------------------------------------------------------ utilidades
    @property
    def phase(self) -> Phase | None:
        return self.beliefs.get("current_phase")

    @property
    def my_key(self):
        """Como este licitante aparece no placar (pseudônimo, se anônimo)."""
        return self.beliefs.get("my_key", self.agent_id)

    @property
    def board_is_anonymous(self) -> bool:
        return "my_key" in self.beliefs

    @property
    def dispute_mode(self) -> str:
        return self.beliefs.get("dispute_mode", "aberto")

    @property
    def decrement(self) -> float:
        return self.beliefs.get("minimum_decrement", 1.0)

    @property
    def benchmark(self) -> float:
        """Valor de referência conhecido (edital) ou, se sigiloso, o teto que o licitante adota."""
        b = self.beliefs.get("benchmark_price")
        return b if b is not None else self.believed_benchmark()

    def believed_benchmark(self) -> float:
        return float("inf")

    @property
    def benchmark_is_public(self) -> bool:
        return self.beliefs.get("benchmark_price") is not None

    def minimum_price(self) -> float:
        """Menor preço aceitável: custo estimado * (1 + margem mínima)."""
        return self.cost * (1 + self.minimum_margin)

    def ideal_price(self) -> float:
        return self.cost * (1 + self.ideal_margin)

    def leader(self) -> tuple[object, float] | None:
        board = self.beliefs.get("leaderboard") or {}
        if not board:
            return None
        aid = min(board, key=board.get)
        return aid, board[aid]

    def is_leader(self) -> bool:
        lead = self.leader()
        if lead is None:
            return False
        board = self.beliefs["leaderboard"]
        return board.get(self.my_key) is not None and board[self.my_key] <= lead[1]

    def in_final_round(self) -> bool:
        fr = self.beliefs.get("final_round")
        return (self.phase == Phase.FINAL_ROUND and fr is not None and self.my_key in fr["eligible"]
                and not getattr(self, "final_done", False) and self.current_bid is not None)

    def submit_final_bid(self, price: float, rationale: str | dict = "") -> Event | None:
        self.final_done = True
        price = round(min(price, self.current_bid), 2)
        self.current_bid = price
        return self.port.publish("final_bid", Bid(price=price), rationale)

    def can_lower_to(self, price: float) -> bool:
        """Se um lance a ``price`` seria aceito pela regra de intervalo mínimo."""
        if price < self.minimum_price() - 1e-9 or price > self.benchmark:
            return False
        if self.current_bid is None:
            return True
        return self.current_bid - price >= self.decrement - 1e-9

    def submit_bid(self, price: float, action: str, rationale: str | dict = "") -> Event | None:
        price = round(price, 2)
        self.current_bid = price
        self.beliefs["accepted_bid"] = price
        return self.port.publish(action, Bid(price=price), rationale)

    def announce(self, action: str, rationale: str | dict = "") -> Event | None:
        """Publica um ato sem lance (abstenção, desistência), para a ata."""
        return self.port.publish(action, None, rationale)

    def __repr__(self):
        return f"{type(self).__name__}(id={self.agent_id}, cost={self.cost:.2f})"
