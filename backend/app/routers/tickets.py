from fastapi import APIRouter, Depends, Header, HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from ..agent.runner import run_agent
from ..config import get_settings
from ..db import get_db
from ..models import Customer, Ticket
from ..schemas import AgentRunOut, TicketCreate, TicketDetail, TicketOut

router = APIRouter(prefix="/api/tickets", tags=["tickets"])


def _get_ticket(db: Session, ticket_id: int) -> Ticket:
    ticket = db.get(Ticket, ticket_id)
    if ticket is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Ticket not found")
    return ticket


@router.get("", response_model=list[TicketOut])
def list_tickets(status_filter: str | None = None, db: Session = Depends(get_db)):
    q = select(Ticket).options(selectinload(Ticket.customer)).order_by(Ticket.id.desc())
    if status_filter:
        q = q.where(Ticket.status == status_filter)
    return db.scalars(q).all()


@router.get("/{ticket_id}", response_model=TicketDetail)
def get_ticket(ticket_id: int, db: Session = Depends(get_db)):
    return _get_ticket(db, ticket_id)


@router.post("", response_model=TicketOut, status_code=status.HTTP_201_CREATED)
def create_ticket(
    body: TicketCreate,
    db: Session = Depends(get_db),
    x_webhook_secret: str | None = Header(default=None),
):
    secret = get_settings().webhook_secret
    if secret and x_webhook_secret != secret:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Bad webhook secret")

    customer = db.scalar(select(Customer).where(Customer.email == body.customer_email))
    if customer is None:
        customer = Customer(name=body.customer_email.split("@")[0], email=body.customer_email)
        db.add(customer)
        db.flush()
    ticket = Ticket(customer_id=customer.id, subject=body.subject, body=body.body)
    db.add(ticket)
    db.commit()
    db.refresh(ticket)
    return ticket


@router.post("/{ticket_id}/run", response_model=AgentRunOut)
def run_ticket_agent(ticket_id: int, db: Session = Depends(get_db)):
    ticket = _get_ticket(db, ticket_id)
    return run_agent(db, ticket)
