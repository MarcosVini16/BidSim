from pydantic import BaseModel


class TenderNotice(BaseModel):
    id: int
    title: str
    description: str
    benchmark_price: float
    minimum_decrement: float
