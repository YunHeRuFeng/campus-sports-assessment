from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field


class ClassCreate(BaseModel):
    name: str = Field(min_length=1, max_length=100)
    grade: str | None = Field(default=None, max_length=32)
    school_year: str | None = Field(default=None, max_length=32)


class ClassUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=100)
    grade: str | None = Field(default=None, max_length=32)
    school_year: str | None = Field(default=None, max_length=32)


class ClassOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    name: str
    grade: str | None
    school_year: str | None
    student_count: int = 0
    created_at: datetime | None = None
    updated_at: datetime | None = None
