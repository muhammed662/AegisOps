import logging
from datetime import datetime, timezone
import math

from app.database import SessionLocal
from app.investigation.agent import run_agent_investigation
from app.investigation.diagnosis import (
    diagnose_kubernetes_evidence,
)
from app.investigation.kubernetes_evidence import (
    collect_kubernetes_evidence,
)
from app.investigation.ollama_client import (
    OLLAMA_MODEL,
    OllamaError,
)
from app.models import Incident, Investigation


logger = logging.getLogger("aegisops.investigation")


def validate_ai_analysis(ai_analysis: dict):
    """Validate an AI response before saving it."""

    if not isinstance(ai_analysis, dict):
        raise OllamaError(
            "AI analysis must be a JSON object."
        )

    diagnosis = ai_analysis.get("diagnosis")
    reasoning_summary = ai_analysis.get(
        "reasoning_summary"
    )
    confidence = ai_analysis.get("confidence")
    if confidence is None:
        # Missing confidence means no confidence.
        confidence = 0.0

    elif isinstance(confidence, str):
        try:
            confidence = float(confidence)

        except ValueError:
            pass

    ai_analysis["confidence"] = confidence
    recommended_actions = ai_analysis.get(
        "recommended_actions"
    )
    evidence_used = ai_analysis.get(
        "evidence_used"
    )

    if not isinstance(diagnosis, str) or not diagnosis.strip():
        raise OllamaError(
            "AI analysis contains an invalid diagnosis."
        )

    if (
        not isinstance(reasoning_summary, str)
        or not reasoning_summary.strip()
    ):
        raise OllamaError(
            "AI analysis contains an invalid reasoning summary."
        )

    if (
        isinstance(confidence, bool)
        or not isinstance(confidence, (int, float))
        or not math.isfinite(confidence)
        or not 0 <= confidence <= 1
    ):
        raise OllamaError(
            "AI analysis contains an invalid confidence value."
        )

    if (
        not isinstance(recommended_actions, list)
        or not all(
            isinstance(action, str)
            for action in recommended_actions
        )
    ):
        raise OllamaError(
            "AI analysis contains invalid recommended actions."
        )

    if (
        not isinstance(evidence_used, list)
        or not all(
            isinstance(item, str)
            for item in evidence_used
        )
    ):
        raise OllamaError(
            "AI analysis contains invalid evidence references."
        )


def run_investigation(investigation_id: int):
    """
    Run rule-based and agentic AI investigation.

    If the agent fails, the rule-based result is preserved.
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

        incident = database_session.get(
            Incident,
            investigation.incident_id,
        )

        if incident is None:
            raise RuntimeError(
                "The incident connected to this investigation "
                "could not be found."
            )

        investigation.status = "running"
        investigation.started_at = datetime.now(
            timezone.utc
        )
        investigation.error_message = None
        database_session.commit()

        evidence = collect_kubernetes_evidence(
            namespace="aegisops-demo",
            label_selector=(
                "app.kubernetes.io/part-of=aegisops"
            ),
            tail_lines=50,
        )

        rule_analysis = diagnose_kubernetes_evidence(
            evidence
        )

        evidence["analysis"] = {
            "rule_based": {
                "diagnosis": rule_analysis[
                    "diagnosis"
                ],
                "findings": rule_analysis[
                    "findings"
                ],
                "recommended_actions": rule_analysis[
                    "recommended_actions"
                ],
            },
            "findings": rule_analysis[
                "findings"
            ],
            "error_log_lines": rule_analysis[
                "error_log_lines"
            ],
        }

        # Rules are always the safe default.
        investigation.diagnosis = rule_analysis[
            "diagnosis"
        ]
        investigation.recommended_actions = (
            rule_analysis["recommended_actions"]
        )
        investigation.analyzer = "rule-based-v1"

        try:
            agent_investigation = (
                run_agent_investigation(
                    incident=incident,
                    rule_analysis=rule_analysis,
                )
            )

            agent_result = agent_investigation[
                "agent"
            ]
            ai_analysis = agent_investigation[
                "analysis"
            ]

            # Store the successful read-only tool trace first.
            evidence["analysis"]["agent"] = {
                **agent_result,
                "status": "completed",
            }

            validate_ai_analysis(ai_analysis)

            evidence["analysis"]["ai"] = {
                **ai_analysis,
                "status": "completed",
                "model": OLLAMA_MODEL,
            }

            investigation.diagnosis = ai_analysis[
                "diagnosis"
            ]
            investigation.recommended_actions = (
                ai_analysis["recommended_actions"]
            )
            investigation.analyzer = "agentic-ai-v1"

            logger.info(
                "Agentic AI analysis completed",
                extra={
                    "event": (
                        "agentic_ai_analysis_completed"
                    ),
                    "investigation_id": investigation_id,
                    "ai_model": OLLAMA_MODEL,
                    "ai_confidence": ai_analysis[
                        "confidence"
                    ],
                    "agent_tool_calls": agent_result[
                        "tool_call_count"
                    ],
                    "agent_stopped_reason": (
                        agent_result["stopped_reason"]
                    ),
                },
            )

        except OllamaError as ai_error:
            # AI failure is not fatal.
            if "agent" not in evidence["analysis"]:
                evidence["analysis"]["agent"] = {
                    "status": "unavailable",
                    "model": OLLAMA_MODEL,
                    "error": str(ai_error)[:1000],
                }

            evidence["analysis"]["ai"] = {
                "status": "unavailable",
                "model": OLLAMA_MODEL,
                "error": str(ai_error)[:1000],
            }

            logger.warning(
                "Agentic AI unavailable; using rule-based result",
                extra={
                    "event": "agentic_ai_unavailable",
                    "investigation_id": investigation_id,
                    "ai_model": OLLAMA_MODEL,
                    "ai_error": str(ai_error)[:1000],
                },
            )

        investigation.evidence = evidence
        investigation.status = "completed"
        investigation.completed_at = datetime.now(
            timezone.utc
        )
        database_session.commit()

        logger.info(
            "Investigation completed",
            extra={
                "event": "investigation_completed",
                "investigation_id": investigation_id,
                "analyzer": investigation.analyzer,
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
            investigation.error_message = str(error)[
                :2000
            ]
            investigation.completed_at = datetime.now(
                timezone.utc
            )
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