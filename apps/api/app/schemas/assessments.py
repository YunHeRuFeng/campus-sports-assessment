from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field


class AssessmentSessionCreate(BaseModel):
    student_id: str
    sport_code: str = Field(default="standing_long_jump", max_length=64)
    title: str | None = Field(default=None, max_length=200)
    recorded_at: datetime | None = None
    teacher_user_id: str | None = None


class AssessmentSessionOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    student_id: str
    sport_code: str
    title: str | None
    recorded_at: datetime | None
    status: str
    created_at: datetime | None = None
    updated_at: datetime | None = None
