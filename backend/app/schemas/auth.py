"""Request and response models for the sign-in routes."""

from typing import Literal

from pydantic import BaseModel


class AuthConfigOut(BaseModel):
    provider: Literal["single", "oauth"]
    provider_name: str | None


class LoginIn(BaseModel):
    email: str
    password: str


class ExchangeIn(BaseModel):
    code: str


class TokenOut(BaseModel):
    access_token: str
    token_type: Literal["bearer"] = "bearer"
    expires_in: int
    email: str
