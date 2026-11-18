"""Injeção de falhas: o certame sempre termina, e a falha vira registro auditável."""

from src.agents.auditor import Auditor
from src.agents.bidder import Bidder
from src.agents.llm_bidder import LLMBidder
from src.agents.llm_client import ScriptedLLMClient
from src.phase import Phase
from tests import scenarios
from tests.doubles import CrashingBidder
from tests.invariants import check_season


def test_auctioneer_killed_in_judgement_gives_flawed_result_and_alert():
    runner, _ = scenarios.default(n=3)
    runner.kill(scenarios.AUCTIONEER_ID, at_phase=Phase.JUDGEMENT)
    results = runner.run()
    check_season(runner)
    for r in results:
        assert r["status"] == "adjudicado_com_vicio"
        assert set(r["missing_acts"]) >= {"negociacao", "habilitacao"}
        assert any(a["alert_type"] == "ato_nao_praticado" for a in r["alerts"])


def test_auctioneer_killed_with_price_above_confidential_benchmark_fails_the_tender():
    runner, _ = scenarios.custom([(Bidder, 900.0), (Bidder, 950.0)], 1, dispute_mode="fechado", confidential_benchmark=True)
    runner.kill(scenarios.AUCTIONEER_ID, at_phase=Phase.JUDGEMENT)
    r = runner.run()[0]
    assert r["status"] == "fracassado"  # sem negociação não há como adjudicar acima da referência


def test_auditor_killed_tender_still_closes_and_audit_can_be_redone_later():
    runner, _ = scenarios.default(n=3)
    runner.kill(scenarios.AUDITOR_ID)
    results = runner.run()
    assert all(r["audited"] is False and r["alerts"] == [] for r in results)
    assert not [e for e in runner.event_bus.history if e.action == "audit_complete"]
    # auditoria post hoc sobre a mesma ata
    assert Auditor.replay(runner.event_bus.history) == []  # temporada limpa
    runner2, _ = scenarios.default(n=3)
    runner2.kill(scenarios.AUDITOR_ID)
    runner2.kill(scenarios.AUCTIONEER_ID, at_phase=Phase.JUDGEMENT)
    runner2.run()
    assert {a.alert_type for a in Auditor.replay(runner2.event_bus.history)} == {"ato_nao_praticado"}


def test_bidder_killed_during_dispute_stops_bidding_and_tender_completes():
    runner, bidders = scenarios.default(n=1)
    runner.kill(2, at_phase=Phase.DISPUTE)
    r = runner.run()[0]
    check_season(runner)
    assert r["status"] == "adjudicado"
    assert not [e for e in runner.event_bus.history if e.agent_id == 2 and e.action == "lower_bid"]


def test_crashing_agent_is_isolated_and_logged():
    runner, _ = scenarios.custom([(Bidder, 800.0), (Bidder, 820.0), (CrashingBidder, 700.0)], 2)
    results = runner.run()
    check_season(runner)
    fails = [e for e in runner.event_bus.history if e.action == "agent_failure"]
    assert fails and fails[0].content["agent_id"] == 3 and fails[0].visibility == "audit"
    assert all(r["status"].startswith("adjudicado") for r in results)


def test_llm_provider_outage_gives_safe_actions():
    def down(schema, ctx, prompt):
        raise ConnectionError("provedor fora do ar")
    spec = [(Bidder, 800.0), (Bidder, 820.0),
            lambda i, bus: LLMBidder(i, 700.0, 0.25, 0.05, bus, client=ScriptedLLMClient(down))]
    runner, agents = scenarios.custom(spec, 2)
    results = runner.run()
    check_season(runner)
    llm = agents[2]
    assert llm.decisions and all(d["guardrails"][0].startswith("erro_llm") for d in llm.decisions)
    assert all(r["winner"] != 3 for r in results)  # falha vira ação segura (abster/aguardar), não lance
    assert not runner.failures


def test_all_bidders_killed_gives_deserted_tender():
    runner, bidders = scenarios.default(n=2)
    for b in bidders:
        runner.kill(b.agent_id)
    results = runner.run()
    assert [r["status"] for r in results] == ["deserto", "deserto"]


def test_killed_then_revived_auctioneer_resumes():
    runner, _ = scenarios.default(n=2)
    runner.kill(scenarios.AUCTIONEER_ID, at_phase=Phase.JUDGEMENT)
    runner.run_tender(1)
    runner.revive(scenarios.AUCTIONEER_ID)
    r = runner.run_tender(2)
    assert runner.results[0]["status"] == "adjudicado_com_vicio" and r["status"] == "adjudicado"


def test_auctioneer_killed_during_appeal_flags_missing_decision():
    from src.runner import MarketConfig
    market = MarketConfig(doc_failure_prob=0.6, doc_sanable_share=1.0)
    ref, _ = scenarios.default(n=8, seed=4, market=market)
    target = next(r["tender_id"] for r in ref.run() if r["appeals"])  # primeiro certame com recurso
    runner, _ = scenarios.default(n=8, seed=4, market=market)
    for t in range(1, target):
        runner.run_tender(t)
    runner.kill(scenarios.AUCTIONEER_ID, at_phase=Phase.APPEAL)
    r = runner.run_tender(target)
    check_season(runner)
    assert "decisao_recurso" in r["missing_acts"] and r["status"] == "adjudicado_com_vicio"
    assert any(a["alert_type"] == "decisao_recurso_ausente" for a in r["alerts"])


def test_llm_budget_exhaustion_degrades_to_safe_actions():
    from src.agents.llm_client import BudgetExceeded, MeteredLLMClient, MockLLMClient
    client = MeteredLLMClient(MockLLMClient(seed=1), max_calls=3)
    spec = [(Bidder, 800.0), (Bidder, 820.0),
            lambda i, bus: LLMBidder(i, 700.0, 0.25, 0.05, bus, client=client)]
    runner, agents = scenarios.custom(spec, 3)
    runner.run()
    check_season(runner)
    assert client.usage["calls"] == 3 and client.usage["refused"] > 0
    assert any(BudgetExceeded.__name__ in n for d in agents[2].decisions for n in d["guardrails"])
