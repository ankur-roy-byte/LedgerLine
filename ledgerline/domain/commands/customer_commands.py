"""Customer commands."""
from __future__ import annotations

import uuid
from dataclasses import dataclass


@dataclass(frozen=True, kw_only=True)
class RegisterCustomer:
    email: str
    full_name: str


@dataclass(frozen=True, kw_only=True)
class UpdateEmail:
    customer_id: uuid.UUID
    email: str


@dataclass(frozen=True, kw_only=True)
class AddPhone:
    customer_id: uuid.UUID
    phone: str


@dataclass(frozen=True, kw_only=True)
class UpdateAddress:
    customer_id: uuid.UUID
    address: str


# --- KYC commands ---
@dataclass(frozen=True, kw_only=True)
class SubmitKycDocuments:
    customer_id: uuid.UUID
    document_refs: list[str]


@dataclass(frozen=True, kw_only=True)
class VerifyKyc:
    customer_id: uuid.UUID
    verified_by: str


@dataclass(frozen=True, kw_only=True)
class RejectKyc:
    customer_id: uuid.UUID
    reason: str


@dataclass(frozen=True, kw_only=True)
class RequestKycResubmission:
    customer_id: uuid.UUID
    reason: str
