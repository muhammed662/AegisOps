import logging
import math
from datetime import datetime, timezone

from app.database import SessionLocal
from app.investigation.agent import run_agent_investigation
from app.investigation.diagnosis import (
    diagnose_kubernetes_evidence,
)
from app.investigation.kubernetes_evidence import (
    collect_kubernetes_evidence,
)
from app.investigation.prometheus_history import (
    PrometheusError,
    collect_historical_prometheus_evidence,
)
from app.investigation.ollama_client import (
    OLLAMA_MODEL,
    OllamaError,
)
from app.models import Incident, Investigation


logger = logging.getLogger("aegisops.investigation")

MAX_RESOLVED_EVIDENCE_DELAY_SECONDS = 15 * 60

TRUSTED_HISTORICAL_METRICS = (
    "availability",
    "request_rate",
    "p95_latency_seconds",
    "api_cpu_cores",
    "api_memory_bytes",
)


def normalize_datetime(
    value,
) -> datetime | None:
    """Convert a datetime or ISO timestamp to UTC."""

    if value is None:
        return None

    if isinstance(value, str):
        try:
            value = datetime.fromisoformat(
                value.replace("Z", "+00:00")
            )

        except ValueError:
            return None

    if not isinstance(value, datetime):
        return None

    if value.tzinfo is None:
        return value.replace(
            tzinfo=timezone.utc
        )

    return value.astimezone(
        timezone.utc
    )


def assess_evidence_time_alignment(
    incident,
    evidence: dict,
) -> dict:
    """
    Determine whether collected evidence is close enough to the incident.

    Evidence collected while an incident is still firing is considered
    current. For resolved incidents, evidence must be collected within
    fifteen minutes of the incident ending.
    """

    collected_at = normalize_datetime(
        evidence.get("collected_at")
    )

    reference_time = normalize_datetime(
        incident.ends_at or incident.starts_at
    )

    result = {
        "aligned": False,
        "status": "unknown",
        "incident_reference_time": (
            reference_time.isoformat()
            if reference_time is not None
            else None
        ),
        "evidence_collected_at": (
            collected_at.isoformat()
            if collected_at is not None
            else None
        ),
        "delay_seconds": None,
        "maximum_delay_seconds": (
            MAX_RESOLVED_EVIDENCE_DELAY_SECONDS
        ),
        "reason": "",
    }
    if collected_at is None or reference_time is None:
        result["reason"] = (
            "The incident time or evidence collection time "
            "is missing or invalid."
        )
        return result

    delay_seconds = max(
        0.0,
        (
            collected_at - reference_time
        ).total_seconds(),
    )

    result["delay_seconds"] = round(
        delay_seconds,
        3,
    )

    if incident.status == "firing":
        result["aligned"] = True
        result["status"] = "active_incident"
        result["reason"] = (
            "The incident was still firing when the "
            "investigation was requested."
        )
        return result

    if (
        delay_seconds
        <= MAX_RESOLVED_EVIDENCE_DELAY_SECONDS
    ):
        result["aligned"] = True
        result["status"] = "aligned"
        result["reason"] = (
            "Evidence was collected within the accepted "
            "time window after the incident."
        )
        return result

    delay_minutes = round(
        delay_seconds / 60,
        1,
    )

    result["status"] = "stale"
    result["reason"] = (
        f"Evidence was collected {delay_minutes} minutes "
        "after the incident reference time, which exceeds "
        "the 15-minute limit."
    )

    return result


def assess_historical_prometheus_alignment(
    historical_prometheus: dict,
) -> dict:
    """
    Determine whether Prometheus contains real incident-time samples.

    The error-rate query is excluded because its vector(0) fallback can
    produce zeros even when stored data is absent.
    """

    result = {
        "aligned": False,
        "status": "unavailable",
        "metrics_with_samples": [],
        "reason": "",
    }

    if not isinstance(
        historical_prometheus,
        dict,
    ):
        result["reason"] = (
            "Historical Prometheus evidence is missing."
        )
        return result

    if historical_prometheus.get("status") != "completed":
        result["reason"] = (
            historical_prometheus.get(
                "error"
            )
            or "Historical Prometheus collection did not complete."
        )
        return result

    queries = historical_prometheus.get(
        "queries",
        {},
    )

    if not isinstance(queries, dict):
        result["status"] = "invalid"
        result["reason"] = (
            "Historical Prometheus query results are invalid."
        )
        return result

    metrics_with_samples = []

    for metric_name in TRUSTED_HISTORICAL_METRICS:
        metric_result = queries.get(
            metric_name,
            {},
        )

        if not isinstance(metric_result, dict):
            continue

        summary = metric_result.get(
            "summary",
            {},
        )

        if not isinstance(summary, dict):
            continue

        sample_count = summary.get(
            "sample_count",
            0,
        )

        if (
            isinstance(sample_count, int)
            and not isinstance(sample_count, bool)
            and sample_count > 0
        ):
            metrics_with_samples.append(
                metric_name
            )

    result["metrics_with_samples"] = (
        metrics_with_samples
    )

    if metrics_with_samples:
        result["aligned"] = True
        result["status"] = (
            "historical_samples_available"
        )
        result["reason"] = (
            "Prometheus contains incident-time samples for: "
            + ", ".join(metrics_with_samples)
            + "."
        )
        return result

    result["status"] = "no_historical_samples"
    result["reason"] = (
        "Prometheus returned no trustworthy stored samples for "
        "the incident time window. The data may be older than "
        "the configured retention period."
    )

    return result


def build_time_guard_result(
    time_alignment: dict,
) -> dict:
    """Return a safe result when evidence is not time-aligned."""

    return {
        "diagnosis": (
            "The historical root cause cannot be determined "
            "from the available evidence because the evidence "
            "was not collected close enough to the incident. "
            + time_alignment["reason"]
        ),
        "recommended_actions": [
            (
                "Review Prometheus metrics covering the exact "
                "incident time window."
            ),
            (
                "Check archived application and Kubernetes logs "
                "from the incident time."
            ),
            (
                "Run a new investigation while the alert is "
                "actively firing."
            ),
        ],
    }


def validate_ai_analysis(
    ai_analysis: dict,
):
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

    try:
        if isinstance(confidence, bool):
            raise ValueError

        confidence = float(confidence)

    except (TypeError, ValueError):
        confidence = 0.0

    if (
        not math.isfinite(confidence)
        or not 0 <= confidence <= 1
    ):
        confidence = 0.0

    ai_analysis["confidence"] = confidence

    recommended_actions = ai_analysis.get(
        "recommended_actions"
    )
    evidence_used = ai_analysis.get(
        "evidence_used"
    )

    if (
        not isinstance(diagnosis, str)
        or not diagnosis.strip()
    ):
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


def run_investigation(
    investigation_id: int,
):
    """
    Run rule-based and agentic AI investigation.

    The time-alignment guard prevents stale evidence from becoming
    the final diagnosis. AI and agent results remain available for
    inspection even when the guard blocks them.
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
        try:
            historical_prometheus = (
                collect_historical_prometheus_evidence(
                    incident=incident,
                    namespace="aegisops-demo",
                    service="aegisops-api",
                )
            )

        except PrometheusError as prometheus_error:
            historical_prometheus = {
                "status": "unavailable",
                "error": str(prometheus_error)[:1000],
            }

            logger.warning(
                "Historical Prometheus evidence unavailable",
                extra={
                    "event": (
                        "historical_prometheus_unavailable"
                    ),
                    "investigation_id": investigation_id,
                    "prometheus_error": str(
                        prometheus_error
                    )[:1000],
                },
            )

        evidence["historical_prometheus"] = (
            historical_prometheus
        )

        rule_analysis = diagnose_kubernetes_evidence(
            evidence
        )

        time_alignment = assess_evidence_time_alignment(
            incident=incident,
            evidence=evidence,
        )

        historical_alignment = (
            assess_historical_prometheus_alignment(
                historical_prometheus
            )
        )

        evidence["analysis"] = {
            "time_alignment": time_alignment,
            "historical_prometheus_alignment": (
                historical_alignment
            ),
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

        investigation.diagnosis = rule_analysis[
            "diagnosis"
        ]
        investigation.recommended_actions = (
            rule_analysis["recommended_actions"]
        )
        investigation.analyzer = "rule-based-v1"

        time_guard_active = (
            incident.status == "resolved"
            and not time_alignment["aligned"]
            and not historical_alignment["aligned"]
        )

        if time_guard_active:
            guard_alignment = dict(
                time_alignment
            )
            guard_alignment["reason"] = (
                time_alignment["reason"]
                + " "
                + historical_alignment["reason"]
            )

            guarded_result = build_time_guard_result(
                guard_alignment
            )

            investigation.diagnosis = guarded_result[
                "diagnosis"
            ]
            investigation.recommended_actions = (
                guarded_result["recommended_actions"]
            )
            investigation.analyzer = (
                "time-alignment-guard-v1"
            )

        try:
            agent_investigation = (
                run_agent_investigation(
                    incident=incident,
                    rule_analysis=rule_analysis,
                    historical_prometheus=(
                        historical_prometheus
                    ),
                )
            )

            agent_result = agent_investigation[
                "agent"
            ]
            ai_analysis = agent_investigation[
                "analysis"
            ]

            evidence["analysis"]["agent"] = {
                **agent_result,
                "status": "completed",
            }

            validate_ai_analysis(
                ai_analysis
            )

            evidence["analysis"]["ai"] = {
                **ai_analysis,
                "status": "completed",
                "model": OLLAMA_MODEL,
                "used_as_final": (
                    not time_guard_active
                ),
            }

            if time_guard_active:
                evidence["analysis"]["ai"][
                    "not_used_reason"
                ] = guard_alignment["reason"]

            else:
                investigation.diagnosis = (
                    ai_analysis["diagnosis"]
                )
                investigation.recommended_actions = (
                    ai_analysis[
                        "recommended_actions"
                    ]
                )
                investigation.analyzer = (
                    "agentic-ai-v1"
                )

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
                    "ai_used_as_final": (
                        not time_guard_active
                    ),
                    "agent_tool_calls": agent_result[
                        "tool_call_count"
                    ],
                    "agent_stopped_reason": (
                        agent_result[
                            "stopped_reason"
                        ]
                    ),
                },
            )

        except OllamaError as ai_error:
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
                "used_as_final": False,
            }

            logger.warning(
                "Agentic AI unavailable; using safe result",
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