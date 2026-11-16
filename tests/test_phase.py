from src.phase import Phase, get_next_phase


def test_get_next_phase_follows_the_certame_protocol():
    assert get_next_phase(Phase.PUBLICATION, "published") == Phase.PROPOSAL
    assert get_next_phase(Phase.PROPOSAL, "proposals_closed_open") == Phase.DISPUTE
    assert get_next_phase(Phase.PROPOSAL, "proposals_closed_sealed") == Phase.JUDGEMENT
    assert get_next_phase(Phase.PROPOSAL, "no_proposals") == Phase.CLOSED
    assert get_next_phase(Phase.DISPUTE, "dispute_closed") == Phase.JUDGEMENT
    assert get_next_phase(Phase.JUDGEMENT, "adjudicated") == Phase.CONTROL
    assert get_next_phase(Phase.JUDGEMENT, "judgement_timeout") == Phase.CONTROL
    assert get_next_phase(Phase.CONTROL, "audit_complete") == Phase.CLOSED
    assert get_next_phase(Phase.PUBLICATION, "invalid_event") == Phase.NULL
    assert get_next_phase(Phase.DISPUTE, "adjudicated") == Phase.NULL  # não se adjudica na disputa
