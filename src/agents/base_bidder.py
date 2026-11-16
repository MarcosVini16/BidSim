from src.agents.agent import Agent
from src.env.event_bus import EventBus
from src.models.acts import Bid, DiligenceResponse, HabilitationDocs, Offer, Refusal, Role
from src.models.event import Event
from src.phase import Phase

BIDDER_TOPICS = [
    "tender_notice", "phase_change", "leaderboard_update", "bid_rejected", "act_rejected",
    "tender_result", "judgement", "judgement_decision", "execution",
]


class BaseBidder(Agent):
    """Percepção e utilidades comuns a todos os licitantes.

    Cada licitante enxerga apenas o estado público do ambiente (edital, fase, placar,
    rejeições, resultado), os atos do Pregoeiro endereçados a ele e o próprio custo
    estimado, que é privado. Nenhum licitante recebe mensagens de outro licitante.

    Ciclo: ``act()`` responde primeiro às conversas de julgamento pendentes
    (``handle_judgement``) e depois chama ``decide()``, que cada tipo implementa.
    As respostas padrão de julgamento (aceitar o alvo se cobrir o piso, senão contrapropor
    no piso, senão recusar; declarar o custo estimado na diligência; entregar os documentos)
    são a política reativa; BDI e LLM as sobrescrevem.
    """

    kind = "base"

    def __init__(self, agent_id: int, cost: float, ideal_margin: float, minimum_margin: float, event_bus: EventBus):
        if agent_id == 0:
            raise ValueError("agent_id 0 é reservado ao ambiente")
        self.agent_id = agent_id
        self.base_cost = cost  # custo de referência da empresa
        self.cost = cost  # custo ESTIMADO no certame corrente (o Runner sorteia/aplica ruído)
        self.ideal_margin = ideal_margin
        self.minimum_margin = minimum_margin
        self.documents_ok = True  # situação documental no certame corrente (sorteada pelo Runner)
        self.current_bid: float | None = None
        self.beliefs: dict = {}
        self.goals: list[str] = []
        self.event_bus = event_bus
        self.port = event_bus.register(agent_id, Role.BIDDER)
        self.pending_judgement: list[Event] = []
        # Memória de longo prazo (persiste entre certames)
        self.history: list[dict] = []
        self.wins = 0
        self.profit = 0.0
        self.executions: list[dict] = []  # custo estimado × real dos contratos vencidos
        self._cost_at_result: float | None = None
        for topic in BIDDER_TOPICS:
            self.port.subscribe(topic)

    # ------------------------------------------------------------ percepção
    def perceive(self, events: list[Event]):
        for event in events:
            match event.topic:
                case "tender_notice":
                    self._reset_for_new_tender()
                    self.beliefs["tender_notice"] = event.content
                    self.beliefs["benchmark_price"] = event.content.benchmark_price
                    self.beliefs["minimum_decrement"] = event.content.minimum_decrement
                    self.beliefs["dispute_mode"] = event.content.dispute_mode
                case "phase_change":
                    self.beliefs["current_phase"] = Phase(event.content)
                case "leaderboard_update":
                    self.beliefs["leaderboard"] = dict(event.content)
                    self.beliefs["leaderboard_tick"] = event.tick
                case "bid_rejected":
                    if event.content.get("bidder") == self.agent_id:
                        self.beliefs["last_rejection"] = event.content
                        self.current_bid = self.beliefs.get("leaderboard", {}).get(self.agent_id, self.beliefs.get("accepted_bid_confirmed"))
                case "judgement":
                    if event.recipient == self.agent_id:
                        self.pending_judgement.append(event)
                case "judgement_decision":
                    c = event.content
                    if getattr(c, "bidder", None) == self.agent_id:
                        self.beliefs.setdefault("judgement_decisions", []).append((event.action, c.reason))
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

    # ------------------------------------------------------------ ciclo
    def act(self):
        self.handle_judgement()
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
            self._reply(request, "refuse_offer", Refusal(justificativa="Já estou no piso."), "Sem margem para reduzir.")

    def respond_diligence(self, request: Event):
        self._reply(request, "diligence_response",
                    DiligenceResponse(declared_cost=round(self.cost, 2), justificativa="Planilha de custo estimado."),
                    "Declara o custo estimado da empresa.")

    def respond_habilitation(self, request: Event):
        docs = ["contrato_social", "regularidade_fiscal", "atestado_tecnico"]
        self._reply(request, "habilitation_docs",
                    HabilitationDocs(complete=self.documents_ok, documentos=docs if self.documents_ok else docs[:1]),
                    "Entrega a documentação disponível.")

    # ------------------------------------------------------------ utilidades
    @property
    def phase(self) -> Phase | None:
        return self.beliefs.get("current_phase")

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

    def leader(self) -> tuple[int, float] | None:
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
        return board.get(self.agent_id) is not None and board[self.agent_id] <= lead[1]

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
