import json
import os
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen


OLLAMA_BASE_URL = os.getenv(
    "OLLAMA_BASE_URL",
    "http://127.0.0.1:11434",
)

OLLAMA_MODEL = os.getenv(
    "OLLAMA_MODEL",
    "qwen3.5:2b",
)

OLLAMA_TIMEOUT_SECONDS = float(
    os.getenv(
        "OLLAMA_TIMEOUT_SECONDS",
        "180",
    )
)


AI_RESPONSE_SCHEMA = {
    "type": "object",
    "properties": {
        "diagnosis": {
            "type": "string",
        },
        "reasoning_summary": {
            "type": "string",
        },
        "confidence": {
            "type": "number",
            "minimum": 0,
            "maximum": 1,
        },
        "recommended_actions": {
            "type": "array",
            "maxItems": 4,
            "items": {
                "type": "string",
            },
        },
        "evidence_used": {
            "type": "array",
            "maxItems": 4,
            "items": {
                "type": "string",
            },
        },
    },
    "required": [
        "diagnosis",
        "reasoning_summary",
        "confidence",
        "recommended_actions",
        "evidence_used",
    ],
    "additionalProperties": False,
}

class OllamaError(RuntimeError):
    """Raised when the local Ollama request fails."""


def request_ai_analysis(
    system_prompt: str,
    user_prompt: str,
) -> dict:
    """Request a structured incident analysis from local Ollama."""

    request_body = {
        "model": OLLAMA_MODEL,
        "messages": [
            {
                "role": "system",
                "content": system_prompt,
            },
            {
                "role": "user",
                "content": user_prompt,
            },
        ],
        "format": AI_RESPONSE_SCHEMA,
        "think": False,
        "stream": False,
        "keep_alive": "10m",
        "options": {
            "temperature": 0.1,
            "num_ctx": 8192,
            "num_predict": 800,
        },
    }

    request = Request(
        url=(
            f"{OLLAMA_BASE_URL.rstrip('/')}"
            "/api/chat"
        ),
        data=json.dumps(request_body).encode("utf-8"),
        headers={
            "Content-Type": "application/json",
        },
        method="POST",
    )

    try:
        with urlopen(
            request,
            timeout=OLLAMA_TIMEOUT_SECONDS,
        ) as response:
            response_body = response.read().decode(
                "utf-8",
            )

    except HTTPError as error:
        error_body = error.read().decode(
            "utf-8",
            errors="replace",
        )

        raise OllamaError(
            f"Ollama returned HTTP {error.code}: "
            f"{error_body[:1000]}"
        ) from error

    except (URLError, TimeoutError) as error:
        raise OllamaError(
            f"Could not reach Ollama: {error}"
        ) from error

    try:
        response_payload = json.loads(response_body)
        message_content = response_payload["message"]["content"]
        analysis = json.loads(message_content)

    except (
        json.JSONDecodeError,
        KeyError,
        TypeError,
    ) as error:
        raise OllamaError(
            "Ollama returned an invalid structured response."
        ) from error

    return analysis