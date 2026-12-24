from datetime import datetime
from decimal import Decimal
from typing import Optional
from pydantic import BaseModel, Field, ConfigDict
from app.models import TransactionType, TransactionStatus


# --- Auth & User Schemas ---
class UserCreate(BaseModel):
    email: str = Field(..., min_length=5, max_length=255)
    full_name: str = Field(..., min_length=2, max_length=255)
    password: str = Field(..., min_length=6, max_length=128)


class UserLogin(BaseModel):
    email: str
    password: str


class UserResponse(BaseModel):
    id: int
    email: str
    full_name: str
    created_at: datetime

    model_config = ConfigDict(from_attributes=True)


class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"


# --- Wallet Schemas ---
class WalletCreate(BaseModel):
    currency: str = Field(default="USD", min_length=3, max_length=3)


class WalletResponse(BaseModel):
    id: int
    user_id: int
    currency: str
    balance: Decimal
    created_at: datetime

    model_config = ConfigDict(from_attributes=True)


# --- Transaction Schemas ---
class AmountRequest(BaseModel):
    amount: Decimal = Field(..., gt=0, description="Amount must be strictly greater than zero")
    description: Optional[str] = Field(default=None, max_length=500)


class TransferRequest(BaseModel):
    sender_wallet_id: int
    receiver_wallet_id: int
    amount: Decimal = Field(..., gt=0, description="Amount must be strictly greater than zero")
    idempotency_key: str = Field(..., min_length=4, max_length=255)
    description: Optional[str] = Field(default=None, max_length=500)


class TransactionResponse(BaseModel):
    id: int
    sender_wallet_id: Optional[int]
    receiver_wallet_id: Optional[int]
    amount: Decimal
    tx_type: TransactionType
    status: TransactionStatus
    idempotency_key: Optional[str]
    description: Optional[str]
    created_at: datetime

    model_config = ConfigDict(from_attributes=True)
