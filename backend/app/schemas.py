import re
from datetime import date
from decimal import Decimal

from pydantic import BaseModel, Field, field_validator

EMAIL_PATTERN = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


class Transaction(BaseModel):
    id: str
    transaction_date: date
    merchant_raw: str
    merchant: str
    amount: Decimal
    currency: str = "INR"
    category: str
    source: str
    payment_method: str = "Credit Card"
    confidence: Decimal = Decimal("0.86")
    is_duplicate: bool = False


class ChatRequest(BaseModel):
    message: str = Field(min_length=1, max_length=2000)
    conversation_id: str | None = None


class TransactionUpdate(BaseModel):
    category: str | None = None
    merchant: str | None = None


class Credentials(BaseModel):
    email: str
    password: str = Field(min_length=8, max_length=128)

    @field_validator("email")
    @classmethod
    def valid_email(cls, value: str) -> str:
        cleaned = value.strip().lower()
        if not EMAIL_PATTERN.match(cleaned):
            raise ValueError("Enter a valid email address")
        return cleaned


class RegisterRequest(Credentials):
    display_name: str = Field(min_length=1, max_length=80)
