"""
backend/modules/finance/schemas.py
Pydantic v2 Request/Response Validation Schemas for Module 4: Finance & Requests.
"""
from typing import Optional, Literal
from pydantic import BaseModel, Field, ConfigDict, field_validator, model_validator


class PaymentInitiateSchema(BaseModel):
    model_config = ConfigDict(extra="ignore")

    ledger_id: int = Field(..., ge=1)
    amount: float = Field(..., gt=0.0)
    payment_method: Literal["UPI", "CARD", "NETBANKING"]


class FeeLedgerCreateSchema(BaseModel):
    model_config = ConfigDict(extra="ignore")

    student_id: Optional[int] = Field(None, ge=1)
    program_id: Optional[int] = Field(None, ge=1)
    semester_id: int = Field(..., ge=1)
    fee_category: str = Field(..., min_length=2, max_length=50)
    amount_due: float = Field(..., gt=0.0)
    due_date: str = Field(..., pattern=r"^\d{4}-\d{2}-\d{2}$")

    @model_validator(mode="after")
    def check_target_specified(self):
        if not self.student_id and not self.program_id:
            raise ValueError("Must specify either 'student_id' for individual or 'program_id' for bulk assignment.")
        return self


class FeeLedgerAdjustSchema(BaseModel):
    model_config = ConfigDict(extra="ignore")

    amount_due: Optional[float] = Field(None, ge=0.0)
    status: Optional[Literal["WAIVED", "UNPAID", "PAID", "PARTIAL"]] = None
    reason: str = Field(..., min_length=3, max_length=500)

    @field_validator("reason")
    @classmethod
    def validate_non_empty(cls, v: str) -> str:
        s = v.strip()
        if len(s) < 3:
            raise ValueError("Reason must be at least 3 non-whitespace characters.")
        return s


class StudentRequestCreateSchema(BaseModel):
    model_config = ConfigDict(extra="ignore")

    request_type: Literal["BONAFIDE", "REVALUATION", "DUPLICATE_ID", "LEAVE"]
    details: str = Field(..., min_length=3, max_length=1000)

    @field_validator("details")
    @classmethod
    def validate_non_empty(cls, v: str) -> str:
        s = v.strip()
        if len(s) < 3:
            raise ValueError("Details must be at least 3 non-whitespace characters.")
        return s


class StudentRequestReviewSchema(BaseModel):
    model_config = ConfigDict(extra="ignore")

    status: Literal["APPROVED", "REJECTED", "COMPLETED"]
    reviewer_notes: Optional[str] = Field(None, max_length=500)
