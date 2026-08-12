import pytest

from app.investigation.agent_tools import (
    AgentToolError,
    execute_agent_tool,
)


def test_agent_rejects_unknown_tool():
    with pytest.raises(
        AgentToolError,
        match="Unknown or unapproved tool",
    ):
        execute_agent_tool(
            tool_name="delete_pod",
            arguments={
                "namespace": "aegisops-demo",
            },
        )


def test_agent_rejects_unapproved_namespace():
    with pytest.raises(
        AgentToolError,
        match="may only inspect",
    ):
        execute_agent_tool(
            tool_name="get_pods",
            arguments={
                "namespace": "kube-system",
            },
        )
def test_agent_rejects_excessive_event_limit():
    with pytest.raises(
        AgentToolError,
        match="limit must be between 1 and 50",
    ):
        execute_agent_tool(
            tool_name="get_events",
            arguments={
                "namespace": "aegisops-demo",
                "limit": 5000,
            },
        )


def test_agent_rejects_excessive_log_limit():
    with pytest.raises(
        AgentToolError,
        match="tail_lines must be between 1 and 100",
    ):
        execute_agent_tool(
            tool_name="get_logs",
            arguments={
                "namespace": "aegisops-demo",
                "workload": "api",
                "tail_lines": 10000,
            },
        )
def test_agent_executes_approved_pod_tool(
    monkeypatch,
):
    expected_result = {
        "namespace": "aegisops-demo",
        "pod_count": 1,
        "pods": [
            {
                "name": "aegisops-api-test",
                "phase": "Running",
            }
        ],
    }

    def fake_collect_pod_evidence(
        namespace,
        label_selector,
    ):
        assert namespace == "aegisops-demo"
        assert label_selector == (
            "app.kubernetes.io/part-of=aegisops"
        )

        return expected_result

    monkeypatch.setattr(
        "app.investigation.agent_tools.collect_pod_evidence",
        fake_collect_pod_evidence,
    )

    result = execute_agent_tool(
        tool_name="get_pods",
        arguments={
            "namespace": "aegisops-demo",
        },
    )

    assert result == expected_result