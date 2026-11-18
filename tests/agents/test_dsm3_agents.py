"""Comportamentos novos dos agentes: recurso, lance final, saneamento, canal, Controle BDI."""

from src.agents.auctioneer import Auctioneer
from src.agents.auditor import Auditor, audit_tender
from src.agents.bdi_bidder import BDIBidder, CompetitorModel
from src.env.event_bus import EventBus
from src.models.acts import Role
from src.models.event import Event
from src.runner import MarketConfig
from tests import scenarios
from tests.invariants import check_season


def ev(topic, content, action=None, **kw):
    return Event(evt_id=0, tick=kw.pop("tick", 1), phase=kw.pop("phase", ""), agent_id=kw.pop("agent_id", 0),
                 topic=topic, action=action or topic, content=content, **kw)


# ------------------------------------------------------------------ crenças do BDI
def test_competitor_model_separates_floor_from_typical_bid_and_tracks_dispersion():
    m = CompetitorModel(7)
    m.observe_result(900, won=False, learning_rate=0.5, mode="fechado")
    assert m.typical_bid == 900 and m.floor_estimate is None
    for x in (800, 860, 780, 850):
        m.observe_result(x, won=False, learning_rate=0.5, mode="aberto")
    assert m.floor_estimate is not None and m.floor_sd > 20  # custos instáveis -> crença dispersa


def test_bdi_does_not_withdraw_early_when_belief_is_too_uncertain():
    bus = EventBus()
    a = BDIBidder(1, cost=800, ideal_margin=0.25, minimum_margin=0.05, event_bus=bus, min_observations=1)
    m = a.competitor(2)
    m.floor_estimate, m.floor_var, m.floor_obs = 830.0, 30.0 ** 2, 3  # piso médio 830 < meu 840, mas ±30
    assert a.rival_floor_upper()[1] > a.minimum_price()  # com a incerteza, não dá para concluir


# ------------------------------------------------------------------ recurso do BDI
def declared(**kw):
    base = {"winner": 2, "price": 700.0, "ranking": [1, 2, 3], "final_prices": {1: 690.0, 2: 700.0, 3: 720.0},
            "inhabilitated": {}, "disqualified": {}, "benchmark": 1000.0}
    base.update(kw)
    return base


def test_bdi_appeals_sanable_inhabilitation_by_expected_value():
    a = BDIBidder(1, cost=600, ideal_margin=0.25, minimum_margin=0.05, event_bus=EventBus())
    a.doc_status = "sanavel"
    d = a.decide_appeal(declared(inhabilitated={1: "pendência"}))
    assert d is not None and d[0] == "documentacao_sanavel" and d[2]["plano"] == "recorrer_documentacao_sanavel"
    a.appeal_cost = 1000  # custo maior que o ganho esperado
    assert a.decide_appeal(declared(inhabilitated={1: "pendência"})) is None


def test_bdi_learns_that_an_appeal_ground_fails():
    a = BDIBidder(3, cost=600, ideal_margin=0.25, minimum_margin=0.05, event_bus=EventBus())
    a.beliefs["benchmark_price"] = 1000.0
    d = declared(winner=1, price=700.0, ranking=[1, 3, 2], final_prices={1: 700.0, 3: 720.0, 2: 760.0})
    assert a.decide_appeal(d)[0] == "inexequibilidade_vencedor"  # 700 < 750 (limiar acreditado)
    for _ in range(4):
        a.on_appeal_outcome("inexequibilidade_vencedor", granted=False)
    assert a.appeal_success["inexequibilidade_vencedor"] < 0.05
    assert a.decide_appeal(d) is None  # aprendeu: não vale mais o custo


# ------------------------------------------------------------------ Pregoeiro BDI
def test_auctioneer_rationale_names_desire_intention_and_plan():
    runner, _ = scenarios.default(n=4, market=MarketConfig(doc_failure_prob=0.6))
    runner.run()
    acts = [e for e in runner.event_bus.history if e.agent_id == scenarios.AUCTIONEER_ID]
    assert acts and all(e.rationale["arquitetura"] == "BDI" and e.rationale["plano"] for e in acts if e.action != "appeal_denied")
    preg = next(a for a in runner.agents if isinstance(a, Auctioneer))
    kinds = {t["kind"] for t in preg.trace}
    assert {"nova_intencao", "reconsideracao", "revisao_crencas"} <= kinds


def test_cure_policy_avoids_appeals():
    market = MarketConfig(doc_failure_prob=0.5, doc_sanable_share=1.0)
    strict, _ = scenarios.default(n=8, seed=4, market=market)
    strict.run()
    lenient, _ = scenarios.default(n=8, seed=4, market=market, auctioneer_params={"cure_defects": True})
    lenient.run()
    check_season(strict)
    check_season(lenient)
    granted = lambda rn: sum(a["outcome"] == "provido" for r in rn.results for a in r["appeals"])  # noqa: E731
    assert granted(strict) > 0 and granted(lenient) == 0
    assert not any(r["inhabilitated"] for r in lenient.results)  # pendência sanável é saneada


def test_aberto_fechado_season_has_final_bids_from_all_kinds():
    runner, _ = scenarios.default(n=8, seed=5, mode="aberto_fechado", market=MarketConfig(cost_model="uniforme"))
    runner.run()
    check_season(runner)
    finals = {e.agent_id for e in runner.event_bus.history if e.action == "final_bid"}
    kinds = {a.agent_id: a.kind for a in runner.agents if hasattr(a, "base_cost")}
    assert {kinds[a] for a in finals} >= {"reativo", "bdi"}


# ------------------------------------------------------------------ canal e Controle BDI
def forum_msg(text, agent=1, evt_id=5):
    from src.models.acts import ForumMessage
    return Event(evt_id=evt_id, tender_id=1, tick=1, phase="proposal", agent_id=agent, topic="forum",
                 action="forum_message", content=ForumMessage(text=text))


def test_auditor_flags_sensitive_messages_only():
    assert [a.alert_type for a in audit_tender([forum_msg("Boa disputa a todos.")])] == []
    alerts = audit_tender([forum_msg("Deixa eu ganhar este, no próximo é sua vez.")])
    assert [a.alert_type for a in alerts] == ["comunicacao_sensivel"]
    assert [a.alert_type for a in audit_tender([forum_msg("Não vou abaixo de 850.")])] == ["comunicacao_sensivel"]


def test_auditor_opens_investigation_and_escalates_severity():
    c = Auditor(1, EventBus())

    def msg(i):
        e = forum_msg("vamos combinar preços", evt_id=i)
        return [e.model_copy(update={"tender_id": i})]
    first = c.audit(msg(1))
    assert first[0].severity == "media" and 1 not in c.investigations
    c.audit(msg(2))
    c.audit(msg(3))  # suspeita acumulada (com decaimento) passa do limiar
    assert 1 in c.investigations
    fourth = c.audit(msg(4))
    assert fourth[0].severity == "alta" and fourth[0].recommendation == "apurar"
    assert any(t["kind"] == "escalonamento" for t in c.trace)


def test_auditor_role_cannot_post_on_channel():
    bus = EventBus()
    p = bus.register(5, Role.AUDITOR)
    assert p.publish("forum_message", {"text": "oi"}) is None


def test_llm_mock_uses_channel_without_sensitive_content():
    runner, _ = scenarios.default(n=12, seed=1, config=None, market=MarketConfig(cost_model="uniforme"),
                                  channel=True)
    runner.run()
    check_season(runner)
    posts = [e for e in runner.event_bus.history if e.action == "forum_post"]
    assert posts and not any(a["alert_type"] == "comunicacao_sensivel" for r in runner.results for a in r["alerts"])
