"""Schemas for the one-time login code."""

from pydantic import BaseModel, Field


class LoginCodeStatus(BaseModel):
    """Whether sign-in asks for a code, and how many recovery codes are unused."""

    enabled: bool
    recovery_codes_left: int = 0


class PasswordProof(BaseModel):
    """The current password, asked again before the second step is set up."""

    password: str


class LoginCodeEnrolment(BaseModel):
    """What goes into the authenticator app."""

    secret: str
    uri: str
    qr: str | None = None


class LoginCodeAnswer(BaseModel):
    """A code from the app, or a recovery code."""

    code: str = Field(min_length=6, max_length=32)


class RecoveryCodes(BaseModel):
    """The recovery codes, shown once."""

    recovery_codes: list[str]


class LoginCodeOff(PasswordProof, LoginCodeAnswer):
    """Switching the code off takes the password and a code."""
