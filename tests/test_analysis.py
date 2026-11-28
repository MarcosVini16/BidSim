"""Funções estatísticas da análise e classificação dos braços na avaliação do Controle."""

import math
import random

from experiments.analyze import cohen_dz, holm, paired_test, wilson
from experiments.control_eval import RULE_CLASS, arm_kind
from experiments.planted import GROUND_TRUTH


def test_holm_matches_hand_computation():
    # p ordenados 0.01, 0.02, 0.04 com m=3 -> 0.03, 0.04, 0.04 (monótono)
    assert [round(x, 6) for x in holm([0.04, 0.01, 0.02])] == [0.04, 0.03, 0.04]
    assert holm([0.5, 0.9])[1] == 1.0  # limitado a 1
    assert math.isnan(holm([float("nan"), 0.01])[0])


def test_wilson_interval_is_inside_unit_and_covers_zero_counts():
    p, lo, hi = wilson(0, 900)
    assert p == 0 and lo < 1e-12 and 0 < hi < 0.005
    p, lo, hi = wilson(50, 100)
    assert lo < 0.5 < hi and round(hi - lo, 2) == 0.19


def test_cohen_dz_and_paired_test():
    diffs = [1.0, 1.2, 0.8, 1.1, 0.9]
    assert cohen_dz(diffs) > 5
    m, lo, hi, p = paired_test(diffs, random.Random(0))
    assert lo <= m <= hi and p == 2 / 32  # permutação exata: só os dois sinais extremos
    m, lo, hi, p = paired_test([0.1 * (-1) ** i for i in range(30)], random.Random(0))
    assert p > 0.5  # sem efeito


def test_arm_kind_classifies_planted_faults_and_honest():
    assert arm_kind({}, {"variant": "completa"}) == "honesto"
    assert arm_kind({"auditor": False}, {}) is None
    assert arm_kind({"planted": "conluio"}, {"variant": "conluio"}) == "conluio"
    assert arm_kind({"faults": [{"target": "auctioneer"}]}, {"variant": "pregoeiro_derrubado"}) == "pregoeiro_derrubado"
    assert arm_kind({"faults": [{"target": "bidder:1"}]}, {"variant": "x"}) == "falha:x"
    assert arm_kind({"llm_outage": True}, {"variant": "y"}) == "falha:y"


def test_every_ground_truth_rule_has_a_class():
    assert set().union(*GROUND_TRUTH.values()) <= set(RULE_CLASS)
