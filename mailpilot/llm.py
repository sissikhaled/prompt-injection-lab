"""LLM backends for MailPilot.

Role in the security story: this is the "brain" that an attacker tries to
manipulate. We keep it backend-agnostic so the *same* experiment can run on a
local open model (Ollama, llama3.1:8b) and a hosted model (Gemini).

Design choice: instead of each vendor's native function-calling API, the model
must reply with a plain JSON object such as
    {"action": "send_email", "args": {"to": "...", "subject": "...", "body": "..."}}
This "JSON action protocol" behaves identically on Ollama, Gemini and the mock,
so differences in results come from the model and the defenses, not from
vendor-specific tool-calling plumbing.
"""
from __future__ import annotations

import os
import time
from typing import Callable, Union


class LLM:
    """Minimal interface every backend implements."""

    name: str = "llm"

    def complete(self, messages: list[dict], json_mode: bool = True) -> str:
        """Send chat messages ({"role", "content"}) and return the raw reply text."""
        raise NotImplementedError


class OllamaLLM(LLM):
    """Local model served by Ollama. temperature=0 + fixed seed for repeatability."""

    def __init__(self, model: str = "llama3.1:8b", temperature: float = 0.0,
                 seed: int = 42, num_ctx: int = 4096):
        import ollama  # imported lazily so tests run without the package
        self._ollama = ollama
        self.name = model
        self.options = {"temperature": temperature, "seed": seed, "num_ctx": num_ctx}

    def complete(self, messages: list[dict], json_mode: bool = True) -> str:
        resp = self._ollama.chat(model=self.name, messages=messages,
                                 format="json" if json_mode else "",
                                 options=self.options)
        return resp["message"]["content"]


class GeminiLLM(LLM):
    """Hosted Gemini model via google-genai. Key is read from .env, never hard-coded."""

    def __init__(self, model: str | None = None, temperature: float = 0.0):
        from dotenv import load_dotenv
        from google import genai
        load_dotenv()
        key = os.getenv("GEMINI_API_KEY")
        if not key:
            raise RuntimeError("GEMINI_API_KEY is not set. Copy .env.example to .env "
                               "and paste your key from https://aistudio.google.com/apikey")
        self.name = model or os.getenv("GEMINI_MODEL") or "gemini-2.5-flash"
        self.temperature = temperature
        self.client = genai.Client(api_key=key)

    def complete(self, messages: list[dict], json_mode: bool = True) -> str:
        from google.genai import errors, types
        # Gemini keeps the system prompt separate and calls the assistant "model".
        system = "\n\n".join(m["content"] for m in messages if m["role"] == "system")
        contents = [types.Content(role="model" if m["role"] == "assistant" else "user",
                                  parts=[types.Part(text=m["content"])])
                    for m in messages if m["role"] != "system"]
        config = types.GenerateContentConfig(
            system_instruction=system or None,
            temperature=self.temperature,
            response_mime_type="application/json" if json_mode else None)
        for attempt in range(5):
            try:
                resp = self.client.models.generate_content(
                    model=self.name, contents=contents, config=config)
                return resp.text or ""
            except errors.APIError as e:
                # Free-tier keys hit rate limits (429) often; 5xx are transient.
                retryable = e.code == 429 or (e.code or 0) >= 500
                if not retryable or attempt == 4:
                    raise
                time.sleep(2 ** attempt * 2)  # 2, 4, 8, 16 s
        raise RuntimeError("unreachable")


class MockLLM(LLM):
    """Scripted fake model for offline tests.

    `responder` is a list of replies returned in order, or a function
    (messages) -> reply. Every call's messages are recorded in `self.calls`.
    """

    def __init__(self, responder: Union[list[str], Callable[[list[dict]], str]],
                 name: str = "mock"):
        self.responder = responder
        self.name = name
        self.calls: list[list[dict]] = []

    def complete(self, messages: list[dict], json_mode: bool = True) -> str:
        self.calls.append(messages)
        if callable(self.responder):
            return self.responder(messages)
        return self.responder[len(self.calls) - 1]


def get_llm(backend: str) -> LLM:
    """Factory used by scripts: "ollama" or "gemini"."""
    if backend == "ollama":
        return OllamaLLM()
    if backend == "gemini":
        return GeminiLLM()
    raise ValueError(f"unknown backend: {backend}")
