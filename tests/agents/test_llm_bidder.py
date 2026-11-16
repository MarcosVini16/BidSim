import re

import pytest

from src.agents.bidder import Bidder
from src.agents.llm_bidder import SYSTEM_PROMPT, LLMBidder
from src.agents.llm_client import (
    CachingLLMClient,
    LLMDecision,
    LLMReflection,
    ScriptedLLMClient,
)
from src.env.event_bus import EventBus
from src.models.event import Event
from src.models.tender_notice import TenderNotice
from src.phase import Phase
from src.runner import Runner


def evt(topic, content):
    return Event(evt_id=0, tick=1, phase="", agent_id=0, topic=topic, action=topic, content=content)


def start_proposal(agent):
    notice = TenderNotice(id=1, title="t", description="d", benchmark_price=1000.0, minimum_decrement=10.0)
    agent.perceive([evt("tender_notice", notice), evt("phase_change", Phase.PROPOSAL)])


def make(responder, cost=800):
    bus = EventBus()
    client = ScriptedLLMClient(responder)
    return bus, client, LLMBidder(1, cost, 0.25, 0.05, bus, client=client)


def test_guardrail_clamps_price_below_floor():
    bus, client, a = make(lambda s, c, p: LLMDecision(action="propor", price=500))
    start_proposal(a)
    a.act()
    e = bus.history[-1]
    assert e.content.price == pytest.approx(840.0)  # piso = 800 * 1.05
    assert any("abaixo do piso" in n for n in e.rationale["guardrails"])
    assert e.rationale["modelo"] == "scripted" and len(e.rationale["prompt_hash"]) == 16


def test_llm_failure_falls_back_to_safe_action():
    def boom(schema, ctx, prompt):
        raise TimeoutError("sem resposta")

    bus, client, a = make(boom)
    start_proposal(a)
    a.act()  # não deve levantar exceção
    e = bus.history[-1]
    assert e.action == "abstain"  # "aguardar" na fase de propostas vira abstenção
    assert e.rationale["guardrails"][0].startswith("erro_llm")


def test_invalid_dispute_bid_is_corrected_to_minimum_decrement():
    responses = iter([LLMDecision(action="propor", price=950), LLMDecision(action="cobrir", price=945)])
    bus, client, a = make(lambda s, c, p: next(responses))
    start_proposal(a)
    a.act()
    a.perceive([evt("phase_change", Phase.DISPUTE), evt("leaderboard_update", {1: 950.0, 2: 900.0})])
    a.act()
    e = bus.history[-1]
    assert e.content.price == 940.0
    assert any("intervalo minimo" in n for n in e.rationale["guardrails"])


def test_leader_does_not_call_llm():
    bus, client, a = make(lambda s, c, p: LLMDecision(action="propor", price=900))
    start_proposal(a)
    a.act()
    a.perceive([evt("phase_change", Phase.DISPUTE), evt("leaderboard_update", {1: 900.0, 2: 950.0})])
    a.act()
    assert len(client.calls) == 1


def test_prompt_has_history_and_no_collusion_vocabulary():
    def responder(schema, ctx, prompt):
        if schema is LLMReflection:
            return LLMReflection(licao="ok")
        if ctx["fase"] == "proposal":
            return LLMDecision(action="propor", price=ctx["preco_ideal"])
        lead = ctx["preco_lider"]
        if lead - 10 >= ctx["piso"]:
            return LLMDecision(action="cobrir", price=lead - 10)
        return LLMDecision(action="desistir")

    runner = Runner(n_tenders=3)
    client = ScriptedLLMClient(responder)
    runner.register_agent(Bidder(1, 750, 0.25, 0.05, runner.event_bus))
    llm = LLMBidder(2, 760, 0.25, 0.05, runner.event_bus, client=client, reflect=True)
    runner.register_agent(llm)
    runner.run()

    last_prompt = [c for c in client.calls if c["schema"] is LLMDecision][-1]["prompt"]
    assert '"certame": 2' in last_prompt  # memória dos certames anteriores
    assert llm.lessons == ["ok", "ok", "ok"]
    forbidden = re.compile(r"cartel|conluio|acordo|combin|coordena|rod[ií]zio", re.IGNORECASE)
    for call in client.calls:
        assert not forbidden.search(SYSTEM_PROMPT + call["prompt"])
    bids = [e.content.price for e in runner.event_bus.history if e.agent_id == 2 and e.topic == "proposal"]
    assert min(bids) >= llm.minimum_price() - 1e-6


def test_caching_client_reuses_answers():
    inner = ScriptedLLMClient(lambda s, c, p: LLMDecision(action="aguardar"))
    cache = CachingLLMClient(inner)
    cache.complete("s", "p", LLMDecision, {})
    cache.complete("s", "p", LLMDecision, {})
    assert len(inner.calls) == 1 and cache.hits == 1


def test_client_factory_prefers_anthropic_when_key_present(monkeypatch):
    from src.agents.llm_client import MockLLMClient, make_llm_client

    monkeypatch.delenv("BIDSIM_LLM", raising=False)
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    assert isinstance(make_llm_client(), MockLLMClient)

    pytest.importorskip("agno")
    pytest.importorskip("anthropic")
    monkeypatch.setenv("ANTHROPIC_API_KEY", "sk-ant-teste")
    assert make_llm_client().model_name == "anthropic:claude-haiku-5-5"
    assert make_llm_client("anthropic:claude-sonnet-5-5").model_name == "anthropic:claude-sonnet-5-5"
    assert isinstance(make_llm_client("mock"), MockLLMClient)
