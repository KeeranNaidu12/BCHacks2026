# Captain dashboard and demo

[Documentation index](README.md) · [Local development](local-development.md)

## What the dashboard shows

The dashboard (`frontend/src/pages/CaptainMap.tsx`) is the captain's view of a check-in. It reads `GET /api/groups/<id>/map` every 5 seconds and the fire feed every 60 seconds.

- **Map.** Registered homes drawn as SVG pins on OpenStreetMap tiles, coloured by status. Pins are the addresses households gave when they joined, not anyone's live location. Homes whose address couldn't be matched precisely have no pin.
- **Priority list.** HELP first, then households with mobility, vehicle or medical needs that haven't replied, then other no-replies, unclear, away and safe. Each row shows the resident's own words (marked when the AI interpreted them), whether the text was delivered, when they replied, and how far a no-reply has been escalated.
- **Manual marking.** The captain or a sub-captain can mark any household SAFE, HELP or AWAY after a call or a knock on the door. The AI never overrides a captain.
- **Resident reports.** Things the AI picked out of replies, such as a pet left behind or a neighbour with no ride, with a button to dismiss each one once it's dealt with.
- **Active fires nearby.** Current fire points from the [BC Wildfire Service feed](https://delivery.maps.gov.bc.ca/arcgis/rest/services/mpcm/bcgwpub/MapServer/502), cached for 5 minutes, sorted by straight-line distance from the centre of the group's homes. Distance is not a measure of safety. The dashboard shows when the feed was fetched and says so when it's unavailable; an empty feed is not an all-clear.
- **Boundary.** If the event has a stored boundary polygon, it's drawn as a dashed outline. One loaded by the training scripts is labelled "Training boundary (not an official order)". See [Training boundaries](geo-replay.md).
- **Training replay.** A drill tool, described below.

## Isolated demo

The demo stack has its own database, its own `.env.demo` and different ports, so it can run next to your normal setup without touching it. It never sends real texts, and its six sample households and their replies are synthetic.

With Docker running:

```
python scripts/start_demo.py
```

It prints a captain email and a fresh password. Open http://localhost:5174/login, log in, then **My groups → Open dashboard**. The API is on port 5001. Running it again keeps the demo group and prints a new password.

To stop it without deleting the demo data:

```
docker compose -p rollcall-demo --env-file .env.demo -f docker-compose.demo.yml down
```

Don't use the demo for real emergency coordination.

## Training replay

In the dashboard, open **Training replay** and select **Use my location** (browsers allow this on HTTPS or `localhost`). Enter the latitude and longitude of the evacuation spot chosen for the drill, within 10 km, then select **Run simulation**. Move the **Replay minute** slider to watch three fictional fires spread over six simulated hours.

The two coordinates are sent to FireWatch for that one run; they aren't saved and nothing in the check-in changes. The replay doesn't use live fire data. The dashed line, if shown, is a route on the simulation's grid, not directions along real roads. See the [wildfire simulation guide](wildfire-simulation.md) for how it works.
