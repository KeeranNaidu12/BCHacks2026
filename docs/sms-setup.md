# SMS check-ins

[Documentation index](README.md) · [Local development](local-development.md)

## How it fits together

```
React dashboard ──► POST /api/groups/<id>/checkin
                    checkins/service.py writes the event, one check-in per household
                    and one 'queued' message per contact, in one transaction
worker          ──► sends queued messages through the SMS provider
                ──► reminder at 10 min, captain alert at 20 min
Resident reply  ──► Twilio ──► POST /sms/inbound
                    signature check → dedupe → find contact by phone hash
                    → parse SAFE/HELP/AWAY → update check-in → reply
React dashboard ──► GET /api/groups/<id>/map (every 5 s: counts, map points, priority list, flags)
```

The `messages` table is the send queue (an outbox). Escalation is worked out from the
database on every tick, so a worker restart can't lose a reminder.

## Captain API (JSON, for the React frontend)

All need a logged-in captain or sub-captain of that group; anyone else gets a 404, so the
group's existence isn't confirmed. POSTs need the `X-CSRFToken` header, which
`frontend/src/api.ts` already sends.

| Method | Path | Body | Returns |
| --- | --- | --- | --- |
| GET | `/api/groups/<id>/map` | | `{group, event, households, counts, flags, center, orderPolygon}` |
| POST | `/api/groups/<id>/checkin` | | `201 {event}`, or `409` if one is running |
| POST | `/api/events/<id>/all-clear` | | `{event}` |
| POST | `/api/checkins/<id>/status` | `{"status": "SAFE"}` | `{checkin}` |
| POST | `/api/flags/<id>/resolve` | | `204`: the resident report leaves the dashboard |

Each item in `households` has `address`, `lat`, `lng`, `status`, `reply`, `parsedBy`,
`needs`, `delivery`, `escalation` and `repliedAt`, already sorted by priority: HELP,
no reply with a priority need, no reply, unclear, away, safe.

## 1. Try it with the mock provider (no Twilio)

`docker compose up` starts the database, Redis, backend, worker and frontend.
In another terminal:

```powershell
docker compose exec backend python scripts/sms_demo.py setup --phone +12505550100 --phone +12505550101
docker compose exec backend python scripts/sms_demo.py start
docker compose exec backend python scripts/sms_demo.py reply --phone +12505550100 --body "we're safe"
docker compose exec backend python scripts/sms_demo.py status
```

`docker compose logs -f worker` shows each `[mock sms]`. For a quick escalation demo set
`REMINDER_AFTER_MINUTES=1` and `CAPTAIN_ALERT_AFTER_MINUTES=2` in `.env`.
The demo captain logs in as `demo-captain@firewatch.test` / `demo-pass-123`.

## 2. Real texts with Twilio

1. Buy a **Canadian** number (+1 250 or +1 236). Canadian long codes don't need US A2P 10DLC registration.
2. **Trial accounts can only text verified numbers.** Verify every demo phone, judges' included,
   or upgrade. Trial texts also start with "Sent from your Twilio trial account".
3. In `.env`: `SMS_PROVIDER=twilio`, SID, auth token, from number, and `TRUST_PROXY=true`.
4. `ngrok http 5000`, then set the number's **A message comes in** webhook to
   `https://<your-id>.ngrok-free.app/sms/inbound` (HTTP POST). Without `TRUST_PROXY=true`
   every reply gets a 403, because Twilio signs the https URL and Flask sees http.
5. `sms_demo.py setup --captain-phone <your phone> --phone <a verified phone>`, `start`, reply from the phone.

## 3. The HELP keyword

Twilio reserves HELP, STOP and START. A bare "HELP" makes Twilio send its own canned text
("Reply STOP to unsubscribe. Msg&Data Rates May Apply.") as well as forwarding it to us; we
still mark the household HELP and alert the captain.

To replace the canned text, put the number in a **Messaging Service**, turn on
**Advanced Opt-Out**, and set the HELP reply to:

> FireWatch: if a check-in is running, your captain has been alerted. If you're in immediate danger, call 911.

("If a check-in is running" matters: Twilio sends this reply even when no check-in is
active.) With Advanced Opt-Out on, Twilio forwards the text with `OptOutType=HELP`; the
webhook marks the household HELP and alerts the captain, but sends no second reply.
Advanced Opt-Out can't be turned off again without contacting Twilio support.
STOP works the same way: Twilio blocks further texts and we set `contacts.opted_out`.

## 4. AI reading of replies (optional)

The keyword parser handles "SAFE", "help", "not home". The worker then sends every reply
that isn't a single bare keyword to an AI model (`app/ai_parser.py`), with the prompt from
`app/ai_prompt.py`. The rules are in code, not the prompt:

- The AI can make a reply **more** urgent, never less: it never lowers a HELP, can raise a
  keyword SAFE / AWAY to HELP, and turns a SAFE it can't confirm into UNCLEAR for the captain.
- An UNCLEAR reply becomes HELP if the AI says so, or SAFE / AWAY only with confidence
  of at least `AI_MIN_CONFIDENCE` (0.8). Otherwise it stays UNCLEAR for the captain.
- Flags (e.g. "Mrs Dubois next door, no ride") appear in `GET /api/groups/<id>/map` as `flags`.
- Only the reply text goes to the model. If the model fails, the reply is retried up to
  3 times, then left for the captain. Nothing else changes.

The full table of rules is in the [project README](../README.md#how-a-reply-is-read).

Turn it on in `.env`:

```
AI_PROVIDER=groq
GROQ_API_KEY=gsk_...
AI_MODEL=openai/gpt-oss-120b
```

Check the key and model with one reply, without saving anything:

```powershell
docker compose exec backend python scripts/try_ai.py "we're out but mrs dubois next door has no ride"
```

`AI_PROVIDER=mock` runs everything without a key (the mock always answers UNCLEAR).

To score the AI against the labelled replies in `eval/cases.csv`, see
[Score the AI reader](local-development.md#4-score-the-ai-reader).
