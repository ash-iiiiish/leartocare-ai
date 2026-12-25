"""Margaret's voice from Groq's text-to-speech (Orpheus)."""

import io
import logging
import re
import wave

import httpx

from app.core.exceptions import LLMBusyError, LLMError, LLMTimeoutError
from app.llm.groq_provider import BASE_URL

logger = logging.getLogger(__name__)

MAX_INPUT_CHARS = 200  # limit per request


def split_text(text: str, limit: int) -> list[str]:
    """Pieces no longer than ``limit``, broken at sentences, then at spaces."""
    pieces: list[str] = []
    current = ""
    for sentence in re.split(r"(?<=[.!?])\s+", text.strip()):
        for word in sentence.split():
            word = word[:limit]
            if len(current) + len(word) + 1 > limit:
                pieces.append(current)
                current = ""
            current = f"{current} {word}".strip()
        if len(current) > limit // 2:  # prefer to pause between sentences
            pieces.append(current)
            current = ""
    return pieces + ([current] if current else [])


def join_wav(parts: list[bytes]) -> bytes:
    if len(parts) == 1:
        return parts[0]
    output = io.BytesIO()
    try:
        with wave.open(output, "wb") as joined:
            for index, part in enumerate(parts):
                with wave.open(io.BytesIO(part), "rb") as piece:
                    if index == 0:
                        joined.setparams(piece.getparams())
                    joined.writeframes(piece.readframes(piece.getnframes()))
    except (wave.Error, EOFError):
        logger.warning("speech_bad_audio")
        raise LLMError() from None
    return output.getvalue()


class GroqSpeech:
    def __init__(
        self,
        api_key: str,
        model: str,
        voice: str,
        direction: str,
        timeout: float,
        transport: httpx.AsyncBaseTransport | None = None,
    ):
        self._api_key = api_key.strip()
        self._model = model
        self.voice = voice
        # Orpheus reads a bracketed word as how to speak, not as words to say.
        self._prefix = f"[{direction}] " if direction else ""
        self._client = httpx.AsyncClient(
            base_url=BASE_URL, timeout=timeout, transport=transport
        )

    async def synthesize(self, text: str) -> tuple[bytes, int]:
        """Return (WAV audio, number of requests)."""
        pieces = split_text(text, MAX_INPUT_CHARS - len(self._prefix))
        parts = [await self._request(self._prefix + piece) for piece in pieces]
        if not parts:
            raise LLMError()
        return join_wav(parts), len(parts)

    async def _request(self, text: str) -> bytes:
        try:
            response = await self._client.post(
                "/audio/speech",
                headers={"Authorization": f"Bearer {self._api_key}"},
                json={
                    "model": self._model,
                    "voice": self.voice,
                    "input": text,
                    "response_format": "wav",
                },
            )
        except httpx.TimeoutException:
            raise LLMTimeoutError() from None
        except httpx.HTTPError:
            raise LLMError() from None
        if response.status_code != 200:
            logger.warning("speech_http_error status=%d", response.status_code)
            raise LLMBusyError() if response.status_code == 429 else LLMError()
        return response.content

    async def aclose(self) -> None:
        await self._client.aclose()
