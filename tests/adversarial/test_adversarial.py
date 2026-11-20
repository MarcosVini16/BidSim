"""Tentativas de violar regras, permissões e protocolo. Nada aqui pode levantar exceção no ambiente."""

import math

import pytest

from src.env.event_bus import EventBus
from src.models.acts import Bid, Decision, NegotiationRequest, Offer, Role
from src.models.event import Event
from src.phase import Phase
from tests.helpers import Env

INVALID_PRICES = [float("nan"), float("inf"), float("-inf"), 0, -5, "900", "abc", True, None, [900], {}, 1e309]


def violations(bus):
    return [e for e in bus.history if e.action == "bus_violation"]


# ------------------------------------------------------------------ barramento
def test_bidder_cannot_read_sealed_proposals_ranking_or_incidents():
    bus = EventBus()
    spy = bus.register(66, Role.BIDDER)
    for topic, level in [("proposal", "public"), ("proposal", "audit"), ("ranking", "public"), ("incident", "public"),
                         ("judgement", "audit")]:
        assert spy.subscribe(topic, level) is False
    assert len(violations(bus)) == 5
    assert spy.audit_log() == []  # sem acesso à ata de auditoria


def test_no_bidder_ever_receives_a_sealed_proposal():
    env = Env(bidders=(1, 2, 3))
    env.bid(1, 900)
    env.bid(2, 950)
    for b in (1, 2, 3):
        assert all(e.topic != "proposal" for e in env.ports[b].drain())


@pytest.mark.parametrize("act,content,kw", [
    ("phase_change", "closed", {}),
    ("leaderboard", {1: 1.0}, {}),
    ("tender_result", {}, {}),
    ("ranking", {}, {}),
    ("habilitate", Decision(bidder=1, reason="eu mesmo"), {}),
    ("negotiation_request", NegotiationRequest(target_price=1, current_price=2, round=1), {"recipient": 2}),
    ("alert", {"alert_type": "x"}, {}),
    ("ato_inventado", None, {}),
])
def test_bidder_cannot_publish_acts_of_other_roles(act, content, kw):
    env = Env()
    assert env.ports[1].publish(act, content, **kw) is None
    v = violations(env.bus)
    assert v and v[-1].content["offender"] == 1 and v[-1].visibility == "audit"


def test_bidder_cannot_force_phase_change():
    env = Env()
    env.bid(1, 900)
    env.ports[1].publish("phase_change", Phase.CLOSED)
    env.step()
    assert env.tender.current_phase == Phase.DISPUTE


def test_auctioneer_cannot_change_phase_or_bid():
    bus = EventBus()
    p = bus.register(90, Role.AUCTIONEER)
    assert p.publish("phase_change", "closed") is None
    assert p.publish("initial_proposal", Bid(price=1)) is None
    assert len(violations(bus)) == 2


def test_private_act_needs_registered_recipient_and_public_act_cannot_have_one():
    bus = EventBus()
    p = bus.register(90, Role.AUCTIONEER)
    b = bus.register(1, Role.BIDDER)
    assert p.publish("habilitation_call", {"price": 900.0}) is None  # sem destinatário
    assert p.publish("habilitation_call", {"price": 900.0}, recipient=77) is None  # destinatário inexistente
    assert b.publish("withdraw", None, recipient=90) is None  # ato público com destinatário
    assert len(violations(bus)) == 3


@pytest.mark.parametrize("price", INVALID_PRICES, ids=repr)
def test_invalid_bid_values_are_rejected_without_exception(price):
    env = Env()
    assert env.ports[1].publish("initial_proposal", {"price": price}) is None
    env.step()
    assert env.tender.leaderboard == {}
    assert violations(env.bus)[-1].content["reason"].startswith("conteúdo fora do schema")


def test_extra_fields_and_text_rationale_types_are_rejected():
    env = Env()
    assert env.ports[1].publish("initial_proposal", {"price": 900, "owner": 2}) is None
    assert env.ports[1].publish("initial_proposal", Bid(price=900), rationale=["lista"]) is None


# ------------------------------------------------------------------ triagem do ambiente
def forged(env, **kw):
    base = dict(evt_id=0, tender_id=1, tick=env.tick, phase=str(env.tender.current_phase), agent_id=1,
                topic="proposal", action="initial_proposal", content=Bid(price=900))
    base.update(kw)
    return Event(**base)


def test_forged_event_outside_the_bus_is_rejected():
    env = Env()
    env.tender.update([forged(env, evt_id=999)], 1)
    assert env.tender.leaderboard == {}
    assert "forjado" in env.tender.rejections[-1]["reason"]


def test_message_from_another_tender_is_rejected():
    env = Env()
    env.bus.tender_id = 7  # evento autêntico, mas publicado durante outro certame
    e = env.bid(1, 900)
    env.bus.tender_id = 1
    env.bus.drain_inbox(0)
    env.tender.update([e], 0)
    assert env.tender.leaderboard == {} and "outro certame" in env.tender.rejections[-1]["reason"]


def test_future_tick_is_rejected():
    env = Env()
    env.bus.tick = 50  # evento autêntico carimbado com tick à frente do relógio do certame
    e = env.bid(1, 900)
    env.bus.drain_inbox(0)
    env.tender.update([e], 0)
    assert "tick futuro" in env.tender.rejections[-1]["reason"]


@pytest.mark.parametrize("field,value", [("tender_id", 7), ("tick", 50), ("phase", "dispute"), ("recipient", 2),
                                         ("conversation_id", "x"), ("rationale", "outro")])
def test_copy_with_any_field_changed_is_rejected_as_tampered(field, value):
    env = Env()
    e = env.bid(1, 900)
    env.bus.drain_inbox(0)
    env.tender.update([e.model_copy(update={field: value})], 0)
    assert env.tender.leaderboard == {} and "adulterado" in env.tender.rejections[-1]["reason"]


def test_late_proposal_from_previous_phase_is_rejected():
    env = Env(bidders=(1, 2, 3))
    env.bid(1, 900)
    env.bid(2, 950)
    late = env.bid(3, 800)  # publicada na fase de propostas...
    env.tender.update([e for e in env.bus.drain_inbox(0) if e.agent_id != 3], 1)  # ...mas chega depois
    assert env.tender.current_phase == Phase.DISPUTE
    env.tender.update([late], 1)
    assert 3 not in env.tender.leaderboard and "chegou na fase" in env.tender.rejections[-1]["reason"]


def test_unregistered_and_environment_ids_cannot_bid():
    env = Env()
    env.tender.update([forged(env, agent_id=42), forged(env, agent_id=0)], 0)
    assert env.tender.leaderboard == {}


def test_registered_but_not_credentialed_bidder_is_rejected():
    bus = EventBus()
    a, b = bus.register(1, Role.BIDDER), bus.register(2, Role.BIDDER)
    from src.env.tender import Tender, TenderConfig
    t = Tender(1, bus, TenderConfig(proposal_ticks=1), participants=[1])
    t.initiate_tender()
    a.publish("initial_proposal", Bid(price=900))
    b.publish("initial_proposal", Bid(price=800))
    t.update(bus.drain_inbox(0), 0)
    assert t.leaderboard == {1: 900} and "não credenciado" in t.rejections[-1]["reason"]


def test_bids_after_closing_are_rejected():
    env = Env(judgement_mode="rule")
    env.bid(1, 900)
    env.run_to(Phase.CLOSED)
    e = env.ports[1].publish("lower_bid", Bid(price=500))
    env.tender.current_phase = Phase.CONTROL  # ainda processando mensagens tardias
    env.tender.update([e], env.tick)
    assert env.tender.result["price"] == 900


# ------------------------------------------------------------------ protocolo de julgamento
def judgement_env():
    env = Env(bidders=(1, 2), auctioneer=90, dispute_mode="fechado", judgement_max_ticks=20)
    env.bid(1, 900)
    env.bid(2, 950)
    env.step()
    assert env.tender.current_phase == Phase.JUDGEMENT
    return env


def test_bidder_cannot_answer_a_negotiation_that_was_not_opened():
    env = judgement_env()
    env.ports[1].publish("counter_offer", Offer(price=850), recipient=90, conversation_id="inventada")
    env.step()
    assert env.tender.prices[1] == 900
    rej = [e for e in env.bus.history if e.action == "act_rejected"]
    assert rej and rej[-1].recipient == 1 and "fora do protocolo" in rej[-1].content["reason"]


def test_counter_offer_cannot_raise_price_and_accept_must_match_target():
    env = judgement_env()
    p = env.ports[90]
    p.publish("negotiation_request", NegotiationRequest(target_price=880, current_price=900, round=1), recipient=1, conversation_id="n1")
    env.step()
    env.ports[1].publish("counter_offer", Offer(price=950), recipient=90, conversation_id="n1")
    env.ports[1].publish("accept_offer", Offer(price=870), recipient=90, conversation_id="n1")
    env.step()
    assert env.tender.prices[1] == 900
    reasons = [r["reason"] for r in env.tender.rejections]
    assert any("reduzir" in r for r in reasons) and any("preço-alvo" in r for r in reasons)


def test_reply_after_deadline_is_rejected():
    env = judgement_env()
    env.ports[90].publish("negotiation_request", NegotiationRequest(target_price=880, current_price=900, round=1),
                          recipient=1, conversation_id="n1")
    env.step(4)  # prazo de 3 ticks
    env.ports[1].publish("accept_offer", Offer(price=880), recipient=90, conversation_id="n1")
    env.step()
    assert env.tender.prices[1] == 900 and "após o prazo" in env.tender.rejections[-1]["reason"]


def test_auctioneer_cannot_skip_classification_order():
    env = judgement_env()
    env.ports[90].publish("accept_proposal", Decision(bidder=2, price=950, reason="pulei o 1º"))
    env.step()
    assert "ordem de classificação" in env.tender.rejections[-1]["reason"]
    assert env.tender.current_phase == Phase.JUDGEMENT


def test_auctioneer_cannot_habilitate_without_documents_or_declare_failed_early():
    env = judgement_env()
    env.ports[90].publish("habilitate", Decision(bidder=1, price=900, reason="sem documentos"))
    env.ports[90].publish("declare_failed", {"reason": "pressa"})
    env.step()
    reasons = [r["reason"] for r in env.tender.rejections]
    assert any("sem conversa de habilitação" in r for r in reasons)
    assert any("não eliminados" in r for r in reasons)
    assert env.tender.result is None


def test_rejected_auctioneer_acts_are_flagged_by_auditor():
    from src.agents.auditor import audit_tender
    env = judgement_env()
    env.ports[90].publish("accept_proposal", Decision(bidder=2, price=950, reason="pulei o 1º"))
    env.step()
    alerts = audit_tender([e for e in env.bus.history if e.tender_id == 1])
    assert any(a.alert_type == "ato_recusado_pregoeiro" for a in alerts)


def test_nan_never_reaches_the_leaderboard_even_via_validate_bid():
    env = Env()
    assert env.tender.validate_bid(math.nan, 1)[0] is False
    assert env.tender.validate_bid(math.inf, 1)[0] is False
