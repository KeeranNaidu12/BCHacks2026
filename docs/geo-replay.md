# Task 13 — historical context and training boundary

Uses the existing CSV dataset and `simulation.plot_wildfire` data readers. No dataset
or simulator files are copied, changed, or duplicated.

- `app/geo.py`: validates WGS84 Polygon/MultiPolygon GeoJSON, drops optional Z
  coordinates, checks topology in PostGIS, and stores a geography MultiPolygon
  in `events.order_polygon`.
- `scripts/load_orders.py`: imports a single historical or synthetic polygon into
  the isolated mock demo. The caller must supply a verified historical evacuation
  boundary if claiming historical order data. Fire perimeters are not orders.
- `scripts/replay.py`: reads the recorded 2023 McDougall Creek ignition and
  perimeter size via existing simulation data readers. The separate dashboard
  rectangle is hand-authored around the six synthetic demo household locations.
  No wildfire forecasts or evacuation recommendations are generated.
- `frontend/src/pages/CaptainMap.tsx`: only the replay legend changes to
  "Training boundary (not an official order)". If you have edited this file since
  the uploaded snapshot, merge that one text change instead of overwriting it.
- `tests/test_geo_replay.py`: four offline structure/reference tests.

## Preview (no DB or API key needed)

From the repository root:

```powershell
python scripts/replay.py
python -m unittest discover -s tests -p test_geo_replay.py -v
```

## Apply to isolated demo

With Docker Desktop running, start the existing demo:

```powershell
python scripts/start_demo.py
```

Use a separate terminal if necessary. Run from the repository root:

```powershell
docker compose -p rollcall-demo --env-file .env.demo -f docker-compose.demo.yml exec -T backend python scripts/replay.py --apply
```

Open the dashboard URL printed by the script. Log in using the credentials from
`start_demo.py`. Refresh the page. The dashed training boundary should appear
around the fictional homes. Existing active check-in statuses are preserved.
If a previous check-in ended, the script creates a new training event with
NO_REPLY statuses. The script queues no messages. The demo still runs its
existing mock worker. Never use these scripts against the production database.

To load a separate, verified historical evacuation boundary in GeoJSON format
(copy it inside the repo first):

```powershell
docker compose -p rollcall-demo --env-file .env.demo -f docker-compose.demo.yml exec -T backend python scripts/load_orders.py dataset/orders/example.geojson --apply
```

The example path is illustrative; no official evacuation boundary is provided.
Use a single GeoJSON Polygon, MultiPolygon or Feature, in EPSG:4326.
The imported polygon is always labelled a training boundary and is not a
current official order. It replaces the active demo event's stored polygon.
No current order monitoring, automatic alerts, or changes to actual residents
are included.

## Verification

Offline tests and historical context preview passed against the supplied CSVs.
The live PostGIS write, actual dashboard display, and React build have not been
tested in the user's Docker environment. The historical data are repository
records, not independently verified live data.
