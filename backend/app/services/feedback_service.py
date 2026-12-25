"""End of session: decide whether it can be assessed, then score only what is evidenced."""

from app.core.tracing import span
from app.llm.base import ChatMessage, LLMProvider
from app.llm.structured import complete_structured
from app.models.assessment import Assessment, DimensionResult, EvidenceItem
from app.models.conversation import Message, Speaker
from app.models.session import Session, SessionStatus
from app.prompts.feedback import FEEDBACK_PROMPT
from app.schemas.llm_outputs import AssessmentOutput, DimensionOutput
from app.services.conversation_service import ConversationService
from app.services.session_service import SessionService

MIN_STUDENT_TURNS = 3
MAX_TOKENS = 3000
LONG_TRANSCRIPT_CHARS = 14_000
DIMENSIONS = ("communication", "consent", "dignity")
NO_EVIDENCE = "There wasn't enough verifiable evidence in the conversation to score this."


def _normalise(text: str) -> str:
    text = text.replace("\u2019", "'").lower()
    return " ".join(text.split()).strip(" .,!?\"'\u201c\u201d")


def student_turns(session: Session) -> dict[str, Message]:
    return {
        m.id: m for m in session.messages if m.speaker == Speaker.STUDENT and m.in_roleplay
    }


def incomplete_reason(session: Session) -> str | None:
    if session.requires_trainer:
        return "support"
    if session.status == SessionStatus.CHECK_IN:
        return "check_in"
    if len(student_turns(session)) < MIN_STUDENT_TURNS:
        return "insufficient"
    return None


def format_transcript(session: Session) -> str:
    lines = [m for m in session.messages if m.in_roleplay and m.speaker != Speaker.SYSTEM]
    long = sum(len(m.text) for m in lines) > LONG_TRANSCRIPT_CHARS
    out = []
    for m in lines:
        text = m.text[:80] if long and m.speaker == Speaker.MARGARET else m.text
        note = f"  [pressure: {m.analysis.pressure}]" if m.analysis else ""
        out.append(f"[{m.id}] {m.speaker.value.title()}: {text}{note}")
    return "\n".join(out)


def verify(output: DimensionOutput, turns: dict[str, Message]) -> DimensionResult:
    """Keep only quotes that really appear in the cited student message."""
    evidence = []
    for item in output.evidence:
        quote = _normalise(item.quote)
        message = turns.get(item.message_id)
        if message and len(quote) >= 3 and quote in _normalise(message.text):
            evidence.append(EvidenceItem(message_id=item.message_id, quote=item.quote))
    if not evidence:
        return DimensionResult(score=None, explanation=NO_EVIDENCE)
    return DimensionResult(
        score=output.score,
        explanation=output.explanation[:800],
        positives=[p[:200] for p in output.positives[:3]],
        improvements=[p[:200] for p in output.improvements[:3]],
        evidence=evidence[:4],
    )


class FeedbackService:
    def __init__(
        self,
        llm: LLMProvider,
        model: str,
        sessions: SessionService,
        conversation: ConversationService,
    ):
        self._llm = llm
        self._model = model
        self._sessions = sessions
        self._conversation = conversation

    async def end(self, session_id: str, token: str | None) -> Session:
        """End the session and attach feedback. Safe to repeat.

        If the model fails, the session stays open so the student can try again.
        """
        self._sessions.get(session_id, token)
        async with self._conversation.lock(session_id):
            session = self._sessions.get(session_id, token)
            if session.status == SessionStatus.ENDED and session.assessment:
                return session

            reason = incomplete_reason(session)
            with span(
                "session_feedback",
                metadata={"thread_id": session.id},
                student_turns=len(student_turns(session)),
            ) as run:
                assessment = (
                    Assessment(status="incomplete", reason=reason)
                    if reason
                    else await self._assess(session)
                )
                run.output(status=assessment.status, reason=assessment.reason)

            session = self._sessions.get(session_id, token)
            if session.requires_trainer:  # help was requested while we waited
                assessment = Assessment(status="incomplete", reason="support")
            session.status = SessionStatus.ENDED
            session.assessment = assessment
            self._sessions.save(session)
            return session

    async def _assess(self, session: Session) -> Assessment:
        turns = student_turns(session)
        messages = [
            ChatMessage(role="system", content=FEEDBACK_PROMPT),
            ChatMessage(role="user", content=format_transcript(session)),
        ]
        results: dict[str, DimensionResult] = {}
        for _ in range(2):  # ask again if a quote could not be verified
            output = await complete_structured(
                self._llm, messages, AssessmentOutput, model=self._model, max_tokens=MAX_TOKENS
            )
            with span("evidence_check", "tool") as check:
                results = {name: verify(getattr(output, name), turns) for name in DIMENSIONS}
                check.output(
                    scores={name: r.score for name, r in results.items()},
                    verified_quotes={name: len(r.evidence) for name, r in results.items()},
                )
            if all(r.score is not None for r in results.values()):
                return Assessment(status="complete", **results)
        return Assessment(status="incomplete", reason="no_evidence", **results)
