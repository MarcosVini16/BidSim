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


# ---------------------------------------------------------------- DSM3
from src.models.acts import NegotiationRequest  # noqa: E402


def neg_request(target, current, rnd=1):
    return Event(evt_id=0, tick=5, phase="judgement", agent_id=90, topic="judgement", action="negotiation_request",
                 content=NegotiationRequest(target_price=target, current_price=current, round=rnd),
                 recipient=1, conversation_id="c1")


def make_bdi(cost=800, confidential=False):
    from src.models.acts import Role
    bus = EventBus()
    bus.register(90, Role.AUCTIONEER)
    a = BDIBidder(1, cost=cost, ideal_margin=0.25, minimum_margin=0.05, event_bus=bus)
    n = TenderNotice(id=1, title="t", description="d", benchmark_price=None if confidential else 1000.0,
                     minimum_decrement=10.0, confidential_benchmark=confidential)
    a.perceive([evt("tender_notice", n), evt("phase_change", Phase.JUDGEMENT)])
    return bus, a


def last_reply(bus):
    e = [x for x in bus.history if x.agent_id == 1][-1]
    return e.action, getattr(e.content, "price", None), e.rationale.get("plano")


def test_bdi_negotiation_plans():
    bus, a = make_bdi(cost=800)  # piso 840
    a.perceive([neg_request(880, 900)])
    a.act()
    assert last_reply(bus) == ("accept_offer", 880, "aceitar_alvo")
    a.perceive([neg_request(820, 900)])
    a.act()
    assert last_reply(bus) == ("counter_offer", 860.0, "contraproposta_dividida")
    a.perceive([neg_request(820, 840)])
    a.act()
    assert last_reply(bus)[0::2] == ("refuse_offer", "recusar")


def test_bdi_counters_just_below_believed_confidential_benchmark():
    bus, a = make_bdi(cost=800, confidential=True)
    a.benchmark_belief = 1000.0  # aprendido dos resultados anteriores
    a.perceive([neg_request(1000, 1100)])
    a.act()
    assert last_reply(bus)[0] == "accept_offer"  # alvo cobre o piso: aceita
    a.perceive([neg_request(830, 1100)])  # alvo abaixo do piso; teto acreditado 1000 cobre o piso
    a.act()
    assert last_reply(bus) == ("counter_offer", 999.99, "contraproposta_teto")


def test_bdi_learns_benchmark_from_results():
    bus, a = make_bdi(cost=800, confidential=True)
    a.perceive([evt("tender_result", {"winner": 2, "price": 900, "benchmark": 1000.0, "final_bids": {2: 900}})])
    assert a.benchmark_belief == 1000.0 and a.benchmark == 1000.0


def test_bdi_cost_bias_belief_raises_floor_after_underestimation():
    bus, a = make_bdi(cost=800)
    floor_before = a.minimum_price()
    a.perceive([evt("tender_result", {"winner": 1, "price": 900, "benchmark": 1000.0, "final_bids": {1: 900}})])
    a.perceive([Event(evt_id=0, tick=9, phase="closed", agent_id=0, topic="execution", action="execution",
                      content={"tender_id": 1, "true_cost": 880.0, "price": 900, "profit": 20.0}, recipient=1)])
    assert a.cost_bias > 0.04
    assert a.minimum_price() > floor_before
    assert a.profit == 20.0  # lucro com o custo real
    assert any(t["kind"] == "revisao_vies_custo" for t in a.trace)


def test_bdi_sealed_proposal_undercuts_rival_typical_bid():
    bus = EventBus()
    a = BDIBidder(1, cost=700, ideal_margin=0.25, minimum_margin=0.05, event_bus=bus, min_observations=1)
    a.perceive([evt("tender_result", {"winner": 2, "price": 850, "final_bids": {1: 900, 2: 850}, "dispute_mode": "fechado"})])
    n = TenderNotice(id=2, title="t", description="d", benchmark_price=1000.0, minimum_decrement=10.0, dispute_mode="fechado")
    a.perceive([evt("tender_notice", n), evt("phase_change", Phase.PROPOSAL)])
    a.act()
    e = bus.history[-1]
    assert e.rationale["plano"] == "proposta_selada"
    assert e.content.price == 840.0  # abaixo do lance típico do rival (850 - 10), acima do piso 735
