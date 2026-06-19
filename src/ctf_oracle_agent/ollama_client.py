from __future__ import annotations

import json
from dataclasses import dataclass
from typing import Any, Callable, Iterable

import requests


@dataclass
class ChatMessage:
    role: str
    content: str


class OllamaClient:
    def __init__(
        self,
        base_url: str,
        model: str,
        timeout: int = 120,
        trace_callbacks: dict[str, Callable[..., Any]] | None = None,
    ) -> None:
        self.base_url = base_url.rstrip("/")
        self.model = model
        self.timeout = timeout
        self.trace_callbacks = trace_callbacks or {}

    def chat(self, messages: Iterable[ChatMessage]) -> str:
        messages_list = [message.__dict__ for message in messages]
        on_start = self.trace_callbacks.get("on_llm_start")
        on_end = self.trace_callbacks.get("on_llm_end")
        span_id = None
        if on_start:
            span_id = on_start(messages_list, self.model)
        payload = {
            "model": self.model,
            "messages": messages_list,
            "stream": False,
            "format": "json",
            "options": {
                "temperature": 0,
            },
        }
        response = requests.post(
            f"{self.base_url}/api/chat",
            json=payload,
            timeout=self.timeout,
        )
        response.raise_for_status()
        body = response.json()
        content = body["message"]["content"]

        # Ollama JSON mode still returns the JSON object as a string.
        json.loads(content)
        if on_end and span_id:
            on_end(span_id, content)
        return content
