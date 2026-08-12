from datetime import datetime, timezone
from types import SimpleNamespace

from app.investigation.agent import (
    run_agent_investigation,
    run_agent_tool_loop,
)


def create_test_incident():
    return SimpleNamespace(
        id=100,
        alert_name="AegisOpsApiDown",
        status="firing",
        severity="critical",
        service="aegisops-api",
        summary="The API is unavailable.",
        description="Prometheus cannot reach the API.",
        starts_at=datetime(
            2026,
            8,
            11,
            10,
            0,
            tzinfo=timezone.utc,
        ),
        ends_at=None,
    )


def test_agent_executes_selected_tool(
    monkeypatch,
):
    agent_responses = iter(
        [
            {
                "role": "assistant",
                "content": "",
                "tool_calls": [
                    {
                        "id": "call-test-1",
                        "function": {
                            "index": 0,
                            "name": "get_pods",
                            "arguments": {
                                "namespace": "aegisops-demo",
                            },
                        },
                    }
                ],
            },
            {
                "role": "assistant",
                "content": (
                    "I have collected enough evidence."
                ),
            },
        ]
    )

    received_message_histories = []

    def fake_request_agent_chat(messages):
        received_message_histories.append(
            list(messages)
        )

        return next(
            agent_responses,
        )

    def fake_execute_agent_tool(
        tool_name,
        arguments,
    ):
        assert tool_name == "get_pods"
        assert arguments == {
            "namespace": "aegisops-demo",
        }

        return {
            "namespace": "aegisops-demo",
            "pod_count": 1,
            "pods": [
                {
                    "name": "aegisops-api-test",
                    "phase": "Running",
                }
            ],
        }

    monkeypatch.setattr(
        "app.investigation.agent.request_agent_chat",
        fake_request_agent_chat,
    )

    monkeypatch.setattr(
        "app.investigation.agent.execute_agent_tool",
        fake_execute_agent_tool,
    )

    result = run_agent_tool_loop(
        create_test_incident(),
    )

    assert result["status"] == "completed"
    assert result["tool_call_count"] == 1
    assert result["stopped_reason"] == "model_finished"
    assert len(result["tool_trace"]) == 1

    tool_step = result["tool_trace"][0]

    assert tool_step["tool_name"] == "get_pods"
    assert tool_step["status"] == "completed"

    second_request_messages = (
        received_message_histories[1]
    )

    tool_messages = [
        message
        for message in second_request_messages
        if message["role"] == "tool"
    ]

    assert len(tool_messages) == 1
    assert tool_messages[0]["tool_name"] == "get_pods"
    assert "aegisops-api-test" in (
        tool_messages[0]["content"]
    )


def test_agent_rejects_repeated_tool_call(
    monkeypatch,
):
    repeated_tool_call = {
        "role": "assistant",
        "content": "",
        "tool_calls": [
            {
                "id": "repeated-call",
                "function": {
                    "index": 0,
                    "name": "get_pods",
                    "arguments": {
                        "namespace": "aegisops-demo",
                    },
                },
            }
        ],
    }

    agent_responses = iter(
        [
            repeated_tool_call,
            repeated_tool_call,
            {
                "role": "assistant",
                "content": "Investigation finished.",
            },
        ]
    )

    executed_tools = []

    def fake_request_agent_chat(messages):
        return next(
            agent_responses,
        )

    def fake_execute_agent_tool(
        tool_name,
        arguments,
    ):
        executed_tools.append(
            {
                "tool_name": tool_name,
                "arguments": arguments,
            }
        )

        return {
            "pod_count": 1,
            "pods": [],
        }

    monkeypatch.setattr(
        "app.investigation.agent.request_agent_chat",
        fake_request_agent_chat,
    )

    monkeypatch.setattr(
        "app.investigation.agent.execute_agent_tool",
        fake_execute_agent_tool,
    )

    result = run_agent_tool_loop(
        create_test_incident(),
    )

    # Qwen requested it twice, but Kubernetes was called only once.
    assert len(executed_tools) == 1
    assert result["tool_call_count"] == 2

    assert result["tool_trace"][0]["status"] == (
        "completed"
    )
    assert result["tool_trace"][1]["status"] == (
        "rejected"
    )

    assert "already executed" in (
        result["tool_trace"][1]["result"]["error"]
    )

def test_agent_investigation_produces_final_analysis(
    monkeypatch,
):
    fake_agent_result = {
        "status": "completed",
        "model": "qwen3.5:2b",
        "tool_call_count": 1,
        "stopped_reason": "model_finished",
        "final_message": "",
        "tool_trace": [
            {
                "step": 1,
                "tool_name": "get_pods",
                "arguments": {
                    "namespace": "aegisops-demo",
                },
                "status": "completed",
                "result": {
                    "pod_count": 1,
                    "pods": [
                        {
                            "name": "aegisops-api-test",
                            "phase": "Running",
                        }
                    ],
                },
            }
        ],
    }

    fake_ai_analysis = {
        "diagnosis": "The root cause is undetermined.",
        "reasoning_summary": (
            "The pod is currently running, but historical "
            "evidence is unavailable."
        ),
        "confidence": 0.2,
        "recommended_actions": [
            "Review historical Prometheus metrics.",
        ],
        "evidence_used": [
            "The API pod is currently running.",
        ],
    }

    def fake_run_agent_tool_loop(incident):
        assert incident.id == 100
        return fake_agent_result

    def fake_request_ai_analysis(
        system_prompt,
        user_prompt,
    ):
        assert "controlled read-only agent tool loop" in (
            system_prompt
        )
        assert "AGENT_EVIDENCE_JSON" in user_prompt
        assert "get_pods" in user_prompt
        assert "aegisops-api-test" in user_prompt

        return fake_ai_analysis

    monkeypatch.setattr(
        "app.investigation.agent.run_agent_tool_loop",
        fake_run_agent_tool_loop,
    )

    monkeypatch.setattr(
        "app.investigation.agent.request_ai_analysis",
        fake_request_ai_analysis,
    )

    rule_analysis = {
        "diagnosis": "No active failure was found.",
        "findings": [],
        "recommended_actions": [
            "Review historical metrics.",
        ],
        "error_log_lines": [],
    }

    result = run_agent_investigation(
        incident=create_test_incident(),
        rule_analysis=rule_analysis,
    )

    assert result["agent"] == fake_agent_result
    assert result["analysis"] == fake_ai_analysis
    assert result["analysis"]["confidence"] == 0.2