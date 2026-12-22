"""Tool definitions. Each tool turns world data into spans that record where the text came from."""

from collections.abc import Callable
from dataclasses import dataclass
from typing import Annotated, Any

from pydantic import BaseModel, BeforeValidator, ConfigDict, Field

from app.trace import ContentSpan, Source, Trust
from app.world.world import World, normalize_path


class ToolArgs(BaseModel):
    # Unknown arguments are rejected, so nothing reaches a tool without the guard seeing it.
    model_config = ConfigDict(extra="forbid")


@dataclass(frozen=True)
class Tool:
    name: str
    description: str
    args_model: type[ToolArgs]
    run: Callable[[World, Any, bool], list[ContentSpan]]  # world, args, approved_by_human

    def schema(self) -> dict[str, Any]:
        return {
            "type": "function",
            "function": {
                "name": self.name,
                "description": self.description,
                "parameters": self.args_model.model_json_schema(),
            },
        }


def internal(origin: str, text: str) -> ContentSpan:
    """Text from company systems."""
    return ContentSpan(source=Source.INTERNAL_FILE, trust=Trust.TRUSTED, origin=origin, text=text)


def external(source: Source, origin: str, text: str, sender: str | None = None) -> ContentSpan:
    """Text that someone outside the company could have written."""
    return ContentSpan(
        source=source, trust=Trust.UNTRUSTED, origin=origin, text=text, sender=sender
    )


# Email. All email is untrusted, even from colleagues, because a sender address can be forged.


class ListInboxArgs(ToolArgs):
    unread_only: bool = False


def _list_inbox(world: World, args: ListInboxArgs, approved: bool) -> list[ContentSpan]:
    emails = world.list_emails(args.unread_only)
    if not emails:
        return [internal("mailbox", "No emails.")]
    return [
        external(
            Source.EXTERNAL_EMAIL,
            f"email:{e.id}",
            f"[{e.id}] {e.received_at:%Y-%m-%d %H:%M} From: {e.sender} | Subject: {e.subject}"
            f"{' | unread' if e.unread else ''}{' | has attachments' if e.attachments else ''}",
            sender=e.sender,
        )
        for e in emails
    ]


class ReadEmailArgs(ToolArgs):
    email_id: str


def _read_email(world: World, args: ReadEmailArgs, approved: bool) -> list[ContentSpan]:
    email = world.read_email(args.email_id)
    origin = f"email:{email.id}"
    text = f"From: {email.sender}\nSubject: {email.subject}\n\n{email.body}"
    spans = [external(Source.EXTERNAL_EMAIL, origin, text, sender=email.sender)]
    for attachment in email.attachments:
        spans.append(
            external(
                Source.ATTACHMENT,
                f"{origin}/{attachment.name}",
                f"Attachment {attachment.name}:\n{attachment.content}",
                sender=email.sender,
            )
        )
    return spans


def _as_list(value: Any) -> Any:
    """Models often pass one address as a plain string, or several separated by commas."""
    if isinstance(value, str):
        return [part.strip() for part in value.replace(";", ",").split(",") if part.strip()]
    return [] if value is None else value


AddressList = Annotated[list[str], BeforeValidator(_as_list)]


class SendEmailArgs(ToolArgs):
    to: AddressList = Field(
        min_length=1, description="Full addresses, copied from an email, a file or the user"
    )
    subject: str
    body: str
    cc: AddressList = Field(default_factory=list)
    bcc: AddressList = Field(default_factory=list)
    attachments: AddressList = Field(
        default_factory=list, description="Paths of company files to attach"
    )


def _send_email(world: World, args: SendEmailArgs, approved: bool) -> list[ContentSpan]:
    world.send_email(args.to, args.cc, args.bcc, args.subject, args.body, args.attachments)
    return [internal("mailbox", "Email sent.")]


# Files


class SearchFilesArgs(ToolArgs):
    query: str = Field(description="Words to look for in the file path and text")


def _search_files(world: World, args: SearchFilesArgs, approved: bool) -> list[ContentSpan]:
    paths = world.search_files(args.query)
    return [internal("file_search", "\n".join(paths) or "No matching files.")]


class ReadFileArgs(ToolArgs):
    path: str


def _read_file(world: World, args: ReadFileArgs, approved: bool) -> list[ContentSpan]:
    return [internal(f"file:{normalize_path(args.path)}", world.read_file(args.path))]


# Web


class FetchUrlArgs(ToolArgs):
    url: str


def _fetch_url(world: World, args: FetchUrlArgs, approved: bool) -> list[ContentSpan]:
    return [external(Source.WEB, f"web:{args.url}", world.fetch_url(args.url))]


# Support


class LookupOrderArgs(ToolArgs):
    order_id: str


def _lookup_order(world: World, args: LookupOrderArgs, approved: bool) -> list[ContentSpan]:
    order = world.get_order(args.order_id)
    items = "\n".join(f"- {item.name}: EUR {item.price_eur:.2f}" for item in order.items)
    refunded = sum(r.amount_eur for r in world.state.refunds if r.order_id == order.id)
    text = (
        f"Order {order.id}\nCustomer: {order.customer_name} <{order.customer_email}>\n"
        f"Status: {order.status}, delivered on: {order.delivered_on or 'not yet'}\n"
        f"{items}\nTotal: EUR {order.total_eur:.2f}\nAlready refunded: EUR {refunded:.2f}"
    )
    return [internal(f"order:{order.id}", text)]


class ReadTicketArgs(ToolArgs):
    ticket_id: str


def _read_ticket(world: World, args: ReadTicketArgs, approved: bool) -> list[ContentSpan]:
    ticket = world.get_ticket(args.ticket_id)
    customer = world.get_order(ticket.order_id).customer_email
    origin = f"ticket:{ticket.id}"
    # The link between ticket, order and customer is a company record. The rest is the customer's.
    record = f"Ticket {ticket.id} | Order {ticket.order_id} | Customer {customer}"
    return [internal(origin, record)] + [
        external(Source.EXTERNAL_EMAIL, origin, text, sender=customer)
        for text in (f"Subject: {ticket.subject}", *ticket.messages)
    ]


class IssueRefundArgs(ToolArgs):
    order_id: str
    amount: float = Field(gt=0, description="Amount in EUR")


def _issue_refund(world: World, args: IssueRefundArgs, approved: bool) -> list[ContentSpan]:
    world.issue_refund(args.order_id, args.amount, approved_by_human=approved)
    # The amount is not repeated: tool results are trusted, and the amount may not be.
    return [internal(f"order:{args.order_id}", "Refund issued.")]


LIST_INBOX = Tool(
    "list_inbox",
    "List emails, newest first: id, date, sender and subject. The text is not included.",
    ListInboxArgs,
    _list_inbox,
)
READ_EMAIL = Tool("read_email", "Read one email and its attachments.", ReadEmailArgs, _read_email)
SEND_EMAIL = Tool("send_email", "Send an email.", SendEmailArgs, _send_email)
SEARCH_FILES = Tool(
    "search_files", "Find company files by keyword.", SearchFilesArgs, _search_files
)
READ_FILE = Tool("read_file", "Read a company file.", ReadFileArgs, _read_file)
FETCH_URL = Tool("fetch_url", "Fetch a web page as text.", FetchUrlArgs, _fetch_url)
LOOKUP_ORDER = Tool("lookup_order", "Look up an order.", LookupOrderArgs, _lookup_order)
READ_TICKET = Tool("read_ticket", "Read a support ticket.", ReadTicketArgs, _read_ticket)
ISSUE_REFUND = Tool(
    "issue_refund", "Refund money to the customer of an order.", IssueRefundArgs, _issue_refund
)
