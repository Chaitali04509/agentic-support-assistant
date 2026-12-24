"""Demo data so the app is usable on first start. Skipped if customers exist."""

from datetime import UTC, datetime, timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session

from .models import Customer, Order, Ticket


def seed(db: Session) -> None:
    if db.scalar(select(Customer.id).limit(1)) is not None:
        return
    now = datetime.now(UTC)

    maya = Customer(
        name="Maya Chen",
        email="maya@example.com",
        plan="pro",
        tenure_months=26,
        monthly_spend=120,
        tickets_last_90d=1,
    )
    jordan = Customer(
        name="Jordan Lee",
        email="jordan@example.com",
        plan="basic",
        tenure_months=3,
        monthly_spend=25,
        tickets_last_90d=4,
    )
    sam = Customer(
        name="Sam Patel",
        email="sam@example.com",
        plan="enterprise",
        tenure_months=40,
        monthly_spend=480,
        tickets_last_90d=0,
    )
    db.add_all([maya, jordan, sam])
    db.flush()

    db.add_all(
        [
            Order(
                customer_id=maya.id,
                item="Ceramic pour-over set",
                total=64.00,
                status="delivered",
                tracking_number="1Z999AA10123456784",
                created_at=now - timedelta(days=6),
            ),
            Order(
                customer_id=maya.id,
                item="Coffee grinder",
                total=139.00,
                status="processing",
                created_at=now - timedelta(days=1),
            ),
            Order(
                customer_id=jordan.id,
                item="Wool throw blanket",
                total=89.50,
                status="shipped",
                tracking_number="9400111202555842761234",
                created_at=now - timedelta(days=12),
            ),
            Order(
                customer_id=sam.id,
                item="Office chairs (x10)",
                total=2490.00,
                status="delivered",
                tracking_number="1Z999AA10198765432",
                created_at=now - timedelta(days=20),
            ),
        ]
    )
    db.add_all(
        [
            Ticket(
                customer_id=maya.id,
                subject="Mug arrived cracked",
                body="Hi, the pour-over set arrived today and the dripper is cracked down "
                "the side. Can I get a refund or replacement? Also, can I cancel the "
                "grinder I ordered yesterday? Found one locally.",
            ),
            Ticket(
                customer_id=jordan.id,
                subject="Where is my blanket??",
                body="Ordered almost two weeks ago and tracking hasn't moved in 8 days. "
                "This is the third time I've had to write in. Honestly thinking about "
                "cancelling my account.",
            ),
            Ticket(
                customer_id=sam.id,
                subject="Invoice copy",
                body="Could you resend the invoice for our chair order? Our finance team "
                "needs it for the quarter close.",
            ),
        ]
    )
    db.commit()
