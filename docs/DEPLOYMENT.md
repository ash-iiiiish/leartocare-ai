# Deployment

## Before students use it

1. Set `SUPPORT_CONTACTS` and `TRAINER_CONTACT`, and verify each number.
2. Have a safeguarding lead review `services/safety_messages.py` and
   `prompts/distress_detection.py`, and test them with the real model.
3. Agree who checks on a student after an escalation. The app notifies nobody.
4. Tell students their text is sent to Groq and stored for up to 7 days.

## One server (frontend and backend together)

```bash
cd backend
pip install -r requirements.txt
uvicorn app.main:create_app --factory --host 127.0.0.1 --port 8000
```

- Put an HTTPS reverse proxy in front. The microphone needs HTTPS.
- Configure uvicorn's `--proxy-headers` and `--forwarded-allow-ips` so rate
  limits see real client addresses.
- Run **one** worker. Session locks and rate limits live in the process.
- Keep `GROQ_API_KEY` in the environment or a protected `.env`.
- Keep `backend/data/` private and on persistent disk.
- There is no login. Restrict access (VPN or proxy authentication) so strangers
  can't spend your model quota.

## Frontend hosted separately

Set `SERVE_FRONTEND=false` and `CORS_ORIGINS` to the frontend's address on the
backend, and set `apiBase` in `frontend/config.js`.
