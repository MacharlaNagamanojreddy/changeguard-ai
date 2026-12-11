"""LLM providers. Only a local Ollama server is implemented."""

import json
from typing import Protocol

import httpx2 as httpx


class LLMError(Exception):
    pass


class LLMProvider(Protocol):
    name: str

    def generate_json(self, prompt: str, schema: dict) -> dict: ...


class OllamaProvider:
    def __init__(
        self, base_url: str, model: str, timeout: float = 120,
        transport: httpx.BaseTransport | None = None,
    ):  # fmt: skip
        self.name = f"ollama:{model}"
        self.model = model
        self.http = httpx.Client(base_url=base_url, timeout=timeout, transport=transport)

    def generate_json(self, prompt: str, schema: dict) -> dict:
        try:
            response = self.http.post(
                "/api/generate",
                json={
                    "model": self.model,
                    "prompt": prompt,
                    "stream": False,
                    "format": schema,
                    "options": {"temperature": 0, "num_ctx": 4096},
                    "keep_alive": "2m",  # free memory soon on small machines
                },
            )
            response.raise_for_status()
            return json.loads(response.json()["response"])
        except (httpx.HTTPError, KeyError, ValueError) as error:
            raise LLMError(f"{self.name} did not return a usable answer.") from error
