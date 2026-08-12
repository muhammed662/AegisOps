import os

from app.investigation.kubernetes_evidence import (
    collect_event_evidence,
    collect_log_evidence,
    collect_pod_evidence,
    collect_workload_evidence,
)


INVESTIGATION_NAMESPACE = os.getenv(
    "INVESTIGATION_NAMESPACE",
    "aegisops-demo",
)
AGENT_TOOL_DEFINITIONS = [
    {
        "type": "function",
        "function": {
            "name": "get_pods",
            "description": (
                "List AegisOps pods, container states, readiness, "
                "and restart counts."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "namespace": {
                        "type": "string",
                        "description": (
                            "The Kubernetes namespace to inspect."
                        ),
                    }
                },
                "required": [
                    "namespace",
                ],
                "additionalProperties": False,
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "get_workloads",
            "description": (
                "Inspect AegisOps Deployments and StatefulSets, "
                "including desired and ready replicas."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "namespace": {
                        "type": "string",
                        "description": (
                            "The Kubernetes namespace to inspect."
                        ),
                    }
                },
                "required": [
                    "namespace",
                ],
                "additionalProperties": False,
            },
        },
    },
]
AGENT_TOOL_DEFINITIONS.extend(
    [
        {
            "type": "function",
            "function": {
                "name": "get_events",
                "description": (
                    "Get recent Kubernetes events that may explain "
                    "pod, probe, scheduling, or image failures."
                ),
                "parameters": {
                    "type": "object",
                    "properties": {
                        "namespace": {
                            "type": "string",
                        },
                        "limit": {
                            "type": "integer",
                            "minimum": 1,
                            "maximum": 50,
                        },
                    },
                    "required": [
                        "namespace",
                        "limit",
                    ],
                    "additionalProperties": False,
                },
            },
        },
        {
            "type": "function",
            "function": {
                "name": "get_logs",
                "description": (
                    "Read limited recent logs from the AegisOps "
                    "API or database pods."
                ),
                "parameters": {
                    "type": "object",
                    "properties": {
                        "namespace": {
                            "type": "string",
                        },
                        "workload": {
                            "type": "string",
                            "enum": [
                                "api",
                                "database",
                            ],
                        },
                        "tail_lines": {
                            "type": "integer",
                            "minimum": 1,
                            "maximum": 100,
                        },
                    },
                    "required": [
                        "namespace",
                        "workload",
                        "tail_lines",
                    ],
                    "additionalProperties": False,
                },
            },
        },
    ]
)
class AgentToolError(RuntimeError):
    """Raised when the agent requests an unsafe tool call."""


def validate_namespace(namespace):
    """
    Allow the agent to inspect only the approved namespace.
    """

    if namespace != INVESTIGATION_NAMESPACE:
        raise AgentToolError(
            "The agent may only inspect the "
            f"{INVESTIGATION_NAMESPACE!r} namespace."
        )
def validate_integer(
    value,
    argument_name: str,
    minimum: int,
    maximum: int,
):
    """
    Validate limits such as event count and log line count.
    """

    if isinstance(value, bool) or not isinstance(value, int):
        raise AgentToolError(
            f"{argument_name} must be an integer."
        )

    if not minimum <= value <= maximum:
        raise AgentToolError(
            f"{argument_name} must be between "
            f"{minimum} and {maximum}."
        )

def execute_get_pods(arguments: dict) -> dict:
    """Execute the approved pod-inspection tool."""

    namespace = arguments.get("namespace")
    validate_namespace(namespace)

    return collect_pod_evidence(
        namespace=namespace,
        label_selector=(
            "app.kubernetes.io/part-of=aegisops"
        ),
    )


def execute_get_workloads(arguments: dict) -> dict:
    """Execute the approved workload-inspection tool."""

    namespace = arguments.get("namespace")
    validate_namespace(namespace)

    return collect_workload_evidence(
        namespace=namespace,
    )
def execute_get_events(arguments: dict) -> dict:
    """Execute the approved Kubernetes event tool."""

    namespace = arguments.get("namespace")
    limit = arguments.get("limit")

    validate_namespace(namespace)

    validate_integer(
        value=limit,
        argument_name="limit",
        minimum=1,
        maximum=50,
    )

    return collect_event_evidence(
        namespace=namespace,
        limit=limit,
    )


def execute_get_logs(arguments: dict) -> dict:
    """Execute the approved limited log-reading tool."""

    namespace = arguments.get("namespace")
    workload = arguments.get("workload")
    tail_lines = arguments.get("tail_lines")

    validate_namespace(namespace)

    validate_integer(
        value=tail_lines,
        argument_name="tail_lines",
        minimum=1,
        maximum=100,
    )

    workload_selectors = {
        "api": "app.kubernetes.io/name=aegisops-api",
        "database": (
            "app.kubernetes.io/name=aegisops-database"
        ),
    }

    label_selector = workload_selectors.get(
        workload,
    )

    if label_selector is None:
        raise AgentToolError(
            "workload must be either 'api' or 'database'."
        )

    return collect_log_evidence(
        namespace=namespace,
        label_selector=label_selector,
        tail_lines=tail_lines,
    )
def execute_agent_tool(
    tool_name: str,
    arguments: dict,
) -> dict:
    """
    Execute one approved read-only tool selected by the AI.
    """

    if not isinstance(tool_name, str):
        raise AgentToolError(
            "Tool name must be a string."
        )

    if not isinstance(arguments, dict):
        raise AgentToolError(
            "Tool arguments must be a JSON object."
        )

    approved_tools = {
        "get_pods": execute_get_pods,
        "get_workloads": execute_get_workloads,
        "get_events": execute_get_events,
        "get_logs": execute_get_logs,
    }

    tool_function = approved_tools.get(
        tool_name,
    )

    if tool_function is None:
        raise AgentToolError(
            f"Unknown or unapproved tool: {tool_name!r}."
        )

    return tool_function(arguments)