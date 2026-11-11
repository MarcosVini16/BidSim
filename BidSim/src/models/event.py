from typing import Any, Literal

from pydantic import BaseModel


class Bid(BaseModel):
    price: float


class BidResponse(BaseModel):
    accepted: bool
    price: float | None


class Event(BaseModel):
    """Evento canônico da ata.

    - ``content`` aceita qualquer payload serializável (Bid, TenderNotice, placar, resultado...).
    - ``rationale`` pode ser texto livre ou um dicionário estruturado. Ele só é entregue
      a assinantes com nível ``audit``; os demais recebem uma cópia com rationale vazio.
    """

    evt_id: int
    tender_id: int = 0
    tick: int
    phase: str
    agent_id: int
    topic: str
    action: str
    content: Any = None
    rationale: str | dict = ""
    visibility: Literal["public", "audit"] = "public"
    in_reply_to: int | None = None


def validate_bid(bid: Bid) -> bool:
    """Validate a bid based on its price.

    Args:
        bid (Bid): The bid to be validated.

    Returns:
        bool: True if the bid is valid, False otherwise.
    """
    return bid.price > 0


def bid_price(content: Any) -> float | None:
    """Extrai o valor de um lance, aceitando ``Bid``, dict ``{"price": x}`` ou número."""
    if isinstance(content, Bid):
        return content.price
    if isinstance(content, dict) and "price" in content:
        return float(content["price"])
    if isinstance(content, (int, float)) and not isinstance(content, bool):
        return float(content)
    return None
