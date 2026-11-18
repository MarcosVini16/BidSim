"""Pregoeiro com arquitetura BDI explícita (agente de contratação no pregão).

Ele **não** escolhe o vencedor nem muda a fase: quem classifica é a regra de preço do
ambiente, e quem muda de fase é o ambiente. As decisões próprias do Pregoeiro seguem o
ciclo BDI, com planos determinísticos (normas do edital e da lei):

- **Crenças**: classificação, preços vigentes, valor de referência (mesmo sigiloso), limiar
  de exequibilidade, estado de cada conversa (``ConversationTracker``), documentos
  recebidos, decisões tomadas, recursos abertos.
- **Desejos**: ``!julgar`` (concluir o julgamento com uma proposta aceitável e um licitante
  habilitado, respeitando a ordem de classificação) e ``!decidir_recurso``.
- **Intenção**: o candidato em análise (compromisso com ele até eliminá-lo ou habilitá-lo)
  ou o recurso em decisão. Reconsiderada quando chega resposta, quando um prazo esgota ou
  quando o julgamento é reaberto por recurso.
- **Planos** (gatilho, contexto, corpo): negociar (art. 61), desclassificar acima da
  referência, diligenciar a exequibilidade, aceitar, convocar, habilitar, sanear pendência
  formal (art. 64, se a política permitir), inabilitar, declarar fracasso; e, no recurso,
  prover por pendência sanável, prover por desclassificação indevida, prover por
  inexequibilidade do vencedor, ou negar.

Parâmetros de política: ``negotiation_ask`` (redução pedida quando o preço já está abaixo da
referência), ``always_negotiate`` e ``cure_defects`` (se ``False``, inabilita por pendência
sanável: rigor formal que o recurso pode corrigir).
"""

from dataclasses import dataclass, field
from typing import Callable

from src.agents.agent import Agent
from src.env.event_bus import EventBus
from src.models.acts import (
    AppealDecision,
    Decision,
    DiligenceRequest,
    FailedDeclaration,
    HabilitationCall,
    NegotiationClose,
    NegotiationRequest,
    Role,
)
from src.models.event import Event
from src.phase import Phase
from src.protocol import ConversationTracker, InvalidTransition

AUCTIONEER_TOPICS = ["tender_notice", "phase_change", "ranking", "judgement", "act_rejected", "tender_result",
                    "declaration", "appeal"]


@dataclass
class AuctioneerIntention:
    goal: str  # !julgar | !decidir_recurso
    target: object  # licitante em análise ou conversation_id do recurso
    created_tick: int
    step: str = "inicio"  # etapa do plano em curso
    plan: str | None = None
    declared_cost: float | None = None
    history: list[str] = field(default_factory=list)


@dataclass
class AuctioneerPlan:
    name: str
    trigger: str
    context: Callable[["Auctioneer"], bool]
    body: Callable[["Auctioneer"], None]


class Auctioneer(Agent):
    kind = "auctioneer"

    def __init__(self, agent_id: int, event_bus: EventBus, negotiation_ask: float = 0.02,
                 always_negotiate: bool = True, cure_defects: bool = False):
        self.agent_id = agent_id
        self.event_bus = event_bus
        self.port = event_bus.register(agent_id, Role.AUCTIONEER)
        self.negotiation_ask = negotiation_ask
        self.always_negotiate = always_negotiate
        self.cure_defects = cure_defects
        for t in AUCTIONEER_TOPICS:
            self.port.subscribe(t)
        self.trace: list[dict] = []
        self.tick = 0
        self.plans = self._plan_library()
        self._reset()

    # ================================================================== crenças
    def _reset(self):
        self.tender_id: int | None = None
        self.phase: Phase | None = None
        self.active = False
        self.queue: list[int] = []
        self.prices: dict[int, float] = {}
        self.benchmark = 0.0
        self.threshold = 0.0
        self.rounds = 2
        self.reply_ticks = 3
        self.negotiated_before: set[int] = set()
        self.diligenced: set[int] = set()
        self.docs: dict[int, object] = {}  # documentos recebidos por licitante
        self.decisions: dict[int, tuple[str, str, float | None]] = {}  # licitante -> (ato, motivo, custo declarado)
        self.declared: dict | None = None
        self.appeals: dict[str, dict] = {}  # cid -> crenças sobre o recurso
        self.cured: set[int] = set()  # recurso provido por pendência sanável: saneamento admitido
        self.intention: AuctioneerIntention | None = None
        self.conv_id: str | None = None
        self.deadline = 0
        self.round = 0
        self.target = 0.0
        self.inbox: list[Event] = []
        self.conversations = ConversationTracker()
        self.counter = 0

    @property
    def candidate(self) -> int | None:
        it = self.intention
        return it.target if it is not None and it.goal == "!julgar" else None

    def perceive(self, events: list[Event]):
        for e in events:
            self.tick = max(self.tick, e.tick)
            match e.topic:
                case "tender_notice":
                    self._reset()
                    self.tender_id = e.tender_id
                case "phase_change" if e.action == "phase_change":
                    self.phase = Phase(e.content)
                    if self.phase != Phase.JUDGEMENT:
                        self.active = False
                case "ranking":
                    self._on_ranking(e.content)
                case "judgement" if e.recipient == self.agent_id:
                    self.inbox.append(e)
                case "declaration":
                    self.declared = e.content
                case "appeal":
                    self._on_appeal_event(e)
                case "act_rejected" if e.recipient == self.agent_id:
                    self._log("ato_recusado_pelo_ambiente", reason=e.content.get("reason"), act=e.content.get("act"))
                case _:
                    pass

    def _on_ranking(self, c: dict):
        self.tender_id = c["tender_id"]
        eliminated = set(c.get("eliminated", []))
        self.queue = [a for a, _ in c["ranking"] if a not in eliminated]
        self.prices = {a: p for a, p in c["ranking"]}
        self.benchmark, self.threshold = c["benchmark_price"], c["threshold_price"]
        self.rounds, self.reply_ticks = c["negotiation_rounds"], c["reply_ticks"]
        self.negotiated_before = set(c.get("negotiated", []))
        self.diligenced = set(c.get("diligenced", []))
        self.active = True
        if c.get("reopened"):
            self._log("reconsideracao", reason="julgamento reaberto por recurso", queue=list(self.queue))
            self.intention = None
        self._log("classificacao_recebida", ranking=c["ranking"], reopened=bool(c.get("reopened")))

    def _on_appeal_event(self, e: Event):
        cid = e.conversation_id
        match e.action:
            case "appeal_intent":
                self.appeals[cid] = {"appellant": e.agent_id, "ground": e.content.ground, "intent_tick": e.tick,
                                     "reasons_tick": None, "counter": False, "decided": False}
            case "appeal_reasons" if cid in self.appeals:
                self.appeals[cid]["reasons_tick"] = e.tick
                self.appeals[cid]["razoes"] = e.content.reasons
            case "counter_reasons" if cid in self.appeals:
                self.appeals[cid]["counter"] = True
            case "appeal_granted" | "appeal_denied" if cid in self.appeals:
                self.appeals[cid]["decided"] = True
            case _:
                pass

    # ================================================================== ciclo BDI
    def act(self):
        # 1. revisão de crenças: respostas recebidas e prazos
        replies, self.inbox = self.inbox, []
        for r in replies:
            self._on_reply(r)
        it = self.intention
        if it and it.step.startswith("aguardar") and self.tick >= self.deadline:
            self._on_timeout()
        # 2. desejos -> 3. deliberação -> 4. planos, até precisar aguardar resposta
        for _ in range(12):
            options = self.generate_options()
            if not options:
                break
            self.deliberate(options)
            if self.intention is None or self.intention.step.startswith("aguardar"):
                break
            if not self.execute(self.intention):
                break

    def generate_options(self) -> list[tuple[str, object]]:
        if self.phase == Phase.JUDGEMENT and self.active:
            return [("!julgar", None)]
        if self.phase == Phase.APPEAL:
            ready = [cid for cid, a in self.appeals.items() if self._appeal_ready(a)]
            return [("!decidir_recurso", cid) for cid in sorted(ready)]
        return []

    def _appeal_ready(self, a: dict) -> bool:
        if a["decided"] or a["reasons_tick"] is None:
            return False
        return a["counter"] or self.tick >= a["reasons_tick"] + self.reply_ticks  # prazo de contrarrazões

    def deliberate(self, options):
        goal, target = options[0]
        it = self.intention
        if it is not None and it.goal == goal and (goal == "!julgar" or it.target == target):
            return  # compromisso com a intenção corrente
        self.intention = AuctioneerIntention(goal, target, self.tick)
        self._log("nova_intencao", goal=goal, target=target)

    def execute(self, it: AuctioneerIntention) -> bool:
        for plan in self.plans:
            if plan.trigger == it.goal and plan.context(self):
                it.plan = plan.name
                it.history.append(plan.name)
                plan.body(self)
                return True
        self._log("sem_plano_aplicavel", goal=it.goal, stage=it.step)
        return False

    # ================================================================== biblioteca de planos
    def _plan_library(self) -> list[AuctioneerPlan]:
        J, R = "!julgar", "!decidir_recurso"

        def step(name):
            return lambda a: a.intention is not None and a.intention.step == name

        def price(a):
            return a.prices[a.candidate]

        return [
            # ---- escolha do candidato (intenção = o próximo da classificação)
            AuctioneerPlan("proximo_candidato", J, lambda a: a.candidate is None and bool(a.queue), Auctioneer._p_next),
            AuctioneerPlan("declarar_fracasso", J, lambda a: a.candidate is None and not a.queue, Auctioneer._p_fail),
            # ---- aceitabilidade
            AuctioneerPlan("negociar", J, lambda a: step("negociar")(a) and a.candidate not in a.negotiated_before
                  and (price(a) > a.benchmark or a.always_negotiate), Auctioneer._p_negotiate),
            AuctioneerPlan("seguir_sem_negociar", J, step("negociar"), Auctioneer._p_skip_negotiation),
            AuctioneerPlan("desclassificar_acima_referencia", J,
                  lambda a: step("aceitabilidade")(a) and price(a) > a.benchmark + 1e-6, Auctioneer._p_disqualify_above),
            AuctioneerPlan("diligenciar", J, lambda a: step("aceitabilidade")(a) and price(a) < a.threshold
                  and a.candidate not in a.diligenced, Auctioneer._p_diligence),
            AuctioneerPlan("aceitar_proposta", J, step("aceitabilidade"), Auctioneer._p_accept),
            AuctioneerPlan("desclassificar_inexequivel", J, lambda a: step("diligencia_respondida")(a)
                  and a.intention.declared_cost > price(a) + 1e-6, Auctioneer._p_disqualify_inexequible),
            AuctioneerPlan("aceitar_apos_diligencia", J, step("diligencia_respondida"), Auctioneer._p_accept),
            # ---- habilitação
            AuctioneerPlan("convocar_habilitacao", J, step("habilitar"), Auctioneer._p_call),
            AuctioneerPlan("habilitar", J, lambda a: step("documentos_recebidos")(a) and a.docs[a.candidate].complete,
                  Auctioneer._p_habilitate),
            AuctioneerPlan("sanear_e_habilitar", J, lambda a: step("documentos_recebidos")(a)
                  and (a.cure_defects or a.candidate in a.cured) and a.docs[a.candidate].curable, Auctioneer._p_cure),
            AuctioneerPlan("inabilitar", J, step("documentos_recebidos"), Auctioneer._p_inhabilitate),
            # ---- recurso
            AuctioneerPlan("prover_documentacao_sanavel", R, lambda a: a._ground() == "documentacao_sanavel"
                  and getattr(a.docs.get(a._appellant()), "curable", False), Auctioneer._p_grant_reinstate),
            AuctioneerPlan("prover_desclassificacao_indevida", R, lambda a: a._ground() == "desclassificacao_indevida"
                  and a._wrong_disqualification(), Auctioneer._p_grant_reinstate),
            AuctioneerPlan("prover_inexequibilidade_vencedor", R, lambda a: a._ground() == "inexequibilidade_vencedor"
                  and a._winner_unchecked_below_threshold(), Auctioneer._p_grant_disqualify_winner),
            AuctioneerPlan("negar_recurso", R, lambda a: True, Auctioneer._p_deny),
        ]

    # ---------------------------------------------------------------- corpos: julgamento
    def _p_next(self):
        c = self.queue.pop(0)
        self.intention.target = c
        self.intention.step = "negociar"
        self.round = 0
        self._log("candidato", bidder=c, price=self.prices[c])

    def _p_fail(self):
        self._decide("declare_failed", FailedDeclaration(reason="nenhuma proposta aceitável e habilitada"),
                     "Todos os classificados foram desclassificados ou inabilitados.")
        self.active = False
        self.intention = None

    def _p_negotiate(self):
        p = self.prices[self.candidate]
        if self.round == 0:
            self.target = round(self.benchmark if p > self.benchmark else p * (1 - self.negotiation_ask), 2)
        if self.target >= p - 0.005:
            self.intention.step = "aceitabilidade"
            return
        self.round += 1
        content = NegotiationRequest(target_price=self.target, current_price=p, round=self.round)
        rule = "acima da referência: alvo = referência" if p > self.benchmark else f"pede redução de {self.negotiation_ask:.0%}"
        if self.round == 1:
            self._open("negociacao", "negotiation_request", content, f"Negociação (art. 61): {rule}.")
        else:
            self._send("negotiation_request", content, f"Nova rodada ({self.round}) de negociação.")
        self.intention.step = "aguardar_negociacao"

    def _p_skip_negotiation(self):
        self.intention.step = "aceitabilidade"

    def _close_negotiation(self, agreed: bool):
        p = self.prices[self.candidate]
        self._send("close_negotiation", NegotiationClose(outcome="acordo" if agreed else "sem_acordo", price=p),
                   f"Negociação encerrada {'com' if agreed else 'sem'} acordo em {p:.2f}.")
        self.negotiated_before.add(self.candidate)
        self.intention.step = "aceitabilidade"

    def _p_disqualify_above(self):
        self._eliminate("disqualify", f"preço {self.prices[self.candidate]:.2f} acima do valor de referência após negociação")

    def _p_diligence(self):
        p = self.prices[self.candidate]
        self._open("diligencia", "diligence_request", DiligenceRequest(price=p, threshold_price=self.threshold),
                   f"Preço {p:.2f} abaixo do limiar de exequibilidade {self.threshold:.2f}: diligência antes de decidir.")
        self.diligenced.add(self.candidate)
        self.intention.step = "aguardar_diligencia"

    def _p_accept(self):
        c, p = self.candidate, self.prices[self.candidate]
        reason = ("exequibilidade demonstrada em diligência" if self.intention.step == "diligencia_respondida"
                  else "preço aceitável e exequível")
        self._decide("accept_proposal", Decision(bidder=c, price=p, reason=reason), f"{reason}: {p:.2f}.")
        self.intention.step = "habilitar"

    def _p_disqualify_inexequible(self):
        d, p = self.intention.declared_cost, self.prices[self.candidate]
        self._eliminate("disqualify", f"inexequível: custo declarado {d:.2f} > preço {p:.2f}", declared=d)

    def _p_call(self):
        self._open("habilitacao", "habilitation_call", HabilitationCall(price=self.prices[self.candidate]),
                   "Convoca para habilitação.")
        self.intention.step = "aguardar_documentos"

    def _p_habilitate(self):
        c = self.candidate
        self._decide("habilitate", Decision(bidder=c, price=self.prices[c], reason="documentação completa"),
                     "Habilitado: documentação completa.", conversation=True)
        self._done()

    def _p_cure(self):
        c = self.candidate
        self._decide("habilitate", Decision(bidder=c, price=self.prices[c], reason="pendência formal sanada (art. 64)"),
                     "Pendência sanável: saneada por diligência e habilitado.", conversation=True)
        self._done()

    def _p_inhabilitate(self):
        d = self.docs[self.candidate]
        reason = "pendência formal sanável não aceita (rigor formal)" if d.curable else "documentação incompleta"
        self._eliminate("inhabilitate", f"{reason}: {', '.join(d.pending_items) or 'documentos'}", conversation=True)

    def _done(self):
        self.decisions[self.candidate] = ("habilitate", "", None)
        self.active = False
        self.intention = None

    # ---------------------------------------------------------------- corpos: recurso
    def _appeal(self) -> dict:
        return self.appeals[self.intention.target]

    def _ground(self) -> str:
        return self._appeal()["ground"]

    def _appellant(self) -> int:
        return self._appeal()["appellant"]

    def _wrong_disqualification(self) -> bool:
        """Revê a própria decisão: desclassificou por inexequível, mas o custo declarado cobria o preço."""
        act, reason, declared = self.decisions.get(self._appellant(), ("", "", None))
        price = self.prices.get(self._appellant())
        return act == "disqualify" and "inexequível" in reason and declared is not None and price is not None and declared <= price

    def _winner_unchecked_below_threshold(self) -> bool:
        d = self.declared or {}
        w, p = d.get("winner"), d.get("price")
        return w is not None and p is not None and p < self.threshold and w not in self.diligenced

    def _appeal_decision(self, act: str, effect: str, reason: str):
        a = self._appeal()
        content = AppealDecision(appellant=a["appellant"], ground=a["ground"], effect=effect, reason=reason)
        self.port.publish(act, content, self._rationale(act, reason), conversation_id=self.intention.target)
        a["decided"] = True
        self._log("recurso_decidido", appellant=a["appellant"], ground=a["ground"], act=act)
        self.intention = None

    def _p_grant_reinstate(self):
        if self._ground() == "documentacao_sanavel":
            self.cured.add(self._appellant())
        self._appeal_decision("appeal_granted", "reintegrar_recorrente",
                              "Pendência formal sanável: inabilitação revista (art. 64)."
                              if self._ground() == "documentacao_sanavel" else "Desclassificação revista.")

    def _p_grant_disqualify_winner(self):
        self._appeal_decision("appeal_granted", "desclassificar_vencedor",
                              "Preço vencedor abaixo do limiar sem diligência de exequibilidade.")

    def _p_deny(self):
        reason = {
            "documentacao_sanavel": "a pendência não é sanável",
            "desclassificacao_indevida": "a desclassificação seguiu o edital (custo declarado acima do preço, ou preço acima da referência)",
            "inexequibilidade_vencedor": "o preço vencedor está acima do limiar ou teve a exequibilidade demonstrada em diligência",
        }[self._ground()]
        self._appeal_decision("appeal_denied", "nenhum", f"Recurso negado: {reason}.")

    # ---------------------------------------------------------------- respostas e prazos
    def _on_reply(self, e: Event):
        it = self.intention
        if it is None or it.goal != "!julgar" or e.conversation_id != self.conv_id or e.agent_id != self.candidate:
            return self._log("resposta_ignorada", reason="conversa não está aberta", act=e.action, source=e.agent_id)
        if e.tick >= self.deadline:
            return self._log("resposta_ignorada", reason="após o prazo", act=e.action, source=e.agent_id)
        try:
            self.conversations.step(e.conversation_id, e.action, e.agent_id, e.tick)
        except (InvalidTransition, ValueError) as exc:
            return self._log("resposta_ignorada", reason=str(exc), act=e.action, source=e.agent_id)
        c = self.candidate
        self._log("revisao_crencas", reason=f"resposta {e.action}", bidder=c)
        match e.action:
            case "accept_offer":
                self.prices[c] = e.content.price
                self._close_negotiation(agreed=True)
            case "counter_offer":
                self.prices[c] = e.content.price
                if e.content.price <= self.benchmark + 1e-6 and (self.round >= self.rounds or e.content.price <= self.target):
                    self._close_negotiation(agreed=True)
                elif self.round < self.rounds:
                    it.step = "negociar"
                    self._p_negotiate()
                else:
                    self._close_negotiation(agreed=False)
            case "refuse_offer":
                self._close_negotiation(agreed=False)
            case "diligence_response":
                it.declared_cost = e.content.declared_cost
                it.step = "diligencia_respondida"
            case "habilitation_docs":
                self.docs[c] = e.content
                it.step = "documentos_recebidos"

    def _on_timeout(self):
        it = self.intention
        try:
            self.conversations.step(self.conv_id, "timeout", self.candidate, self.tick)
        except (InvalidTransition, ValueError):
            pass
        self._log("reconsideracao", reason="prazo esgotado", stage=it.step, bidder=self.candidate)
        match it.step:
            case "aguardar_negociacao":
                self._close_negotiation(agreed=False)
            case "aguardar_diligencia":
                self._eliminate("disqualify", "diligência sem resposta no prazo")
            case "aguardar_documentos":
                self._eliminate("inhabilitate", "documentação não entregue no prazo", conversation=True)

    # ---------------------------------------------------------------- atos
    def _open(self, proto: str, act: str, content, rationale: str):
        self.counter += 1
        self.conv_id = f"t{self.tender_id}-{proto}-{self.candidate}-{self.counter}"
        self._send(act, content, rationale)

    def _send(self, act: str, content, rationale: str):
        try:
            self.conversations.step(self.conv_id, act, self.candidate, self.tick)
        except (InvalidTransition, ValueError) as exc:
            self._log("ato_fora_do_protocolo", act=act, reason=str(exc))
            return None
        self.deadline = self.tick + self.reply_ticks
        return self.port.publish(act, content, self._rationale(act, rationale), recipient=self.candidate,
                                 conversation_id=self.conv_id)

    def _decide(self, act: str, content, rationale: str, conversation: bool = False):
        return self.port.publish(act, content, self._rationale(act, rationale),
                                 conversation_id=self.conv_id if conversation else None)

    def _eliminate(self, act: str, reason: str, conversation: bool = False, declared: float | None = None):
        c = self.candidate
        self._decide(act, Decision(bidder=c, price=self.prices.get(c), reason=reason), reason, conversation=conversation)
        self.decisions[c] = (act, reason, declared)
        self._log("eliminado", bidder=c, act=act, reason=reason)
        self.conv_id = None
        self.intention = AuctioneerIntention("!julgar", None, self.tick)  # reconsideração: próximo candidato
        self._log("reconsideracao", reason="candidato eliminado; intenção passa ao próximo")

    def _rationale(self, act: str, text: str) -> dict:
        it = self.intention
        c = self.candidate
        return {
            "arquitetura": "BDI", "papel": "auctioneer", "ato": act,
            "desejo": it.goal if it else None, "intencao": it.target if it else None, "plano": it.plan if it else None,
            "crencas_usadas": {"licitante": c, "preco_vigente": self.prices.get(c), "valor_referencia": self.benchmark,
                               "limiar_exequibilidade": self.threshold, "rodada": self.round,
                               "politica": {"sanear": self.cure_defects, "reducao_pedida": self.negotiation_ask}},
            "justificativa": text,
        }

    def _log(self, kind: str, **data):
        self.trace.append({"tick": self.tick, "tender": self.tender_id, "kind": kind, **data})
