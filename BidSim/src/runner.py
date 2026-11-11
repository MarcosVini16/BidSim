import random

from src.agents.agent import Agent
from src.env.event_bus import ENVIRONMENT_ID, EventBus
from src.env.simulation_clock import SimulationClock
from src.env.tender import Tender, TenderConfig
from src.env.tender_record import TenderRecord
from src.phase import Phase


class Runner:
    """Executa uma série de certames com os mesmos licitantes.

    Os licitantes persistem entre certames, o que permite que aprendam com o
    comportamento dos concorrentes. O Runner só avança o relógio e entrega as caixas
    de entrada; quem muda de fase é o ambiente (Tender), nunca um agente.
    """

    def __init__(
        self,
        n_tenders: int = 1,
        config: TenderConfig | None = None,
        log_path: str | None = None,
        seed: int = 42,
        max_ticks: int = 500,
        cost_noise: float = 0.0,
    ):
        self.n_tenders = n_tenders
        self.config = config or TenderConfig()
        self.record = TenderRecord(log_path, tender_id=1) if log_path else None
        self.event_bus = EventBus(recorder=self.record.record_event if self.record else None)
        self.clock = SimulationClock()
        self.rng = random.Random(seed)
        self.max_ticks = max_ticks
        self.cost_noise = cost_noise  # choque de custo por certame: custo = base * (1 ± noise)
        self.agents: list[Agent] = []  # List of agents participating in the tender
        self.results: list[dict] = []

    def register_agent(self, agent: Agent):
        """Register an agent to participate in the tenders."""
        if getattr(agent, "event_bus", self.event_bus) is not self.event_bus:
            raise ValueError("o agente deve usar o event_bus do Runner (runner.event_bus)")
        self.agents.append(agent)

    def _deliver_and_act(self):
        order = list(self.agents)
        self.rng.shuffle(order)  # ordem aleatória por tick: ninguém tem vantagem fixa de chegada
        for agent in order:
            agent.perceive(self.event_bus.drain_inbox(agent.agent_id))
            agent.act()

    def run_tender(self, tender_id: int) -> dict:
        """Run one tender process until the environment closes it."""
        if self.record:
            self.record.new_tender(tender_id)
        self.clock.reset()
        if self.cost_noise:
            for agent in self.agents:
                if hasattr(agent, "base_cost"):
                    agent.cost = round(agent.base_cost * (1 + self.rng.uniform(-self.cost_noise, self.cost_noise)), 2)
        tender = Tender(tender_id, self.event_bus, self.config)
        tender.initiate_tender()
        while tender.current_phase != Phase.CLOSED:
            if self.clock.tick >= self.max_ticks:
                raise RuntimeError(f"certame {tender_id} excedeu {self.max_ticks} ticks")
            self.clock.advance()
            self.event_bus.tick = self.clock.tick
            self._deliver_and_act()
            tender.update(self.event_bus.drain_inbox(ENVIRONMENT_ID), self.clock.tick)
        # Entrega final (resultado) para os licitantes aprenderem
        for agent in self.agents:
            agent.perceive(self.event_bus.drain_inbox(agent.agent_id))
        self.results.append(tender.result)
        return tender.result

    def run(self) -> list[dict]:
        """Run the full series of tenders."""
        for i in range(1, self.n_tenders + 1):
            self.run_tender(i)
        return self.results


if __name__ == "__main__":
    from src.bidsim import main

    main()
