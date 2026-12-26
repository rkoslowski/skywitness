"""The one place that talks to a model, over the OpenAI-style chat API of llama.cpp."""

import json
import os
import time
import urllib.request
from dataclasses import dataclass
from typing import Any

DEFAULT_URL = "http://127.0.0.1:8089/v1"
TIMEOUT_S = 300


@dataclass(frozen=True)
class Reply:
    text: str
    model: str
    duration_s: float
    prompt_tokens: int
    output_tokens: int
    # Speed details, only reported by llama.cpp.
    timings: dict[str, float]


def ask(system: str, user: str, schema: dict[str, Any], max_tokens: int = 400) -> Reply:
    """Ask for JSON that follows `schema`. The server enforces the shape, not the content."""
    body = {
        "model": os.environ.get("SKYWITNESS_LLM_MODEL", "local"),
        "messages": [{"role": "system", "content": system}, {"role": "user", "content": user}],
        "response_format": {
            "type": "json_schema",
            "json_schema": {"name": "answer", "strict": True, "schema": schema},
        },
        "temperature": 0,
        "seed": 0,
        "max_tokens": max_tokens,
    }
    headers = {"Content-Type": "application/json"}
    if key := os.environ.get("SKYWITNESS_LLM_KEY"):
        headers["Authorization"] = f"Bearer {key}"
    url = os.environ.get("SKYWITNESS_LLM_URL", DEFAULT_URL).rstrip("/") + "/chat/completions"
    request = urllib.request.Request(url, json.dumps(body).encode(), headers)
    start = time.monotonic()
    with urllib.request.urlopen(request, timeout=TIMEOUT_S) as response:
        answer = json.load(response)
    return Reply(
        text=answer["choices"][0]["message"]["content"],
        model=answer["model"],
        duration_s=time.monotonic() - start,
        prompt_tokens=answer["usage"]["prompt_tokens"],
        output_tokens=answer["usage"]["completion_tokens"],
        timings=answer.get("timings", {}),
    )
