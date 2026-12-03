# FireWatch documentation

[Back to the project README](../README.md)

| Guide | Start here if you want to… |
| --- | --- |
| [Local development](local-development.md) | Run the whole app with Docker Compose, run the tests and the AI eval. |
| [SMS check-ins](sms-setup.md) | How texts go out and replies come back, the AI reader's rules, Twilio and the HELP keyword. |
| [Captain dashboard and demo](captain-map.md) | What the dashboard shows, and how to start an isolated demo with sample households. |
| [Training boundaries](geo-replay.md) | Draw a training evacuation boundary on the demo dashboard, or load one from GeoJSON. |
| [Wildfire simulation](wildfire-simulation.md) | Run the fire-spread and route-planning training tool on its own. |

## What a reply means

| Reply | What the household is reporting |
| --- | --- |
| `SAFE` | They report that they're safe. |
| `HELP` | They are asking for assistance. |
| `AWAY` | They report being away from the neighbourhood. |
| Anything else | `UNCLEAR`: they replied, but the meaning isn't clear. They're asked to reply again, and the captain sees their words. |
| No reply | Their status is unknown. They get a reminder, then the captain is alerted. |

These are self-reported statuses, not independent confirmation of evacuation. A `HELP` reply is for the captain's follow-up; it is not an emergency dispatch request. Official emergency directions take precedence.

Use synthetic household data for demos; don't put real addresses or phone numbers in the repo.
