from __future__ import annotations

from datetime import datetime

from pydantic import EmailStr, Field, field_validator

from app.schemas.common import InputModel, OutputModel
from app.security.crypto import password_policy_errors


def _check_password(v: str) -> str:
    errors = password_policy_errors(v)
    if errors:
        raise ValueError("Password " + ", ".join(errors))
    return v


class LoginRequest(InputModel):
    email: EmailStr
    password: str = Field(min_length=1, max_length=128)
    remember: bool = False


class OrgRef(OutputModel):
    id: int
    name: str
    code: str
    is_demo: bool


class CentreRef(OutputModel):
    id: int
    name: str
    centre_code: str
    is_active: bool


class UserMe(OutputModel):
    id: int
    name: str
    email: str
    phone: str | None
    role: str
    organization: OrgRef
    centre: CentreRef | None
    must_change_password: bool
    last_login_at: datetime | None


class TokenResponse(OutputModel):
    access_token: str
    token_type: str = "bearer"
    expires_in: int
    user: UserMe


class ForgotPasswordRequest(InputModel):
    email: EmailStr


class ResetPasswordRequest(InputModel):
    token: str = Field(min_length=20, max_length=200)
    new_password: str

    _v = field_validator("new_password")(_check_password)


class ChangePasswordRequest(InputModel):
    current_password: str = Field(min_length=1, max_length=128)
    new_password: str

    _v = field_validator("new_password")(_check_password)


class ProfileUpdate(InputModel):
    name: str = Field(min_length=2, max_length=200)
    phone: str | None = Field(default=None, max_length=40)
