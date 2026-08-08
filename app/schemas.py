from datetime import datetime
from decimal import Decimal
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field


class ProductCreate(BaseModel):
    name: str = Field(
        min_length=1,
        max_length=100,
    )

    price: Decimal = Field(
        gt=0,
        max_digits=10,
        decimal_places=2,
    )


class ProductResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str
    price: Decimal
    created_at: datetime


class OrderCreate(BaseModel):
    product_id: int = Field(
        gt=0,
    )

    quantity: int = Field(
        gt=0,
        le=100,
    )


class OrderResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    product_id: int
    quantity: int
    status: str
    created_at: datetime


class AlertmanagerAlert(BaseModel):
    model_config = ConfigDict(populate_by_name=True)

    status: Literal["firing", "resolved"]
    labels: dict[str, str] = Field(default_factory=dict)
    annotations: dict[str, str] = Field(default_factory=dict)

    starts_at: datetime = Field(
        alias="startsAt",
    )

    ends_at: datetime | None = Field(
        default=None,
        alias="endsAt",
    )

    generator_url: str | None = Field(
        default=None,
        alias="generatorURL",
    )

    fingerprint: str = Field(
        min_length=1,
        max_length=128,
    )


class AlertmanagerWebhook(BaseModel):
    model_config = ConfigDict(populate_by_name=True)

    version: str | None = None
    status: Literal["firing", "resolved"]
    receiver: str | None = None

    group_key: str | None = Field(
        default=None,
        alias="groupKey",
    )

    group_labels: dict[str, str] = Field(
        default_factory=dict,
        alias="groupLabels",
    )

    common_labels: dict[str, str] = Field(
        default_factory=dict,
        alias="commonLabels",
    )

    common_annotations: dict[str, str] = Field(
        default_factory=dict,
        alias="commonAnnotations",
    )

    external_url: str | None = Field(
        default=None,
        alias="externalURL",
    )

    alerts: list[AlertmanagerAlert]


class AlertWebhookResponse(BaseModel):
    received: int
    created: int
    updated: int


class IncidentResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    fingerprint: str
    alert_name: str
    status: str
    severity: str
    service: str
    summary: str
    description: str
    labels: dict[str, str]
    annotations: dict[str, str]
    starts_at: datetime
    ends_at: datetime | None
    generator_url: str | None
    received_at: datetime
    updated_at: datetime
class InvestigationResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    incident_id: int
    status: Literal[
        "queued",
        "running",
        "completed",
        "failed",
    ]
    analyzer: str
    evidence: dict | None
    diagnosis: str | None
    recommended_actions: list[str] | None
    error_message: str | None
    started_at: datetime | None
    completed_at: datetime | None
    created_at: datetime
    updated_at: datetime