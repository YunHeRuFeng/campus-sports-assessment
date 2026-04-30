from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field


class StudentCreate(BaseModel):
    student_no: str | None = Field(default=None, max_length=64)
    name: str = Field(min_length=1, max_length=64)
    gender: str | None = Field(default="unknown", max_length=16)
    height_cm: float | None = None
    weight_kg: float | None = None
    notes: str | None = None


class StudentUpdate(BaseModel):
    student_no: str | None = Field(default=None, max_length=64)
    name: str | None = Field(default=None, min_length=1, max_length=64)
    gender: str | None = Field(default=None, max_length=16)
    height_cm: float | None = None
    weight_kg: float | None = None
    notes: str | None = None


class StudentOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    class_id: str
    student_no: str | None
    name: str
    gender: str | None
    height_cm: float | None
    weight_kg: float | None
    notes: str | None = None
    latest_score: float | None = None
    latest_grade: str | None = None
    created_at: datetime | None = None
    updated_at: datetime | None = None


class StudentBrief(BaseModel):
    id: str
    student_no: str | None
    name: str


class StudentHistoryRecord(BaseModel):
    result_id: str
    session_id: str
    sport_name: str
    created_at: datetime
    total_score: float
    grade: str
    summary: str | None


class StudentHistoryOut(BaseModel):
    student: StudentBrief
    records: list[StudentHistoryRecord]
