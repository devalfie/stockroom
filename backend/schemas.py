"""Validated request and response models for stockroom API payloads."""

from typing import Literal

from pydantic import BaseModel, Field


class Credentials(BaseModel):
    username: str = Field(min_length=1, max_length=80)
    password: str = Field(min_length=10, max_length=256)


class Bootstrap(Credentials):
    event_name: str | None = Field(default=None, max_length=120)


class EventInput(BaseModel):
    name: str = Field(min_length=1, max_length=120)


class EventStatusInput(BaseModel):
    status: str = Field(pattern="^(OPEN|CLOSED)$")


class EventNotificationTeamInput(BaseModel):
    team_id: str | None = Field(default=None, max_length=64)


class ProductInput(BaseModel):
    sku: str = Field(min_length=1, max_length=80)
    name: str = Field(min_length=1, max_length=120)
    variant: str = Field(min_length=1, max_length=120)
    description: str = Field(default="", max_length=1000)
    barcode: str | None = Field(default=None, max_length=120)


class ProductUpdate(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    variant: str = Field(min_length=1, max_length=120)
    description: str = Field(default="", max_length=1000)
    barcode: str | None = Field(default=None, max_length=120)


class LocationInput(BaseModel):
    location_id: str = Field(min_length=1, max_length=40)
    name: str = Field(min_length=1, max_length=120)


class LocationUpdate(BaseModel):
    name: str = Field(min_length=1, max_length=120)


class OpeningStockInput(BaseModel):
    location_id: str
    sku: str
    quantity: int = Field(ge=0)


class MovementInput(BaseModel):
    from_location: str
    to_location: str
    sku: str
    quantity: int = Field(gt=0)
    notes: str = Field(default="", max_length=1000)


class SaleInput(BaseModel):
    location_id: str
    sku: str
    quantity: int = Field(gt=0)
    notes: str = Field(default="", max_length=1000)


class RequestInput(BaseModel):
    location_id: str
    sku: str
    quantity: int = Field(gt=0)
    notes: str = Field(default="", max_length=1000)


class FulfillInput(BaseModel):
    supplying_location: str


class ThresholdInput(BaseModel):
    quantity: int = Field(ge=0, le=1000000)


class TeamInput(BaseModel):
    name: str = Field(min_length=1, max_length=80)
    description: str = Field(default="", max_length=500)
    permissions: list[
        Literal[
            "VIEW_EVENTS",
            "MANAGE_EVENTS",
            "VIEW_REPORTS",
            "MANAGE_STOCK",
            "RECORD_ACTIVITY",
            "VIEW_NOTIFICATIONS",
            "RECEIVE_NOTIFICATIONS",
        ]
    ] = Field(default_factory=list)


class UserInput(Credentials):
    role: str = Field(pattern="^(ADMIN|MANAGER|STAFF)$")
    team_id: str | None = Field(default=None, max_length=64)


class UserTeamInput(BaseModel):
    team_id: str | None = Field(default=None, max_length=64)


class ClosingCountInput(BaseModel):
    location_id: str
    sku: str
    physical_quantity: int = Field(ge=0)
    notes: str = Field(default="", max_length=1000)
