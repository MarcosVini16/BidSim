from src.agents.base_bidder import BaseBidder
from src.models.event import Event
from src.phase import Phase


class Bidder(BaseBidder):
    """Licitante reativo (linha de base).

    Regra condição-ação: propõe custo * (1 + margem ideal) e, na disputa, cobre o líder
    pelo intervalo mínimo enquanto o preço ficar acima do próprio piso. Não guarda
    modelo dos concorrentes nem aprende entre certames.
    """

    kind = "reativo"

    def on_event(self, event: Event):
        match event.topic:
            case "phase_change":
                if event.content == Phase.PROPOSAL:
                    self.goals.append("submit_initial_proposal")
            case "leaderboard_update":
                lead = self.leader()
                if lead and lead[0] != self.agent_id and self.phase == Phase.DISPUTE:
                    if lead[1] > self.minimum_price() and "lower_bid" not in self.goals:
                        self.goals.append("lower_bid")
            case "bid_rejected":
                pass

    def act(self):
        """Decide on actions based on current beliefs and goals."""
        for goal in list(self.goals):
            match goal:
                case "submit_initial_proposal":
                    self.make_initial_proposal(self.benchmark)
                case "lower_bid":
                    new_bid = self.lower_bid(self.decrement)
                    if new_bid is not None:
                        self.submit_bid(new_bid, "lower_bid", f"Cobre o líder pelo intervalo mínimo ({self.decrement}).")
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
