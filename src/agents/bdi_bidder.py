"""Licitante com arquitetura BDI (Beliefs, Desires, Intentions).

Ciclo de raciocínio executado a cada tick (``act``):

1. **Revisão de crenças** (``perceive``/``on_event``): edital, fase, placar, rejeições,
   resultado, e um *modelo de cada concorrente* (piso estimado), revisado a cada lance
   observado e a cada resultado de certame.
2. **Geração de opções / desejos** (``generate_options``): ``!participar`` na fase de
   propostas; ``!liderar`` na disputa quando não é o primeiro colocado.
3. **Deliberação** (``deliberate``): escolhe a intenção. Compromisso *single-minded*:
   a intenção é mantida até ser alcançada ou até ser considerada impossível. Há
   **reconsideração** quando uma crença em que a intenção se apoia muda (o preço do líder).
4. **Seleção e execução de plano** (``execute``): biblioteca de planos no estilo
   AgentSpeak — cada plano tem *gatilho* (o objetivo), *contexto* (condição sobre as
   crenças) e *corpo* (ação). O primeiro plano aplicável é escolhido. Se o plano falhar
   (lance rejeitado pelo ambiente), ele é marcado como falho para aquela intenção e o
   próximo plano aplicável é tentado (plano alternativo).

Aprendizado entre certames: o piso estimado de cada concorrente é atualizado com os
lances finais publicados no resultado (média móvel exponencial). Com essas crenças o
agente decide, por exemplo, desistir cedo de uma disputa que acredita não poder vencer,
ou abrir com proposta mais alta quando os concorrentes conhecidos têm piso alto.
"""

from dataclasses import dataclass, field
from typing import Callable

from src.agents.base_bidder import BaseBidder
from src.env.event_bus import EventBus
from src.models.event import Event
from src.phase import Phase

# ---------------------------------------------------------------------- crenças


@dataclass
class CompetitorModel:
    """Crença sobre um concorrente: até onde ele aceita baixar o preço."""

    agent_id: int
    floor_estimate: float | None = None  # piso estimado (preço mínimo que ele aceita)
    lowest_seen: float | None = None  # menor lance visto no certame corrente
    tenders_seen: int = 0
    wins: int = 0
    final_bids: list[float] = field(default_factory=list)

    def observe_bid(self, price: float):
        """Revisão durante a disputa: um lance abaixo do piso estimado o refuta."""
        self.lowest_seen = price if self.lowest_seen is None else min(self.lowest_seen, price)
        if self.floor_estimate is not None and price < self.floor_estimate:
            self.floor_estimate = price

    def observe_result(self, final_bid: float, won: bool, learning_rate: float):
        """Revisão após o certame.

        - Perdedor: parou de cobrir em ``final_bid``, então o piso dele está perto disso.
        - Vencedor: só sabemos que o piso dele é <= ``final_bid`` (cota superior).

        Nos dois casos a evidência entra por média móvel exponencial, para que crenças
        antigas decaiam (custos mudam entre certames). Se o vencedor só fosse revisado para
        baixo, uma única vitória barata por sorte fixaria uma crença pessimista para sempre
        e o agente nunca mais disputaria (armadilha observada na primeira versão).
        """
        self.tenders_seen += 1
        self.final_bids.append(final_bid)
        self.lowest_seen = None
        if won:
            self.wins += 1
        if self.floor_estimate is None:
            self.floor_estimate = final_bid
        else:
            self.floor_estimate = (1 - learning_rate) * self.floor_estimate + learning_rate * final_bid

    def confident(self, min_observations: int) -> bool:
        return self.floor_estimate is not None and self.tenders_seen >= min_observations


# ---------------------------------------------------------------------- intenções e planos


@dataclass
class Intention:
    goal: str  # objetivo (gatilho), ex.: "!liderar"
    basis: float | None  # preço do líder quando a intenção foi adotada
    created_tick: int
    plan: str | None = None
    status: str = "ativa"  # ativa | concluida | abandonada
    failed_plans: set[str] = field(default_factory=set)


@dataclass
class Plan:
    name: str
    trigger: str
    context: Callable[["BDIBidder"], bool]
    body: Callable[["BDIBidder", Intention], None]


class BDIBidder(BaseBidder):
    kind = "bdi"

    def __init__(
        self,
        agent_id: int,
        cost: float,
        ideal_margin: float,
        minimum_margin: float,
        event_bus: EventBus,
        learning_rate: float = 0.5,
        min_observations: int = 2,
    ):
        super().__init__(agent_id, cost, ideal_margin, minimum_margin, event_bus)
        self.learning_rate = learning_rate
        self.min_observations = min_observations
        self.competitors: dict[int, CompetitorModel] = {}
        self.intention: Intention | None = None
        self.withdrawn = False
        self.awaiting_confirmation = False
        self.tick = 0
        self.plans: list[Plan] = self._plan_library()
        self.trace: list[dict] = []  # registro do raciocínio (útil para testes/relatório)

    # ================================================================== percepção
    def _reset_for_new_tender(self):
        super()._reset_for_new_tender()
        self.intention = None
        self.withdrawn = False
        self.awaiting_confirmation = False

    def competitor(self, agent_id: int) -> CompetitorModel:
        return self.competitors.setdefault(agent_id, CompetitorModel(agent_id))

    def on_event(self, event: Event):
        self.tick = event.tick
        match event.topic:
            case "leaderboard_update":
                self.awaiting_confirmation = False
                for aid, price in event.content.items():
                    if aid != self.agent_id:
                        self.competitor(aid).observe_bid(price)
                self._check_intention_after_belief_change()
            case "bid_rejected" if event.content.get("bidder") == self.agent_id:
                # Falha de plano: o ambiente recusou o lance
                self.awaiting_confirmation = False
                if self.intention and self.intention.plan:
                    self.intention.failed_plans.add(self.intention.plan)
                    self._log("falha_plano", plano=self.intention.plan, motivo=event.content.get("reason"))
            case "tender_result":
                result = event.content
                for aid, final_bid in result.get("final_bids", {}).items():
                    if aid != self.agent_id:
                        self.competitor(aid).observe_result(final_bid, aid == result.get("winner"), self.learning_rate)
            case _:
                pass

    def _check_intention_after_belief_change(self):
        it = self.intention
        if it is None or it.status != "ativa":
            return
        if it.goal == "!liderar" and self.is_leader():
            it.status = "concluida"
            self._log("intencao_concluida", objetivo=it.goal)
            self.intention = None
            return
        lead = self.leader()
        if lead and it.basis is not None and lead[1] != it.basis:
            # Reconsideração: a crença que sustentava a intenção mudou
            self._log("reconsideracao", objetivo=it.goal, antes=it.basis, agora=lead[1])
            it.basis = lead[1]
            it.failed_plans.clear()

    # ================================================================== ciclo BDI
    def act(self):
        options = self.generate_options()
        self.deliberate(options)
        if self.intention and self.intention.status == "ativa" and not self.awaiting_confirmation:
            self.execute(self.intention)

    def generate_options(self) -> list[str]:
        """Desejos possíveis dado o estado de crenças."""
        if self.withdrawn or self.phase is None:
            return []
        if self.phase == Phase.PROPOSAL and self.current_bid is None:
            return ["!participar"]
        if self.phase == Phase.DISPUTE and self.current_bid is not None and not self.is_leader():
            return ["!liderar"]
        return []

    def deliberate(self, options: list[str]):
        """Filtro: mantém a intenção corrente se ela ainda é uma opção (compromisso)."""
        if self.intention and self.intention.status == "ativa" and self.intention.goal in options:
            return
        if not options:
            self.intention = None
            return
        lead = self.leader()
        self.intention = Intention(goal=options[0], basis=lead[1] if lead else None, created_tick=self.tick)
        self._log("nova_intencao", objetivo=options[0])

    def execute(self, intention: Intention):
        for plan in self.plans:
            if plan.trigger != intention.goal or plan.name in intention.failed_plans:
                continue
            if plan.context(self):
                intention.plan = plan.name
                plan.body(self, intention)
                return
        # Nenhum plano aplicável: a intenção é abandonada
        intention.status = "abandonada"
        self._log("sem_plano_aplicavel", objetivo=intention.goal)
        self.intention = None

    # ================================================================== crenças derivadas
    def rival_floor(self, confident_only: bool = True) -> tuple[int, float] | None:
        """Menor piso estimado entre os concorrentes do placar atual (ou todos conhecidos)."""
        board = self.beliefs.get("leaderboard")
        ids = [a for a in (board or self.competitors) if a != self.agent_id]
        floors = [
            (a, self.competitors[a].floor_estimate)
            for a in ids
            if a in self.competitors
            and self.competitors[a].floor_estimate is not None
            and (not confident_only or self.competitors[a].confident(self.min_observations))
        ]
        return min(floors, key=lambda x: x[1]) if floors else None

    def _beliefs_snapshot(self) -> dict:
        lead = self.leader()
        rf = self.rival_floor()
        return {
            "custo_proprio": self.cost,
            "piso_proprio": round(self.minimum_price(), 2),
            "lance_atual": self.current_bid,
            "lider": lead[0] if lead else None,
            "preco_lider": lead[1] if lead else None,
            "rival_mais_forte": rf[0] if rf else None,
            "piso_estimado_rival": round(rf[1], 2) if rf else None,
        }

    def _rationale(self, intention: Intention, plan: str, justification: str) -> dict:
        return {
            "arquitetura": "BDI",
            "desejo": intention.goal,
            "plano": plan,
            "crencas_usadas": self._beliefs_snapshot(),
            "justificativa": justification,
        }

    def _log(self, kind: str, **data):
        self.trace.append({"tick": self.tick, "tipo": kind, **data})

    # ================================================================== biblioteca de planos
    def _plan_library(self) -> list[Plan]:
        return [
            # ---------------- +!participar (fase de propostas)
            Plan("abster", "!participar",
                 context=lambda a: a.minimum_price() > a.benchmark,
                 body=BDIBidder._plan_abstain),
            Plan("proposta_informada", "!participar",
                 context=lambda a: a.rival_floor() is not None,
                 body=BDIBidder._plan_informed_proposal),
            Plan("proposta_padrao", "!participar",
                 context=lambda a: True,
                 body=BDIBidder._plan_default_proposal),
            # ---------------- +!liderar (fase de disputa)
            Plan("desistencia_antecipada", "!liderar",
                 # rival já aceitou preço abaixo do meu piso: cobrirá qualquer lance que eu possa dar
                 context=lambda a: (rf := a.rival_floor()) is not None and rf[1] < a.minimum_price(),
                 body=BDIBidder._plan_early_withdraw),
            Plan("cobrir_lider", "!liderar",
                 context=lambda a: (lead := a.leader()) is not None and a.can_lower_to(lead[1] - a.decrement),
                 body=BDIBidder._plan_cover_leader),
            Plan("lance_no_piso", "!liderar",
                 context=lambda a: (lead := a.leader()) is not None and lead[1] > a.minimum_price()
                 and a.can_lower_to(a.minimum_price()),
                 body=BDIBidder._plan_floor_bid),
            Plan("desistir", "!liderar",
                 context=lambda a: True,
                 body=BDIBidder._plan_withdraw),
        ]

    # ---------------- corpos dos planos
    def _plan_abstain(self, it: Intention):
        self.withdrawn = True
        it.status = "concluida"
        self.announce("abstain", self._rationale(it, "abster", "Piso próprio acima do valor de referência."))

    def _plan_informed_proposal(self, it: Intention):
        rid, floor = self.rival_floor()
        # Se o rival mais forte conhecido tem piso alto, abre logo abaixo dele (mais margem);
        # nunca abaixo do preço ideal nem acima do valor de referência.
        price = min(self.benchmark, max(self.ideal_price(), floor - self.decrement))
        self.submit_bid(price, "initial_proposal", self._rationale(
            it, "proposta_informada",
            f"Rival mais forte ({rid}) tem piso estimado {floor:.2f}; proposta ajustada a essa crença."))
        it.status = "concluida"

    def _plan_default_proposal(self, it: Intention):
        price = min(self.benchmark, self.ideal_price())
        self.submit_bid(price, "initial_proposal", self._rationale(
            it, "proposta_padrao", "Sem crenças sobre os concorrentes: custo * (1 + margem ideal)."))
        it.status = "concluida"

    def _plan_early_withdraw(self, it: Intention):
        rid, floor = self.rival_floor()
        self.withdrawn = True
        it.status = "abandonada"
        self.announce("withdraw", self._rationale(
            it, "desistencia_antecipada",
            f"Acredito que o licitante {rid} aceita até {floor:.2f}, abaixo do meu piso; disputa considerada inviável."))

    def _plan_cover_leader(self, it: Intention):
        lid, lprice = self.leader()
        self.submit_bid(lprice - self.decrement, "lower_bid", self._rationale(
            it, "cobrir_lider", f"Cobre o líder {lid} pelo intervalo mínimo, preservando margem."))
        self.awaiting_confirmation = True

    def _plan_floor_bid(self, it: Intention):
        self.submit_bid(self.minimum_price(), "lower_bid", self._rationale(
            it, "lance_no_piso", "Intervalo mínimo não cabe acima do piso; último lance possível no piso."))
        self.awaiting_confirmation = True

    def _plan_withdraw(self, it: Intention):
        self.withdrawn = True
        it.status = "abandonada"
        self.announce("withdraw", self._rationale(it, "desistir", "Não há lance válido acima do piso próprio."))
