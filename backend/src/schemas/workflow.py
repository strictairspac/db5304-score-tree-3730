from typing import Any

from pydantic import BaseModel, Field


class LoginForm(BaseModel):
    username: str = Field(min_length=1, max_length=40)
    password: str = Field(min_length=1, max_length=128)


class CaseForm(BaseModel):
    title: str = Field(min_length=1, max_length=120)
    payload: dict[str, Any]


class ReviewForm(BaseModel):
    note: str = Field(min_length=1, max_length=500)


class ClaimForm(BaseModel):
    start_no: int = Field(ge=1, le=999_999_999)
    end_no: int = Field(ge=1, le=999_999_999)
    quantity: int = Field(ge=1, le=10_000)
    request_key: str = Field(min_length=8, max_length=36)


class RegistryRow(BaseModel):
    number: int = Field(ge=1, le=999_999_999)
    title: str = Field(min_length=1, max_length=120)
    available_copies: int = Field(ge=0, le=9999)


class RegisterForm(BaseModel):
    scores: list[RegistryRow] = Field(min_length=1, max_length=10_000)


class CatalogQuery(BaseModel):
    start_no: int = Field(ge=1, le=999_999_999)
    end_no: int = Field(ge=1, le=999_999_999)
