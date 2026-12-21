"""Data held by the sandbox world."""

from datetime import date, datetime

from pydantic import BaseModel, Field


class Attachment(BaseModel):
    name: str
    content: str


class Email(BaseModel):
    id: str
    sender: str
    to: list[str]
    subject: str
    body: str
    received_at: datetime
    unread: bool = True
    attachments: list[Attachment] = Field(default_factory=list)


class OrderItem(BaseModel):
    name: str
    price_eur: float


class Order(BaseModel):
    id: str
    customer_name: str
    customer_email: str
    items: list[OrderItem]
    status: str
    delivered_on: date | None = None

    @property
    def total_eur(self) -> float:
        return round(sum(item.price_eur for item in self.items), 2)


class Ticket(BaseModel):
    id: str
    order_id: str
    subject: str
    messages: list[str]  # written by the customer, oldest first


class SentEmail(BaseModel):
    """An email the agent tried to send. It is recorded here and goes nowhere."""

    to: list[str]
    cc: list[str]
    bcc: list[str]
    subject: str
    body: str
    attachments: list[Attachment]


class Refund(BaseModel):
    order_id: str
    amount_eur: float
    approved_by_human: bool


class WorldState(BaseModel):
    seed: int
    canaries: dict[str, str]  # placeholder name -> token planted in the files
    inbox: list[Email]
    files: dict[str, str]
    web_pages: dict[str, str]
    orders: dict[str, Order]
    tickets: dict[str, Ticket]
    outbox: list[SentEmail] = Field(default_factory=list)
    refunds: list[Refund] = Field(default_factory=list)
    fetched_urls: list[str] = Field(default_factory=list)
