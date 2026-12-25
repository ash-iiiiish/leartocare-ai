# Architecture

One FastAPI application (a modular monolith) and a plain HTML/CSS/JavaScript
frontend with no build step.

```
browser: speech recognition -> text -> POST /messages
server:  validate -> safety check + communication analysis
                  -> resident state (rules) -> Margaret reply (model)
                  -> reply guard -> response
browser: show text -> speak it
```

| Folder | Holds |
| --- | --- |
| `backend/app/api` | Routes, dependencies, middleware |
| `backend/app/services` | Business rules |
| `backend/app/llm` | Model provider interface, Groq and mock |
| `backend/app/repositories` | Session storage: memory, SQLite |
| `backend/app/prompts`, `personas` | Text given to the model, resident definitions |
| `frontend/js` | Screen flow, API client, speech adapters |

## Decisions

- The safety service outranks the character. Its messages are fixed text, never
  generated, and never spoken as Margaret.
- Trust, comfort and consent are decided by rules in `resident_state.py`. The
  model words the reply but cannot agree to care on its own.
- Model output is validated against strict schemas. The model has no tools.
- A score needs a quote that really appears in a student message.

## API

Calls on a session need the `X-Session-Token` header.

| Endpoint | Purpose |
| --- | --- |
| `GET /api/health` | Provider, and whether a key is set (not whether it is valid) |
| `POST /api/sessions` | New session, token, opening line |
| `GET /api/sessions/{id}` | Status, transcript, feedback |
| `POST /api/sessions/{id}/messages` | `text`, `client_message_id`, `input_mode` |
| `POST /api/sessions/{id}/pause`, `/resume` | Pause; resume (never after escalation) |
| `POST /api/sessions/{id}/support` | Student asks for help |
| `POST /api/sessions/{id}/end` | End and return feedback; safe to repeat |
| `POST /api/sessions/{id}/messages/{message_id}/flag` | "Felt unrealistic" |
| `DELETE /api/sessions/{id}` | Delete (refused for flagged sessions) |
| `GET /api/sessions/{id}/messages/{message_id}/audio` | Margaret's line as speech |

## Extension points

| To add | Change |
| --- | --- |
| PostgreSQL or Redis | Implement `repositories/base.py` |
| Another resident | Add `personas/<name>.json`, adjust the prompt, add a picker |
| Another model provider | Implement `llm/base.py`, register in `llm/factory.py` |
| Another voice service | Replace `llm/groq_speech.py` behind `synthesize()` |
| Streaming or WebSockets | New route beside `routes/sessions.py`; keep the safety check first |
| Trainer dashboard | Needs accounts first; read `requires_trainer` and flagged replies |
