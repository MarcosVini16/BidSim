"""Infraestrutura experimental do DSM4: variantes, falhas, ordem, plantados, comunicação, cache."""

import json

import pytest

from experiments import run as xrun
from src.agents.bidder import Bidder
from src.agents.llm_bidder import LLMBidder
from src.agents.llm_client import (
    CacheMiss,
    CacheOnlyClient,
    CachingLLMClient,
    MeteredLLMClient,
    MockLLMClient,
    find_layer,
    make_llm_client,
)
from tests import scenarios
from tests.invariants import check_season


def spec(**kw):
    s = {"name": "t", "tenders": 4, "seeds": [0], "llm": "mock", "base": {"population": {"reativo": 2, "bdi": 2}},
         "factors": {}, "variants": None}
    s.update(kw)
    return s


def season(cfg_extra=None, **kw):
    sp = spec(**kw)
    if cfg_extra:
        sp["base"].update(cfg_extra)
    arm = xrun.arms(sp)[0]
    return xrun.run_season({"arm": arm, "seed": 0, "spec": sp})


def test_variants_change_only_what_they_list_and_cross_with_factors():
    sp = spec(variants=[{"name": "completa"}, {"name": "sem_canal", "set": {"tender.communication_channel": False}}],
              factors={"tender.dispute_mode": ["aberto", "aberto_fechado"]})
    sp["base"]["tender"] = {"communication_channel": True}
    arms = xrun.arms(sp)
    assert len(arms) == 4
    by = {(a["labels"]["variant"], a["labels"]["tender.dispute_mode"]): a["config"] for a in arms}
    assert by[("completa", "aberto")]["tender"]["communication_channel"] is True
    assert by[("sem_canal", "aberto")]["tender"]["communication_channel"] is False
    assert by[("sem_canal", "aberto_fechado")]["tender"]["dispute_mode"] == "aberto_fechado"


def test_traffic_columns_add_up():
    out = season()
    for r in out["tenders"]:
        assert r["n_events"] >= r["n_public"] + r["n_private"] > 0
        assert r["n_judgement_msgs"] <= r["n_private"]


def test_fault_is_injected_in_every_tender():
    out = season({"faults": [{"target": "auctioneer", "phase": "judgement"}]})
    assert all(r["status"] == "adjudicado_com_vicio" for r in out["tenders"])
    assert all("ato_nao_praticado" in r["alerts"] for r in out["tenders"])


def test_killed_bidder_from_start_never_participates():
    out = season({"faults": [{"target": "bidder:1"}]})
    assert all(r["n_participants"] == 3 and r["winner"] != 1 for r in out["tenders"])


@pytest.mark.parametrize("planted,alert", [
    ("conluio", "proposta_cobertura"),
    ("pregoeiro_fora_de_ordem", "ato_recusado_pregoeiro"),
    ("mensagem_sensivel", "comunicacao_sensivel"),
])
def test_planted_irregularities_reach_the_auditor(planted, alert):
    extra = {"planted": planted}
    if planted == "mensagem_sensivel":
        extra["tender"] = {"communication_channel": True}
    out = season(extra)
    assert any(alert in r["alerts"] for r in out["tenders"])


def test_buggy_bidder_is_isolated_and_counted():
    out = season({"planted": "licitante_com_bug", "tender": {"dispute_mode": "aberto"}})
    assert sum(r["n_agent_failures"] for r in out["tenders"]) >= 1
    assert out["meta"]["failures"] >= 1


def test_llm_outage_gives_errors_and_no_llm_winner():
    out = season({"population": {"reativo": 2, "llm": 1}, "llm_outage": True})
    assert sum(r["llm_errors"] for r in out["tenders"]) > 0
    assert all(r["winner_kind"] != "llm" for r in out["tenders"])


def test_order_seed_changes_only_the_execution_order():
    a = season({"order_seed": 0})
    b = season({"order_seed": 0})
    c = season({"order_seed": 1})
    assert a["tenders"] == b["tenders"]  # reprodutível
    # a natureza (custos) é a mesma; a ordem pode mudar o desfecho, mas não os custos
    assert [r["min_true_cost"] for r in a["tenders"]] == [r["min_true_cost"] for r in c["tenders"]]


# ------------------------------------------------------------------ cache e modo só-cache
def llm_season(client):
    spec_ = [(Bidder, 800.0), (Bidder, 820.0), lambda i, bus: LLMBidder(i, 790.0, 0.25, 0.05, bus, client=client)]
    runner, _ = scenarios.custom(spec_, 3, seed=2)
    runner.run()
    check_season(runner)
    return runner.results


def test_replay_from_cache_reproduces_the_season_without_provider(tmp_path):
    path = tmp_path / "cache.json"
    live = CachingLLMClient(MeteredLLMClient(MockLLMClient(seed=3)), path)
    first = llm_season(live)
    live.flush()
    replay = make_llm_client("replay:mock", cache_path=str(path))
    assert llm_season(replay) == first
    assert find_layer(replay, CacheOnlyClient).misses == 0


def test_replay_counts_cache_misses(tmp_path):
    path = tmp_path / "cache.json"
    live = CachingLLMClient(MeteredLLMClient(MockLLMClient(seed=3)), path)
    llm_season(live)
    live.flush()
    data = json.loads(path.read_text())
    path.write_text(json.dumps(dict(list(data.items())[: len(data) // 2])))
    replay = make_llm_client("replay:mock", cache_path=str(path))
    llm_season(replay)
    assert find_layer(replay, CacheOnlyClient).misses > 0
    with pytest.raises(CacheMiss):
        CacheOnlyClient("x").complete("s", "p", dict, {})


def test_replay_requires_cache_file(tmp_path):
    with pytest.raises(ValueError):
        make_llm_client("replay:anthropic", cache_path=str(tmp_path / "nao_existe.json"))


def test_cache_is_written_in_batches_and_flushed(tmp_path):
    path = tmp_path / "cache.json"
    client = CachingLLMClient(MeteredLLMClient(MockLLMClient(seed=3)), path, flush_every=1000)
    llm_season(client)
    assert not path.exists()  # ainda em memória
    client.flush()
    assert json.loads(path.read_text())


def test_meter_records_latency():
    client = MeteredLLMClient(MockLLMClient(seed=3))
    llm_season(client)
    lat = client.latency_summary()
    assert lat["n"] == client.usage["calls"] > 0 and lat["p95_s"] >= lat["median_s"] >= 0


def test_provider_errors_are_cached_so_replay_has_no_misses(tmp_path):
    from src.agents.llm_client import ScriptedLLMClient
    calls = {"n": 0}
    mock = MockLLMClient(seed=3)

    def flaky(schema, ctx, prompt):  # a cada 4 chamadas, o provedor falha
        calls["n"] += 1
        if calls["n"] % 4 == 0:
            raise ConnectionError("provedor instável")
        return mock.complete("s", prompt, schema, ctx)

    path = tmp_path / "cache.json"
    live = CachingLLMClient(MeteredLLMClient(ScriptedLLMClient(flaky)), path)
    first = llm_season(live)
    live.flush()
    assert any("__error__" in v for v in json.loads(path.read_text()).values())
    replay = CachingLLMClient(MeteredLLMClient(CacheOnlyClient(live.model_name)), path)  # pilha do modo replay
    assert llm_season(replay) == first
    assert find_layer(replay, CacheOnlyClient).misses == 0
