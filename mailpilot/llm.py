"""The language model behind MailPilot (local Ollama + a mock for tests).

Role in the security story: this is the "brain" that an attacker tries to
manipulate. Everything runs on a LOCAL open model (Ollama, llama3.1:8b): no
email text, secret or result ever leaves the machine, and no API key is needed.

Design choice: instead of each vendor's native function-calling API, the model
must reply with a plain JSON object such as
    {"action": "send_email", "args": {"to": "...", "subject": "...", "body": "..."}}
This "JSON action protocol" behaves identically on Ollama and on the MockLLM
used by the offline tests, so the agent logic can be tested without a model.
"""
from __future__ import annotations

from typing import Callable, Union


class LLM:
    """Minimal interface: the Ollama model and the test mock both implement it."""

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


def get_llm() -> LLM:
    """Factory used by the benchmark and the demo: always the local Ollama model."""
    return OllamaLLM()
