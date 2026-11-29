"""Historical incident context and synthetic training boundary for the mock dashboard."""
import argparse
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))


def scenario():
    from simulation.plot_wildfire import fire_points_in_bbox, find_perimeters, historical_ignitions
    directory = ROOT / "dataset" / "csv"
    key = ("2023", "K52767")
    points = fire_points_in_bbox(directory, (-120.0, 49.5, -119.0, 50.3))
    time, point = historical_ignitions(points, [key])[0]
    perimeter = find_perimeters(directory, [key])[key]
    # Hand-authored rectangle around the fictional seed_demo households.
    # NOT the recorded fire perimeter, an official order, or simulated spread.
    west, south, east, north = -119.616, 49.840, -119.597, 49.856
    geometry = {"type": "Polygon", "coordinates": [[
        [west, south], [east, south], [east, north], [west, north], [west, south]
    ]]}
    return {"incident": "McDougall Creek", "fire_number": key[1], "year": int(key[0]),
            "recorded_ignition": time.isoformat(), "recorded_point_lon_lat": point,
            "recorded_perimeter_hectares": float(perimeter["FIRE_SIZE_HECTARES"]),
            "training_boundary": geometry,
            "boundary_note": "Synthetic demonstration only; not an official evacuation order."}


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--apply", action="store_true", help="Save the synthetic boundary to the mock demo")
    args = p.parse_args()
    data = scenario()
    print(json.dumps(data, indent=2))
    if args.apply:
        from load_orders import apply_boundary
        apply_boundary(data["training_boundary"])
    else:
        print("Preview only. No database changes.")


if __name__ == "__main__":
    main()
