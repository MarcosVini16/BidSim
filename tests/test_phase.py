from src.phase import Phase, get_next_phase


def test_get_next_phase():
    assert get_next_phase(Phase.PUBLICATION, "deadline_expired") == Phase.PROPOSAL
    assert get_next_phase(Phase.PROPOSAL, "deadline_expired") == Phase.DISPUTE
    assert get_next_phase(Phase.PROPOSAL, "no_proposals") == Phase.CLOSED
    assert get_next_phase(Phase.DISPUTE, "deadline_expired") == Phase.JUDGEMENT
    assert get_next_phase(Phase.JUDGEMENT, "judgement_complete") == Phase.CLOSED
    assert get_next_phase(Phase.JUDGEMENT, "deadline_expired") == Phase.CLOSED
    assert get_next_phase(Phase.PUBLICATION, "invalid_event") == Phase.NULL
