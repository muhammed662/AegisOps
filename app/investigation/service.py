import logging
from datetime import datetime, timezone

from app.database import SessionLocal
from app.investigation.diagnosis import (
    diagnose_kubernetes_evidence,
)
from app.investigation.kubernetes_evidence import (
    collect_kubernetes_evidence,
)
from app.models import Investigation


logger = logging.getLogger("aegisops.investigation")


def run_investigation(investigation_id: int):
    """
    Collect Kubernetes evidence for an investigation.

    This function uses its own database session because it will run
    separately from the API request that created the investigation.
    """

    database_session = SessionLocal()

    try:
        investigation = database_session.get(
            Investigation,
            investigation_id,
        )

        if investigation is None:
            logger.error(
                "Investigation not found",
                extra={
                    "event": "investigation_not_found",
                    "investigation_id": investigation_id,
                },
            )
            return

        investigation.status = "running"
        investigation.started_at = datetime.now(timezone.utc)
        investigation.error_message = None
        database_session.commit()

        evidence = collect_kubernetes_evidence(
            namespace="aegisops-demo",
            label_selector="app.kubernetes.io/part-of=aegisops",
            tail_lines=50,
        )

        analysis = diagnose_kubernetes_evidence(
            evidence,
        )

        evidence["analysis"] = {
            "findings": analysis["findings"],
            "error_log_lines": analysis["error_log_lines"],
        }

        investigation.evidence = evidence
        investigation.diagnosis = analysis["diagnosis"]
        investigation.recommended_actions = analysis[
            "recommended_actions"
        ]
        investigation.analyzer = "rule-based-v1"
        investigation.status = "completed"
        investigation.completed_at = datetime.now(timezone.utc)
        database_session.commit()

        logger.info(
            "Investigation completed",
            extra={
                "event": "investigation_completed",
                "investigation_id": investigation_id,
            },
        )

    except Exception as error:
        database_session.rollback()

        investigation = database_session.get(
            Investigation,
            investigation_id,
        )

        if investigation is not None:
            investigation.status = "failed"
            investigation.error_message = str(error)[:2000]
            investigation.completed_at = datetime.now(timezone.utc)
            database_session.commit()

        logger.exception(
            "Investigation failed",
            extra={
                "event": "investigation_failed",
                "investigation_id": investigation_id,
            },
        )

    finally:
        database_session.close()
