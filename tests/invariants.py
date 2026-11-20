"""Invariantes verificados ao fim de cada certame/temporada (cenários e2e e de falha)."""

from src.models.acts import ACTS, AUDIT_ROLES
from src.phase import Phase
from src.protocol import OPENING_ACTS, InvalidTransition, protocol

VALID_STATUS = {"adjudicado", "adjudicado_com_vicio", "fracassado", "deserto"}


def phase_path_is_valid(phases: list[str]) -> bool:
    """Cada par consecutivo de fases tem uma transição no protocolo ``certame``."""
    spec = protocol("certame")
    state = spec.initial
    for nxt in phases:
        if not any(src == state and dst == nxt for (src, _), dst in spec.transitions.items()):
            return False
        state = nxt
    return True


def replay_conversations(events, reply_ticks: int) -> dict[str, str]:
    """Reaplica todos os atos de julgamento por conversa; aplica timeouts como o ambiente."""
    states: dict[str, tuple[str, str, int]] = {}  # conv -> (protocolo, estado, último tick)
    for e in events:
        if e.topic not in ("judgement", "appeal") and e.action not in ("habilitate", "inhabilitate"):
            continue
        cid = e.conversation_id
        if not cid:
            continue
        if cid not in states:
            proto = OPENING_ACTS[e.action]
            states[cid] = (proto, protocol(proto).initial, e.tick)
        proto, state, last = states[cid]
        spec = protocol(proto)
        if not spec.allows(state, e.action) and spec.allows(state, "timeout") and e.tick >= last + reply_ticks:
            state = spec.next_state(state, "timeout")
        if e.action == "inhabilitate" and state == "inhabilitated":
            continue
        state = spec.next_state(state, e.action)  # levanta InvalidTransition se violar o contrato
        states[cid] = (proto, state, e.tick)
    return {cid: s for cid, (_, s, _) in states.items()}


def check_season(runner) -> None:
    bus = runner.event_bus
    history = bus.history
    benchmark = runner.config.benchmark_price
    # sigilo: só papéis de auditoria assinam propostas e incidentes
    for topic in ("proposal", "incident"):
        for aid, level in bus.subscribers.get(topic, []):
            assert bus.role_of(aid) in AUDIT_ROLES and level == "audit", (topic, aid)
    # todo ato está no catálogo e foi enviado por papel autorizado
    for e in history:
        spec = ACTS[e.action]
        assert bus.role_of(e.agent_id) in spec.senders, e
        if spec.private:
            assert e.recipient is not None
    for r in runner.results:
        tid = r["tender_id"]
        assert r["status"] in VALID_STATUS
        evs = [e for e in history if e.tender_id == tid]
        phases = [str(e.content) for e in evs if e.action == "phase_change"]
        assert phase_path_is_valid(phases), phases
        assert phases[-1] == Phase.CLOSED
        # integridade: todo valor do placar final foi efetivamente publicado pelo próprio licitante
        published = {}
        for e in evs:
            if e.topic == "proposal":
                published.setdefault(e.agent_id, set()).add(e.content.price)
        for a, price in r["final_bids"].items():
            assert price in published.get(a, set()), f"certame {tid}: lance {price} de {a} não consta da ata"
        if r["status"] in ("adjudicado", "adjudicado_com_vicio"):
            assert r["price"] <= benchmark + 1e-6, "adjudicado acima do valor de referência"
            assert r["winner"] in r["participants"]
            if r["status"] == "adjudicado" and r["judgement_mode"] == "auctioneer":
                assert any(e.action == "habilitate" and e.content.bidder == r["winner"] for e in evs)
        try:
            replay_conversations(evs, runner.config.reply_ticks)
        except InvalidTransition as exc:  # pragma: no cover - mensagem de falha
            raise AssertionError(f"certame {tid}: conversa fora do protocolo: {exc}") from exc
        ids = {e.evt_id for e in evs}
        all_ids = {e.evt_id for e in history}
        for a in r.get("alerts", []):
            season = ("rodizio_vencedores", "recurso_protelatorio", "formalismo_excessivo")
            scope = all_ids if a["alert_type"] in season else ids  # regras de temporada citam vários certames
            assert a["evidence"] and set(a["evidence"]) <= scope, a
