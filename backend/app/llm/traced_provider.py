"""Records every model call as an LLM run, whichever provider makes it."""

from pydantic import BaseModel

from app.core.tracing import span
from app.llm.base import ChatMessage, LLMProvider


class TracedProvider(LLMProvider):
    def __init__(self, inner: LLMProvider, provider: str):
        self._inner = inner
        self._provider = provider

    async def complete(
        self,
        messages: list[ChatMessage],
        *,
        model: str,
        max_tokens: int,
        temperature: float,
        output: type[BaseModel] | None = None,
    ) -> str:
        step = output.__name__ if output else "text"
        with span(
            f"llm:{step}",
            "llm",
            text={"messages": [m.model_dump() for m in messages]},
            metadata={"ls_provider": self._provider, "ls_model_name": model},
            max_tokens=max_tokens,
            temperature=temperature,
        ) as run:
            result = await self._inner.complete(
                messages,
                model=model,
                max_tokens=max_tokens,
                temperature=temperature,
                output=output,
            )
            run.output(text={"content": result})
            return result

    async def aclose(self) -> None:
        await self._inner.aclose()
