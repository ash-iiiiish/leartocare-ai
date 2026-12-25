"""Provider interface. Services depend on this, never on a vendor."""

from abc import ABC, abstractmethod
from typing import Literal

from pydantic import BaseModel


class ChatMessage(BaseModel):
    role: Literal["system", "user", "assistant"]
    content: str


class LLMProvider(ABC):
    @abstractmethod
    async def complete(
        self,
        messages: list[ChatMessage],
        *,
        model: str,
        max_tokens: int,
        temperature: float,
        output: type[BaseModel] | None = None,
    ) -> str:
        """Return the model's text, as JSON matching ``output`` when given. Raise an LLMError subclass on any failure.

        No tools are offered to the model, so it can only produce text.
        """

    async def aclose(self) -> None:
        """Release network resources."""
