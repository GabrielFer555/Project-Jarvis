"""Langfuse tracing for one conversational turn at a time."""

import json
from base64 import b64encode
from contextlib import contextmanager
from typing import Iterator
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen
from uuid import UUID

from langfuse import get_client, propagate_attributes
from langfuse.langchain import CallbackHandler

from .settings import Settings, load_settings

_client = None


def init_observability() -> None:
    """Initialize the SDK singleton from its LANGFUSE_* environment variables."""
    global _client
    _client = get_client()


def ping_langfuse(settings: Settings | None = None) -> None:
    """Require both readiness and a project authenticated with the SDK key pair."""
    settings = settings or load_settings()
    base_url = settings.langfuse_base_url.rstrip("/")
    credentials = f"{settings.langfuse_public_key}:{settings.langfuse_secret_key}"
    authorization = "Basic " + b64encode(credentials.encode("utf-8")).decode("ascii")
    try:
        ready = Request(f"{base_url}/api/public/ready", method="GET")
        with urlopen(ready, timeout=5) as response:
            if not 200 <= response.getcode() < 300:
                raise ValueError("ready returned a non-success status")

        projects = Request(
            f"{base_url}/api/public/projects",
            headers={"Authorization": authorization, "Accept": "application/json"},
            method="GET",
        )
        with urlopen(projects, timeout=5) as response:
            if not 200 <= response.getcode() < 300:
                raise ValueError("projects returned a non-success status")
            body = json.loads(response.read())
        if not isinstance(body, dict) or not isinstance(body.get("data"), list):
            raise ValueError("projects returned an invalid body")
        if not any(isinstance(item, dict) and item.get("id") for item in body["data"]):
            raise ValueError("projects returned no authenticated project")
    except (HTTPError, URLError, TimeoutError, OSError, ValueError, TypeError):
        raise RuntimeError("Langfuse inacessível") from None


class TurnTrace:
    def __init__(self, client, root_span, handler: CallbackHandler) -> None:
        self.client = client
        self.root_span = root_span
        self.handler = handler

    def complete(self, spoken: str, reasoning: str | None, tool_calls: list[dict]) -> None:
        self.root_span.update(output=spoken)
        with self.client.start_as_current_observation(
            as_type="span",
            name="decisao",
            output={
                "pensamento": reasoning,
                "tools_oferecidas": [],
                "tool_calls": tool_calls,
                "considerou_tools": bool(tool_calls),
                "falado": spoken,
            },
        ):
            pass

    def fail(self, exc: Exception) -> None:
        self.root_span.update(level="ERROR", status_message=str(exc))


@contextmanager
def trace_turn(session_id: UUID, text: str) -> Iterator[TurnTrace]:
    """Open a root observation, nest LangChain calls, and flush at turn end."""
    client = _client or get_client()
    try:
        with propagate_attributes(session_id=str(session_id)):
            with client.start_as_current_observation(
                as_type="span", name="jarvis.turn", input=text
            ) as root_span:
                yield TurnTrace(client, root_span, CallbackHandler())
    finally:
        try:
            client.flush()
        except Exception as exc:
            print(f"Falha ao enviar trace ao Langfuse: {exc}")


def tool_calls_from_message(message) -> list[dict]:
    """Preserve emitted tool calls without interpreting the reasoning text."""
    result = []
    for call in getattr(message, "tool_calls", None) or []:
        if not isinstance(call, dict):
            continue
        args = call.get("args")
        try:
            json.dumps(args)
        except (TypeError, ValueError):
            args = str(args)
        result.append({"name": str(call.get("name", "")), "args": args})
    return result
