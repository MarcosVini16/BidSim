from src.agents.agent import Agent
from src.env.event_bus import EventBus
from src.models.event import Bid, Event
from src.phase import Phase

BIDDER_TOPICS = ["tender_notice", "phase_change", "leaderboard_update", "bid_rejected", "tender_result"]


class BaseBidder(Agent):
    """Percepção e utilidades comuns a todos os licitantes.

    Cada licitante enxerga apenas o estado público do ambiente (edital, fase, placar,
    rejeições, resultado) e o próprio custo, que é privado. Nenhum licitante recebe
    mensagens de outro licitante: a coordenação é estigmérgica, via ambiente.
    """

    kind = "base"

    def __init__(self, agent_id: int, cost: float, ideal_margin: float, minimum_margin: float, event_bus: EventBus):
        if agent_id == 0:
            raise ValueError("agent_id 0 é reservado ao ambiente")
        self.agent_id = agent_id
        self.base_cost = cost  # custo de referência da empresa
        self.cost = cost  # custo no certame corrente (o Runner pode aplicar choque de custo)
        self.ideal_margin = ideal_margin
        self.minimum_margin = minimum_margin
        self.current_bid: float | None = None
        self.beliefs: dict = {}
        self.goals: list[str] = []
        self.event_bus = event_bus
        # Memória de longo prazo (persiste entre certames)
        self.history: list[dict] = []  # resultados de certames observados
        self.wins = 0
        self.profit = 0.0
        for topic in BIDDER_TOPICS:
            event_bus.subscribe(topic, agent_id)

    # ------------------------------------------------------------ percepção
    def perceive(self, events: list[Event]):
        for event in events:
            match event.topic:
                case "tender_notice":
                    self._reset_for_new_tender()
                    self.beliefs["tender_notice"] = event.content
                    self.beliefs["benchmark_price"] = event.content.benchmark_price
                    self.beliefs["minimum_decrement"] = event.content.minimum_decrement
                case "phase_change":
                    self.beliefs["current_phase"] = Phase(event.content)
                case "leaderboard_update":
                    self.beliefs["leaderboard"] = dict(event.content)
                    self.beliefs["leaderboard_tick"] = event.tick
                case "bid_rejected":
                    if event.content.get("bidder") == self.agent_id:
                        self.beliefs["last_rejection"] = event.content
                        # O lance não valeu: volta a acreditar no último lance aceito
                        self.current_bid = self.beliefs.get("leaderboard", {}).get(self.agent_id, self.beliefs.get("accepted_bid"))
                case "tender_result":
                    self._learn_from_result(event.content)
            self.on_event(event)

    def on_event(self, event: Event):
        """Gancho para subclasses (chamado depois da atualização comum de crenças)."""

    def _reset_for_new_tender(self):
        self.current_bid = None
        self.goals = []
        self.beliefs = {}

    def _learn_from_result(self, result: dict):
        self.history.append(result)
        if result.get("winner") == self.agent_id:
            self.wins += 1
            self.profit += result["price"] - self.cost
        self.beliefs["last_result"] = result

    # ------------------------------------------------------------ utilidades
    @property
    def phase(self) -> Phase | None:
        return self.beliefs.get("current_phase")

    @property
    def decrement(self) -> float:
        return self.beliefs.get("minimum_decrement", 1.0)

    @property
    def benchmark(self) -> float:
        return self.beliefs.get("benchmark_price", float("inf"))

    def minimum_price(self) -> float:
        """Menor preço aceitável: custo * (1 + margem mínima)."""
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
        # Em empate, não há como saber o desempate pelo placar: considera-se líder se empatado
        return board.get(self.agent_id) is not None and board[self.agent_id] <= lead[1]

    def can_lower_to(self, price: float) -> bool:
        """Se um lance a ``price`` seria aceito pela regra de intervalo mínimo."""
        if price < self.minimum_price() - 1e-9 or price > self.benchmark:
            return False
        if self.current_bid is None:
            return True
        return self.current_bid - price >= self.decrement - 1e-9

    def submit_bid(self, price: float, action: str, rationale: str | dict = "") -> Event:
        price = round(price, 2)
        self.current_bid = price
        self.beliefs["accepted_bid"] = price
        return self.event_bus.build_and_publish(self.agent_id, "proposal", action, Bid(price=price), rationale)

    def announce(self, action: str, rationale: str | dict = "") -> Event:
        """Publica um ato sem lance (ex.: abstenção, desistência), para a ata."""
        return self.event_bus.build_and_publish(self.agent_id, "bidder_status", action, None, rationale)

    def __repr__(self):
        return f"{type(self).__name__}(id={self.agent_id}, cost={self.cost:.2f})"
