# SMS check-ins (Programmer B)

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
React dashboard ──► GET /api/groups/<id>/checkin (polls for counts, map points, priority list)
```

The `messages` table is the send queue (an outbox). Escalation is worked out from the
database on every tick, so a worker restart can't lose a reminder.

## Captain API (JSON, for the React frontend)

All need a logged-in captain of that group. POSTs need the `X-CSRFToken` header,
which `frontend/src/api.ts` already sends.

| Method | Path | Body | Returns |
| --- | --- | --- | --- |
| GET | `/api/groups/<id>/checkin` | | `{event: null}` or `{event, counts, checkins}` sorted by priority |
| POST | `/api/groups/<id>/checkin` | | `201 {event}`, or `409` if one is running |
| POST | `/api/events/<id>/all-clear` | | `{event}` |
| POST | `/api/checkins/<id>/status` | `{"status": "SAFE"}` | `{checkin}` |

Each item in `checkins` has `status`, `reply`, `remindersSent` and a `household` with
`address`, `lat`, `lng` and the needs flags. Priority order: HELP, no reply with a
priority need, no reply, unclear, away, safe.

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
The demo captain logs in as `demo-captain@rollcall.test` / `demo-pass-123`.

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

> Roll Call: your captain has been alerted. If you're in immediate danger, call 911.

Advanced Opt-Out can't be turned off again without contacting Twilio support.
STOP works the same way: Twilio blocks further texts and we set `contacts.opted_out`.
