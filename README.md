# LearnToCare AI

Communication practice for healthcare students with Margaret, a fictional
82-year-old care-home resident who doesn't want a shower. A training aid, not a
clinical or grading tool.

> **Do not use with students yet.** The safety wording and distress detection
> have not been reviewed by a safeguarding lead. See Safety below.

## What it does

- Voice or typed conversation, with a recording indicator and live waveform
- Margaret speaks in a soft woman's voice (Groq Orpheus), or your device's voice
  if that isn't available
- Optional LangSmith tracing of each component (`docs/TRACING.md`)
- Margaret replies in character, and her mood follows how you treat her
- Stops the roleplay for distress, or offers a check-in when unsure
- Feedback on communication, consent and dignity, quoting your own words
- Past sessions on this device, pause and resume, optional tips

## Quick start

You need Python 3.11 or newer and a [Groq API key](https://console.groq.com/keys).

**macOS / Linux:** `./run.sh` (or `sh run.sh`)
**Windows:** double-click `run.bat`.

The first run installs the dependencies and creates `backend/.env`. Put your key
after `GROQ_API_KEY=` in that file, stop the server and run it again. Then open
**http://localhost:8000** in Chrome or Edge.

No key yet? Set `LLM_PROVIDER=mock` for scripted demo replies. Demo mode does
not judge what you say and gives no scores.

Use `localhost`: browsers only allow the microphone there or over HTTPS.

## Run by hand

```bash
cd backend
python -m venv .venv
source .venv/bin/activate        # Windows: .venv\Scripts\activate
pip install -r requirements.txt
cp .env.example .env             # Windows: copy .env.example .env
uvicorn app.main:create_app --factory
```

Interactive API docs: http://localhost:8000/docs

## Test

```bash
cd backend && pytest                       # the language model is mocked
cd frontend && npm test                    # Node 20 or newer
cd backend && python -m scripts.live_check # real Groq calls, needs your key
```

Run `live_check` once before relying on anything: it is the only check that
talks to the real models.

## Margaret's voice

The natural voice uses Groq's `canopylabs/orpheus-v1-english`. Open that model
in the Groq console once and accept its terms, or requests fail and your
device's voice is used instead. The free tier allows only a little use (check
Limits in the console), so expect the device voice after a few conversations.

Change it in `backend/.env`: `TTS_VOICE` (`autumn`, `diana`, `hannah`),
`TTS_DIRECTION` (how to speak, e.g. `softly`), or `TTS_PROVIDER=browser`.

## Feedback scores

Each area is scored 0 to 10. A score is shown only when the model quotes words
you really said; otherwise it reads "Not scored". Sessions with fewer than three
messages, or stopped for a check-in or support, are not scored. Margaret saying
no never counts against you.

## Data and privacy

- No audio is stored. Your browser's speech recognition may send audio to its
  maker's servers.
- Conversation text is sent to Groq, and Margaret's lines again for her voice.
- With LangSmith tracing on, labels (and, if you choose, text) go to LangSmith.
- Transcripts are stored **unencrypted** in `backend/data/sessions.db`.
  Abandoned sessions are deleted after 60 idle minutes; finished and flagged
  ones after 7 days.
- Each session has its own token, kept in the browser's local storage. Anyone
  using the same browser profile can open its past sessions, so use
  "Clear history" on shared computers.

## Voice check (do this on your own devices)

| Check | Chrome | Safari | Firefox |
| --- | --- | --- | --- |
| Margaret speaks her opening line | | | |
| Mic permission prompt, then live waveform | | | n/a |
| Your words appear and can be edited | | | n/a |
| Blocking the mic shows a clear message | | | n/a |
| Typing fallback works | | | |
| End session shows feedback | | | |

## Check Groq with your key

```bash
cd backend
python -m scripts.live_check
```

## Test

```bash
cd backend
pytest
```

## Safety

The student is checked before Margaret answers.

| Result | What happens |
| --- | --- |
| Explicit self-harm wording | Escalates at once, without the model |
| Model says distress | Escalates: roleplay stops and cannot resume |
| Model is unsure, or the check fails | Check-in: continue or get support |

**Before any student uses it:** set `SUPPORT_CONTACTS` and `TRAINER_CONTACT` in
`backend/.env`, and have a safeguarding lead review
`app/services/safety_messages.py` and `app/prompts/distress_detection.py`.
Nobody is notified automatically. This is not a clinical assessment.

## How Margaret adapts

Rules in `app/services/resident_state.py`, not the model, decide her state.
Pressure lowers trust and comfort and makes her refuse. Respect, empathy,
patience and asking permission raise them slowly. An apology wins back half of
what was lost. She can agree only after her worry is acknowledged, with both
scores at 65 or more and two calm messages since any pressure.

## Known limitations

- **Never run against the real Groq service during development**, so reply
  quality, safety judgements and scoring are untested.
- Real microphone and voice output were not tested; browser tests used fakes.
- `run.bat` has not been run on Windows.
- Voice input needs a browser with speech recognition (Chrome, Edge, Safari).
- No accounts: a flagged session does not identify the student and nobody is
  notified.
- The fixed phrase screen for distress is English only.
- Each message makes two model calls (three when summarising), so a free Groq
  tier can report "busy" with several students.
- One server process only. Rate limits are per IP, so a classroom behind one
  address shares them.

## More

- `docs/ARCHITECTURE.md`: how it fits together, API and extension points
- `docs/DEPLOYMENT.md`: putting it on a server


# Contributor: ash-iiiiish
