"""Executa uma temporada de certames com os mesmos agentes.

O Runner é infraestrutura, não agente: avança o relógio, entrega as caixas de entrada e
faz o papel da **natureza** (sorteia custos reais e estimados, aplica a capacidade ocupada
e a situação documental). Quem muda de fase é o ambiente (``Tender``), nunca um agente.

Tolerância a falha:
- um agente que levanta exceção fica inativo no certame e a falha vai para a ata
  (``agent_failure``); o certame continua;
- ``kill(agent_id, at_phase)`` simula a queda de um agente a partir de uma fase
  (ex.: Pregoeiro no julgamento) — o ambiente segue pelo relógio.
"""

import random
from dataclasses import dataclass, field
from typing import Literal

from src.agents.agent import Agent
from src.env.event_bus import ENVIRONMENT_ID, EventBus
from src.env.simulation_clock import SimulationClock
from src.env.tender import Tender, TenderConfig
from src.env.tender_record import TenderRecord
from src.models.acts import Role
from src.phase import Phase


@dataclass
class MarketConfig:
    """Parâmetros do mercado (natureza)."""

    cost_model: Literal["choque", "uniforme"] = "choque"
    cost_noise: float = 0.0  # "choque": custo real = base * (1 ± noise)
    cost_range: tuple[float, float] = (700.0, 900.0)  # "uniforme": custo real sorteado por certame
    estimate_noise: float = 0.0  # desvio-padrão relativo do erro de estimativa (custo incerto)
    estimate_bias: float = 0.0  # viés médio do estimador (negativo = empresas subestimam)
    capacity_penalty: float = 0.0  # aumento do custo de quem venceu recentemente
    capacity_tenders: int = 0  # por quantos certames a capacidade fica ocupada
    doc_failure_prob: float = 0.0  # chance de documentação incompleta por certame


@dataclass
class TenderLog:
    """Registro privado da natureza (não vai para a ata): base dos experimentos."""

    tender_id: int
    true_costs: dict[int, float]
    estimated_costs: dict[int, float]
    documents_ok: dict[int, bool]
    result: dict = field(default_factory=dict)


class Runner:
    def __init__(
        self,
        n_tenders: int = 1,
        config: TenderConfig | None = None,
        log_path: str | None = None,
        seed: int = 42,
        max_ticks: int = 500,
        cost_noise: float = 0.0,
        market: MarketConfig | None = None,
    ):
        self.n_tenders = n_tenders
        self.config = config or TenderConfig()
        self.market = market or MarketConfig(cost_noise=cost_noise)
        self.record = TenderRecord(log_path, tender_id=1) if log_path else None
        self.event_bus = EventBus(recorder=self.record.record_event if self.record else None)
        self.clock = SimulationClock()
        self.rng = random.Random(seed)
        self.max_ticks = max_ticks
        self.agents: list[Agent] = []
        self.results: list[dict] = []
        self.logs: list[TenderLog] = []
        self.kills: dict[int, Phase | None] = {}
        self.dead: set[int] = set()
        self.last_win: dict[int, int] = {}  # agent_id -> último certame vencido
        self.failures: list[dict] = []

    # ------------------------------------------------------------------ agentes
    def register_agent(self, agent: Agent):
        if getattr(agent, "event_bus", None) is not self.event_bus:
            raise ValueError("o agente deve usar o event_bus do Runner (runner.event_bus)")
        self.agents.append(agent)

    def bidders(self) -> list[Agent]:
        return [a for a in self.agents if self.event_bus.role_of(a.agent_id) == Role.BIDDER]

    def kill(self, agent_id: int, at_phase: Phase | None = None):
        """O agente para de agir a partir de ``at_phase`` (ou já)."""
        self.kills[agent_id] = at_phase

    def revive(self, agent_id: int):
        self.kills.pop(agent_id, None)
        self.dead.discard(agent_id)

    # ------------------------------------------------------------------ natureza
    def _nature(self, tender_id: int) -> TenderLog:
        m = self.market
        true, est, docs = {}, {}, {}
        for a in self.bidders():
            if m.cost_model == "uniforme":
                cost = self.rng.uniform(*m.cost_range)
            else:
                cost = a.base_cost * (1 + self.rng.uniform(-m.cost_noise, m.cost_noise)) if m.cost_noise else a.base_cost
            if m.capacity_tenders and tender_id - self.last_win.get(a.agent_id, -10**9) <= m.capacity_tenders:
                cost *= 1 + m.capacity_penalty
            estimate = cost * (1 + m.estimate_bias + self.rng.gauss(0, m.estimate_noise)) if m.estimate_noise or m.estimate_bias else cost
            true[a.agent_id], est[a.agent_id] = round(cost, 2), round(max(estimate, 1.0), 2)
            docs[a.agent_id] = self.rng.random() >= m.doc_failure_prob
            a.cost = est[a.agent_id]
            a.documents_ok = docs[a.agent_id]
        return TenderLog(tender_id, true, est, docs)

    # ------------------------------------------------------------------ execução
    def _alive(self, agent: Agent, phase: Phase) -> bool:
        aid = agent.agent_id
        if aid in self.dead:
            return False
        if aid in self.kills:
            at = self.kills[aid]
            order = list(Phase)
            if at is None or order.index(phase) >= order.index(at):
                self.dead.add(aid)
                return False
        return True

    def _deliver_and_act(self, tender: Tender, inactive: set[int]):
        order = list(self.agents)
        self.rng.shuffle(order)  # ordem aleatória por tick: ninguém tem vantagem fixa de chegada
        for agent in order:
            inbox = self.event_bus.drain_inbox(agent.agent_id)
            if agent.agent_id in inactive or not self._alive(agent, tender.current_phase):
                continue
            try:
                agent.on_tick(self.clock.tick)
                agent.perceive(inbox)
                agent.act()
            except Exception as exc:  # um agente com bug não derruba o certame
                inactive.add(agent.agent_id)
                info = {"agent_id": agent.agent_id, "tender_id": tender.id, "phase": str(tender.current_phase),
                        "error": f"{type(exc).__name__}: {exc}"[:300]}
                self.failures.append(info)
                self.event_bus.incident("agent_failure", info, "Agente isolado: inativo até o fim do certame.")

    def run_tender(self, tender_id: int) -> dict:
        if self.record:
            self.record.new_tender(tender_id)
        self.clock.reset()
        nature = self._nature(tender_id)
        participants = [a.agent_id for a in self.bidders() if a.agent_id not in self.dead]
        tender = Tender(tender_id, self.event_bus, self.config, participants=participants)
        tender.initiate_tender()
        inactive: set[int] = set()
        while tender.current_phase != Phase.CLOSED:
            if self.clock.tick >= self.max_ticks:
                raise RuntimeError(f"certame {tender_id} excedeu {self.max_ticks} ticks")
            self.clock.advance()
            self.event_bus.tick = self.clock.tick
            self._deliver_and_act(tender, inactive)
            tender.update(self.event_bus.drain_inbox(ENVIRONMENT_ID), self.clock.tick)
        result = tender.result
        winner = result.get("winner")
        if winner is not None:
            self.last_win[winner] = tender_id
            true_cost = nature.true_costs.get(winner)
            if true_cost is not None:
                self.event_bus.env.publish("execution", {
                    "tender_id": tender_id, "true_cost": true_cost, "price": result["price"],
                    "profit": round(result["price"] - true_cost, 2)}, "Execução do contrato: custo real revelado.",
                    recipient=winner)
        # entrega final (resultado, execução) para os agentes aprenderem
        for agent in self.agents:
            inbox = self.event_bus.drain_inbox(agent.agent_id)
            if self._alive(agent, Phase.CLOSED) and agent.agent_id not in inactive:
                try:
                    agent.perceive(inbox)
                except Exception:
                    pass
        nature.result = result
        self.logs.append(nature)
        self.results.append(result)
        return result

    def run(self) -> list[dict]:
        for i in range(1, self.n_tenders + 1):
            self.run_tender(i)
        return self.results


if __name__ == "__main__":
    from src.bidsim import main

    main()
