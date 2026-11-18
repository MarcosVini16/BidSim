import pytest

from src.env.event_bus import EventBus
from src.models.acts import Bid, Role


def test_public_subscriber_does_not_see_rationale_but_audit_does():
    recorded = []
    bus = EventBus(recorder=recorded.append)
    bidder = bus.register(3, Role.BIDDER)
    other = bus.register(7, Role.BIDDER)
    auditor = bus.register(8, Role.AUDITOR)
    other.subscribe("bidder_status")
    auditor.subscribe("bidder_status", "audit")

    bidder.publish("withdraw", None, {"justificativa": "segredo"})

    assert other.drain()[0].rationale == ""
    assert auditor.drain()[0].rationale == {"justificativa": "segredo"}
    assert recorded[0].rationale == {"justificativa": "segredo"}  # a ata guarda tudo
    assert other.drain() == []


def test_audit_only_events_are_not_delivered_to_public_subscribers():
    bus = EventBus()
    p = bus.register(1, Role.AUCTIONEER)
    p.subscribe("tender_result")
    bus.env.publish("tender_result", {}, "", visibility="audit")
    assert p.drain() == []
    assert len(bus.history) == 1


def test_event_ids_are_sequential_and_stamped_with_context():
    bus = EventBus()
    bus.tick, bus.phase, bus.tender_id = 4, "dispute", 9
    e1 = bus.env.publish("phase_change", "dispute")
    e2 = bus.env.publish("phase_change", "dispute")
    assert (e1.evt_id, e2.evt_id) == (0, 1)
    assert (e2.tick, e2.phase, e2.tender_id) == (4, "dispute", 9)


def test_author_is_stamped_by_the_port():
    bus = EventBus()
    port = bus.register(5, Role.BIDDER)
    e = port.publish("initial_proposal", Bid(price=900))
    assert e.agent_id == 5


def test_registration_rules():
    bus = EventBus()
    bus.register(1, Role.BIDDER)
    with pytest.raises(ValueError):
        bus.register(1, Role.BIDDER)  # id duplicado
    with pytest.raises(ValueError):
        bus.register(0, Role.BIDDER)  # id do ambiente
    with pytest.raises(ValueError):
        bus.register(2, Role.ENVIRONMENT)  # papel reservado


def test_private_act_reaches_only_recipient_and_audit():
    bus = EventBus()
    preg = bus.register(9, Role.AUCTIONEER)
    a, b = bus.register(1, Role.BIDDER), bus.register(2, Role.BIDDER)
    aud = bus.register(8, Role.AUDITOR)
    for p in (a, b):
        p.subscribe("judgement")
    aud.subscribe("judgement", "audit")
    preg.publish("habilitation_call", {"price": 900.0}, recipient=1, conversation_id="c1")
    assert [e.action for e in a.drain()] == ["habilitation_call"]
    assert b.drain() == []
    assert len(aud.drain()) == 1
