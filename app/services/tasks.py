from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import Activity


def add_activity(
    db: Session, user_id: int, *, activity_type: str, title: str, reference_id: int
) -> None:
    """Add a line to the student's recent activity. The caller saves it with its own changes."""
    db.add(Activity(user_id=user_id, type=activity_type, title=title, reference_id=reference_id))


def list_activities(db: Session, user_id: int, limit: int) -> list[Activity]:
    query = select(Activity).where(Activity.user_id == user_id)
    query = query.order_by(Activity.created_at.desc(), Activity.id.desc())
    return list(db.scalars(query.limit(limit)))
