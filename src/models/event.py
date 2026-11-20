from typing import Any, Literal

from pydantic import BaseModel, ConfigDict

from src.models.acts import Bid

__all__ = ["Bid", "Event", "bid_price"]


class Event(BaseModel):
    """Evento canônico da ata.

    - ``action`` é o ato comunicativo; tem de existir no catálogo (``src/models/acts.py``).
    - ``content`` segue o schema do ato (validado pelo barramento para atos de agentes).
    - ``rationale`` (texto ou dicionário) só é entregue a assinantes de nível ``audit``;
      os demais recebem uma cópia com rationale vazio.
    - ``recipient``: em atos privados, só o destinatário (e a auditoria) recebe o evento.
    - ``conversation_id``: identifica a conversa (negociação, diligência, habilitação).
    - ``in_reply_to``: referência causal para auditoria, não canal.

    Imutável (``frozen``): ninguém altera um evento recebido; o barramento entrega a cada
    destinatário uma cópia profunda independente.
    """

    model_config = ConfigDict(frozen=True)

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
    recipient: int | None = None
    conversation_id: str | None = None
    in_reply_to: int | None = None


def bid_price(content: Any) -> float | None:
    """Extrai o valor de um lance já validado (``Bid`` ou dict ``{"price": x}``).

    Retorna ``None`` para qualquer conteúdo fora do schema (NaN, texto, campos extras...).
    """
    if isinstance(content, Bid):
        return content.price
    try:
        return Bid.model_validate(content).price
    except Exception:
        return None
