"""
backend/modules/exams/schemas.py
Pydantic v2 Request/Response Validation Schemas for Module 3: Examinations.
"""
from typing import Optional, Literal
from pydantic import BaseModel, Field, ConfigDict, field_validator, model_validator


class AssessmentComponentCreateSchema(BaseModel):
    model_config = ConfigDict(extra="ignore")

    id: Optional[int] = None
    title: str = Field(..., min_length=1, max_length=100)
    component_type: Literal["INTERNAL", "EXTERNAL", "PRACTICAL"]
    weight_percent: float = Field(..., gt=0.0, le=100.0)
    max_score: float = Field(..., gt=0.0)


class AssessmentComponentUpdateSchema(BaseModel):
    model_config = ConfigDict(extra="ignore")

    id: Optional[int] = None
    title: Optional[str] = Field(None, min_length=1, max_length=100)
    component_type: Optional[Literal["INTERNAL", "EXTERNAL", "PRACTICAL"]] = None
    weight_percent: Optional[float] = Field(None, gt=0.0, le=100.0)
    max_score: Optional[float] = Field(None, gt=0.0)


class MarksDraftEntry(BaseModel):
    model_config = ConfigDict(extra="ignore")

    student_id: int = Field(..., ge=1)
    raw_score: Optional[float] = None
    score: Optional[float] = None

    @model_validator(mode="after")
    def resolve_raw_score(self):
        if self.raw_score is None:
            if self.score is not None:
                self.raw_score = self.score
            else:
                raise ValueError("raw_score or score is required.")
        return self


class MarksDraftBulkSchema(BaseModel):
    model_config = ConfigDict(extra="ignore")

    component_id: int = Field(..., ge=1)
    entries: list[MarksDraftEntry] = Field(..., min_length=1)


class ExamScheduleCreateSchema(BaseModel):
    model_config = ConfigDict(extra="ignore")

    allocation_id: int = Field(..., ge=1)
    exam_date: str = Field(..., pattern=r"^\d{4}-\d{2}-\d{2}$")
    start_time: str = Field(..., pattern=r"^\d{2}:\d{2}$")
    end_time: str = Field(..., pattern=r"^\d{2}:\d{2}$")
    room: str = Field(..., min_length=1, max_length=50)
    exam_type: Literal["INTERNAL", "END_SEMESTER", "PRACTICAL"] = "END_SEMESTER"


class MarksUnlockSchema(BaseModel):
    model_config = ConfigDict(extra="ignore")

    allocation_id: int = Field(..., ge=1)
    component_id: Optional[int] = None
    reason: str = Field(..., min_length=3, max_length=500)

    @field_validator("reason")
    @classmethod
    def validate_non_empty(cls, v: str) -> str:
        s = v.strip()
        if len(s) < 3:
            raise ValueError("Reason must be at least 3 non-whitespace characters.")
        return s


class MarksModerateSchema(BaseModel):
    model_config = ConfigDict(extra="ignore")

    moderated_score: float = Field(..., ge=0.0)
    reason: str = Field(..., min_length=3, max_length=500)

    @field_validator("reason")
    @classmethod
    def validate_non_empty(cls, v: str) -> str:
        s = v.strip()
        if len(s) < 3:
            raise ValueError("Reason must be at least 3 non-whitespace characters.")
        return s


class ResultsPublishSchema(BaseModel):
    model_config = ConfigDict(extra="ignore")

    semester_id: int = Field(..., ge=1)
    program_id: Optional[int] = None


class VerificationRequestPublicSchema(BaseModel):
    model_config = ConfigDict(extra="ignore")

    roll_number: Optional[str] = None
    student_institutional_id: Optional[str] = None
    requester_org: Optional[str] = None
    requester_organization: Optional[str] = None
    requester_name: Optional[str] = None
    requester_email: str = Field(..., min_length=5, max_length=255)
    purpose: Optional[str] = None

    @model_validator(mode="after")
    def resolve_fields(self):
        if not self.roll_number and self.student_institutional_id:
            self.roll_number = self.student_institutional_id
        if not self.requester_org and self.requester_organization:
            self.requester_org = self.requester_organization
        if not self.roll_number:
            raise ValueError("roll_number or student_institutional_id is required.")
        if not self.requester_org:
            raise ValueError("requester_org or requester_organization is required.")
        return self


class VerificationProcessSchema(BaseModel):
    model_config = ConfigDict(extra="ignore")

    status: Literal["VERIFIED", "REJECTED"]
    remarks: Optional[str] = Field(None, max_length=500)
