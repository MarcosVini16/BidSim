"""Pregoeiro: conduz o julgamento e a habilitação (agente de contratação no pregão).

Ele **não** escolhe o vencedor nem muda a fase: quem classifica é a regra de preço do
ambiente, e quem muda de fase é o ambiente. As decisões próprias do Pregoeiro são:

1. **Negociação** com o colocado em análise (art. 61): pede o valor de referência como alvo
   se o preço estiver acima dele; senão pede uma redução de ``negotiation_ask``. Até
   ``negotiation_rounds`` rodadas. Sem acordo e acima da referência → desclassifica.
2. **Exequibilidade**: abaixo do limiar (fração do valor de referência) abre **diligência**
   antes de desclassificar (presunção relativa); desclassifica se o custo declarado não
   cobre o preço ou se não houver resposta.
3. **Habilitação**: convoca, recebe os documentos e habilita ou inabilita.
4. Eliminado um licitante, convoca o próximo da classificação; sem ninguém, declara o
   certame fracassado.

Cada conversa segue o protocolo de ``protocols.yaml`` (``ConversationTracker``); respostas
fora do protocolo ou depois do prazo são ignoradas e registradas no ``trace``.
"""

from src.agents.agent import Agent
from src.env.event_bus import EventBus
from src.models.acts import (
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

PREGOEIRO_TOPICS = ["tender_notice", "phase_change", "ranking", "judgement", "act_rejected", "tender_result"]


class Pregoeiro(Agent):
    kind = "pregoeiro"

    def __init__(self, agent_id: int, event_bus: EventBus, negotiation_ask: float = 0.02, always_negotiate: bool = True):
        self.agent_id = agent_id
        self.event_bus = event_bus
        self.port = event_bus.register(agent_id, Role.PREGOEIRO)
        self.negotiation_ask = negotiation_ask
        self.always_negotiate = always_negotiate
        for t in PREGOEIRO_TOPICS:
            self.port.subscribe(t)
        self.trace: list[dict] = []
        self.tick = 0
        self._reset()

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
        self.candidate: int | None = None
        self.stage: str | None = None  # negociar | aguardar_negociacao | exequibilidade | aguardar_diligencia | habilitar | aguardar_documentos
        self.conv_id: str | None = None
        self.deadline = 0
        self.round = 0
        self.target = 0.0
        self.inbox: list[Event] = []
        self.conversations = ConversationTracker()
        self.counter = 0

    # ------------------------------------------------------------------ percepção
    def perceive(self, events: list[Event]):
        for e in events:
            self.tick = max(self.tick, e.tick)
            match e.topic:
                case "tender_notice":
                    self._reset()
                    self.tender_id = e.tender_id
                case "phase_change":
                    self.phase = Phase(e.content)
                    if self.phase != Phase.JUDGEMENT:
                        self.active = False
                case "ranking":
                    c = e.content
                    self.tender_id = c["tender_id"]
                    self.queue = [a for a, _ in c["ranking"]]
                    self.prices = {a: p for a, p in c["ranking"]}
                    self.benchmark = c["benchmark_price"]
                    self.threshold = c["threshold_price"]
                    self.rounds = c["negotiation_rounds"]
                    self.reply_ticks = c["reply_ticks"]
                    self.active = True
                    self._log("classificacao_recebida", ranking=c["ranking"])
                case "judgement" if e.recipient == self.agent_id:
                    self.inbox.append(e)
                case "act_rejected" if e.recipient == self.agent_id:
                    self._log("ato_recusado_pelo_ambiente", motivo=e.content.get("reason"), ato=e.content.get("act"))
                case _:
                    pass

    # ------------------------------------------------------------------ ciclo
    def act(self):
        if not self.active:
            return
        replies, self.inbox = self.inbox, []
        for r in replies:
            self._on_reply(r)
        if self.stage and self.stage.startswith("aguardar") and self.tick >= self.deadline:
            self._on_timeout()
        # avança enquanto não estiver aguardando resposta
        for _ in range(10):
            if not self.active or (self.stage and self.stage.startswith("aguardar")):
                break
            self._step()

    def _step(self):
        if self.candidate is None:
            if not self.queue:
                self._decide("declare_failed", FailedDeclaration(reason="nenhuma proposta aceitável e habilitada"),
                             "Todos os classificados foram desclassificados ou inabilitados.")
                self.active = False
                return
            self.candidate = self.queue.pop(0)
            self.round = 0
            self.stage = "negociar"
            self._log("candidato", licitante=self.candidate, preco=self.prices[self.candidate])
        c, price = self.candidate, self.prices[self.candidate]
        match self.stage:
            case "negociar":
                if price > self.benchmark or self.always_negotiate:
                    self._request_negotiation()
                else:
                    self.stage = "exequibilidade"
            case "exequibilidade":
                if price > self.benchmark + 1e-6:
                    self._eliminate("disqualify", f"preço {price:.2f} acima do valor de referência após negociação")
                elif price < self.threshold:
                    self._open("diligencia", "diligence_request", DiligenceRequest(price=price, threshold_price=self.threshold),
                               f"Preço {price:.2f} abaixo do limiar de exequibilidade {self.threshold:.2f}: diligência antes de decidir.")
                    self.stage = "aguardar_diligencia"
                else:
                    self._decide("accept_proposal", Decision(bidder=c, price=price, reason="preço aceitável e exequível"),
                                 f"{price:.2f} ≤ referência e ≥ limiar {self.threshold:.2f}.")
                    self.stage = "habilitar"
            case "habilitar":
                self._open("habilitacao", "habilitation_call", HabilitationCall(price=price),
                           "Convoca para habilitação.")
                self.stage = "aguardar_documentos"

    # ------------------------------------------------------------------ negociação
    def _request_negotiation(self):
        c, price = self.candidate, self.prices[self.candidate]
        if self.round == 0:
            self.target = round(self.benchmark if price > self.benchmark else price * (1 - self.negotiation_ask), 2)
        if self.target >= price - 0.005:
            self.stage = "exequibilidade"
            return
        self.round += 1
        content = NegotiationRequest(target_price=self.target, current_price=price, round=self.round)
        rule = "acima da referência: alvo = referência" if price > self.benchmark else f"pede redução de {self.negotiation_ask:.0%}"
        if self.round == 1:
            self._open("negociacao", "negotiation_request", content, f"Negociação (art. 61): {rule}.")
        else:
            self._send("negotiation_request", content, f"Nova rodada ({self.round}) de negociação.")
        self.stage = "aguardar_negociacao"

    def _close_negotiation(self, agreed: bool):
        price = self.prices[self.candidate]
        self._send("close_negotiation", NegotiationClose(outcome="acordo" if agreed else "sem_acordo", price=price),
                   f"Negociação encerrada {'com' if agreed else 'sem'} acordo em {price:.2f}.")
        self.stage = "exequibilidade"

    # ------------------------------------------------------------------ respostas
    def _on_reply(self, e: Event):
        if e.conversation_id != self.conv_id or e.agent_id != self.candidate:
            return self._log("resposta_ignorada", motivo="conversa não está aberta", ato=e.action, de=e.agent_id)
        if e.tick >= self.deadline:
            return self._log("resposta_ignorada", motivo="após o prazo", ato=e.action, de=e.agent_id)
        try:
            self.conversations.step(e.conversation_id, e.action, e.agent_id, e.tick)
        except (InvalidTransition, ValueError) as exc:
            return self._log("resposta_ignorada", motivo=str(exc), ato=e.action, de=e.agent_id)
        c = self.candidate
        match e.action:
            case "accept_offer":
                self.prices[c] = e.content.price
                self._close_negotiation(agreed=True)
            case "counter_offer":
                self.prices[c] = e.content.price
                if e.content.price <= self.benchmark + 1e-6 and (self.round >= self.rounds or e.content.price <= self.target):
                    self._close_negotiation(agreed=True)
                elif self.round < self.rounds:
                    self.stage = "negociar_rodada"
                    self._request_negotiation_round()
                else:
                    self._close_negotiation(agreed=False)
            case "refuse_offer":
                self._close_negotiation(agreed=False)
            case "diligence_response":
                declared, price = e.content.declared_cost, self.prices[c]
                if declared <= price + 1e-6:
                    self._decide("accept_proposal", Decision(bidder=c, price=price, reason="exequibilidade demonstrada em diligência"),
                                 f"Custo declarado {declared:.2f} ≤ preço {price:.2f}.")
                    self.stage = "habilitar"
                else:
                    self._eliminate("disqualify", f"inexequível: custo declarado {declared:.2f} > preço {price:.2f}")
            case "habilitation_docs":
                if e.content.complete:
                    self._decide("habilitate", Decision(bidder=c, price=self.prices[c], reason="documentação completa"),
                                 "Habilitado: documentação completa.", conversation=True)
                    self.active = False
                    self.stage = "concluido"
                else:
                    self._eliminate("inhabilitate", "documentação incompleta", conversation=True)

    def _request_negotiation_round(self):
        self._request_negotiation()

    def _on_timeout(self):
        try:
            self.conversations.step(self.conv_id, "timeout", self.candidate, self.tick)
        except (InvalidTransition, ValueError):
            pass
        self._log("prazo_esgotado", etapa=self.stage, licitante=self.candidate)
        match self.stage:
            case "aguardar_negociacao":
                self._close_negotiation(agreed=False)
            case "aguardar_diligencia":
                self._eliminate("disqualify", "diligência sem resposta no prazo")
            case "aguardar_documentos":
                self._eliminate("inhabilitate", "documentação não entregue no prazo", conversation=True)

    # ------------------------------------------------------------------ atos
    def _open(self, proto: str, act: str, content, rationale: str):
        self.counter += 1
        self.conv_id = f"t{self.tender_id}-{proto}-{self.candidate}-{self.counter}"
        self._send(act, content, rationale)

    def _send(self, act: str, content, rationale: str):
        try:
            self.conversations.step(self.conv_id, act, self.candidate, self.tick)
        except (InvalidTransition, ValueError) as exc:
            self._log("ato_fora_do_protocolo", ato=act, motivo=str(exc))
            return None
        self.deadline = self.tick + self.reply_ticks
        return self.port.publish(act, content, self._rationale(act, rationale), recipient=self.candidate,
                                 conversation_id=self.conv_id)

    def _decide(self, act: str, content, rationale: str, conversation: bool = False):
        return self.port.publish(act, content, self._rationale(act, rationale),
                                 conversation_id=self.conv_id if conversation else None)

    def _eliminate(self, act: str, reason: str, conversation: bool = False):
        c = self.candidate
        self._decide(act, Decision(bidder=c, price=self.prices.get(c), reason=reason), reason, conversation=conversation)
        self._log("eliminado", licitante=c, ato=act, motivo=reason)
        self.candidate, self.stage, self.conv_id = None, None, None

    def _rationale(self, act: str, text: str) -> dict:
        return {"papel": "pregoeiro", "ato": act, "licitante": self.candidate,
                "preco_vigente": self.prices.get(self.candidate), "valor_referencia": self.benchmark,
                "limiar_exequibilidade": self.threshold, "justificativa": text}

    def _log(self, kind: str, **data):
        self.trace.append({"tick": self.tick, "tender": self.tender_id, "tipo": kind, **data})
