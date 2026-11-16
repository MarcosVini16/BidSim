from src.phase import Phase
from tests.helpers import Env


def test_bid_validation_rules():
    env = Env()
    t = env.tender
    assert t.current_phase == Phase.PROPOSAL
    assert t.validate_bid(1200, 1)[0] is False  # acima do valor de referência
    t.update_leaderboard(1, 900)
    assert t.validate_bid(880, 1)[0] is False  # só uma proposta na fase de propostas
    t.current_phase = Phase.DISPUTE
    assert t.validate_bid(895, 1)[0] is False  # decremento menor que o intervalo mínimo
    assert t.validate_bid(890, 1)[0] is True
    assert t.validate_bid(850, 2)[0] is False  # sem proposta não entra na disputa


def test_full_tender_lifecycle_with_rule_judgement():
    env = Env(judgement_mode="regra")
    env.bid(1, 950)
    env.bid(2, 900)
    env.step()
    assert env.tender.current_phase == Phase.DISPUTE

    env.bid(1, 890)
    env.bid(2, 895)  # recusado: lance não é menor que o próprio por 10
    env.step()
    rejected = env.observed("bid_rejected")
    assert rejected and rejected[0].content["bidder"] == 2 and rejected[0].recipient == 2
    assert rejected[0].in_reply_to is not None

    env.run_to(Phase.CLOSED)
    r = env.tender.result
    assert (r["winner"], r["price"], r["desagio_pct"]) == (1, 890, 11.0)
    assert r["audited"] is False  # sem Controle: prazo de controle esgotado


def test_deserted_tender_when_no_proposals():
    env = Env()
    env.step()
    assert env.tender.current_phase == Phase.CLOSED
    assert env.tender.result["status"] == "deserto"


def test_sealed_mode_skips_dispute():
    env = Env(dispute_mode="fechado", judgement_mode="regra")
    env.bid(1, 950)
    env.bid(2, 900)
    env.step()
    assert env.tender.current_phase == Phase.CONTROL  # proposta selada é o lance final
    assert env.tender.result["winner"] == 2


def test_confidential_benchmark_is_hidden_and_bids_above_it_are_accepted():
    env = Env(confidential_benchmark=True, judgement_mode="regra")
    notice = next(e for e in env.bus.history if e.action == "tender_notice")
    assert notice.content.benchmark_price is None
    env.bid(1, 1100)
    env.step()
    assert env.tender.leaderboard == {1: 1100}


def test_without_pregoeiro_judgement_times_out_with_flaws():
    env = Env()
    env.bid(1, 900)
    env.bid(2, 950)
    env.run_to(Phase.CLOSED)
    r = env.tender.result
    assert r["status"] == "adjudicado_com_vicio"
    assert set(r["atos_nao_praticados"]) >= {"negociacao", "habilitacao"}
