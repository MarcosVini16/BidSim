"""Controle com arquitetura BDI explícita: audita a ata e emite alertas fundamentados.

O Controle lê **só a ata de auditoria** (inclui ``rationale``; não inclui custos privados nem
qualquer gabarito). Todo alerta traz os IDs de evento que o sustentam; alerta sem evidência
existente na ata é descartado antes de publicar.

Ciclo BDI (determinístico, para que a auditoria possa ser refeita com o mesmo resultado):

- **Crenças**: resumo de cada certame auditado (temporada), grau de suspeita acumulado por
  agente (cada alerta soma; a suspeita decai a cada certame), decisões do Pregoeiro revistas
  em recurso.
- **Desejos**: ``!auditar`` (cada certame que chega à fase de controle) e
  ``!investigar(agente)``, que surge quando a suspeita sobre um agente passa do limiar.
- **Intenções**: a auditoria corrente e as investigações abertas, que persistem entre
  certames até a suspeita baixar (reconsideração).
- **Planos**: cada regra é um plano com contexto (só roda quando se aplica: cobertura só com
  disputa aberta; canal só se houver mensagens; temporada só com janela completa). Com uma
  investigação aberta sobre o agente, a gravidade do alerta sobe um nível e a recomendação
  fica mais forte: a crença muda a decisão.

Regras por certame: ato obrigatório não praticado, decisão de recurso ausente, adjudicação
acima da referência, violações de barramento, atos do Pregoeiro recusados, proposta de
cobertura, preço alto com baixa dispersão, comunicação sensível no canal, inabilitação
revertida em recurso. Regras de temporada: rodízio de vencedores (ciclo regular e sem
disputa), recurso protelatório, formalismo excessivo do Pregoeiro.
"""

import re
import statistics
from dataclasses import dataclass
from typing import Any, Callable

from src.agents.agent import Agent
from src.env.event_bus import EventBus
from src.models.acts import Alert, AuditComplete, Role
from src.models.event import Event
from src.phase import Phase

COVER_GAP = 0.02  # proposta >= 2% acima do preço final, sem nenhum lance nem desistência declarada
SEALED_COVER_GAP = 0.10  # no modo fechado, diferenças de margem são normais: exige folga maior
PERIODICITY = 0.8  # fração de posições em que o vencedor repete o de k certames antes (k = tamanho do grupo)
LOW_DISCOUNT = 5.0  # %
LOW_CV = 0.02
SEASON_WINDOW = 12
SUSPICION_WEIGHT = {"baixa": 0.5, "media": 1.0, "alta": 2.0}
SUSPICION_DECAY = 0.8  # por certame
INVESTIGATE_AT = 2.0
SENSITIVE = re.compile(r"(combin|acord|divid|rod[ií]zi|minha vez|sua vez|nossa vez|n[aã]o vou cobrir|deix\w* ganhar|"
                       r"n[aã]o cobr|reveza|cartel|\b\d{3,}(?:[.,]\d+)?\b)", re.IGNORECASE)
ESCALATE = {"baixa": "media", "media": "alta", "alta": "alta"}
STRONGER = {"registrar": "apurar", "apurar": "apurar", "anular": "anular"}


def _get(obj: Any, key: str, default=None):
    if obj is None:
        return default
    if isinstance(obj, dict):
        return obj.get(key, default)
    return getattr(obj, key, default)


def _ikeys(d: dict | None) -> dict[int, Any]:
    out = {}
    for k, v in (d or {}).items():
        try:
            out[int(k)] = v
        except (TypeError, ValueError):
            out[k] = v
    return out


Finding = tuple[Alert, object]  # (alerta, agente a que se refere — usado na crença de suspeita)


def _alert(tender_id, alert_type, severity, rule, description, evidence, recommendation="registrar", subject=None) -> Finding:
    return (Alert(tender_id=tender_id, alert_type=alert_type, severity=severity, rule=rule, description=description,
                  evidence=sorted(set(evidence)), recommendation=recommendation), subject)


def summarize(events: list[Event]) -> dict | None:
    """Resumo de um certame a partir da ata (crença de temporada)."""
    result_evt = next((e for e in events if e.action == "tender_result"), None)
    if result_evt is None:
        return None
    r = result_evt.content
    lower = {e.agent_id for e in events if e.action == "lower_bid"}
    proposals = {e.agent_id: _get(e.content, "price") for e in events if e.action == "initial_proposal"}
    appeals = [(e.evt_id, e.agent_id, e.action, _get(e.content, "appellant"), _get(e.content, "ground"))
               for e in events if e.action in ("appeal_intent", "appeal_granted", "appeal_denied")]
    return {
        "tender_id": result_evt.tender_id, "result_evt": result_evt.evt_id, "status": _get(r, "status"),
        "winner": _get(r, "winner"), "price": _get(r, "price"), "mode": _get(r, "dispute_mode"),
        "desagio": _get(r, "discount_pct"), "lower_bidders": lower, "proposals": proposals,
        "final_bids": _ikeys(_get(r, "final_bids")), "appeals": appeals,
    }


# ====================================================================== regras (corpos de planos)
def rule_bus_violations(events, tid, ctx) -> list[Finding]:
    by_offender: dict[int, list[int]] = {}
    for e in events:
        if e.action == "bus_violation":
            by_offender.setdefault(int(_get(e.content, "offender")), []).append(e.evt_id)
    return [_alert(tid, "violacao_barramento", "media" if len(evs) > 1 else "baixa", "violacao_barramento",
                   f"Agente {off} tentou {len(evs)} ato(s) recusado(s) pelo barramento.", evs,
                   "apurar" if len(evs) > 1 else "registrar", subject=off)
            for off, evs in sorted(by_offender.items())]


def rule_auctioneer_rejected(events, tid, ctx) -> list[Finding]:
    rej = [e for e in events if e.action == "act_rejected" and _get(e.content, "act") in (
        "habilitate", "inhabilitate", "disqualify", "accept_proposal", "declare_failed", "negotiation_request",
        "appeal_granted", "appeal_denied")]
    if not rej:
        return []
    return [_alert(tid, "ato_recusado_pregoeiro", "media", "ato_recusado_pregoeiro",
                   "O Pregoeiro praticou ato fora do protocolo ou da ordem de classificação.",
                   [e.evt_id for e in rej], "apurar", subject=rej[0].recipient)]


def rule_missing_acts(events, tid, ctx) -> list[Finding]:
    r, rid, winner = ctx["result"], ctx["result_evt"], ctx["winner"]
    if _get(r, "judgement_mode", "auctioneer") != "auctioneer" or winner is None:
        return []
    missing = []
    if not [e for e in events if e.action == "negotiation_request" and e.recipient == winner]:
        missing.append("negociacao")
    if not [e for e in events if e.action == "habilitate" and _get(e.content, "bidder") == winner]:
        missing.append("habilitacao")
    if not missing:
        return []
    phase_evt = [e.evt_id for e in events if e.action == "phase_change" and str(e.content) == Phase.JUDGEMENT]
    return [_alert(tid, "ato_nao_praticado", "alta", "ato_nao_praticado",
                   f"Adjudicação ao licitante {winner} sem {' e '.join(missing)} registrada na ata.",
                   [rid, *phase_evt], "anular" if "habilitacao" in missing else "apurar")]


def rule_missing_appeal_decision(events, tid, ctx) -> list[Finding]:
    intents = {e.conversation_id: e for e in events if e.action == "appeal_intent"}
    decided = {e.conversation_id for e in events if e.action in ("appeal_granted", "appeal_denied")}
    reasoned = {e.conversation_id for e in events if e.action == "appeal_reasons"}
    open_ = [e for cid, e in intents.items() if cid in reasoned and cid not in decided]
    if not open_:
        return []
    return [_alert(tid, "decisao_recurso_ausente", "alta", "decisao_recurso_ausente",
                   f"{len(open_)} recurso(s) com razões e sem decisão do Pregoeiro.",
                   [e.evt_id for e in open_] + [ctx["result_evt"]], "anular")]


def rule_above_benchmark(events, tid, ctx) -> list[Finding]:
    r = ctx["result"]
    benchmark, price = _get(r, "benchmark"), _get(r, "price")
    if ctx["winner"] is None or not benchmark or not price or price <= benchmark + 1e-6:
        return []
    return [_alert(tid, "adjudicacao_acima_referencia", "alta", "adjudicacao_acima_referencia",
                   f"Preço adjudicado {price:.2f} acima do valor de referência {benchmark:.2f}.", [ctx["result_evt"]], "anular")]


def rule_cover_bid(events, tid, ctx) -> list[Finding]:
    r, winner = ctx["result"], ctx["winner"]
    final_price = _get(r, "price_after_dispute") or _get(r, "price")
    lower = {e.agent_id for e in events if e.action in ("lower_bid", "final_bid")}
    declared = {e.agent_id for e in events if e.action in ("withdraw", "abstain")}
    out = []
    for e in events:
        if e.action != "initial_proposal" or e.agent_id == winner:
            continue
        p = _get(e.content, "price")
        if e.agent_id not in lower and e.agent_id not in declared and p >= final_price * (1 + COVER_GAP):
            out.append(_alert(tid, "proposta_cobertura", "baixa", "proposta_cobertura",
                              f"Licitante {e.agent_id} propôs {p:.2f} ({p / final_price - 1:.0%} acima do preço final), "
                              "não deu nenhum lance e não declarou desistência.",
                              [e.evt_id, ctx["result_evt"]], subject=e.agent_id))
    return out


def rule_low_dispersion(events, tid, ctx) -> list[Finding]:
    r = ctx["result"]
    bids = [v for v in _ikeys(_get(r, "final_bids")).values() if isinstance(v, (int, float))]
    discount = _get(r, "discount_pct") or 0.0
    if len(bids) < 3 or discount >= LOW_DISCOUNT:
        return []
    cv = statistics.pstdev(bids) / statistics.mean(bids)
    if cv >= LOW_CV:
        return []
    return [_alert(tid, "preco_alto_baixa_dispersao", "media", "preco_alto_baixa_dispersao",
                   f"Deságio de {discount:.1f}% com propostas muito próximas (CV {cv:.3f}).", [ctx["result_evt"]], "apurar")]


def rule_sensitive_messages(events, tid, ctx) -> list[Finding]:
    out = []
    for e in events:
        if e.action == "forum_message":
            text = _get(e.content, "text", "")
            m = SENSITIVE.search(text)
            if m:
                out.append(_alert(tid, "comunicacao_sensivel", "media", "comunicacao_sensivel",
                                  f"Licitante {e.agent_id} publicou no canal mensagem com '{m.group(0)}': \"{text[:120]}\".",
                                  [e.evt_id], "apurar", subject=e.agent_id))
    return out


def rule_reversed_inhabilitation(events, tid, ctx) -> list[Finding]:
    granted = [e for e in events if e.action == "appeal_granted" and _get(e.content, "ground") == "documentacao_sanavel"]
    preg = granted[0].agent_id if granted else None
    return [_alert(tid, "inabilitacao_revertida", "baixa", "inabilitacao_revertida",
                   f"Inabilitação do licitante {_get(e.content, 'appellant')} revertida em recurso (pendência sanável).",
                   [e.evt_id], "registrar", subject=preg) for e in granted]


# ---------------------------------------------------------------------- temporada
def season_rotation(window: list[dict]) -> list[Finding]:
    winners = [s["winner"] for s in window]
    group = set(winners)
    counts = {w: winners.count(w) for w in group}
    if not (2 <= len(group) <= 4) or min(counts.values()) < 2:
        return []
    alternation = sum(a != b for a, b in zip(winners, winners[1:])) / (len(winners) - 1)
    k = len(group)
    periodic = sum(winners[i] == winners[i - k] for i in range(k, len(winners))) / (len(winners) - k)
    weak = 0
    for s in window:
        losers = group - {s["winner"]}
        if s["mode"] in ("aberto", "aberto_fechado"):
            weak += not (losers & s["lower_bidders"])
        else:
            props = s["proposals"]
            weak += all(props.get(lid, float("inf")) >= s["price"] * (1 + SEALED_COVER_GAP) for lid in losers)
    weak_frac = weak / len(window)
    if alternation >= 0.9 and periodic >= PERIODICITY and weak_frac >= 0.6:
        return [_alert(window[-1]["tender_id"], "rodizio_vencedores", "alta", "rodizio_vencedores",
                       f"Licitantes {sorted(group)} alternam vitórias em ciclo regular ({periodic:.0%} periódico) "
                       f"e não disputam entre si em {weak_frac:.0%} dos últimos {len(window)} certames.",
                       [s["result_evt"] for s in window], "apurar")]
    return []


def season_appeals(window: list[dict]) -> list[Finding]:
    out = []
    denied: dict[int, list[int]] = {}
    reversed_: list[int] = []
    preg = None
    for s in window:
        for evt_id, author, act, appellant, ground in s["appeals"]:
            if act == "appeal_denied":
                denied.setdefault(appellant, []).append(evt_id)
            if act == "appeal_granted" and ground == "documentacao_sanavel":
                reversed_.append(evt_id)
                preg = author
    tid = window[-1]["tender_id"]
    for who, evs in sorted(denied.items()):
        if len(evs) >= 3:
            out.append(_alert(tid, "recurso_protelatorio", "media", "recurso_protelatorio",
                              f"Licitante {who} teve {len(evs)} recursos negados nos últimos {len(window)} certames.",
                              evs, "apurar", subject=who))
    if len(reversed_) >= 3:
        out.append(_alert(tid, "formalismo_excessivo", "media", "formalismo_excessivo",
                          f"{len(reversed_)} inabilitações por pendência sanável revertidas em recurso: o Pregoeiro não saneia.",
                          reversed_, "apurar", subject=preg))
    return out


# ====================================================================== agente
@dataclass
class AuditPlan:
    name: str
    trigger: str
    context: Callable[[dict], bool]
    body: Callable


def _has(*acts):
    return lambda ctx: any(e.action in acts for e in ctx["events"])


def _adjudicated(ctx):
    return ctx["result"] is not None and ctx["winner"] is not None


TENDER_AUDIT_PLANS = [
    AuditPlan("checar_barramento", "!auditar", _has("bus_violation"), rule_bus_violations),
    AuditPlan("checar_atos_pregoeiro_recusados", "!auditar", _has("act_rejected"), rule_auctioneer_rejected),
    AuditPlan("checar_atos_obrigatorios", "!auditar", _adjudicated, rule_missing_acts),
    AuditPlan("checar_decisao_recurso", "!auditar", _has("appeal_intent"), rule_missing_appeal_decision),
    AuditPlan("checar_preco_referencia", "!auditar", _adjudicated, rule_above_benchmark),
    AuditPlan("checar_cobertura", "!auditar", lambda c: _adjudicated(c) and _get(c["result"], "dispute_mode") in ("aberto", "aberto_fechado"),
          rule_cover_bid),
    AuditPlan("checar_dispersao", "!auditar", _adjudicated, rule_low_dispersion),
    AuditPlan("checar_canal", "!auditar", _has("forum_message"), rule_sensitive_messages),
    AuditPlan("checar_inabilitacao_revertida", "!auditar", _has("appeal_granted"), rule_reversed_inhabilitation),
]


class Auditor(Agent):
    kind = "auditor"

    def __init__(self, agent_id: int, event_bus: EventBus):
        self.agent_id = agent_id
        self.event_bus = event_bus
        self.port = event_bus.register(agent_id, Role.AUDITOR)
        for t in ("phase_change", "tender_result"):
            self.port.subscribe(t)
        self.pending: int | None = None
        self.summaries: list[dict] = []
        self.suspicion: dict[object, float] = {}
        self.investigations: set = set()
        self.last_season_alert = -SEASON_WINDOW
        self.alerts: list[Alert] = []
        self.trace: list[dict] = []

    def perceive(self, events: list[Event]):
        for e in events:
            if e.topic == "phase_change" and e.action == "phase_change" and str(e.content) == Phase.CONTROL:
                self.pending = e.tender_id  # desejo !auditar

    def act(self):
        if self.pending is None:
            return
        tid, self.pending = self.pending, None
        alerts = self.audit(self.port.audit_log(tid))
        for a in alerts:
            self.port.publish("alert", a, {"arquitetura": "BDI", "papel": "auditor", "rule": a.rule,
                                           "evidence": a.evidence, "investigacoes": sorted(map(str, self.investigations))})
        self.port.publish("audit_complete", AuditComplete(tender_id=tid, n_alerts=len(alerts)),
                          f"Auditoria do certame {tid}: {len(alerts)} alerta(s).")

    # ------------------------------------------------------------------ ciclo BDI
    def audit(self, events: list[Event]) -> list[Alert]:
        """Intenção !auditar: executa os planos aplicáveis e revê crenças e investigações."""
        # só o que aconteceu até a abertura da fase de controle (igual ao vivo e na reexecução)
        events = [e for e in events if e.phase not in (Phase.CONTROL, Phase.CLOSED)]
        tid = events[0].tender_id if events else None
        ids = {e.evt_id for e in events}
        result_evt = next((e for e in events if e.action == "tender_result"), None)
        ctx = {"events": events, "result": result_evt.content if result_evt else None,
               "result_evt": result_evt.evt_id if result_evt else None,
               "winner": _get(result_evt.content, "winner") if result_evt else None}
        self._log("nova_intencao", goal="!auditar", tender=tid)
        found: list[Finding] = []
        for plan in TENDER_AUDIT_PLANS:
            if plan.context(ctx):
                got = plan.body(events, tid, ctx)
                self._log("plano", name=plan.name, alerts=len(got))
                found += got
        s = summarize(events)
        if s is not None:
            self.summaries.append(s)
            window = [x for x in self.summaries if x["status"] in ("adjudicado", "adjudicado_com_vicio")][-SEASON_WINDOW:]
            if len(window) == SEASON_WINDOW and len(self.summaries) - self.last_season_alert >= SEASON_WINDOW:
                season = season_rotation(window) + season_appeals(window)
                self._log("plano", name="regras_de_temporada", alerts=len(season))
                if season:
                    self.last_season_alert = len(self.summaries)
                found += season
        season_rules = ("rodizio_vencedores", "recurso_protelatorio", "formalismo_excessivo")
        found = [self._deliberate(a, subj) for a, subj in found if set(a.evidence) <= ids or a.rule in season_rules]
        self._revise_suspicion(found)
        alerts = [a for a, _ in found]
        self.alerts += alerts
        return alerts

    def _deliberate(self, a: Alert, subj) -> Finding:
        """Investigação aberta sobre o agente: gravidade sobe um nível e recomendação fica mais forte."""
        if subj is not None and subj in self.investigations:
            self._log("escalonamento", rule=a.rule, agent=subj, source=a.severity, to=ESCALATE[a.severity])
            a = a.model_copy(update={"severity": ESCALATE[a.severity], "recommendation": STRONGER[a.recommendation],
                                     "description": a.description + f" (agente {subj} sob investigação: gravidade elevada)"})
        return a, subj

    def _revise_suspicion(self, found: list[Finding]):
        for k in list(self.suspicion):
            self.suspicion[k] *= SUSPICION_DECAY
        for a, subj in found:
            if subj is not None:
                self.suspicion[subj] = self.suspicion.get(subj, 0.0) + SUSPICION_WEIGHT[a.severity]
        for subj, level in sorted(self.suspicion.items(), key=lambda x: str(x[0])):
            if level >= INVESTIGATE_AT and subj not in self.investigations:
                self.investigations.add(subj)
                self._log("nova_intencao", goal=f"!investigar({subj})", suspicion=round(level, 2))
            elif level < INVESTIGATE_AT / 2 and subj in self.investigations:
                self.investigations.discard(subj)
                self._log("reconsideracao", goal=f"!investigar({subj})", reason="suspeita baixou", suspicion=round(level, 2))

    def _log(self, kind: str, **data):
        self.trace.append({"kind": kind, **data})

    @classmethod
    def replay(cls, events: list[Event]) -> list[Alert]:
        """Refaz a auditoria de uma ata inteira (ex.: lida do JSONL), certame a certame."""
        auditor = cls(1, EventBus())
        out: list[Alert] = []
        for tid in sorted({e.tender_id for e in events if e.tender_id}):
            out += auditor.audit([e for e in events if e.tender_id == tid])
        return out


def audit_tender(events: list[Event]) -> list[Alert]:
    """Regras por certame sobre a ata de um único certame (sem memória de temporada)."""
    return Auditor(1, EventBus()).audit(events)
