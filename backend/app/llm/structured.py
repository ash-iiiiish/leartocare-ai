"""Request JSON matching a model, validate it, and retry once if it does not."""

import logging
from typing import TypeVar

from pydantic import BaseModel, ValidationError

from app.core.exceptions import LLMError
from app.llm.base import ChatMessage, LLMProvider

logger = logging.getLogger(__name__)

T = TypeVar("T", bound=BaseModel)


async def complete_structured(
    llm: LLMProvider,
    messages: list[ChatMessage],
    output: type[T],
    *,
    model: str,
    max_tokens: int,
    temperature: float = 0.0,
) -> T:
    for attempt in (1, 2):
        raw = await llm.complete(
            messages,
            model=model,
            max_tokens=max_tokens,
            temperature=temperature,
            output=output,
        )
        try:
            return output.model_validate_json(raw)
        except ValidationError:
            # The error text would quote model output, so it is not logged.
            logger.warning("invalid_output schema=%s attempt=%d", output.__name__, attempt)
    raise LLMError()
