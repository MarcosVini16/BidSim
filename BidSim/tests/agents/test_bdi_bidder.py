from src.agents.bdi_bidder import BDIBidder, CompetitorModel
from src.agents.bidder import Bidder
from src.env.event_bus import EventBus
from src.env.tender import TenderConfig
from src.models.event import Event
from src.models.tender_notice import TenderNotice
from src.phase import Phase
from src.runner import Runner


def evt(topic, content, agent_id=0, tick=1):
    return Event(evt_id=0, tick=tick, phase="", agent_id=agent_id, topic=topic, action=topic, content=content)


def notice(benchmark=1000.0):
    return evt("tender_notice", TenderNotice(id=1, title="t", description="d", benchmark_price=benchmark, minimum_decrement=10.0))


def test_abstains_when_floor_above_benchmark():
    bus = EventBus()
    a = BDIBidder(1, cost=1000, ideal_margin=0.2, minimum_margin=0.05, event_bus=bus)
    a.perceive([notice(1000), evt("phase_change", Phase.PROPOSAL)])
    a.act()
    status = [e for e in bus.history if e.agent_id == 1]
    assert status[0].action == "abstain"
    assert status[0].rationale["plano"] == "abster"
    assert a.withdrawn


def test_default_then_informed_proposal_uses_beliefs():
    bus = EventBus()
    a = BDIBidder(1, cost=700, ideal_margin=0.2, minimum_margin=0.05, event_bus=bus, min_observations=1)
    a.perceive([notice(), evt("phase_change", Phase.PROPOSAL)])
    a.act()
    first = bus.history[-1]
    assert first.rationale["plano"] == "proposta_padrao" and first.content.price == 840.0

    # Aprende que o concorrente 2 parou em 950 (perdeu) -> piso estimado alto
    a.perceive([evt("tender_result", {"winner": 1, "price": 940, "final_bids": {1: 940, 2: 950}})])
    assert a.competitors[2].floor_estimate == 950
    a.perceive([notice(), evt("phase_change", Phase.PROPOSAL)])
    a.act()
    second = bus.history[-1]
    assert second.rationale["plano"] == "proposta_informada"
    assert second.content.price == 940.0  # logo abaixo do piso do rival, acima do ideal


def test_competitor_model_belief_revision():
    m = CompetitorModel(2)
    m.observe_result(900, won=False, learning_rate=0.5)
    m.observe_result(800, won=False, learning_rate=0.5)
    assert m.floor_estimate == 850
    m.observe_bid(820)  # lance abaixo do piso estimado refuta a crença
    assert m.floor_estimate == 820
    assert m.confident(2)


def test_plan_failure_triggers_alternative_plan():
    bus = EventBus()
    a = BDIBidder(1, cost=800, ideal_margin=0.25, minimum_margin=0.05, event_bus=bus)  # piso 840
    a.perceive([notice(), evt("phase_change", Phase.PROPOSAL)])
    a.act()
    a.perceive([evt("phase_change", Phase.DISPUTE), evt("leaderboard_update", {1: 1000.0, 2: 900.0})])
    a.act()
    assert a.intention.plan == "cobrir_lider"
    # O ambiente rejeita o lance -> plano marcado como falho; próximo aplicável é escolhido
    a.perceive([evt("bid_rejected", {"bidder": 1, "price": 890.0, "reason": "teste"})])
    a.act()
    assert "cobrir_lider" in a.intention.failed_plans
    assert bus.history[-1].rationale["plano"] == "lance_no_piso"
    assert bus.history[-1].content.price == 840.0


def test_withdraws_when_leader_below_floor():
    bus = EventBus()
    a = BDIBidder(1, cost=800, ideal_margin=0.25, minimum_margin=0.05, event_bus=bus)
    a.perceive([notice(), evt("phase_change", Phase.PROPOSAL)])
    a.act()
    a.perceive([evt("phase_change", Phase.DISPUTE), evt("leaderboard_update", {1: 1000.0, 2: 800.0})])
    a.act()
    assert bus.history[-1].action == "withdraw"
    assert a.withdrawn


def test_learns_to_withdraw_early_across_tenders():
    runner = Runner(n_tenders=4, config=TenderConfig())
    bus = runner.event_bus
    strong = Bidder(1, 700, 0.25, 0.05, bus)  # piso 735
    bdi = BDIBidder(2, 800, 0.25, 0.05, bus)  # piso 840: nunca vence
    runner.register_agent(strong)
    runner.register_agent(bdi)
    runner.run()
    plans_by_tender = {}
    for e in bus.history:
        if e.agent_id == 2 and e.action == "withdraw":
            plans_by_tender[e.tender_id] = e.rationale["plano"]
    assert plans_by_tender[1] == "desistir"  # sem crença: disputa até o piso
    assert plans_by_tender[4] == "desistencia_antecipada"  # com crença: desiste cedo
    # Nunca lançou abaixo do próprio piso
    bids = [e.content.price for e in bus.history if e.agent_id == 2 and e.topic == "proposal"]
    assert min(bids) >= bdi.minimum_price() - 1e-6
