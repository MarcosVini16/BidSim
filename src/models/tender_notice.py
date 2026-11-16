from typing import Literal

from pydantic import BaseModel


class TenderNotice(BaseModel):
    """Edital. Com orçamento sigiloso, a versão publicada não traz o valor de referência."""

    id: int
    title: str
    description: str
    benchmark_price: float | None
    minimum_decrement: float
    dispute_mode: Literal["aberto", "fechado"] = "aberto"
    confidential_benchmark: bool = False

    def public_view(self) -> "TenderNotice":
        if self.confidential_benchmark:
            return self.model_copy(update={"benchmark_price": None})
        return self
