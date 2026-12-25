"""Audio for Margaret's lines only, so the voice quota can't be used for other text."""

from collections import OrderedDict

from app.core.exceptions import MessageNotFoundError, VoiceUnavailableError
from app.core.tracing import span
from app.llm.groq_speech import GroqSpeech
from app.models.conversation import Speaker
from app.services.session_service import SessionService

CACHE_SIZE = 64  # held in memory only; replays and repeated lines cost nothing


class SpeechService:
    def __init__(self, sessions: SessionService, speech: GroqSpeech | None):
        self._sessions = sessions
        self._speech = speech
        self._cache: OrderedDict[str, bytes] = OrderedDict()

    @property
    def available(self) -> bool:
        return self._speech is not None

    async def audio(self, session_id: str, token: str | None, message_id: str) -> bytes:
        session = self._sessions.get(session_id, token)
        text = next(
            (
                m.text
                for m in session.messages
                if m.id == message_id and m.speaker == Speaker.MARGARET
            ),
            None,
        )
        if text is None:
            raise MessageNotFoundError()
        if self._speech is None:
            raise VoiceUnavailableError()

        with span(
            "margaret_voice", "tool", metadata={"thread_id": session.id},
            voice=self._speech.voice, characters=len(text), text={"line": text},
        ) as run:
            cached = self._cache.get(text)
            if cached:
                self._cache.move_to_end(text)
                run.output(cached=True, requests=0)
                return cached
            audio, requests = await self._speech.synthesize(text)
            run.output(cached=False, requests=requests)
        self._cache[text] = audio
        if len(self._cache) > CACHE_SIZE:
            self._cache.popitem(last=False)
        return audio

    async def aclose(self) -> None:
        if self._speech:
            await self._speech.aclose()
