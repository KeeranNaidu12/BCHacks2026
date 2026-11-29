# FireWatch — Okanagan Wildfire Check-In

**BC Hacks 2026**

FireWatch is an SMS phone tree for wildfire evacuations. Official alerts tell people when to leave. FireWatch helps a street captain see which households have checked in, which have asked for help, and which still need a follow-up. It supplements official alerts; it does not issue evacuation orders.

## Table of contents

- [How the check-in works](#how-the-check-in-works)
- [Current status](#current-status)
- [Tech stack](#tech-stack)
- [Project guide](docs/README.md)
- [Local development](docs/local-development.md)
- [Wildfire simulation](docs/wildfire-simulation.md)

## How the check-in works

1. A street captain starts a check-in for their neighbourhood.
2. Households receive an SMS asking them to reply `SAFE`, `HELP`, or `AWAY`.
3. Replies update the captain's map and priority list.
4. Households that haven't replied get a reminder, then the captain is alerted so they can follow up.

## Current status

This checkout has the Flask landing page, PostGIS database setup, and a standalone wildfire simulation. The SMS check-in workflow above is the intended MVP. Captain and household enrollment, sending and receiving SMS, the live dashboard, and automated follow-ups are not wired up in this checkout.

## Tech stack

| Area | Stack |
| --- | --- |
| Backend | Python 3.12, Flask (JSON API), SQLAlchemy, GeoAlchemy2 |
| Database | PostgreSQL with PostGIS |
| Frontend | React 18, TypeScript, Vite, React Router |
| Captain map | SVG map on OpenStreetMap tiles, with the BC Wildfire Service active-fire feed |
| Address lookup | BC Address Geocoder |
| SMS | Twilio (inbound webhook and outbound texts) |
| Background jobs | A Python worker that sends queued texts, reminders and captain alerts, and runs the AI reader |
| AI reply reader | Groq (`openai/gpt-oss-120b`) with Zero Data Retention; replies in any language |
| Security | Flask-Login, Flask-WTF (CSRF), Flask-Limiter with Redis, Fernet-encrypted phone numbers |
| Local development | Docker Compose |
| Hosting | Render (Docker web service, Postgres, Key Value), gunicorn |

The [wildfire simulation](docs/wildfire-simulation.md) uses Matplotlib and runs separately from the web app.
