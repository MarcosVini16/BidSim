from src.env.event_bus import EventBus
from src.env.tender import Tender, TenderConfig
from src.models.event import Bid
from src.phase import Phase


def _bid(bus, agent_id, price):
    return bus.build_and_publish(agent_id, "proposal", "bid", Bid(price=price))


def make_tender(**kw):
    bus = EventBus()
    bus.subscribe("tender_result", 99)
    bus.subscribe("bid_rejected", 99)
    tender = Tender(1, bus, TenderConfig(proposal_ticks=1, dispute_quiescence_ticks=2, **kw))
    tender.initiate_tender()
    return bus, tender


def test_bid_validation_rules():
    bus, tender = make_tender()
    assert tender.current_phase == Phase.PROPOSAL
    assert tender.validate_bid(1200, 1)[0] is False  # acima do valor de referência
    tender.update_leaderboard(1, 900)
    assert tender.validate_bid(880, 1)[0] is False  # só uma proposta na fase de propostas
    tender.current_phase = Phase.DISPUTE
    assert tender.validate_bid(895, 1)[0] is False  # decremento menor que o intervalo mínimo
    assert tender.validate_bid(890, 1)[0] is True
    assert tender.validate_bid(850, 2)[0] is False  # sem proposta não entra na disputa


def test_full_tender_lifecycle_and_result():
    bus, tender = make_tender()
    _bid(bus, 1, 950)
    _bid(bus, 2, 900)
    tender.update(bus.drain_inbox(0), tick=1)
    assert tender.current_phase == Phase.DISPUTE

    _bid(bus, 1, 890)
    _bid(bus, 2, 895)  # rejeitado: decremento de 5 < 10
    tender.update(bus.drain_inbox(0), tick=2)
    rejected = [e for e in bus.drain_inbox(99) if e.topic == "bid_rejected"]
    assert rejected and rejected[0].content["bidder"] == 2
    assert rejected[0].in_reply_to is not None

    tender.update([], tick=3)
    tender.update([], tick=4)  # 2 ticks sem lance -> julgamento -> encerrado
    assert tender.current_phase == Phase.CLOSED
    assert tender.result["winner"] == 1
    assert tender.result["price"] == 890
    assert tender.result["desagio_pct"] == 11.0


def test_deserted_tender_when_no_proposals():
    bus, tender = make_tender()
    tender.update([], tick=1)
    assert tender.current_phase == Phase.CLOSED
    assert tender.result["status"] == "deserto"
