"""Pregoeiro contra licitantes roteirizados: negociação, diligência, habilitação e convocação do próximo."""

from src.agents.auctioneer import Auctioneer
from src.models.acts import DiligenceResponse, HabilitationDocs, Offer, Refusal
from src.phase import Phase
from tests.helpers import Env

PREG = 90


def accept(port, e):
    port.publish("accept_offer", Offer(price=e.content.target_price), recipient=e.agent_id,
                 conversation_id=e.conversation_id, in_reply_to=e.evt_id)


def refuse(port, e):
    port.publish("refuse_offer", Refusal(), recipient=e.agent_id, conversation_id=e.conversation_id)


def counter(*prices):
    it = iter(prices)

    def f(port, e):
        port.publish("counter_offer", Offer(price=next(it)), recipient=e.agent_id, conversation_id=e.conversation_id)
    return f


def docs(complete):
    def f(port, e):
        port.publish("habilitation_docs", HabilitationDocs(complete=complete), recipient=e.agent_id,
                     conversation_id=e.conversation_id)
    return f


def declares(cost):
    def f(port, e):
        port.publish("diligence_response", DiligenceResponse(declared_cost=cost), recipient=e.agent_id,
                     conversation_id=e.conversation_id)
    return f


def silent(port, e):
    pass


class Harness:
    def __init__(self, prices: dict[int, float], negotiation=None, habilitation=None, diligence=None, **cfg):
        cfg.setdefault("judgement_max_ticks", 60)
        self.env = Env(bidders=tuple(prices), **cfg)
        self.preg = Auctioneer(PREG, self.env.bus)
        self.handlers = {"negotiation_request": negotiation or {}, "habilitation_call": habilitation or {},
                         "diligence_request": diligence or {}}
        for b, p in prices.items():
            self.env.bid(b, p)

    def run(self):
        env = self.env
        for _ in range(200):
            if env.tender.current_phase == Phase.CLOSED:
                break
            env.tick += 1
            env.bus.tick = env.tick
            self.preg.on_tick(env.tick)
            self.preg.perceive(env.bus.drain_inbox(PREG))
            self.preg.act()
            for b, port in env.ports.items():
                for e in port.drain():
                    h = self.handlers.get(e.action, {})
                    if e.recipient == b and e.action in self.handlers:
                        h.get(b, accept if e.action == "negotiation_request" else docs(True) if e.action == "habilitation_call" else declares(1))(port, e)
            env.tender.update(env.bus.drain_inbox(0), env.tick)
        return env.tender.result

    def acts(self, action):
        return [e for e in self.env.bus.history if e.action == action]


def test_negotiation_accepted_then_habilitated():
    h = Harness({1: 900.0, 2: 950.0}, dispute_mode="fechado")
    r = h.run()
    assert r["status"] == "adjudicado" and r["winner"] == 1
    assert r["price"] == 882.0  # 2% abaixo de 900
    assert [e.action for e in h.env.bus.history if e.topic in ("judgement", "judgement_decision")] == [
        "negotiation_request", "accept_offer", "close_negotiation", "accept_proposal",
        "habilitation_call", "habilitation_docs", "habilitate"]


def test_above_confidential_benchmark_refusal_disqualifies_and_calls_next():
    h = Harness({1: 1100.0, 2: 1150.0}, negotiation={1: refuse}, dispute_mode="fechado", confidential_benchmark=True)
    r = h.run()
    assert r["winner"] == 2 and r["price"] == 1000.0  # alvo = valor de referência
    assert 1 in r["disqualified"] and "acima do valor de referência" in r["disqualified"][1]


def test_two_round_counter_offer_reaches_agreement():
    h = Harness({1: 1100.0, 2: 1200.0}, negotiation={1: counter(1050.0, 990.0)}, dispute_mode="fechado",
                confidential_benchmark=True)
    r = h.run()
    assert r["winner"] == 1 and r["price"] == 990.0
    reqs = h.acts("negotiation_request")
    assert [e.content.round for e in reqs] == [1, 2]
    assert len({e.conversation_id for e in reqs}) == 1  # mesma conversa, duas rodadas


def test_counter_offers_still_above_benchmark_lead_to_disqualification():
    h = Harness({1: 1100.0, 2: 1200.0}, negotiation={1: counter(1080.0, 1050.0)}, dispute_mode="fechado",
                confidential_benchmark=True)
    r = h.run()
    assert 1 in r["disqualified"] and r["winner"] == 2


def test_diligence_failure_disqualifies_and_success_accepts():
    low = Harness({1: 700.0, 2: 900.0}, diligence={1: declares(760.0)}, dispute_mode="fechado")
    r = low.run()
    assert "inexequível" in r["disqualified"][1] and r["winner"] == 2
    ok = Harness({1: 700.0, 2: 900.0}, diligence={1: declares(640.0)}, dispute_mode="fechado")
    r = ok.run()
    assert r["winner"] == 1 and r["price"] == 686.0
    assert ok.acts("diligence_request") and ok.acts("diligence_response")


def test_inhabilitation_cascade_and_failed_tender():
    h = Harness({1: 900.0, 2: 920.0, 3: 940.0}, habilitation={1: docs(False), 2: docs(False)}, dispute_mode="fechado")
    r = h.run()
    assert r["winner"] == 3 and set(r["inhabilitated"]) == {1, 2}
    none = Harness({1: 900.0, 2: 920.0}, habilitation={1: docs(False), 2: docs(False)}, dispute_mode="fechado")
    r = none.run()
    assert r["status"] == "fracassado" and none.acts("declare_failed")


def test_silence_times_out_negotiation_and_habilitation():
    h = Harness({1: 900.0, 2: 950.0}, negotiation={1: silent}, habilitation={1: silent}, dispute_mode="fechado")
    r = h.run()
    assert r["winner"] == 2
    assert "não entregue no prazo" in r["inhabilitated"][1]
    close = h.acts("close_negotiation")[0]
    assert close.content.outcome == "sem_acordo"


def test_auctioneer_never_publishes_phase_changes():
    h = Harness({1: 900.0, 2: 950.0}, dispute_mode="fechado")
    h.run()
    assert all(e.agent_id == 0 for e in h.env.bus.history if e.action == "phase_change")
    assert not [e for e in h.env.bus.history if e.action == "bus_violation"]
