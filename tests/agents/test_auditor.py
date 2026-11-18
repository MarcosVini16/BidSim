"""Controle: regras com evidência, gabarito plantado (precisão e revocação) e reexecução post hoc."""

import json

import pytest

from src.agents.auditor import Auditor, audit_tender
from src.models.acts import Alert
from src.models.event import Event
from src.phase import Phase
from tests import scenarios


def alert_types(results):
    return [a["alert_type"] for r in results for a in r.get("alerts", [])]


def test_clean_competitive_season_raises_no_alerts():
    runner, _ = scenarios.default(n=8)
    results = runner.run()
    assert all(r["audited"] for r in results)
    assert alert_types(results) == []


def test_planted_rotation_is_detected():
    runner, _ = scenarios.colluders()
    results = runner.run()
    winners = [r["winner"] for r in results]
    assert len(set(winners)) == 3 and all(a != b for a, b in zip(winners, winners[1:]))
    rot = [a for r in results for a in r.get("alerts", []) if a["alert_type"] == "rodizio_vencedores"]
    assert len(rot) == 1  # um alerta por janela, não um por certame
    assert rot[0]["severity"] == "alta" and len(rot[0]["evidence"]) == 12
    assert "proposta_cobertura" in alert_types(results)


def test_legitimate_rotation_from_capacity_is_not_flagged():
    runner, _ = scenarios.capacity_rotation()
    results = runner.run()
    winners = [r["winner"] for r in results]
    assert len(set(winners)) >= 2 and sum(a != b for a, b in zip(winners, winners[1:])) >= 8  # alterna de fato
    assert "rodizio_vencedores" not in alert_types(results)


def test_missing_auctioneer_acts_are_flagged_with_evidence():
    runner, _ = scenarios.default(n=2)
    runner.kill(scenarios.AUCTIONEER_ID, at_phase=Phase.JUDGEMENT)
    results = runner.run()
    for r in results:
        assert r["status"] == "adjudicado_com_vicio"
        a = next(a for a in r["alerts"] if a["alert_type"] == "ato_nao_praticado")
        assert a["severity"] == "alta" and a["recommendation"] == "anular"
        ids = {e.evt_id for e in runner.event_bus.history}
        assert set(a["evidence"]) <= ids


def test_replay_from_jsonl_reproduces_live_alerts(tmp_path):
    log = tmp_path / "ata.jsonl"
    runner, _ = scenarios.custom([lambda i, bus, c=c: scenarios.ScriptedColluder(i, c, bus, [1, 2, 3]) for c in (780.0, 790.0, 800.0)],
                                 14, 3, log_path=str(log))
    results = runner.run()
    live = [{k: v for k, v in a.items() if k != "evt_id"} for r in results for a in r["alerts"]]
    events = [Event.model_validate(json.loads(line)) for line in log.read_text().splitlines()]
    replayed = [a.model_dump() for a in Auditor.replay(events)]
    assert live and replayed == live


def test_alert_requires_evidence():
    with pytest.raises(Exception):
        Alert(alert_type="x", severity="alta", rule="x", description="sem evidência", evidence=[])


def test_bus_violation_rule_groups_by_offender():
    evs = [Event(evt_id=i, tender_id=1, tick=1, phase="dispute", agent_id=0, topic="incident", action="bus_violation",
                 content={"offender": 4, "act": "phase_change", "reason": "x"}, visibility="audit") for i in range(3)]
    alerts = audit_tender(evs)
    assert [(a.alert_type, a.severity, a.evidence) for a in alerts] == [("violacao_barramento", "media", [0, 1, 2])]
