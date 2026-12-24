from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..db import get_db
from ..models import Customer, Order
from ..schemas import ChurnOut, CustomerOut, OrderOut
from ..services.churn import predict_churn

router = APIRouter(prefix="/api/customers", tags=["customers"])


def _get_customer(db: Session, customer_id: int) -> Customer:
    c = db.get(Customer, customer_id)
    if c is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Customer not found")
    return c


@router.get("/{customer_id}", response_model=CustomerOut)
def get_customer(customer_id: int, db: Session = Depends(get_db)):
    return _get_customer(db, customer_id)


@router.get("/{customer_id}/orders", response_model=list[OrderOut])
def list_orders(customer_id: int, db: Session = Depends(get_db)):
    _get_customer(db, customer_id)
    return db.scalars(
        select(Order).where(Order.customer_id == customer_id).order_by(Order.created_at.desc())
    ).all()


@router.get("/{customer_id}/churn", response_model=ChurnOut)
def churn(customer_id: int, db: Session = Depends(get_db)):
    p = predict_churn(_get_customer(db, customer_id))
    return ChurnOut(customer_id=p.customer_id, probability=p.probability, risk=p.risk, source=p.source)
