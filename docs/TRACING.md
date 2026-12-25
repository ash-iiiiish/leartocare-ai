# LangSmith tracing

## Turn it on

1. Create an API key at https://smith.langchain.com.
2. In `backend/.env` set `LANGSMITH_TRACING=true` and `LANGSMITH_API_KEY=...`.
3. Restart. `python -m scripts.live_check` (from `backend`) checks the
   connection and produces a few traces.
4. Open the `learntocare-ai` project in LangSmith. The Threads view groups the
   turns of one session.

## What you see

```
conversation_turn                 status, who replied
├─ safety_check          (tool)   level; source: phrase | model | check_failed
│  └─ llm:SafetyAssessment
├─ communication_analysis         ratings, pressure, asked_consent, ...
│  └─ llm:TurnAnalysis
├─ resident_state        (tool)   trust, comfort, mood, consent
├─ memory_summary                 only when the history gets long
└─ character_reply                attempts, whether a scripted line was used
   ├─ llm:ResidentReply
   └─ reply_guard        (tool)   accepted, or why not

session_feedback                  status, reason
├─ llm:AssessmentOutput
└─ evidence_check        (tool)   scores, verified quotes

margaret_voice           (tool)   voice, characters, cached, requests
```

The model is offered no tools. "tool" marks the app's own checks, so you can
filter for them. Model runs show token counts when Groq returns them.

## Privacy

- By default **no conversation text** is sent. Names of steps, timings, token
  counts, session ids, error types and labels (including the safety level and
  scores) are sent.
- `LANGSMITH_TRACE_CONTENT=true` adds what was said, the prompts and replies,
  **including messages that trigger the safety check**. Use it only with made-up
  conversations.
- Session tokens and API keys are never sent.
