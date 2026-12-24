from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..db import get_db
from ..models import Action, ActionStatus
from ..schemas import ActionOut, Decision
from ..services.actions import ActionError, decide

router = APIRouter(prefix="/api/actions", tags=["actions"])


def _get_action(db: Session, action_id: int) -> Action:
    action = db.get(Action, action_id)
    if action is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Action not found")
    return action


@router.get("", response_model=list[ActionOut])
def list_actions(pending_only: bool = False, db: Session = Depends(get_db)):
    q = select(Action).order_by(Action.id.desc())
    if pending_only:
        q = q.where(Action.status == ActionStatus.PENDING)
    return db.scalars(q).all()


@router.post("/{action_id}/approve", response_model=ActionOut)
def approve(action_id: int, body: Decision, db: Session = Depends(get_db)):
    try:
        return decide(
            db,
            _get_action(db, action_id),
            approve=True,
            reviewer=body.reviewer,
            edited_message=body.edited_message,
        )
    except ActionError as e:
        raise HTTPException(status.HTTP_409_CONFLICT, str(e)) from e


@router.post("/{action_id}/reject", response_model=ActionOut)
def reject(action_id: int, body: Decision, db: Session = Depends(get_db)):
    try:
        return decide(db, _get_action(db, action_id), approve=False, reviewer=body.reviewer, note=body.note)
    except ActionError as e:
        raise HTTPException(status.HTTP_409_CONFLICT, str(e)) from e
