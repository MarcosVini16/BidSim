"""Cenários ponta a ponta com semente fixa. Cada um confere a saída e os invariantes da temporada."""

import pytest

from src.agents.bdi_bidder import BDIBidder
from src.agents.bidder import Bidder
from src.runner import MarketConfig
from tests import scenarios
from tests.invariants import check_season


def efficiency(runner):
    hits = [r["winner"] == min(n.true_costs, key=n.true_costs.get) for r, n in zip(runner.results, runner.logs) if r["winner"]]
    return sum(hits) / len(hits)


def test_trivial_open_mode_is_competitive_and_efficient():
    runner, _ = scenarios.default(n=10, seed=11)
    results = runner.run()
    check_season(runner)
    assert all(r["status"] == "adjudicado" for r in results)
    # leilão aberto com custo conhecido: vence o mais eficiente, a menos de um intervalo mínimo
    # (custos mais próximos que o decremento empatam pela ordem de chegada)
    for r, n in zip(results, runner.logs):
        cheapest = min(n.true_costs.values())
        assert n.true_costs[r["winner"]] <= cheapest + runner.config.minimum_decrement
    assert min(r["discount_pct"] for r in results) > 5


def test_trivial_sealed_mode_runs_and_strategy_changes_the_winner():
    market = MarketConfig(cost_model="uniforme")
    runner, _ = scenarios.default(n=30, seed=11, mode="fechado", market=market)
    runner.run()
    check_season(runner)
    assert efficiency(runner) < 1.0  # no fechado a margem escolhida decide


def test_confidential_benchmark_with_negotiation():
    runner, _ = scenarios.default(n=10, seed=4, mode="fechado", confidential=True)
    results = runner.run()
    check_season(runner)
    negotiated = [r for r in results if r["negotiated"]]
    assert negotiated and all(r["price"] <= r["benchmark"] for r in results if r["winner"])
    assert any(r["price"] < r["price_after_dispute"] for r in negotiated)  # negociação reduziu preço


def test_inexequible_price_goes_through_diligence():
    runner, _ = scenarios.custom([(Bidder, 560.0), (Bidder, 800.0)], 2, dispute_mode="aberto")
    results = runner.run()
    check_season(runner)
    acts = [e.action for e in runner.event_bus.history]
    assert "diligence_request" in acts and "diligence_response" in acts
    assert all(r["winner"] == 1 for r in results)  # custo declarado sustenta o preço baixo


def test_inhabilitation_cascade_season():
    market = MarketConfig(doc_failure_prob=0.6)
    runner, _ = scenarios.default(n=12, seed=2, market=market)
    results = runner.run()
    check_season(runner)
    assert any(r["inhabilitated"] for r in results)
    for r in results:
        if r["winner"] is not None:
            assert r["winner"] not in r["inhabilitated"]
            # pendência insanável nunca vence; pendência sanável só vence via recurso provido
            status = runner.logs[r["tender_id"] - 1].doc_status[r["winner"]]
            assert status != "insanavel"
            if status == "sanavel":
                assert any(a["appellant"] == r["winner"] and a["outcome"] == "provido" for a in r["appeals"])


def test_uncertain_cost_produces_losses_and_bdi_learns_bias():
    market = MarketConfig(cost_model="uniforme", estimate_noise=0.06, estimate_bias=-0.06)
    runner, _ = scenarios.custom([(BDIBidder, 800.0), (BDIBidder, 800.0), (Bidder, 800.0)], 30, seed=8, market=market,
                                 dispute_mode="fechado")
    runner.run()
    check_season(runner)
    profits = [r["price"] - n.true_costs[r["winner"]] for r, n in zip(runner.results, runner.logs) if r["winner"]]
    assert min(profits) < 0  # maldição do vencedor acontece
    bdi = [a for a in runner.agents if isinstance(a, BDIBidder)]
    assert all(a.cost_bias > 0 for a in bdi if a.executions)  # aprendeu que subestima


def test_planted_collusion_detected_and_legitimate_rotation_not():
    r1, _ = scenarios.colluders()
    r1.run()
    check_season(r1)
    r2, _ = scenarios.capacity_rotation()
    r2.run()
    check_season(r2)
    flagged = lambda rn: any(a["alert_type"] == "rodizio_vencedores" for r in rn.results for a in r["alerts"])  # noqa: E731
    assert flagged(r1) and not flagged(r2)


@pytest.mark.parametrize("seed", range(8))
@pytest.mark.parametrize("mode,confidential,anonymous,channel", [
    ("aberto", False, False, False), ("aberto_fechado", True, True, True), ("fechado", True, False, False)])
def test_invariants_hold_across_seeds(seed, mode, confidential, anonymous, channel):
    market = MarketConfig(cost_model="uniforme", estimate_noise=0.05, doc_failure_prob=0.15)
    runner, _ = scenarios.default(n=6, seed=seed, mode=mode, confidential=confidential, anonymous=anonymous,
                                  channel=channel, market=market)
    runner.run()
    check_season(runner)
    assert not runner.failures


def test_same_seed_same_season_including_alerts():
    a, _ = scenarios.colluders()
    b, _ = scenarios.colluders()
    assert a.run() == b.run()
