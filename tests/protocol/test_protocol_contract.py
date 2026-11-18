"""Contrato dos protocolos: caminho nominal aceito, transição fora de ordem rejeitada (CP3)."""

import pytest

from src.models.acts import ACTS
from src.protocol import (
    ConversationTracker,
    InvalidTransition,
    load_protocols,
    protocol,
)
from tests.invariants import phase_path_is_valid

CLOCK_EVENTS = {"published", "no_proposals", "proposals_closed_open", "proposals_closed_sealed", "dispute_closed",
                "adjudicated", "failed", "judgement_timeout", "rule_judgement", "audit_complete", "audit_timeout", "timeout",
                "open_stage_closed", "final_round_closed", "result_declared", "no_appeal", "appeals_decided",
                "appeal_timeout"}

NOMINAL = {
    "certame": ["published", "proposals_closed_open", "dispute_closed", "adjudicated", "audit_complete"],
    "negociacao": ["negotiation_request", "counter_offer", "negotiation_request", "accept_offer", "close_negotiation"],
    "diligencia": ["diligence_request", "diligence_response"],
    "habilitacao": ["habilitation_call", "habilitation_docs", "habilitate"],
    "recurso": ["appeal_intent", "appeal_reasons", "counter_reasons", "appeal_denied"],
}

OUT_OF_ORDER = {
    "certame": ["published", "adjudicated"],  # não se adjudica na fase de propostas
    "negociacao": ["accept_offer"],  # aceite sem pedido
    "diligencia": ["diligence_response"],  # resposta sem pedido
    "habilitacao": ["habilitation_call", "habilitate"],  # habilitar sem documentos
    "recurso": ["appeal_intent", "appeal_granted"],  # decidir sem razões
}


@pytest.mark.parametrize("name", sorted(NOMINAL))
def test_nominal_path_reaches_terminal_state(name):
    spec = protocol(name)
    assert spec.is_terminal(spec.run(NOMINAL[name]))


@pytest.mark.parametrize("name", sorted(OUT_OF_ORDER))
def test_out_of_order_event_is_rejected(name):
    with pytest.raises(InvalidTransition):
        protocol(name).run(OUT_OF_ORDER[name])


def test_every_protocol_event_is_a_catalog_act_or_clock_event():
    for spec in load_protocols().values():
        for (_, event) in spec.transitions:
            assert event in ACTS or event in CLOCK_EVENTS, (spec.name, event)


def test_every_judgement_act_belongs_to_some_conversation_protocol():
    used = {ev for spec in load_protocols().values() for (_, ev) in spec.transitions}
    for name, spec in ACTS.items():
        if spec.topic in ("judgement", "appeal"):
            assert name in used, name


def test_every_state_is_reachable_and_terminals_have_no_dead_ends():
    for spec in load_protocols().values():
        reachable, frontier = {spec.initial}, [spec.initial]
        while frontier:
            s = frontier.pop()
            for (src, _), dst in spec.transitions.items():
                if src == s and dst not in reachable:
                    reachable.add(dst)
                    frontier.append(dst)
        assert spec.states == reachable, spec.name
        for s in spec.states - spec.terminal:  # todo estado não terminal tem saída
            assert any(src == s for (src, _) in spec.transitions), (spec.name, s)


def test_tracker_rejects_act_on_someone_elses_conversation():
    t = ConversationTracker()
    t.step("c1", "negotiation_request", bidder=1, tick=1)
    with pytest.raises(ValueError):
        t.step("c1", "accept_offer", bidder=2, tick=2)


def test_tracker_rejects_reply_without_open_conversation():
    with pytest.raises(InvalidTransition):
        ConversationTracker().step("c9", "counter_offer", bidder=1, tick=1)


def test_phase_path_checker():
    assert phase_path_is_valid(["proposal", "dispute", "judgement", "control", "closed"])
    assert phase_path_is_valid(["proposal", "judgement", "control", "closed"])  # fechado
    assert not phase_path_is_valid(["proposal", "control", "closed"])
