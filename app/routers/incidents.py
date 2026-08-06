import logging
from datetime import datetime

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.database import get_database_session
from app.models import Incident
from app.schemas import (
    AlertmanagerWebhook,
    AlertWebhookResponse,
    IncidentResponse,
)


logger = logging.getLogger("aegisops.incidents")

router = APIRouter(
    prefix="/api/v1",
    tags=["incidents"],
)


def normalize_ends_at(
    ends_at: datetime | None,
) -> datetime | None:
    if ends_at is None or ends_at.year <= 1:
        return None

    return ends_at


@router.post(
    "/alerts/alertmanager",
    response_model=AlertWebhookResponse,
    status_code=status.HTTP_202_ACCEPTED,
)
def receive_alertmanager_webhook(
    payload: AlertmanagerWebhook,
    database_session: Session = Depends(get_database_session),
):
    created_count = 0
    updated_count = 0

    for alert in payload.alerts:
        query = select(Incident).where(
            Incident.fingerprint == alert.fingerprint,
        )
        incident = database_session.scalar(query)

        alert_name = alert.labels.get(
            "alertname",
            "UnknownAlert",
        )
        severity = alert.labels.get(
            "severity",
            "unknown",
        )
        service = alert.labels.get(
            "service",
            "unknown",
        )
        summary = alert.annotations.get(
            "summary",
            "",
        )
        description = alert.annotations.get(
            "description",
            "",
        )
        ends_at = normalize_ends_at(alert.ends_at)

        if incident is None:
            incident = Incident(
                fingerprint=alert.fingerprint,
                alert_name=alert_name,
                status=alert.status,
                severity=severity,
                service=service,
                summary=summary,
                description=description,
                labels=alert.labels,
                annotations=alert.annotations,
                starts_at=alert.starts_at,
                ends_at=ends_at,
                generator_url=alert.generator_url,
            )

            database_session.add(incident)
            database_session.flush()
            created_count += 1

        else:
            incident.alert_name = alert_name
            incident.status = alert.status
            incident.severity = severity
            incident.service = service
            incident.summary = summary
            incident.description = description
            incident.labels = alert.labels
            incident.annotations = alert.annotations
            incident.starts_at = alert.starts_at
            incident.ends_at = ends_at
            incident.generator_url = alert.generator_url

            updated_count += 1

    database_session.commit()

    logger.info(
        "Alertmanager webhook processed",
        extra={
            "event": "alertmanager_webhook_processed",
            "alert_status": payload.status,
            "alerts_received": len(payload.alerts),
            "incidents_created": created_count,
            "incidents_updated": updated_count,
        },
    )

    return AlertWebhookResponse(
        received=len(payload.alerts),
        created=created_count,
        updated=updated_count,
    )


@router.get(
    "/incidents",
    response_model=list[IncidentResponse],
)
def list_incidents(
    incident_status: str | None = Query(
        default=None,
        alias="status",
    ),
    limit: int = Query(
        default=100,
        ge=1,
        le=500,
    ),
    database_session: Session = Depends(get_database_session),
):
    query = select(Incident).order_by(
        Incident.received_at.desc(),
    )

    if incident_status is not None:
        query = query.where(
            Incident.status == incident_status,
        )

    query = query.limit(limit)
    incidents = database_session.scalars(query).all()

    return incidents


@router.get(
    "/incidents/{incident_id}",
    response_model=IncidentResponse,
)
def get_incident(
    incident_id: int,
    database_session: Session = Depends(get_database_session),
):
    incident = database_session.get(
        Incident,
        incident_id,
    )

    if incident is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Incident not found",
        )

    return incident