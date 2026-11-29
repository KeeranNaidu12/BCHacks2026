"""Small GIS helpers for training boundaries (longitude, latitude; EPSG:4326)."""
import json
import math


def normalize_polygon(obj):
    """Accept a GeoJSON Polygon, MultiPolygon, or single Feature; reject other shapes."""
    if not isinstance(obj, dict):
        raise ValueError("Expected a GeoJSON object.")
    if obj.get("type") == "Feature":
        obj = obj.get("geometry")
    if not isinstance(obj, dict) or obj.get("type") not in ("Polygon", "MultiPolygon"):
        raise ValueError("Expected Polygon or MultiPolygon geometry, not a fire point.")
    coords = obj.get("coordinates")
    polygons = [coords] if obj["type"] == "Polygon" else coords
    if not isinstance(polygons, list) or not polygons:
        raise ValueError("Empty polygon.")
    clean = []
    for polygon in polygons:
        if not isinstance(polygon, list) or not polygon:
            raise ValueError("Empty polygon component.")
        rings = []
        for ring in polygon:
            if not isinstance(ring, list) or len(ring) < 4:
                raise ValueError("A ring needs at least four positions.")
            points = []
            for p in ring:
                if (not isinstance(p, list) or len(p) not in (2, 3)
                        or any(type(x) not in (int, float) or not math.isfinite(x) for x in p)):
                    raise ValueError("Invalid coordinate.")
                lon, lat = p[:2]
                if not (-180 <= lon <= 180 and -90 <= lat <= 90):
                    raise ValueError("Expected WGS84 longitude and latitude.")
                points.append([lon, lat])
            if points[0] != points[-1] or len({tuple(p) for p in points[:-1]}) < 3:
                raise ValueError("Ring must be closed and have at least three distinct vertices.")
            rings.append(points)
        clean.append(rings)
    return {"type": "MultiPolygon", "coordinates": clean}


def store_replay_boundary(session, event_id, obj):
    """Store a validated training polygon in the existing events geography column.
    Caller owns the transaction and must enforce demo isolation.
    """
    from sqlalchemy import text

    geometry = normalize_polygon(obj)
    params = {"shape": json.dumps(geometry, allow_nan=False), "event_id": event_id}
    expression = "ST_Multi(ST_SetSRID(ST_Force2D(ST_GeomFromGeoJSON(:shape)),4326))"
    valid, empty = session.execute(text(
        f"SELECT ST_IsValid(g), ST_IsEmpty(g) FROM (SELECT {expression} AS g) AS shape"
    ), params).one()
    if not valid or empty:
        raise ValueError("PostGIS rejected the polygon topology.")
    result = session.execute(text(
        f"UPDATE events SET order_polygon=CAST({expression} AS geography), source='replay' "
        "WHERE id=:event_id AND ended_at IS NULL"
    ), params)
    if result.rowcount != 1:
        raise ValueError("No active event to update.")
