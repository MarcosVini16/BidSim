from src.env.event_bus import EventBus


def test_public_subscriber_does_not_see_rationale_but_audit_does():
    recorded = []
    bus = EventBus(recorder=recorded.append)
    bus.subscribe("proposal", 7, access_level="public")
    bus.subscribe("proposal", 0, access_level="audit")

    bus.build_and_publish(3, "proposal", "lower_bid", {"price": 900.0}, {"justificativa": "segredo"})

    public = bus.drain_inbox(7)
    audit = bus.drain_inbox(0)
    assert public[0].rationale == ""
    assert audit[0].rationale == {"justificativa": "segredo"}
    assert recorded[0].rationale == {"justificativa": "segredo"}  # a ata guarda tudo
    assert bus.drain_inbox(7) == []


def test_audit_only_events_are_not_delivered_to_public_subscribers():
    bus = EventBus()
    bus.subscribe("x", 1)
    bus.build_and_publish(0, "x", "a", None, "", visibility="audit")
    assert bus.drain_inbox(1) == []
    assert len(bus.history) == 1


def test_event_ids_are_sequential_and_stamped_with_context():
    bus = EventBus()
    bus.tick, bus.phase, bus.tender_id = 4, "dispute", 9
    e1 = bus.build_and_publish(0, "t", "a")
    e2 = bus.build_and_publish(0, "t", "a")
    assert (e1.evt_id, e2.evt_id) == (0, 1)
    assert (e2.tick, e2.phase, e2.tender_id) == (4, "dispute", 9)
