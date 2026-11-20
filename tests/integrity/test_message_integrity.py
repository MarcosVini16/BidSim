"""Integridade das mensagens (feedback do DSM3).

Duas falhas apontadas pelo professor, reproduzidas aqui como testes de regressão:

1. A distribuição usava cópias superficiais: alterar o placar recebido por um licitante
   alterava a caixa postal de outro licitante e a ata.
2. A triagem do ambiente comparava só ``evt_id``, autor e ato: uma cópia de um lance com
   preço trocado de 900 para 1 era aceita, embora a ata registrasse 900.

Os testes de temporada verificam as mesmas propriedades com agentes reais, em várias ordens
de execução dos agentes (a ordem por tick é sorteada pelo ``Runner``).
"""

import random

import pytest
from pydantic import ValidationError

from src.agents.bdi_bidder import BDIBidder
from src.agents.bidder import Bidder
from src.env.event_bus import EventBus
from src.env.tender_record import TenderRecord
from src.models.acts import Bid, Role
from src.phase import Phase
from src.runner import MarketConfig
from tests import scenarios
from tests.doubles import ForgingBidder, VandalBidder, vandalize
from tests.helpers import Env
from tests.invariants import check_season


def dump(events):
    return [e.model_dump(mode="json") for e in events]


# ------------------------------------------------------------------ distribuição: cópias independentes
def test_altering_a_received_leaderboard_does_not_reach_other_inboxes_or_the_ata():
    """Falha 1 do feedback: placar alterado por um licitante aparecia para o outro e na ata."""
    bus = EventBus()
    a, b = bus.register(1, Role.BIDDER), bus.register(2, Role.BIDDER)
    aud = bus.register(8, Role.AUDITOR)
    for p in (a, b):
        p.subscribe("leaderboard_update")
    aud.subscribe("leaderboard_update", "audit")
    bus.env.publish("leaderboard", {1: 900.0, 2: 950.0}, "Placar.")

    received_a = a.drain()[0]
    received_a.content[1] = 1.0  # o licitante 1 adultera o placar que recebeu
    received_a.content[99] = 5.0

    assert b.drain()[0].content == {1: 900.0, 2: 950.0}
    assert aud.drain()[0].content == {1: 900.0, 2: 950.0}
    assert bus.history[0].content == {1: 900.0, 2: 950.0}


def test_every_delivery_is_an_independent_object():
    bus = EventBus()
    ports = [bus.register(i, Role.BIDDER) for i in (1, 2, 3)]
    for p in ports:
        p.subscribe("tender_result")
    returned = bus.env.publish("tender_result", {"winner": 1, "final_bids": {1: 900.0}, "appeals": [{"x": 1}]})
    received = [p.drain()[0] for p in ports]
    objects = [returned, bus.history[0], *received]
    for attr in ("content",):
        ids = [id(getattr(e, attr)) for e in objects]
        assert len(set(ids)) == len(ids)
    nested = [id(e.content["final_bids"]) for e in objects] + [id(e.content["appeals"][0]) for e in objects]
    assert len(set(nested)) == len(nested)


def test_publisher_changing_its_object_after_publishing_does_not_change_the_ata():
    bus = EventBus()
    b = bus.register(1, Role.BIDDER)
    b.subscribe("leaderboard_update")
    board = {1: 900.0}
    bus.env.publish("leaderboard", board)
    board[1] = 1.0  # o ambiente (ou um bug nele) altera o dicionário depois de publicar
    assert bus.history[0].content == {1: 900.0} and b.drain()[0].content == {1: 900.0}


def test_events_and_act_contents_are_immutable():
    bus = EventBus()
    b = bus.register(1, Role.BIDDER)
    e = b.publish("initial_proposal", Bid(price=900))
    with pytest.raises(ValidationError):
        e.content.price = 1  # schema de conteúdo frozen
    with pytest.raises(ValidationError):
        e.tick = 99  # Event frozen
    assert bus.history[0].content.price == 900


def test_history_is_read_only_and_audit_log_returns_copies():
    bus = EventBus()
    aud = bus.register(8, Role.AUDITOR)
    bus.env.publish("tender_result", {"winner": 1, "price": 900.0})
    assert isinstance(bus.history, tuple)
    log = aud.audit_log()
    vandalize(log[0])  # o Controle mexe na própria cópia
    assert bus.history[0].content == {"winner": 1, "price": 900.0}


def test_recorder_writes_the_published_snapshot(tmp_path):
    record = TenderRecord(str(tmp_path / "ata.jsonl"), tender_id=0)
    bus = EventBus(recorder=record.record_event)
    b = bus.register(1, Role.BIDDER)
    b.subscribe("leaderboard_update")
    bus.env.publish("leaderboard", {1: 900.0})
    vandalize(b.drain()[0])
    assert dump(record.get_events(0)) == dump(bus.history)


# ------------------------------------------------------------------ ambiente: evento recebido = evento publicado
def test_bid_copy_with_price_changed_from_900_to_1_is_rejected_and_ata_keeps_900():
    """Falha 2 do feedback: o ambiente aceitava a cópia com preço adulterado."""
    env = Env(bidders=(1, 2))
    env.bid(1, 950)
    env.bid(2, 980)
    env.step()
    assert env.tender.current_phase == Phase.DISPUTE
    legit = env.bid(1, 900)
    env.bus.drain_inbox(0)  # o ambiente recebe a cópia adulterada no lugar do original
    tampered = legit.model_copy(update={"content": Bid(price=1)})
    assert (tampered.evt_id, tampered.agent_id, tampered.action) == (legit.evt_id, legit.agent_id, legit.action)

    env.tender.update([tampered], env.tick)

    assert env.tender.leaderboard[1] == 950  # nada mudou no placar
    assert "adulterado" in env.tender.rejections[-1]["reason"]
    assert env.bus.history[legit.evt_id].content.price == 900  # a ata continua com o original
    notice = [e for e in env.bus.history if e.action == "bid_rejected"][-1]
    assert notice.recipient == 1 and "adulterado" in notice.content["reason"]


def test_same_values_with_another_content_type_is_not_the_published_event():
    env = Env()
    e = env.bid(1, 900)
    env.bus.drain_inbox(0)
    env.tender.update([e.model_copy(update={"content": {"price": 900.0}})], 0)
    assert env.tender.leaderboard == {} and "adulterado" in env.tender.rejections[-1]["reason"]


def test_untampered_received_event_is_still_accepted():
    env = Env()
    e = env.bid(1, 900)
    env.bus.drain_inbox(0)
    env.tender.update([e], 0)
    assert env.tender.leaderboard == {1: 900}


def test_unknown_or_out_of_range_event_ids_are_forged():
    env = Env()
    e = env.bid(1, 900)
    env.bus.drain_inbox(0)
    for bad in (-1, 10_000):
        env.tender.update([e.model_copy(update={"evt_id": bad})], 0)
        assert "forjado" in env.tender.rejections[-1]["reason"]
    assert env.tender.leaderboard == {}


# ------------------------------------------------------------------ temporadas completas
def vandal_season(enabled: bool, order_seed: int | None = None, **cfg):
    spec = [(Bidder, 800.0), (BDIBidder, 820.0), (Bidder, 840.0),
            lambda i, bus: VandalBidder(i, 860.0, bus, enabled=enabled)]
    market = MarketConfig(cost_model="uniforme", doc_failure_prob=0.3, doc_sanable_share=0.6)
    runner, agents = scenarios.custom(spec, 8, seed=7, market=market, **cfg)
    if order_seed is not None:
        runner.rng = random.Random(order_seed)  # outra ordem de execução, mesma natureza
    runner.run()
    return runner, agents


SEASON_CONFIGS = {
    "aberto_canal": dict(dispute_mode="aberto", communication_channel=True),
    "aberto_fechado_anonimo_sigiloso": dict(dispute_mode="aberto_fechado", anonymous_board=True,
                                            confidential_benchmark=True),
    "fechado": dict(dispute_mode="fechado"),
}


@pytest.mark.parametrize("name", SEASON_CONFIGS)
def test_vandalizing_perceptions_changes_nothing_in_the_season(name):
    """Mesma temporada com e sem um licitante que adultera tudo o que recebe: ata, resultados e
    percepções dos outros agentes têm de ser idênticos."""
    clean, _ = vandal_season(False, **SEASON_CONFIGS[name])
    dirty, agents = vandal_season(True, **SEASON_CONFIGS[name])
    check_season(dirty)
    assert dump(dirty.event_bus.history) == dump(clean.event_bus.history)
    assert dirty.results == clean.results
    for a_clean, a_dirty in zip(clean.agents, dirty.agents):
        if not isinstance(a_dirty, VandalBidder) and hasattr(a_dirty, "history"):
            assert a_dirty.history == a_clean.history  # memória dos outros licitantes intacta
    vandal = next(a for a in agents if isinstance(a, VandalBidder))
    assert vandal.vandalized > 50 and not dirty.failures  # o ataque de fato ocorreu, sem derrubar ninguém


@pytest.mark.parametrize("name", SEASON_CONFIGS)
def test_forged_copies_of_own_bids_are_always_rejected(name):
    spec = [(Bidder, 800.0), (BDIBidder, 820.0), lambda i, bus: ForgingBidder(i, 790.0, bus)]
    runner, agents = scenarios.custom(spec, 6, seed=3, market=MarketConfig(cost_model="uniforme"),
                                      **SEASON_CONFIGS[name])
    runner.run()
    check_season(runner)  # inclui: todo valor do placar final consta da ata
    forger = agents[2]
    tampered = [e for e in runner.event_bus.history
                if e.action == "bid_rejected" and "adulterado" in e.content["reason"]]
    assert forger.forged and len(tampered) == len(forger.forged)
    assert all(e.recipient == forger.agent_id for e in tampered)
    forged_prices = {e.content.price for e in forger.forged}
    legit_prices = {e.content.price for e in runner.event_bus.history
                    if e.topic == "proposal" and e.agent_id == forger.agent_id}
    for r in runner.results:
        if r["winner"] == forger.agent_id:
            assert r["price_after_dispute"] in legit_prices
        assert r["final_bids"].get(forger.agent_id) not in forged_prices - legit_prices


@pytest.mark.parametrize("order_seed", range(8))
@pytest.mark.parametrize("name", SEASON_CONFIGS)
def test_protocol_and_integrity_hold_under_different_execution_orders(name, order_seed, tmp_path):
    """Mesma natureza, 8 ordens de execução por configuração, com um licitante vândalo.

    Em toda ordem: fases e conversas seguem o protocolo, o placar final só tem lances
    publicados, e a ata gravada em disco é idêntica à ata em memória."""
    spec = [(Bidder, 800.0), (BDIBidder, 820.0), (Bidder, 840.0),
            lambda i, bus: VandalBidder(i, 860.0, bus)]
    runner, _ = scenarios.custom(spec, 5, seed=7, log_path=str(tmp_path / "ata.jsonl"),
                                 market=MarketConfig(cost_model="uniforme", doc_failure_prob=0.3),
                                 **SEASON_CONFIGS[name])
    runner.rng = random.Random(1000 + order_seed)
    runner.run()
    check_season(runner)
    on_disk = [e for t in range(1, 6) for e in runner.record.get_events(t)]
    in_memory = [e for e in runner.event_bus.history if e.tender_id in range(1, 6)]
    assert dump(on_disk) == dump(in_memory)
    assert not [e for e in runner.event_bus.history if e.action == "bid_rejected" and "adulterado" in e.content["reason"]]
