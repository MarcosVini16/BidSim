from enum import StrEnum


class Phase(StrEnum):
    """Enum representing the different phases of a bidding process."""
    PUBLICATION = "publication" # Publishing the tender notice
    PROPOSAL = "proposal" # Submission of initial proposals by bidders
    DISPUTE = "dispute" # Phase where bidders can make or lower their bids
    JUDGEMENT = "judgement" # Evaluation of proposals and selection of the winning bid
    CLOSED = "closed" # The bidding process is closed and no further actions can be taken
    NULL = "null" # Represents an undefined or uninitialized phase

TRANSITIONS: dict[tuple[Phase, str], Phase] = {
    (Phase.PUBLICATION, "deadline_expired"): Phase.PROPOSAL,
    (Phase.PROPOSAL, "deadline_expired"): Phase.DISPUTE,
    (Phase.PROPOSAL, "no_proposals"): Phase.CLOSED,
    (Phase.DISPUTE, "deadline_expired"): Phase.JUDGEMENT,
    (Phase.JUDGEMENT, "judgement_complete"): Phase.CLOSED,
    (Phase.JUDGEMENT, "deadline_expired"): Phase.CLOSED
}

def get_next_phase(current_phase: Phase, event: str) -> Phase:
    """Get the next phase based on the current phase and an event.

    Args:
        current_phase (Phase): The current phase of the bidding process.
        event (str): The event that triggers a transition to the next phase.

    Returns:
        Phase: The next phase after applying the event to the current phase.
               If no valid transition exists, returns Phase.NULL.
    """
    return TRANSITIONS.get((current_phase, event), Phase.NULL)
