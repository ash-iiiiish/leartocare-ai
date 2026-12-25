"""Optional LangSmith tracing of each pipeline component.

Off unless LANGSMITH_TRACING=true and a key is set. Only what is passed to
``span`` is sent; nothing is captured automatically. Labels (levels, ratings,
scores) are always sent. Conversation text is sent only when
LANGSMITH_TRACE_CONTENT=true.
"""

import logging
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from typing import Any

import langsmith
from langsmith.run_helpers import get_current_run_tree

from app.core.config import Settings

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class _Tracer:
    client: Any
    project: str
    content: bool


_tracer: _Tracer | None = None


def configure(settings: Settings, client: Any = None) -> None:
    global _tracer
    _tracer = None
    if not settings.langsmith_tracing:
        return
    key = settings.langsmith_api_key
    if client is None:
        if not key or not key.get_secret_value().strip():
            logger.warning("LANGSMITH_TRACING is on but LANGSMITH_API_KEY is not set")
            return
        client = langsmith.Client(
            api_key=key.get_secret_value().strip(),
            api_url=settings.langsmith_endpoint,
            omit_traced_runtime_info=True,
        )
    _tracer = _Tracer(client, settings.langsmith_project, settings.langsmith_trace_content)
    logger.info("tracing_enabled project=%s", settings.langsmith_project)
    if settings.langsmith_trace_content:
        logger.warning(
            "LANGSMITH_TRACE_CONTENT is on: conversation text goes to LangSmith. "
            "Use made-up conversations only."
        )


def record_usage(usage: Any) -> None:
    """Attach token counts to the current model call."""
    run = get_current_run_tree() if _tracer else None
    if run is None or not isinstance(usage, dict):
        return
    run.add_outputs(
        {
            "usage_metadata": {
                "input_tokens": usage.get("prompt_tokens", 0),
                "output_tokens": usage.get("completion_tokens", 0),
                "total_tokens": usage.get("total_tokens", 0),
            }
        }
    )


def flush() -> None:
    """Send anything still queued."""
    if _tracer:
        _tracer.client.flush()


class Span:
    def __init__(self, run: Any = None, content: bool = False):
        self._run = run
        self._content = content

    def output(self, text: dict | None = None, **labels: Any) -> None:
        """``labels`` are always recorded; ``text`` only when content tracing is on."""
        if self._run is not None:
            self._run.add_outputs({**labels, **(text or {} if self._content else {})})


@contextmanager
def span(
    name: str,
    run_type: str = "chain",
    *,
    text: dict | None = None,
    metadata: dict | None = None,
    **labels: Any,
) -> Iterator[Span]:
    """Trace one component. Does nothing when tracing is off."""
    tracer = _tracer
    if tracer is None:
        yield Span()
        return

    inputs = {**labels, **(text or {} if tracer.content else {})}
    failure: BaseException | None = None
    # A child must keep its parent, so the context is only set up for the first span.
    root = get_current_run_tree() is None
    options = {"enabled": True, "client": tracer.client, "project_name": tracer.project}
    with langsmith.tracing_context(**(options | {"metadata": metadata} if root else {"enabled": True})):
        with langsmith.trace(
            name,
            run_type=run_type,
            inputs=inputs,
            metadata=metadata,
            client=tracer.client,
            project_name=tracer.project,
        ) as run:
            try:
                yield Span(run, tracer.content)
                run.end()
            except BaseException as exc:
                # Only the type: messages and tracebacks could quote the conversation.
                failure = exc
                run.end(error=type(exc).__name__)
    if failure:
        raise failure
