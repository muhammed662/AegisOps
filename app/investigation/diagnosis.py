def diagnose_kubernetes_evidence(
    evidence: dict,
) -> dict:
    """Create a basic diagnosis from collected Kubernetes evidence."""

    findings = []
    recommended_actions = []

    pod_evidence = evidence.get(
        "pods",
        {},
    )
    workload_evidence = evidence.get(
        "workloads",
        {},
    )
    event_evidence = evidence.get(
        "events",
        {},
    )
    log_evidence = evidence.get(
        "logs",
        {},
    )

    image_pull_problem = False
    restart_problem = False

    for pod in pod_evidence.get("pods", []):
        for container in pod.get("containers", []):
            state = container.get("state")
            reason = container.get("reason", "")
            restart_count = container.get("restart_count", 0)

            if state == "waiting" and reason in {
                "ImagePullBackOff",
                "ErrImagePull",
                "InvalidImageName",
            }:
                image_pull_problem = True

                findings.append(
                    f"Container {container.get('name')} in pod "
                    f"{pod.get('name')} is waiting because of {reason}."
                )

            if restart_count > 0:
                findings.append(
                    f"Container {container.get('name')} in pod "
                    f"{pod.get('name')} has restarted "
                    f"{restart_count} time(s)."
                )

            if restart_count >= 3:
                restart_problem = True

    database_unavailable = False

    for statefulset in workload_evidence.get(
        "statefulsets",
        [],
    ):
        desired = statefulset.get("desired_replicas", 0)
        ready = statefulset.get("ready_replicas", 0)

        if ready < desired:
            database_unavailable = True

            findings.append(
                f"StatefulSet {statefulset.get('name')} has "
                f"{ready} ready replica(s), but {desired} are required."
            )

    api_unavailable = False

    for deployment in workload_evidence.get(
        "deployments",
        [],
    ):
        desired = deployment.get("desired_replicas", 0)
        ready = deployment.get("ready_replicas", 0)

        if ready < desired:
            api_unavailable = True

            findings.append(
                f"Deployment {deployment.get('name')} has "
                f"{ready} ready replica(s), but {desired} are required."
            )

    warning_events = [
        event
        for event in event_evidence.get("events", [])
        if event.get("type") == "Warning"
    ]

    for event in warning_events[:5]:
        findings.append(
            f"Kubernetes warning {event.get('reason')} for "
            f"{event.get('object_kind')} "
            f"{event.get('object_name')}: "
            f"{event.get('message')}"
        )

    error_log_lines = []

    for container_logs in log_evidence.get(
        "containers",
        [],
    ):
        log_text = container_logs.get("logs") or ""

        for line in log_text.splitlines():
            lower_line = line.lower()

            if any(
                keyword in lower_line
                for keyword in (
                    "error",
                    "exception",
                    "traceback",
                    "http/1.1\" 500",
                )
            ):
                error_log_lines.append(line[:500])

    if image_pull_problem:
        diagnosis = (
            "A container image could not be downloaded or located."
        )
        recommended_actions = [
            "Verify the image name and tag in the Deployment.",
            "Confirm that the image exists in the container registry.",
            "Check imagePullPolicy and registry credentials.",
        ]

    elif database_unavailable:
        diagnosis = (
            "The PostgreSQL StatefulSet does not have all required "
            "replicas ready."
        )
        recommended_actions = [
            "Inspect the PostgreSQL pod status and recent events.",
            "Check PostgreSQL container logs.",
            "Verify the PersistentVolumeClaim and storage availability.",
        ]

    elif api_unavailable:
        diagnosis = (
            "The AegisOps API Deployment does not have all required "
            "replicas ready."
        )
        recommended_actions = [
            "Inspect the API pod status and readiness probe.",
            "Check API container logs and Kubernetes events.",
            "Verify the deployed image and environment configuration.",
        ]

    elif restart_problem:
        diagnosis = (
            "One or more containers are repeatedly restarting."
        )
        recommended_actions = [
            "Inspect the previous container logs.",
            "Check container exit codes and resource limits.",
            "Review liveness probe failures and Kubernetes events.",
        ]

    elif error_log_lines:
        diagnosis = (
            f"All workloads are currently ready, but "
            f"{len(error_log_lines)} error-related log line(s) were found."
        )
        recommended_actions = [
            "Review the captured error log lines.",
            "Compare the log timestamps with the incident start time.",
            "Check dependent services such as PostgreSQL.",
        ]

    else:
        diagnosis = (
            "No active Kubernetes failure was found. The incident may "
            "have recovered before the investigation started."
        )
        recommended_actions = [
            "Compare the incident time with the evidence collection time.",
            "Review historical Prometheus metrics and alert history.",
            "Run another investigation if the alert fires again.",
        ]

    return {
        "diagnosis": diagnosis,
        "recommended_actions": recommended_actions,
        "findings": findings,
        "error_log_lines": error_log_lines[:20],
    }