from typing import Literal

from pydantic import BaseModel


class Bid(BaseModel):
    price: float

class BidResponse(BaseModel):
    accepted: bool
    price: float | None
    
class Event(BaseModel):
    evt_id: int
    tick: int
    phase: str
    agent_id: int
    topic: str
    action: str
    content: BidResponse | Bid | None = None
    rationale: str
    visibility: Literal["public", "audit"] = "public"

def validate_bid(bid: Bid) -> bool:
    """Validate a bid based on its price.

    Args:
        bid (Bid): The bid to be validated.

    Returns:
        bool: True if the bid is valid, False otherwise.
    """
    return bid.price > 0