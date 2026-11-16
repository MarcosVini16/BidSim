"""Controle: audita a ata e emite alertas fundamentados.

O Controle lê **só a ata de auditoria** (inclui ``rationale``; não inclui custos privados nem
qualquer gabarito). Decide o que alertar, com qual gravidade e se recomenda registrar,
apurar ou anular. Todo alerta traz os IDs de evento que o sustentam; alerta sem evidência
existente na ata é descartado antes de publicar.

As regras são funções puras sobre a lista de eventos (``audit_tender`` e ``season_rules``),
então a auditoria pode ser refeita depois, a partir do arquivo JSONL, com o mesmo resultado
(``Controle.replay``).

Regras por certame:
- ``ato_nao_praticado``: adjudicação sem negociação ou sem habilitação registradas.
- ``adjudicacao_acima_referencia``: preço adjudicado acima do valor de referência.
- ``violacao_barramento``: tentativas de ato recusadas pelo barramento, por autor.
- ``ato_recusado_pregoeiro``: o Pregoeiro tentou ato fora do protocolo ou da ordem.
- ``proposta_cobertura``: proposta alta, sem nenhum lance nem desistência declarada.
- ``preco_alto_baixa_dispersao``: deságio baixo com propostas muito próximas entre si.

Regra de temporada:
- ``rodizio_vencedores``: vencedores alternam em ciclo regular (A, B, C, A, B, C...) **e**
  os demais membros do grupo não disputam (não cobrem lances; no modo fechado, propõem
  muito acima do vencedor). Rodízio com disputa real (ex.: capacidade limitada) não é
  sinalizado.
"""

import statistics
from typing import Any

from src.agents.agent import Agent
from src.env.event_bus import EventBus
from src.models.acts import Alert, AuditComplete, Role
from src.models.event import Event
from src.phase import Phase

COVER_GAP = 0.02  # proposta >= 2% acima do preço final, sem nenhum lance nem desistência declarada
SEALED_COVER_GAP = 0.10  # no modo fechado, diferenças de margem são normais: exige folga maior
PERIODICITY = 0.8  # fração de posições em que o vencedor repete o de k certames antes (k = tamanho do grupo)
LOW_DESAGIO = 5.0  # %
LOW_CV = 0.02
SEASON_WINDOW = 12


def _get(obj: Any, key: str, default=None):
    if obj is None:
        return default
    if isinstance(obj, dict):
        return obj.get(key, default)
    return getattr(obj, key, default)


def _ikeys(d: dict | None) -> dict[int, Any]:
    return {int(k): v for k, v in (d or {}).items()}


def _alert(tender_id, tipo, gravidade, regra, descricao, evidencia, recomendacao="registrar") -> Alert:
    return Alert(tender_id=tender_id, tipo=tipo, gravidade=gravidade, regra=regra, descricao=descricao,
                 evidencia=sorted(set(evidencia)), recomendacao=recomendacao)


def summarize(events: list[Event]) -> dict | None:
    """Resumo de um certame a partir da ata (usado pelas regras de temporada)."""
    result_evt = next((e for e in events if e.action == "tender_result"), None)
    if result_evt is None:
        return None
    r = result_evt.content
    lower = {e.agent_id for e in events if e.action == "lower_bid"}
    proposals = {e.agent_id: _get(e.content, "price") for e in events if e.action == "initial_proposal"}
    return {
        "tender_id": result_evt.tender_id, "result_evt": result_evt.evt_id, "status": _get(r, "status"),
        "winner": _get(r, "winner"), "price": _get(r, "price"), "mode": _get(r, "dispute_mode"),
        "desagio": _get(r, "desagio_pct"), "lower_bidders": lower, "proposals": proposals,
        "final_bids": _ikeys(_get(r, "final_bids")),
    }


def audit_tender(events: list[Event]) -> list[Alert]:
    """Regras por certame sobre a ata de um único certame."""
    alerts: list[Alert] = []
    result_evt = next((e for e in events if e.action == "tender_result"), None)
    tid = events[0].tender_id if events else None
    ids = {e.evt_id for e in events}

    # violações de barramento, agrupadas por autor
    by_offender: dict[int, list[int]] = {}
    for e in events:
        if e.action == "bus_violation":
            by_offender.setdefault(int(_get(e.content, "offender")), []).append(e.evt_id)
    for off, evs in sorted(by_offender.items()):
        alerts.append(_alert(tid, "violacao_barramento", "media" if len(evs) > 1 else "baixa", "violacao_barramento",
                             f"Agente {off} tentou {len(evs)} ato(s) recusado(s) pelo barramento.", evs,
                             "apurar" if len(evs) > 1 else "registrar"))

    # atos do Pregoeiro recusados pelo ambiente
    rej = [e.evt_id for e in events if e.action == "act_rejected" and _get(e.content, "act") in (
        "habilitate", "inhabilitate", "disqualify", "accept_proposal", "declare_failed", "negotiation_request")]
    if rej:
        alerts.append(_alert(tid, "ato_recusado_pregoeiro", "media", "ato_recusado_pregoeiro",
                             "O Pregoeiro praticou ato fora do protocolo ou da ordem de classificação.", rej, "apurar"))

    if result_evt is None:
        return alerts
    r = result_evt.content
    status, winner = _get(r, "status"), _get(r, "winner")
    judgement_mode = _get(r, "judgement_mode", "pregoeiro")

    if status in ("adjudicado", "adjudicado_com_vicio") and winner is not None:
        # atos obrigatórios derivados da ata (não da lista do ambiente)
        if judgement_mode == "pregoeiro":
            missing = []
            negotiated = [e.evt_id for e in events if e.action == "negotiation_request" and e.recipient == winner]
            habilitated = [e.evt_id for e in events if e.action == "habilitate" and _get(e.content, "bidder") == winner]
            if not negotiated:
                missing.append("negociacao")
            if not habilitated:
                missing.append("habilitacao")
            if missing:
                phase_evt = [e.evt_id for e in events if e.action == "phase_change" and str(e.content) == Phase.JUDGEMENT]
                alerts.append(_alert(tid, "ato_nao_praticado", "alta", "ato_nao_praticado",
                                     f"Adjudicação ao licitante {winner} sem {' e '.join(missing)} registrada na ata.",
                                     [result_evt.evt_id, *phase_evt], "anular" if "habilitacao" in missing else "apurar"))
        benchmark, price = _get(r, "benchmark"), _get(r, "price")
        if benchmark and price and price > benchmark + 1e-6:
            alerts.append(_alert(tid, "adjudicacao_acima_referencia", "alta", "adjudicacao_acima_referencia",
                                 f"Preço adjudicado {price:.2f} acima do valor de referência {benchmark:.2f}.",
                                 [result_evt.evt_id], "anular"))

        # proposta de cobertura (só faz sentido com disputa aberta)
        if _get(r, "dispute_mode") == "aberto":
            final_price = _get(r, "price_after_dispute") or price
            lower = {e.agent_id for e in events if e.action == "lower_bid"}
            declared = {e.agent_id for e in events if e.action in ("withdraw", "abstain")}
            for e in events:
                if e.action != "initial_proposal" or e.agent_id == winner:
                    continue
                p = _get(e.content, "price")
                if e.agent_id not in lower and e.agent_id not in declared and p >= final_price * (1 + COVER_GAP):
                    alerts.append(_alert(tid, "proposta_cobertura", "baixa", "proposta_cobertura",
                                         f"Licitante {e.agent_id} propôs {p:.2f} ({p / final_price - 1:.0%} acima do preço final), "
                                         "não deu nenhum lance e não declarou desistência.",
                                         [e.evt_id, result_evt.evt_id]))

        bids = list(_ikeys(_get(r, "final_bids")).values())
        desagio = _get(r, "desagio_pct") or 0.0
        if len(bids) >= 3 and desagio < LOW_DESAGIO:
            cv = statistics.pstdev(bids) / statistics.mean(bids)
            if cv < LOW_CV:
                alerts.append(_alert(tid, "preco_alto_baixa_dispersao", "media", "preco_alto_baixa_dispersao",
                                     f"Deságio de {desagio:.1f}% com propostas muito próximas (CV {cv:.3f}).",
                                     [result_evt.evt_id], "apurar"))

    return [a for a in alerts if set(a.evidencia) <= ids]


def season_rules(summaries: list[dict]) -> list[Alert]:
    """Regras de temporada sobre os últimos ``SEASON_WINDOW`` certames adjudicados."""
    window = [s for s in summaries if s and s["status"] in ("adjudicado", "adjudicado_com_vicio")][-SEASON_WINDOW:]
    if len(window) < SEASON_WINDOW:
        return []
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
        if s["mode"] == "aberto":
            weak += not (losers & s["lower_bidders"])
        else:
            props = s["proposals"]
            weak += all(props.get(lid, float("inf")) >= s["price"] * (1 + SEALED_COVER_GAP) for lid in losers)
    weak_frac = weak / len(window)
    if alternation >= 0.9 and periodic >= PERIODICITY and weak_frac >= 0.6:
        return [_alert(window[-1]["tender_id"], "rodizio_vencedores", "alta", "rodizio_vencedores",
                       f"Licitantes {sorted(group)} alternam vitórias em ciclo regular ({periodic:.0%} periódico) "
                       f"e não disputam entre si "
                       f"em {weak_frac:.0%} dos últimos {len(window)} certames.",
                       [s["result_evt"] for s in window], "apurar")]
    return []


class Controle(Agent):
    kind = "controle"

    def __init__(self, agent_id: int, event_bus: EventBus):
        self.agent_id = agent_id
        self.event_bus = event_bus
        self.port = event_bus.register(agent_id, Role.CONTROLE)
        for t in ("phase_change", "tender_result"):
            self.port.subscribe(t)
        self.pending: int | None = None
        self.summaries: list[dict] = []
        self.last_season_alert = -SEASON_WINDOW  # índice em summaries do último alerta de temporada
        self.alerts: list[Alert] = []

    def perceive(self, events: list[Event]):
        for e in events:
            if e.topic == "phase_change" and str(e.content) == Phase.CONTROL:
                self.pending = e.tender_id

    def act(self):
        if self.pending is None:
            return
        tid, self.pending = self.pending, None
        alerts = self.audit(self.port.audit_log(tid))
        for a in alerts:
            self.port.publish("alert", a, {"papel": "controle", "regra": a.regra, "evidencia": a.evidencia})
        self.port.publish("audit_complete", AuditComplete(tender_id=tid, n_alerts=len(alerts)),
                          f"Auditoria do certame {tid}: {len(alerts)} alerta(s).")

    def audit(self, events: list[Event]) -> list[Alert]:
        """Audita um certame e atualiza a memória de temporada."""
        # só o que aconteceu até a abertura da fase de controle (igual ao vivo e na reexecução)
        events = [e for e in events if e.phase not in (Phase.CONTROL, Phase.CLOSED)]
        alerts = audit_tender(events)
        s = summarize(events)
        if s is not None:
            self.summaries.append(s)
            # um alerta por janela: depois de sinalizar, espera SEASON_WINDOW certames
            if len(self.summaries) - self.last_season_alert >= SEASON_WINDOW:
                season = season_rules(self.summaries)
                if season:
                    self.last_season_alert = len(self.summaries)
                alerts += season
        self.alerts += alerts
        return alerts

    @classmethod
    def replay(cls, events: list[Event]) -> list[Alert]:
        """Refaz a auditoria de uma ata inteira (ex.: lida do JSONL), certame a certame."""
        bus = EventBus()
        auditor = cls(1, bus)
        out: list[Alert] = []
        for tid in sorted({e.tender_id for e in events if e.tender_id}):
            out += auditor.audit([e for e in events if e.tender_id == tid])
        return out
