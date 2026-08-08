import logging

from datetime import datetime, timezone
from kubernetes import client, config
from kubernetes.client.exceptions import ApiException
from kubernetes.config.config_exception import ConfigException


logger = logging.getLogger("aegisops.investigation")


def create_kubernetes_clients():
    """
    Create Kubernetes clients.

    Inside Kubernetes, use the pod's ServiceAccount.
    Outside Kubernetes, use the local kubeconfig.
    """

    try:
        config.load_incluster_config()
        connection_mode = "in_cluster"

    except ConfigException:
        config.load_kube_config()
        connection_mode = "local_kubeconfig"

    logger.info(
        "Kubernetes clients created",
        extra={
            "event": "kubernetes_clients_created",
            "connection_mode": connection_mode,
        },
    )

    return {
        "core": client.CoreV1Api(),
        "apps": client.AppsV1Api(),
        "connection_mode": connection_mode,
    }


def get_container_state(container_status):
    """Return a simple description of a container's current state."""

    state = container_status.state

    if state is None:
        return {
            "state": "unknown",
        }

    if state.running is not None:
        return {
            "state": "running",
        }

    if state.waiting is not None:
        return {
            "state": "waiting",
            "reason": state.waiting.reason,
            "message": state.waiting.message,
        }

    if state.terminated is not None:
        return {
            "state": "terminated",
            "reason": state.terminated.reason,
            "exit_code": state.terminated.exit_code,
        }

    return {
        "state": "unknown",
    }


def collect_pod_evidence(
    namespace: str = "aegisops-demo",
    label_selector: str = "",
):
    """Collect health information about pods in a namespace."""

    kubernetes_clients = create_kubernetes_clients()
    core_api = kubernetes_clients["core"]

    pod_list = core_api.list_namespaced_pod(
        namespace=namespace,
        label_selector=label_selector,
    )

    pods = []

    for pod in pod_list.items:
        containers = []

        for container_status in pod.status.container_statuses or []:
            containers.append(
                {
                    "name": container_status.name,
                    "ready": container_status.ready,
                    "restart_count": container_status.restart_count,
                    **get_container_state(container_status),
                }
            )

        pods.append(
            {
                "name": pod.metadata.name,
                "phase": pod.status.phase,
                "pod_ip": pod.status.pod_ip,
                "node": pod.spec.node_name,
                "containers": containers,
            }
        )

    return {
        "namespace": namespace,
        "connection_mode": kubernetes_clients["connection_mode"],
        "pod_count": len(pods),
        "pods": pods,
    }


def collect_event_evidence(
    namespace: str = "aegisops-demo",
    limit: int = 20,
):
    """Collect the most recent Kubernetes events."""

    kubernetes_clients = create_kubernetes_clients()
    core_api = kubernetes_clients["core"]

    event_list = core_api.list_namespaced_event(
        namespace=namespace,
    )

    events = []

    for event in event_list.items:
        timestamp = (
            event.last_timestamp
            or event.event_time
            or event.metadata.creation_timestamp
        )

        events.append(
            {
                "type": event.type,
                "reason": event.reason,
                "message": event.message,
                "count": event.count,
                "object_kind": event.involved_object.kind,
                "object_name": event.involved_object.name,
                "timestamp": (
                    timestamp.isoformat()
                    if timestamp is not None
                    else None
                ),
            }
        )

    events.sort(
        key=lambda event: event["timestamp"] or "",
        reverse=True,
    )

    return {
        "namespace": namespace,
        "event_count": len(events),
        "events": events[:limit],
    }


def collect_workload_evidence(
    namespace: str = "aegisops-demo",
):
    """Collect Deployment and StatefulSet health information."""

    kubernetes_clients = create_kubernetes_clients()
    apps_api = kubernetes_clients["apps"]

    deployment_list = apps_api.list_namespaced_deployment(
        namespace=namespace,
    )

    statefulset_list = apps_api.list_namespaced_stateful_set(
        namespace=namespace,
    )

    deployments = []

    for deployment in deployment_list.items:
        deployments.append(
            {
                "name": deployment.metadata.name,
                "desired_replicas": deployment.spec.replicas or 0,
                "ready_replicas": (
                    deployment.status.ready_replicas or 0
                ),
                "available_replicas": (
                    deployment.status.available_replicas or 0
                ),
                "updated_replicas": (
                    deployment.status.updated_replicas or 0
                ),
                "unavailable_replicas": (
                    deployment.status.unavailable_replicas or 0
                ),
            }
        )

    statefulsets = []

    for statefulset in statefulset_list.items:
        statefulsets.append(
            {
                "name": statefulset.metadata.name,
                "desired_replicas": statefulset.spec.replicas or 0,
                "ready_replicas": (
                    statefulset.status.ready_replicas or 0
                ),
                "current_replicas": (
                    statefulset.status.current_replicas or 0
                ),
                "updated_replicas": (
                    statefulset.status.updated_replicas or 0
                ),
            }
        )

    return {
        "namespace": namespace,
        "deployments": deployments,
        "statefulsets": statefulsets,
    }


def collect_log_evidence(
    namespace: str = "aegisops-demo",
    label_selector: str = "",
    tail_lines: int = 50,
):
    """Collect a limited number of recent container log lines."""

    kubernetes_clients = create_kubernetes_clients()
    core_api = kubernetes_clients["core"]

    pod_list = core_api.list_namespaced_pod(
        namespace=namespace,
        label_selector=label_selector,
    )

    logs = []

    for pod in pod_list.items:
        for container in pod.spec.containers:
            try:
                log_response = core_api.read_namespaced_pod_log(
                    name=pod.metadata.name,
                    namespace=namespace,
                    container=container.name,
                    tail_lines=tail_lines,
                    since_seconds=900,
                    timestamps=True,
                    _preload_content=False,
                )

                try:
                    raw_logs = log_response.data

                    if isinstance(raw_logs, bytes):
                        log_text = raw_logs.decode(
                            "utf-8",
                            errors="replace",
                        )
                    else:
                        log_text = str(raw_logs)

                finally:
                    log_response.close()

                logs.append(
                    {
                        "pod": pod.metadata.name,
                        "container": container.name,
                        "logs": log_text,
                        "error": None,
                    }
                )

            except ApiException as error:
                logs.append(
                    {
                        "pod": pod.metadata.name,
                        "container": container.name,
                        "logs": None,
                        "error": str(error),
                    }
                )

    return {
        "namespace": namespace,
        "tail_lines": tail_lines,
        "containers": logs,
    }
def collect_kubernetes_evidence(
    namespace: str = "aegisops-demo",
    label_selector: str = "",
    tail_lines: int = 50,
):
    """Collect a complete snapshot of Kubernetes evidence."""

    return {
        "collected_at": datetime.now(timezone.utc).isoformat(),
        "namespace": namespace,
        "pods": collect_pod_evidence(
            namespace=namespace,
            label_selector=label_selector,
        ),
        "workloads": collect_workload_evidence(
            namespace=namespace,
        ),
        "events": collect_event_evidence(
            namespace=namespace,
        ),
        "logs": collect_log_evidence(
            namespace=namespace,
            label_selector=label_selector,
            tail_lines=tail_lines,
        ),
    }