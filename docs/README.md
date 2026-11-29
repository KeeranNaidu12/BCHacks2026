# FireWatch documentation

[Back to the project README](../README.md)

| Guide | Start here if you want to… |
| --- | --- |
| [Local development](local-development.md) | Start PostGIS, initialize the schema, and open the Flask landing page. |
| [SMS setup](sms-setup.md) | How texts go out and replies come back, the AI reader's rules, Twilio and the HELP keyword. |
| [Wildfire simulation](wildfire-simulation.md) | Run a one-fire or multi-fire demo, replay recorded ignition locations, or import the simulation in Python. |

## What a reply means

| Reply | What the household is reporting |
| --- | --- |
| `SAFE` | They report that they're safe. |
| `HELP` | They are asking for assistance. |
| `AWAY` | They report being away from the neighbourhood. |
| No reply | Their status is unknown. The captain needs to follow up. |

These are self-reported statuses, not independent confirmation of evacuation. A `HELP` reply is for the captain's follow-up; it is not an emergency dispatch request. Official emergency directions take precedence.

## What is available today

The [Flask application](../app/) currently serves a landing page. Its [database setup script](../scripts/init_db.py) enables PostGIS and creates the tables, but the planned SMS and live dashboard flows are not connected. Use synthetic household data for demos; don’t put real addresses or phone numbers in the repo.

The [simulation](../simulation/) is a separate demo. It reads the [wildfire dataset](../dataset/) and does not send messages or start FireWatch check-ins.
