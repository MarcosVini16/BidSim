"""Infraestrutura experimental: runner YAML, números aleatórios comuns e análise pareada."""

import csv

from experiments import analyze
from experiments import run as exp
from src.bidsim import build_demo
from src.runner import MarketConfig

YAML = """
name: teste
tenders: 4
seeds: 3
llm: mock
base:
  tender: {dispute_mode: aberto_fechado, confidential_benchmark: true, communication_channel: true}
  market: {cost_model: uniforme, doc_failure_prob: 0.2}
factors:
  population: [{reativo: 3}, {bdi: 3}]
  market.cost_model: [uniforme, lognormal]
"""


def test_runner_and_analysis_end_to_end(tmp_path):
    cfg = tmp_path / "t.yaml"
    cfg.write_text(YAML, encoding="utf-8")
    out = tmp_path / "out"
    exp.main([str(cfg), "--workers", "1", "--out", str(out)])
    rows = list(csv.DictReader((out / "tenders.csv").open()))
    assert len(rows) == 4 * 3 * 4  # braços × sementes × certames
    assert {"population", "market.cost_model", "seed", "efficient", "n_appeals"} <= set(rows[0])
    analyze.main([str(out)])
    for f in ("summary.csv", "by_kind.csv", "comparisons.csv", "summary.md"):
        assert (out / f).exists()
    comps = list(csv.DictReader((out / "comparisons.csv").open()))
    assert {c["fator"] for c in comps} == {"population", "market.cost_model"}
    assert all(c["n_sementes"] == "3" for c in comps)


def test_common_random_numbers_across_arms():
    """Mesma semente e mesmo número de licitantes => mesmos custos por posição, qualquer que seja a população."""
    costs = []
    for kinds in (("reativo",) * 3, ("bdi",) * 3, ("reativo", "bdi", "llm")):
        runner, _ = build_demo(5, 9, "mock", None, False, kinds=kinds, market=MarketConfig(cost_model="lognormal"))
        runner.run()
        costs.append([list(n.true_costs.values()) for n in runner.logs])
    assert costs[0] == costs[1] == costs[2]


def test_common_shock_moves_all_costs_together():
    runner, _ = build_demo(30, 2, "mock", None, False, market=MarketConfig(cost_model="uniforme", common_noise=0.1))
    runner.run()
    shocks = [n.common_shock for n in runner.logs]
    means = [sum(n.true_costs.values()) / len(n.true_costs) for n in runner.logs]
    hi = [m for m, s in zip(means, shocks) if s > 0.05]
    lo = [m for m, s in zip(means, shocks) if s < -0.05]
    assert hi and lo and min(hi) > max(lo) - 60 and sum(hi) / len(hi) > sum(lo) / len(lo) + 80


def test_population_parsing():
    assert exp.population_kinds({"bdi": 2, "reativo": 1}) == ["reativo", "bdi", "bdi"]
