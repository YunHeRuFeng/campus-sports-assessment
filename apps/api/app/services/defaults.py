from sqlalchemy.orm import Session

from app.core.config import settings
from app.models.entities import User


def get_default_teacher_id(db: Session) -> str:
    user = db.get(User, settings.demo_teacher_id)
    if user is not None:
        return user.id

    user = db.query(User).filter(User.role == "teacher").first()
    if user is not None:
        return user.id

    user = User(
        id=settings.demo_teacher_id,
        username=settings.demo_teacher_username,
        display_name="体育教师",
        password_hash="mvp-demo-password-hash",
        role="teacher",
    )
    db.add(user)
    db.flush()
    return user.id
