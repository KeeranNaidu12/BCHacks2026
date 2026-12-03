# Training boundaries

[Documentation index](README.md) · [Captain dashboard and demo](captain-map.md)

Each check-in event can store an evacuation boundary (`events.order_polygon`, a PostGIS MultiPolygon). A boundary loaded by these scripts is drawn on the dashboard and labelled **"Training boundary (not an official order)"**. FireWatch does not monitor or import real evacuation orders; these tools exist so captains can practise with one on the map.

Both scripts write only to the [isolated demo](captain-map.md#isolated-demo): they refuse to run unless they're inside the demo stack, with mock SMS and the synthetic demo group.

## Preview the historical context (no database needed)

```
python scripts/replay.py
```

This reads the recorded 2023 McDougall Creek ignition and its perimeter size from the `dataset/` CSVs, using the simulation's data readers, and prints them as JSON with the training boundary it would draw. Nothing is written.

## Draw the demo boundary

With the demo running (`python scripts/start_demo.py`):

```
docker compose -p rollcall-demo --env-file .env.demo -f docker-compose.demo.yml exec -T backend python scripts/replay.py --apply
```

This saves a hand-drawn rectangle around the six demo households to the demo's running check-in. If no check-in is running, it starts a training one with every household at no reply. It queues no texts. Refresh the dashboard to see the dashed boundary.

## Load your own boundary

Put a single GeoJSON Polygon, MultiPolygon or Feature in EPSG:4326 (longitude, latitude) inside the repository, then:

```
docker compose -p rollcall-demo --env-file .env.demo -f docker-compose.demo.yml exec -T backend python scripts/load_orders.py path/to/boundary.geojson --apply
```

It replaces the demo event's stored boundary. Fire perimeters from the dataset are not evacuation orders; if you claim a boundary is a real historical order, use a verified source.

## How it's checked

`app/geo.py` validates the shape before PostGIS sees it: only Polygon or MultiPolygon, closed rings with at least three distinct points, finite WGS84 coordinates. Height values are dropped. PostGIS then checks the topology (`ST_IsValid`) and rejects an invalid or empty shape. Tests: `tests/test_geo_replay.py`.
