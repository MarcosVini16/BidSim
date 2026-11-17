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

DSM3:
- **Modo fechado**: plano ``proposta_selada`` — um único lance, logo abaixo do lance típico
  do rival mais forte (crença), sem descer do próprio piso.
- **Orçamento sigiloso**: crença sobre o valor de referência (média dos valores revelados
  nos resultados), usada como teto da proposta e na negociação.
- **Custo incerto**: crença sobre o viés do próprio estimador de custo (média móvel de
  custo real / estimado nos contratos vencidos). Se a empresa subestima, o piso sobe
  (correção da maldição do vencedor).
- **Negociação** (objetivo ``!negociar``): planos ``aceitar_alvo``, ``contraproposta_teto``,
  ``contraproposta_dividida`` e ``recusar``, com o mesmo esquema gatilho/contexto/corpo.
"""

from dataclasses import dataclass, field
from typing import Callable

from src.agents.base_bidder import BaseBidder
from src.env.event_bus import EventBus
from src.models.acts import Offer, Refusal
from src.models.event import Event
from src.phase import Phase

# ---------------------------------------------------------------------- crenças


@dataclass
class CompetitorModel:
    """Crenças sobre um concorrente, separadas pelo tipo de evidência.

    - ``floor_estimate`` (+ ``floor_var``): até onde ele aceita baixar. Evidência: o último
      lance de quem perdeu uma disputa aberta (parou de cobrir perto do piso). Para o
      vencedor só há cota superior.
    - ``typical_bid``: quanto ele costuma propor quando não vê os outros (proposta selada no
      modo fechado). Inclui a margem dele; **não** é piso.

    A dispersão do piso (``floor_sd``) mede quanto a crença varia entre certames: com custos
    sorteados a cada certame ela é alta, e o agente deixa de tratar a média como certeza.
    """

    agent_id: object
    floor_estimate: float | None = None
    floor_var: float = 0.0
    floor_obs: int = 0
    typical_bid: float | None = None
    bid_obs: int = 0
    lowest_seen: float | None = None  # menor lance visto no certame corrente
    tenders_seen: int = 0
    wins: int = 0
    final_bids: list[float] = field(default_factory=list)

    @property
    def floor_sd(self) -> float:
        return self.floor_var ** 0.5

    def observe_bid(self, price: float):
        """Revisão durante a disputa: um lance abaixo do piso estimado o refuta."""
        self.lowest_seen = price if self.lowest_seen is None else min(self.lowest_seen, price)
        if self.floor_estimate is not None and price < self.floor_estimate:
            self.floor_estimate = price

    def observe_result(self, final_bid: float, won: bool, learning_rate: float, mode: str = "aberto"):
        """Revisão após o certame, conforme o modo de disputa.

        Disputa aberta (aberto, aberto-fechado): o lance final informa o piso. Perdedor parou
        de cobrir ali; vencedor só dá cota superior. A evidência entra por média móvel, e a
        variância acompanha o tamanho das surpresas.
        Modo fechado: o lance é uma proposta selada com margem; atualiza ``typical_bid``.
        """
        self.tenders_seen += 1
        self.final_bids.append(final_bid)
        self.lowest_seen = None
        if won:
            self.wins += 1
        if mode == "fechado":
            self.bid_obs += 1
            self.typical_bid = final_bid if self.typical_bid is None else (
                (1 - learning_rate) * self.typical_bid + learning_rate * final_bid)
            return
        self.floor_obs += 1
        if won and self.floor_estimate is not None and final_bid >= self.floor_estimate:
            # vencedor: cota superior consistente com a crença; confirma sem subir o piso
            self.floor_var *= (1 - learning_rate)
            return
        if self.floor_estimate is None:
            self.floor_estimate = final_bid
            return
        dev = final_bid - self.floor_estimate
        self.floor_estimate += learning_rate * dev
        self.floor_var = (1 - learning_rate) * self.floor_var + learning_rate * dev * dev

    def confident(self, min_observations: int) -> bool:
        return self.floor_estimate is not None and self.floor_obs >= min_observations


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


@dataclass
class NegotiationPlan:
    name: str
    context: Callable[["BDIBidder", Event], bool]
    body: Callable[["BDIBidder", Intention, Event], None]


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
        caution: float = 1.0,
        appeal_cost: float = 5.0,
    ):
        super().__init__(agent_id, cost, ideal_margin, minimum_margin, event_bus, appeal_cost=appeal_cost)
        self.learning_rate = learning_rate
        self.min_observations = min_observations
        self.competitors: dict[int, CompetitorModel] = {}
        self.intention: Intention | None = None
        self.withdrawn = False
        self.awaiting_confirmation = False
        self.tick = 0
        self.plans: list[Plan] = self._plan_library()
        self.trace: list[dict] = []  # registro do raciocínio (útil para testes/relatório)
        self.cost_bias = 0.0  # crença: custo real / estimado - 1 (média móvel)
        self.benchmark_belief: float | None = None  # crença sobre o valor de referência sigiloso
        self.negotiation_plans: list[Plan] = self._negotiation_library()
        self.caution = caution  # quantos desvios-padrão de folga antes de desistir por crença
        # crença sobre a chance de provimento de cada fundamento de recurso (média móvel)
        self.appeal_success = {"documentacao_sanavel": 0.6, "desclassificacao_indevida": 0.3,
                               "inexequibilidade_vencedor": 0.3}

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
                if not self.board_is_anonymous:  # anônimo: não dá para ligar lance a concorrente
                    for aid, price in event.content.items():
                        if aid != self.my_key:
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
                if result.get("benchmark"):
                    b = float(result["benchmark"])
                    self.benchmark_belief = b if self.benchmark_belief is None else (
                        (1 - self.learning_rate) * self.benchmark_belief + self.learning_rate * b)
                mode = result.get("dispute_mode", "aberto")
                for aid, final_bid in result.get("final_bids", {}).items():
                    if aid != self.agent_id:  # o resultado (ata) identifica os licitantes
                        self.competitor(aid).observe_result(final_bid, aid == result.get("winner"), self.learning_rate, mode)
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
    def decide(self):
        options = self.generate_options()
        self.deliberate(options)
        if self.intention and self.intention.status == "ativa" and not self.awaiting_confirmation:
            self.execute(self.intention)

    def generate_options(self) -> list[str]:
        """Desejos possíveis dado o estado de crenças."""
        if self.phase is None:
            return []
        if self.withdrawn and not self.in_final_round():
            return []
        if self.phase == Phase.PROPOSAL and self.current_bid is None:
            return ["!participar"]
        if self.phase == Phase.DISPUTE and self.current_bid is not None and not self.is_leader():
            return ["!liderar"]
        if self.in_final_round():
            return ["!lance_final"]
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

    # ================================================================== custo incerto e orçamento sigiloso
    def on_execution(self, estimated: float, true_cost: float):
        error = true_cost / estimated - 1
        old = self.cost_bias
        self.cost_bias = (1 - self.learning_rate) * self.cost_bias + self.learning_rate * error
        self._log("revisao_vies_custo", estimado=round(estimated, 2), real=round(true_cost, 2),
                  vies_antes=round(old, 4), vies_agora=round(self.cost_bias, 4))

    def believed_benchmark(self) -> float:
        return self.benchmark_belief if self.benchmark_belief is not None else float("inf")

    def corrected_cost(self) -> float:
        """Custo estimado corrigido pelo viés aprendido (só para cima: prudência)."""
        return self.cost * (1 + max(0.0, self.cost_bias))

    def minimum_price(self) -> float:
        return self.corrected_cost() * (1 + self.minimum_margin)

    def ideal_price(self) -> float:
        return self.corrected_cost() * (1 + self.ideal_margin)

    # ================================================================== negociação (!negociar)
    def respond_negotiation(self, request: Event):
        it = Intention(goal="!negociar", basis=request.content.current_price, created_tick=self.tick)
        self._log("nova_intencao", objetivo="!negociar", alvo=request.content.target_price)
        for plan in self.negotiation_plans:
            if plan.context(self, request):
                it.plan = plan.name
                plan.body(self, it, request)
                return
        self._reply(request, "refuse_offer", Refusal(justificativa="sem plano aplicável"), "sem plano aplicável")

    def _negotiation_library(self) -> list:
        return [
            NegotiationPlan("aceitar_alvo",
                            lambda a, r: r.content.target_price >= a.minimum_price() - 1e-9,
                            BDIBidder._neg_accept),
            # orçamento sigiloso: preço vigente acima do teto que acredito existir, e o teto cobre meu piso
            NegotiationPlan("contraproposta_teto",
                            lambda a, r: (not a.benchmark_is_public) and a.benchmark_belief is not None
                            and r.content.current_price > a.benchmark_belief >= a.minimum_price()
                            and a.benchmark_belief < r.content.current_price - 0.005,
                            BDIBidder._neg_counter_ceiling),
            NegotiationPlan("contraproposta_dividida",
                            lambda a, r: a.minimum_price() < r.content.current_price - 0.005,
                            BDIBidder._neg_counter_split),
            NegotiationPlan("recusar", lambda a, r: True, BDIBidder._neg_refuse),
        ]

    def _neg_rationale(self, it, plan, request, justification):
        r = self._rationale(it, plan, justification)
        r["crencas_usadas"].update({"alvo": request.content.target_price, "preco_vigente": request.content.current_price,
                                    "teto_acreditado": self.benchmark_belief, "rodada": request.content.round})
        return r

    def _neg_accept(self, it, request):
        t = request.content.target_price
        self._reply(request, "accept_offer", Offer(price=t),
                    self._neg_rationale(it, "aceitar_alvo", request, f"Alvo {t:.2f} cobre meu piso {self.minimum_price():.2f}."))

    def _neg_counter_ceiling(self, it, request):
        price = round(max(self.minimum_price(), self.benchmark_belief - 0.01), 2)
        self._reply(request, "counter_offer", Offer(price=price), self._neg_rationale(
            it, "contraproposta_teto", request,
            f"Acredito que o valor de referência seja ~{self.benchmark_belief:.2f}; fico logo abaixo para não ser desclassificado."))

    def _neg_counter_split(self, it, request):
        t, cur = request.content.target_price, request.content.current_price
        price = round(max(self.minimum_price(), (t + cur) / 2), 2)
        if price >= cur - 0.005:
            price = round(self.minimum_price(), 2)
        self._reply(request, "counter_offer", Offer(price=price), self._neg_rationale(
            it, "contraproposta_dividida", request, f"Divide a diferença entre {cur:.2f} e o alvo {t:.2f}, sem descer do piso."))

    def _neg_refuse(self, it, request):
        self._reply(request, "refuse_offer", Refusal(justificativa="Preço vigente já está no piso."),
                    self._neg_rationale(it, "recusar", request, "Não há preço possível entre o alvo e o piso."))

    # ================================================================== crenças derivadas
    def _rival_ids(self) -> list:
        board = self.beliefs.get("leaderboard")
        if board and not self.board_is_anonymous:
            return [a for a in board if a != self.my_key]
        return [a for a in self.competitors if a != self.agent_id]  # anônimo: todos os conhecidos

    def rival_floor(self, confident_only: bool = True) -> tuple[object, float] | None:
        """Menor piso estimado entre os concorrentes do placar atual (ou todos conhecidos)."""
        floors = [
            (a, self.competitors[a].floor_estimate)
            for a in self._rival_ids()
            if a in self.competitors
            and self.competitors[a].floor_estimate is not None
            and (not confident_only or self.competitors[a].confident(self.min_observations))
        ]
        return min(floors, key=lambda x: x[1]) if floors else None

    def rival_floor_upper(self) -> tuple[object, float] | None:
        """Piso do rival mais forte somado à incerteza: ``piso + caution * desvio``."""
        rf = self.rival_floor()
        if rf is None:
            return None
        return rf[0], rf[1] + self.caution * self.competitors[rf[0]].floor_sd

    def rival_typical(self) -> tuple[object, float] | None:
        """Menor lance típico (proposta selada) entre os concorrentes conhecidos."""
        bids = [(a, m.typical_bid) for a, m in self.competitors.items()
                if a != self.agent_id and m.typical_bid is not None and m.bid_obs >= self.min_observations]
        return min(bids, key=lambda x: x[1]) if bids else None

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
            "desvio_piso_rival": round(self.competitors[rf[0]].floor_sd, 2) if rf else None,
            "modo_disputa": self.dispute_mode,
            "vies_custo": round(self.cost_bias, 4),
            "teto_acreditado": round(self.benchmark_belief, 2) if self.benchmark_belief else None,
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
            Plan("proposta_selada", "!participar",
                 # modo fechado: um único lance, contra a crença sobre o lance típico do rival
                 context=lambda a: a.dispute_mode == "fechado" and a.rival_typical() is not None,
                 body=BDIBidder._plan_sealed_proposal),
            Plan("proposta_informada", "!participar",
                 context=lambda a: a.rival_floor() is not None,
                 body=BDIBidder._plan_informed_proposal),
            Plan("proposta_padrao", "!participar",
                 context=lambda a: True,
                 body=BDIBidder._plan_default_proposal),
            # ---------------- +!liderar (fase de disputa)
            Plan("desistencia_antecipada", "!liderar",
                 # rival aceita preço abaixo do meu piso MESMO considerando a incerteza da crença
                 context=lambda a: (rf := a.rival_floor_upper()) is not None and rf[1] < a.minimum_price(),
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
            # ---------------- +!lance_final (etapa fechada do aberto-fechado)
            Plan("final_sombreado", "!lance_final",
                 # líder: só baixa se acredita que o 2º pode chegar abaixo do meu lance atual
                 context=lambda a: a.is_leader() and (rf := a.rival_floor()) is not None and rf[1] < a.current_bid,
                 body=BDIBidder._plan_final_shade),
            Plan("final_cobrir", "!lance_final",
                 context=lambda a: not a.is_leader() and (lead := a.leader()) is not None
                 and max(a.minimum_price(), lead[1] - a.decrement) < a.current_bid - 0.005,
                 body=BDIBidder._plan_final_cover),
            Plan("final_manter", "!lance_final", context=lambda a: True, body=BDIBidder._plan_final_keep),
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

    def _plan_sealed_proposal(self, it: Intention):
        rid, typical = self.rival_typical()
        ceiling = min(self.benchmark, self.ideal_price())
        price = max(self.minimum_price(), min(ceiling, typical - self.decrement))
        self.submit_bid(price, "initial_proposal", self._rationale(
            it, "proposta_selada",
            f"Modo fechado: rival mais forte ({rid}) costuma ofertar ~{typical:.2f}; lance único logo abaixo, sem descer do piso."))
        it.status = "concluida"

    def _plan_default_proposal(self, it: Intention):
        price = min(self.benchmark, self.ideal_price())
        self.submit_bid(price, "initial_proposal", self._rationale(
            it, "proposta_padrao", "Sem crenças sobre os concorrentes: custo * (1 + margem ideal)."))
        it.status = "concluida"

    def _plan_early_withdraw(self, it: Intention):
        rid, floor = self.rival_floor_upper()
        self.withdrawn = True
        it.status = "abandonada"
        self.announce("withdraw", self._rationale(
            it, "desistencia_antecipada",
            f"Mesmo com a incerteza da crença, o licitante {rid} aceita até {floor:.2f}, abaixo do meu piso; disputa inviável."))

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

    def _plan_final_shade(self, it: Intention):
        rid, floor = self.rival_floor()
        price = max(self.minimum_price(), floor - self.decrement)
        self.submit_final_bid(price, self._rationale(
            it, "final_sombreado", f"Lidero, mas acredito que {rid} aceita até {floor:.2f}; lance final logo abaixo, sem descer do piso."))
        it.status = "concluida"

    def _plan_final_cover(self, it: Intention):
        lid, lprice = self.leader()
        price = max(self.minimum_price(), lprice - self.decrement)
        self.submit_final_bid(price, self._rationale(
            it, "final_cobrir", f"Lance final abaixo do melhor lance ({lprice:.2f}), limitado ao piso."))
        it.status = "concluida"

    def _plan_final_keep(self, it: Intention):
        self.final_done = True
        it.status = "concluida"
        self._log("final_mantido", lance=self.current_bid)

    # ================================================================== recurso (!recorrer)
    def decide_appeal(self, declared: dict):
        """Desejo ``!recorrer``: só se o valor esperado (chance acreditada × ganho − custo) for positivo."""
        options = []
        my_price = (declared.get("final_prices") or {}).get(self.agent_id)
        if my_price is None:
            return None
        gain = my_price - self.corrected_cost()
        if self.agent_id in (declared.get("inhabilitated") or {}) and self.doc_status == "sanavel":
            options.append(("documentacao_sanavel", "Pendência formal sanável por diligência (art. 64)."))
        reason = (declared.get("disqualified") or {}).get(self.agent_id, "")
        if "inexequível" in reason and self.cost <= my_price:
            options.append(("desclassificacao_indevida", "O custo declarado cobre o preço: a proposta é exequível."))
        winner, wprice = declared.get("winner"), declared.get("price")
        eliminated = set(declared.get("inhabilitated") or {}) | set(declared.get("disqualified") or {})
        line = [a for a in declared.get("ranking", []) if a not in eliminated and a != winner]
        threshold = 0.75 * self.benchmark if self.benchmark != float("inf") else None
        if winner is not None and line and line[0] == self.agent_id and threshold and wprice < threshold:
            options.append(("inexequibilidade_vencedor", f"O preço vencedor {wprice:.2f} está abaixo do limiar de exequibilidade."))
        best = None
        for ground, text in options:
            ev = self.appeal_success[ground] * gain - self.appeal_cost
            self._log("avalia_recurso", fundamento=ground, chance=round(self.appeal_success[ground], 3),
                      ganho=round(gain, 2), valor_esperado=round(ev, 2))
            if ev > 0 and (best is None or ev > best[2]):
                best = (ground, text, ev)
        if best is None:
            return None
        ground, text, ev = best
        it = Intention(goal="!recorrer", basis=None, created_tick=self.tick, plan=f"recorrer_{ground}")
        return ground, text, self._rationale(it, f"recorrer_{ground}",
                                             f"Valor esperado {ev:.2f} > 0 (chance acreditada {self.appeal_success[ground]:.0%}).")

    def on_appeal_outcome(self, ground: str, granted: bool):
        old = self.appeal_success[ground]
        self.appeal_success[ground] = (1 - self.learning_rate) * old + self.learning_rate * (1.0 if granted else 0.0)
        self._log("revisao_chance_recurso", fundamento=ground, provido=granted, antes=round(old, 3),
                  agora=round(self.appeal_success[ground], 3))
