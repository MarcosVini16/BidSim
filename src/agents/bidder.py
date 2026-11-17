from src.agents.base_bidder import BaseBidder
from src.models.event import Event
from src.phase import Phase


class Bidder(BaseBidder):
    """Licitante reativo (linha de base).

    Regra condição-ação: propõe custo * (1 + margem ideal) e, na disputa, cobre o líder
    pelo intervalo mínimo enquanto o preço ficar acima do próprio piso. No modo fechado a
    proposta selada é o lance final. No julgamento usa as respostas padrão do
    ``BaseBidder``. Não guarda modelo dos concorrentes nem aprende entre certames.
    """

    kind = "reativo"

    def on_event(self, event: Event):
        match event.topic:
            case "phase_change":
                if event.content == Phase.PROPOSAL:
                    self.goals.append("submit_initial_proposal")
            case "leaderboard_update":
                lead = self.leader()
                if lead and lead[0] != self.my_key and self.phase == Phase.DISPUTE:
                    if lead[1] > self.minimum_price() and "lower_bid" not in self.goals:
                        self.goals.append("lower_bid")
                    elif lead[1] <= self.minimum_price() and not self.beliefs.get("withdrawn"):
                        self.goals.append("withdraw")
            case "bid_rejected":
                pass

    def decide(self):
        """Regra condição-ação sobre os objetivos gerados pela percepção."""
        if self.in_final_round():
            lead = self.leader()
            if not self.is_leader() and lead is not None:
                target = max(self.minimum_price(), lead[1] - self.decrement)
                if target < self.current_bid - 0.005:
                    self.submit_final_bid(target, "Lance final: cobre o melhor lance até o piso.")
                    self.goals = []
                    return
            self.final_done = True  # líder (ou sem margem): mantém o último lance
        if self.phase == Phase.FINAL_ROUND:
            self.goals = []  # na etapa fechada não há lance comum
            return
        for goal in list(self.goals):
            match goal:
                case "submit_initial_proposal":
                    self.make_initial_proposal(self.benchmark)
                case "lower_bid":
                    new_bid = self.lower_bid(self.decrement)
                    if new_bid is not None:
                        self.submit_bid(new_bid, "lower_bid", f"Cobre o líder pelo intervalo mínimo ({self.decrement}).")
                case "withdraw":
                    self.beliefs["withdrawn"] = True
                    self.announce("withdraw", f"Líder abaixo do meu piso ({self.minimum_price():.2f}); paro de cobrir.")
            self.goals.remove(goal)

    def make_initial_proposal(self, benchmark_price):
        """Make an initial proposal based on the benchmark price and the agent's cost and margins."""
        if self.minimum_price() > benchmark_price:
            self.announce("abstain", "Piso acima do valor de referência.")
            return
        initial_bid = min(self.ideal_price(), benchmark_price)
        self.submit_bid(initial_bid, "initial_proposal", "Calculated as cost * (1 + ideal_margin).")

    def lower_bid(self, decrement) -> float | None:
        """Novo lance: o menor entre (próprio - decremento) e (líder - decremento), limitado ao piso.
        Retorna None se não houver lance válido possível."""
        if self.current_bid is None:
            return None
        lead = self.leader()
        target = self.current_bid - decrement
        if lead is not None:
            target = min(target, lead[1] - decrement)
        target = max(target, self.minimum_price())
        return target if self.can_lower_to(target) else None


ReactiveBidder = Bidder
