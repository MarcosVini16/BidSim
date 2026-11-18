import json

from src.bidsim import build_demo
from src.phase import Phase


def test_demo_series_runs_end_to_end(tmp_path):
    log = tmp_path / "ata.jsonl"
    runner, agents = build_demo(n_tenders=5, seed=1, llm_spec="mock", log_path=str(log), reflect=True)
    results = runner.run()

    assert len(results) == 5
    ids = {a.agent_id for a in agents}
    for r, nat in zip(results, runner.logs):
        assert r["status"] == "adjudicado" and r["audited"]
        assert r["winner"] in ids
        floor = nat.estimated_costs[r["winner"]] * 1.05
        assert r["price"] >= floor - 0.01  # ninguém vence abaixo do próprio piso (custo estimado no certame)
        assert 0 <= r["discount_pct"] <= 100

    rows = [json.loads(line) for line in log.read_text().splitlines()]
    assert len(rows) == len(runner.event_bus.history)
    assert {r["tender_id"] for r in rows} == {1, 2, 3, 4, 5}
    phases = [r["content"] for r in rows if r["topic"] == "phase_change" and r["tender_id"] == 1]
    assert phases == [Phase.PROPOSAL, Phase.DISPUTE, Phase.JUDGEMENT, Phase.APPEAL, Phase.CONTROL, Phase.CLOSED]
    # Só o ambiente (agent_id 0) muda de fase
    assert all(r["agent_id"] == 0 for r in rows if r["topic"] == "phase_change")


def test_same_seed_is_reproducible():
    r1, _ = build_demo(3, seed=7, llm_spec="mock", log_path=None, reflect=False)
    r2, _ = build_demo(3, seed=7, llm_spec="mock", log_path=None, reflect=False)
    assert r1.run() == r2.run()
