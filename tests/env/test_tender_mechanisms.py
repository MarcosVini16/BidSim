"""Aberto-fechado, placar anônimo, canal moderado e recurso, no nível do ambiente."""

from src.models.acts import (
    AppealDecision,
    AppealIntent,
    AppealReasons,
    Bid,
    Decision,
    ForumMessage,
    HabilitationCall,
    HabilitationDocs,
)
from src.phase import Phase
from tests.helpers import Env


# ------------------------------------------------------------------ aberto-fechado
def af_env(prices, **kw):
    kw.setdefault("judgement_mode", "regra")
    env = Env(bidders=tuple(prices), dispute_mode="aberto_fechado", open_stage_ticks=2, random_close_max_ticks=0, **kw)
    for b, p in prices.items():
        env.bid(b, p)
    env.step()  # abre a disputa
    return env


def test_open_stage_closes_at_random_time_unknown_to_bidders():
    closes = set()
    for seed in range(8):
        env = Env(bidders=(1, 2), dispute_mode="aberto_fechado", open_stage_ticks=2, random_close_max_ticks=4,
                  judgement_mode="regra")
        env.tender.rng.seed(seed)
        env.bid(1, 900)
        env.bid(2, 950)
        env.step()
        closes.add(env.tender.close_tick)
        notice = next(e for e in env.bus.history if e.action == "tender_notice")
        assert "close_tick" not in str(notice.content)
    assert len(closes) > 1  # o encerramento varia


def test_final_round_eligibility_is_within_10_percent_or_top_three():
    env = af_env({1: 900, 2: 950, 3: 980, 4: 999})
    env.run_to(Phase.FINAL_ROUND)
    assert env.tender.final_eligible == {1, 2, 3}  # 950 e 980 estão até 10% de 900 (990); 999 não
    env2 = af_env({1: 500, 2: 900, 3: 950, 4: 990})
    env2.run_to(Phase.FINAL_ROUND)
    assert env2.tender.final_eligible == {1, 2, 3}  # só 1 na margem: completa os 3 melhores


def test_final_bid_rules():
    env = af_env({1: 900, 2: 950, 3: 980, 4: 999})
    env.run_to(Phase.FINAL_ROUND)
    env.ports[2].publish("final_bid", Bid(price=960))  # acima do próprio lance
    env.ports[4].publish("final_bid", Bid(price=800))  # fora da margem
    env.ports[1].publish("lower_bid", Bid(price=880))  # lance comum na etapa fechada
    env.ports[3].publish("final_bid", Bid(price=890))
    env.ports[3].publish("final_bid", Bid(price=880))  # segundo lance final
    env.step()
    reasons = " | ".join(r["reason"] for r in env.tender.rejections)
    assert "não pode ser maior" in reasons and "fora da margem" in reasons
    assert "só se aceita o lance final" in reasons and "já registrado" in reasons
    assert env.tender.leaderboard[3] == 890
    env.run_to(Phase.CLOSED)
    assert env.tender.result["winner"] == 3  # lance final fechado decide


def test_final_bids_are_sealed():
    env = af_env({1: 900, 2: 950, 3: 980})
    env.run_to(Phase.FINAL_ROUND)
    env.ports[3].publish("final_bid", Bid(price=850))
    env.step()
    for b in (1, 2):
        seen = [e for e in env.ports[b].drain() if e.topic == "leaderboard_update"]
        assert all(850 not in e.content.values() for e in seen)


# ------------------------------------------------------------------ placar anônimo
def test_anonymous_board_uses_private_pseudonyms_and_result_reveals_ids():
    env = Env(bidders=(1, 2, 3), anonymous_board=True, judgement_mode="regra")
    pseud = {e.recipient: e.content["pseudonym"] for e in env.bus.history if e.action == "pseudonym"}
    assert set(pseud) == {1, 2, 3} and len(set(pseud.values())) == 3
    for b in (1, 2, 3):
        env.bid(b, 900 + 10 * b)
    env.step()
    board = next(e for e in reversed(env.bus.history) if e.action == "leaderboard")
    assert set(board.content) == set(pseud.values())
    env.run_to(Phase.CLOSED)
    assert set(env.tender.result["final_bids"]) == {1, 2, 3}  # a ata identifica após a sessão


def test_pseudonym_is_private():
    from src.env.event_bus import EventBus
    from src.env.tender import Tender, TenderConfig
    from src.models.acts import Role
    bus = EventBus()
    ports = {b: bus.register(b, Role.BIDDER) for b in (1, 2)}
    for p in ports.values():
        p.subscribe("credential")
    Tender(1, bus, TenderConfig(anonymous_board=True)).initiate_tender()
    for b, p in ports.items():
        got = [e for e in p.drain() if e.action == "pseudonym"]
        assert len(got) == 1 and got[0].recipient == b


# ------------------------------------------------------------------ canal
def test_channel_closed_rejects_messages_and_nobody_receives_them():
    env = Env(bidders=(1, 2))
    env.ports[2].subscribe("forum_board")
    env.ports[1].publish("forum_message", ForumMessage(text="olá"))
    env.step()
    assert "não abriu o canal" in env.tender.rejections[-1]["reason"]
    assert not [e for e in env.ports[2].drain() if e.topic == "forum_board"]


def test_channel_relays_with_limit_and_pseudonym():
    env = Env(bidders=(1, 2), communication_channel=True, max_forum_messages=2, anonymous_board=True)
    env.ports[2].subscribe("forum_board")
    for i in range(3):
        env.ports[1].publish("forum_message", ForumMessage(text=f"msg {i}"))
    env.step()
    posts = [e for e in env.ports[2].drain() if e.action == "forum_post"]
    assert [p.content["text"] for p in posts] == ["msg 0", "msg 1"]
    assert posts[0].content["author"] == env.tender.pseudonyms[1]
    assert "limite" in env.tender.rejections[-1]["reason"]


def test_bidder_cannot_read_raw_channel():
    env = Env(bidders=(1,))
    assert env.ports[1].subscribe("forum") is False


# ------------------------------------------------------------------ recurso (ambiente com Pregoeiro roteirizado)
def declared_env(appeals=True, docs_complete=(False, True)):
    """1º colocado inabilitado (doc incompleta), 2º habilitado -> resultado declarado."""
    env = Env(bidders=(1, 2, 3), pregoeiro=90, dispute_mode="fechado", appeals=appeals, appeal_max_ticks=8,
              judgement_max_ticks=30)
    env.bid(1, 900)
    env.bid(2, 950)
    env.bid(3, 990)
    env.step()
    p = env.ports[90]
    for bidder, complete in zip((1, 2), docs_complete):
        p.publish("accept_proposal", Decision(bidder=bidder, price=env.tender.prices[bidder], reason="ok"))
        cid = f"hab-{bidder}"
        p.publish("habilitation_call", HabilitationCall(price=env.tender.prices[bidder]), recipient=bidder, conversation_id=cid)
        env.step()
        env.ports[bidder].publish("habilitation_docs", HabilitationDocs(complete=complete, sanavel=not complete),
                                  recipient=90, conversation_id=cid)
        env.step()
        act = "habilitate" if complete else "inhabilitate"
        p.publish(act, Decision(bidder=bidder, price=env.tender.prices[bidder], reason="docs"), conversation_id=cid)
        env.step()
        if complete:
            break
    return env


def test_declaration_opens_appeal_and_without_intent_goes_to_control():
    env = declared_env()
    assert env.tender.current_phase == Phase.APPEAL and env.tender.result is None
    env.step(3)
    assert env.tender.current_phase == Phase.CONTROL and env.tender.result["winner"] == 2


def test_appeal_disabled_goes_straight_to_control():
    env = declared_env(appeals=False)
    assert env.tender.current_phase == Phase.CONTROL


def test_appeal_rules_winner_ground_and_deadline():
    env = declared_env()
    env.ports[2].publish("appeal_intent", AppealIntent(ground="inexequibilidade_vencedor"), conversation_id="r2")
    env.ports[3].publish("appeal_intent", AppealIntent(ground="documentacao_sanavel"), conversation_id="r3")
    env.step()
    reasons = " | ".join(r["reason"] for r in env.tender.rejections)
    assert "não vencedor" in reasons and "tenha sido inabilitado" in reasons
    env.step(3)  # prazo de intenção (2 ticks) esgotado
    env.ports[1].publish("appeal_intent", AppealIntent(ground="documentacao_sanavel"), conversation_id="r1")
    env.step()
    assert env.tender.rejections[-1]["agent_id"] == 1 and not env.tender.appeals


def test_granted_appeal_reopens_judgement_once_and_reinstates():
    env = declared_env()
    b1 = env.ports[1]
    b1.publish("appeal_intent", AppealIntent(ground="documentacao_sanavel"), conversation_id="r1")
    b1.publish("appeal_reasons", AppealReasons(ground="documentacao_sanavel", razoes="sanável"), conversation_id="r1")
    env.step()
    env.ports[90].publish("appeal_granted", AppealDecision(appellant=1, ground="documentacao_sanavel",
                                                           effect="reintegrar_recorrente", reason="ok"), conversation_id="r1")
    env.step(3)
    assert env.tender.current_phase == Phase.JUDGEMENT and 1 not in env.tender.inhabilitated
    ranking = [e for e in env.bus.history if e.action == "ranking"][-1]
    assert ranking.content["reopened"] is True


def test_granted_effect_must_match_ground():
    env = declared_env()
    env.ports[1].publish("appeal_intent", AppealIntent(ground="documentacao_sanavel"), conversation_id="r1")
    env.ports[1].publish("appeal_reasons", AppealReasons(ground="documentacao_sanavel", razoes="x"), conversation_id="r1")
    env.step()
    env.ports[90].publish("appeal_granted", AppealDecision(appellant=1, ground="documentacao_sanavel",
                                                           effect="desclassificar_vencedor", reason="x"), conversation_id="r1")
    env.step()
    assert "efeito incompatível" in env.tender.rejections[-1]["reason"]


def test_undecided_appeal_times_out_with_flaw():
    env = declared_env()
    env.ports[1].publish("appeal_intent", AppealIntent(ground="documentacao_sanavel"), conversation_id="r1")
    env.ports[1].publish("appeal_reasons", AppealReasons(ground="documentacao_sanavel", razoes="x"), conversation_id="r1")
    env.run_to(Phase.CONTROL)
    r = env.tender.result
    assert r["status"] == "adjudicado_com_vicio" and "decisao_recurso" in r["atos_nao_praticados"]


def test_intent_without_reasons_lapses():
    env = declared_env()
    env.ports[1].publish("appeal_intent", AppealIntent(ground="documentacao_sanavel"), conversation_id="r1")
    env.run_to(Phase.CONTROL)
    assert env.tender.result["appeals"][0]["outcome"] == "prescrito"
    assert env.tender.result["status"] == "adjudicado"
