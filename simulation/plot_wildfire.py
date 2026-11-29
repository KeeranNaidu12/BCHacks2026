import argparse
import csv
from datetime import datetime, timedelta
from math import ceil
from pathlib import Path
from random import Random

from .entities import fill_destinations
from .evacuation_planner import EvacuationLeg, EvacuationPlanner
from .ignition_counts import HourlyIgnitionModel, random_ignitions
from .wildfire_simulation import WildfireSimulation, WindEffect, local_offset_km


CSV_DIRECTORY = Path(__file__).resolve().parents[1] / "dataset" / "csv"
ANTLER_CREEK_BBOX = (-122, 52, -121, 53)
DEMO_SCENARIO_START = datetime(2026, 7, 18, 16)


def point_in_bbox(point, bbox):
    lon, lat = point
    west, south, east, north = bbox
    return west <= lon < east and south <= lat < north


def fire_points_in_bbox(directory, bbox):
    west, south, east, north = bbox
    if not (-180 <= west < east <= 180 and -90 <= south < north <= 90):
        raise ValueError("BBox must be ordered west south east north in decimal degrees.")

    points = {}
    for path in sorted(directory.glob("BC Fire Points *.csv")):
        with path.open(encoding="utf-8-sig", newline="") as file:
            for row in csv.DictReader(file):
                lon, lat = float(row["LONGITUDE"]), float(row["LATITUDE"])
                if point_in_bbox((lon, lat), bbox):
                    points[row["WILDFIRE_YEAR"], row["Fire Number"]] = (
                        (lon, lat), row["IGNITION DATE"]
                    )
    return points


def find_perimeters(directory, fire_keys):
    needed = set(fire_keys)
    found = {}
    previous_limit = csv.field_size_limit(10_000_000)
    try:
        for path in sorted(directory.glob("BC Fire Perimeters *.csv")):
            with path.open(encoding="utf-8-sig", newline="") as file:
                for row in csv.DictReader(file):
                    key = row["FIRE_YEAR"], row["FIRE_NUMBER"]
                    if key in needed:
                        found[key] = row
                        needed.remove(key)
                        if not needed:
                            return found
    finally:
        csv.field_size_limit(previous_limit)
    return found


def perimeter_rings_km(wkt, ignition):
    prefix, suffix = "MULTIPOLYGON Z (((", ")))"
    if not (wkt.startswith(prefix) and wkt.endswith(suffix)):
        raise ValueError("Expected a MULTIPOLYGON Z perimeter from the converted CSV.")
    for polygon in wkt[len(prefix):-len(suffix)].split(")), (("):
        for ring in polygon.split("), ("):
            vertices = [tuple(map(float, vertex.split())) for vertex in ring.split(", ")]
            yield [local_offset_km((x, y), ignition) for x, y, _ in vertices]


def cell_vertices(cells, size_km):
    return [
        [((x + dx) * size_km, (y + dy) * size_km)
         for dx, dy in ((-0.5, -0.5), (0.5, -0.5), (0.5, 0.5), (-0.5, 0.5))]
        for x, y in cells
    ]


def cell_outline_segments(cells, polygons):
    sides = ((0, -1), (1, 0), (0, 1), (-1, 0))
    return [
        (vertices[index], vertices[(index + 1) % 4])
        for (x, y), vertices in zip(cells, polygons, strict=True)
        for index, (dx, dy) in enumerate(sides)
        if (x + dx, y + dy) not in cells
    ]


def historical_ignitions(points, fire_keys):
    records = []
    for key in fire_keys:
        if key not in points:
            raise ValueError(f"No fire point for {key[1]} ({key[0]}) inside this bbox.")
        point, ignition_text = points[key]
        time = datetime.strptime(ignition_text, "%Y-%m-%d %I:%M:%S %p")
        records.append((time, point))
    return sorted(records)


def positive_fire_count(value):
    try:
        count = int(value)
    except ValueError:
        count = 0
    if count < 1:
        raise argparse.ArgumentTypeError("fire count must be a positive integer")
    return count


def ask_destination(index):
    try:
        text = input(f"Destination {index} longitude latitude (Enter for random): ").strip()
    except EOFError:
        return None
    if not text:
        return None
    try:
        lon, lat = map(float, text.split())
    except ValueError:
        raise ValueError("Enter two numbers: longitude latitude.") from None
    return lon, lat


def speed_text(speeds):
    low, high = min(speeds), max(speeds)
    return f"{low:g} m/h" if low == high else f"{low:g}–{high:g} m/h"


def clearance_text(passes, trials):
    return f"{passes / trials:.1%} ({passes}/{trials})"


def leg_outcome(leg: EvacuationLeg) -> str:
    if leg.destination_index is None:
        return "No modeled exit found."
    return f"Chosen destination: D{leg.destination_index + 1}."


def print_trial_summary(leg: EvacuationLeg) -> None:
    if leg.scores is None:
        return
    print(f"Departure from start: minute {leg.minute:g}.")
    if leg.requested_packing_minutes:
        print(f"Packing modeled: {leg.packing_minutes:.2f} of {leg.requested_packing_minutes:g} min.")
    print("Training trials: uniform wind direction and wind speed 0 to 40 km/h.")
    print("Destination clear | Full route clear (both through the end of any assumed wait)")
    for index, score in enumerate(leg.scores, start=1):
        if score is None:
            print(f"D{index}: Not scored (no reference route or wait beyond run end).")
        else:
            destination = clearance_text(score.destination_passes, score.trials)
            full_route = clearance_text(score.route_passes, score.trials)
            print(f"D{index}: {destination} | {full_route}")
    print(leg_outcome(leg))


def leg_caption(leg: EvacuationLeg, wait_minutes: float | None, destination_count: int) -> str:
    previous = leg.previous_destination_index
    if previous is None:
        lines = [f"Departure from start: minute {leg.minute:g}."]
    else:
        lines = [f"Fire warning at D{previous + 1} · minute {leg.minute:.2f}."]
    if leg.no_unused_destinations:
        return "\n".join([*lines, leg_outcome(leg), "No unused destination remains.", "Training only."])

    if leg.route is None or destination_count > 1 or previous is not None or leg.scores is not None:
        lines.append(leg_outcome(leg))
    if leg.requested_packing_minutes:
        lines.append(f"Packing: {leg.packing_minutes:.2f} of {leg.requested_packing_minutes:g} min.")
    if leg.route is not None:
        buffer_label = "Smallest buffer" if leg.scores is None else "Reference buffer"
        if leg.distance_km is not None:
            lines.append(f"Grid route: {leg.distance_km:.2f} km.")
        lines += [
            f"Travel time: {leg.route.travel_minutes:.1f} min.",
            f"{buffer_label}: {leg.route.minimum_buffer_minutes:.1f} min.",
        ]
        if (score := leg.selected_score) is not None:
            lines += [
                f"Destination clear: {clearance_text(score.destination_passes, score.trials)}.",
                f"Full route clear: {clearance_text(score.route_passes, score.trials)}.",
            ]
    if leg.scores is not None:
        lines.append("Reference map. Labels: full-route rates.")
    if wait_minutes is None:
        lines.append("Wait: unknown (not supplied).")
    elif leg.route is not None:
        label = "Assumed wait checked" if leg.scores is None else "Assumed destination wait"
        lines.append(f"{label}: {wait_minutes:g} min.")
    elif leg.wait_outside_horizon:
        lines.append("Wait: unknown past run end.")
    else:
        lines.append("Route and wait not verified.")
    return "\n".join([*lines, "Responder access: unknown.", "Training only."])


def first_arrival_site(arrivals, earliest, label):
    if earliest is None:
        return "None in this run"
    tied = [str(i) for i, arrival in enumerate(arrivals, start=1) if arrival == earliest]
    if len(tied) == 1:
        return f"{label} {tied[0]}"
    if len(tied) <= 3:
        return f"{label}s {', '.join(tied)} (tie)"
    return f"{len(tied)} {label.lower()}s tied"


def main():
    parser = argparse.ArgumentParser(description="Simulate recorded or synthetic fires in a B.C. bounding box.")
    parser.add_argument("--bbox", nargs=4, type=float, default=ANTLER_CREEK_BBOX,
                        metavar=("WEST", "SOUTH", "EAST", "NORTH"))
    parser.add_argument("--year", default="2024", help="Reporting year for historical replay.")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--fire-number", action="append", help="Repeat to select recorded fires.")
    mode.add_argument("--count", type=positive_fire_count,
                      help="Number of simulated fire points (default: 1).")
    mode.add_argument("--random", dest="random_count", action="store_true",
                      help="Draw the count from the fitted model for this area and hour.")
    parser.add_argument("--seed", type=int, help="Repeat a synthetic scenario.")
    parser.add_argument("--point", nargs=2, type=float, action="append", metavar=("LONGITUDE", "LATITUDE"),
                        help="Specify an ignition location; repeat for more points.")
    parser.add_argument("--start", type=datetime.fromisoformat,
                        help="Synthetic scenario start, e.g. 2026-07-18T16:00.")
    parser.add_argument("--target", nargs=2, type=float, metavar=("LONGITUDE", "LATITUDE"),
                        help="Fire arrival target, or traveller start for a training route.")
    parser.add_argument("--evacuation-count", type=int,
                        help="Number of candidate training destinations.")
    parser.add_argument("--safe-zone", nargs=2, type=float, action="append",
                        metavar=("LONGITUDE", "LATITUDE"),
                        help="Training destination; repeat to provide multiple coordinates.")
    parser.add_argument("--prompt-destinations", action="store_true",
                        help="Ask for remaining destination coordinates; Enter picks a random location.")
    parser.add_argument("--departure-minute", type=float, default=0)
    parser.add_argument("--travel-speed-kmh", type=float, default=4)
    parser.add_argument("--packing-minutes", type=float, default=0,
                        help="Maximum training preparation time starting at --departure-minute.")
    parser.add_argument("--wait-minutes", type=float,
                        help="Assumed wait at the training destination after arrival.")
    parser.add_argument("--probability-trials", type=int,
                        help="Compare fixed training routes across this many randomized conditions.")
    parser.add_argument("--probability-workers", type=int, default=1,
                        help="CPU processes for probability trials (default: 1).")
    parser.add_argument("--mcts-iterations", type=int, default=300,
                        help="Route-search iterations per MCTS search (default: 300).")
    speed_mode = parser.add_mutually_exclusive_group()
    speed_mode.add_argument("--speed-m-per-hour", type=float, help="Use one speed for all sites.")
    speed_mode.add_argument("--speed-range", nargs=2, type=int, metavar=("MIN", "MAX"),
                            help="Draw a separate assumed speed in m/h for each site.")
    parser.add_argument("--wind-toward", type=float, metavar="DEGREES",
                        help="Steady downwind bearing: 0 is north, 90 is east.")
    wind_mode = parser.add_mutually_exclusive_group()
    wind_mode.add_argument("--wind-speed-kmh", type=float, metavar="KM/H",
                           help="Steady wind speed used by the demo spread model.")
    wind_mode.add_argument("--wind-factors", nargs=2, type=float, metavar=("DOWNWIND", "UPWIND"),
                           help="Set assumed spread multipliers instead of a wind speed.")
    args = parser.parse_args()
    if args.evacuation_count is not None and args.evacuation_count < 1:
        parser.error("--evacuation-count must be a positive integer.")
    destination_inputs = [tuple(point) for point in (args.safe_zone or ())]
    destination_count = args.evacuation_count or len(destination_inputs)
    planning = destination_count > 0
    if planning and args.target is None:
        parser.error("Evacuation planning requires --target as the traveller's start.")
    if args.wait_minutes is not None and not planning:
        parser.error("--wait-minutes requires a training destination.")
    if args.packing_minutes != 0 and not planning:
        parser.error("--packing-minutes requires a training destination.")
    if args.probability_trials is not None and (args.probability_trials < 1 or not planning):
        parser.error("--probability-trials requires a positive count and a training destination.")
    if args.probability_workers < 1 or (args.probability_workers > 1 and args.probability_trials is None):
        parser.error("--probability-workers requires a positive count; multiple workers require --probability-trials.")
    if args.mcts_iterations < 1:
        parser.error("--mcts-iterations must be a positive integer.")
    if args.prompt_destinations and not planning:
        parser.error("--prompt-destinations requires --evacuation-count or --safe-zone.")
    if args.wind_factors and args.wind_toward is None:
        parser.error("--wind-factors requires --wind-toward.")
    if args.wind_speed_kmh is not None and args.wind_toward is None:
        parser.error("--wind-speed-kmh requires --wind-toward.")
    if args.wind_toward is not None and args.wind_speed_kmh is None and args.wind_factors is None:
        parser.error("--wind-toward requires --wind-speed-kmh or --wind-factors.")
    synthetic = args.fire_number is None
    if args.point and (not synthetic or args.random_count):
        parser.error("--point is for fixed-count scenarios; omit --fire-number and --random.")
    if not synthetic and args.start is not None:
        parser.error("--start is for synthetic scenarios.")
    if not synthetic and not planning and args.speed_range is None and args.seed is not None:
        parser.error("--seed requires a synthetic scenario, --speed-range, or evacuation planning.")
    fixed_speed = args.speed_m_per_hour if args.speed_m_per_hour is not None else 200
    speed_range = args.speed_range
    if synthetic and speed_range is None and args.speed_m_per_hour is None:
        speed_range = (150, 250)
    if speed_range is not None and not 0 <= speed_range[0] <= speed_range[1]:
        parser.error("--speed-range requires 0 <= MIN <= MAX.")
    rng = Random(args.seed)
    try:
        wind = None
        if args.wind_speed_kmh is not None:
            wind = WindEffect.from_speed(args.wind_toward, args.wind_speed_kmh)
        elif args.wind_factors is not None:
            wind = WindEffect(args.wind_toward, *args.wind_factors)
        points = fire_points_in_bbox(CSV_DIRECTORY, args.bbox)
        if synthetic:
            fire_keys = ()
            timestamp = args.start or DEMO_SCENARIO_START
            count = args.count if args.count is not None else 1
            if args.random_count:
                if timestamp.minute or timestamp.second or timestamp.microsecond:
                    raise ValueError("--random requires a start time on the hour.")
                model = HourlyIgnitionModel.fit_timestamps(time for _, time in points.values())
                if (timestamp.month, timestamp.hour) not in model.means:
                    raise ValueError("The ignition count model covers May through September.")
                count = model.sample(timestamp.month, timestamp.hour, rng=rng)
            if count == 0:
                print("This scenario has 0 fire starts. Use --count to choose a positive count.")
                return
            specified = tuple(tuple(point) for point in (args.point or ()))
            if any(not point_in_bbox(point, args.bbox) for point in specified):
                raise ValueError("Each --point must be inside the selected bounding box.")
            records = random_ignitions(
                (point for point, _ in points.values()), count, timestamp, rng, specified=specified
            )
        else:
            fire_keys = tuple(
                dict.fromkeys((args.year, number.upper()) for number in args.fire_number)
            )
            records = historical_ignitions(points, fire_keys)
            timestamp = records[0][0]
        ignition_times, ignition_points = zip(*records)
        ignition_point = ignition_points[0]
        speeds = tuple(
            fixed_speed if speed_range is None else rng.randint(*speed_range)
            for _ in ignition_points
        )
        target = tuple(args.target) if args.target else (ignition_point[0] + 0.015, ignition_point[1])
        simulation_inputs = dict(
            fire_points=ignition_points,
            timestamp=timestamp,
            current_position=target,
            step_minutes=1,
            ignition_times=ignition_times,
            spread_speeds_m_per_hour=speeds,
            wind=wind,
        )
        simulation = WildfireSimulation(**simulation_inputs)
        planner = None
        if planning:
            if args.prompt_destinations:
                for index in range(len(destination_inputs) + 1, destination_count + 1):
                    destination_inputs.append(ask_destination(index))
            destinations = fill_destinations(simulation, destination_count, destination_inputs, rng)
            planner = EvacuationPlanner(
                simulation, destinations, travel_speed_m_per_hour=args.travel_speed_kmh * 1000,
                wait_minutes=args.wait_minutes, mcts_iterations=args.mcts_iterations,
                probability_trials=args.probability_trials, probability_workers=args.probability_workers,
                spread_speed_range=None if speed_range is None else (speed_range[0], speed_range[1]),
                seed=args.seed,
            )
        if ignition_times[-1] > timestamp + timedelta(hours=simulation.hours):
            raise ValueError(f"Selected ignition times must fit within {simulation.hours:g} hours.")
        result = simulation.run()
        route, scores, route_caption = None, None, None
        replay_legs = ()
        if planner is not None:
            replay_legs = planner.plan(args.departure_minute, spread=result, packing_minutes=args.packing_minutes)
            first_leg = replay_legs[0]
            route, scores = first_leg.route, first_leg.scores
            route_caption = leg_caption(first_leg, args.wait_minutes, destination_count)
            print_trial_summary(first_leg)
        perimeters = find_perimeters(CSV_DIRECTORY, fire_keys) if fire_keys else {}
        rings = [
            ring
            for row in perimeters.values()
            for ring in perimeter_rings_km(row["geometry_wkt"], ignition_point)
        ]
    except ValueError as exc:
        parser.error(str(exc))

    import matplotlib.pyplot as plt
    from matplotlib.collections import LineCollection, PolyCollection
    from matplotlib.widgets import Button, Slider

    cell_size_m = result.cell_size_m
    frames = {round(hours * 60): cells for hours, cells in result.frames}
    minutes = tuple(frames)
    hectares = {round(hours * 60): area for hours, area in result.burned_area_ha_by_hour}
    size_km = cell_size_m / 1000
    offsets = [local_offset_km(point, ignition_point) for point in ignition_points]
    site_offsets = tuple(dict.fromkeys(offsets))
    site_count = len(site_offsets)
    maximum_speed = max(speeds) * (wind.downwind_factor if wind else 1)
    site_radius = max(4 * size_km, maximum_speed * simulation.hours / 1000 + size_km) * 1.12
    if synthetic:
        noun = "site" if site_count == 1 else "sites"
        title = f"Synthetic wildfire scenario · {site_count} ignition {noun}"
        speed_draw = "Uniform" if speed_range and speed_range[0] < speed_range[1] else "Fixed"
        observed_note = ("Speed draw", speed_draw)
        caption = "Starts and arrival simulated.\nNo recorded outlines."
    else:
        case_label = fire_keys[0][1] if len(fire_keys) == 1 else f"{site_count} ignition sites"
        title = f"Wildfire simulation · {case_label} ({args.year})"
        caption = "Mapping time unknown.\nArrival is simulated.\nTime zone unknown."
        if len(fire_keys) == 1 and perimeters:
            observed_ha = float(perimeters[fire_keys[0]]["FIRE_SIZE_HECTARES"])
            observed_note = ("Mapped area", f"{observed_ha:,.1f} ha")
        else:
            observed_note = ("Outlines", f"{len(perimeters)} / {len(fire_keys)}")
    if route_caption is not None:
        caption = route_caption

    fig, (map_ax, area_ax, notes_ax) = plt.subplots(
        1, 3, figsize=(13, 6), width_ratios=(1.55, 1.25, 1)
    )
    fig.subplots_adjust(left=0.07, right=0.97, top=0.85, bottom=0.26, wspace=0.38)
    fig.suptitle(
        title,
        x=0.07, y=0.96, ha="left", fontsize=16, fontweight="bold",
    )
    burned = PolyCollection(
        cell_vertices(frames[minutes[-1]], size_km),
        facecolors="#e76937", edgecolors="none", alpha=0.75, label="Simulated spread",
    )
    map_ax.add_collection(burned)
    ignitions = map_ax.scatter(
        *zip(*site_offsets), facecolors="none", edgecolors="#182630",
        linewidths=1, s=36, zorder=4, picker=True, label="Ignition sites",
    )
    map_ax.scatter(
        *local_offset_km(target, ignition_point),
        marker="X", color="#692ba0", edgecolors="white", linewidths=1, s=76, zorder=5,
        label="Traveller start" if planning else "Current position" if args.target else "Demo target",
    )
    traveller, route_line = None, None
    goal_labels = []

    def goal_label(index):
        label = f"D{index + 1}"
        if scores is not None:
            score = scores[index]
            label += f": {score.route_passes / score.trials:.0%}" if score else ": not scored"
        return label

    def route_coordinates():
        if not route:
            return (), ()
        return zip(*((x * size_km, y * size_km) for x, y in route.cells))

    if planner is not None:
        start_cell = replay_legs[0].origin
        goal_positions = [(x * size_km, y * size_km) for x, y in planner.destination_cells]
        label = "Training destinations" if len(goal_positions) > 1 else "Training destination"
        map_ax.scatter(*zip(*goal_positions), marker="^", color="#176f65",
                       s=70, zorder=5, label=label)
        if len(goal_positions) > 1 or scores is not None:
            for index, position in enumerate(goal_positions):
                goal_labels.append(map_ax.annotate(
                    goal_label(index), position, xytext=(4, 3), textcoords="offset points",
                    fontsize=8, color="#176f65", annotation_clip=True, zorder=6,
                ))
        route_line, = map_ax.plot(*route_coordinates(), color="#176f65", linestyle="--", linewidth=2,
                                  zorder=3.5, label="MCTS route")
        traveller = map_ax.scatter(*(coordinate * size_km for coordinate in start_cell), color="#176f65",
                                    edgecolors="white", s=46, zorder=6)
    outline = LineCollection([], colors="#a9411b", linewidths=0.9, zorder=2.5)
    map_ax.add_collection(outline, autolim=False)
    if 1 < site_count <= 12:
        for index, point in enumerate(site_offsets, start=1):
            map_ax.annotate(
                str(index), point, xytext=(4, 3), textcoords="offset points",
                fontsize=8, color="#182630", annotation_clip=True, zorder=6,
            )
    map_ax.margins(0.12)
    map_ax.autoscale_view()
    initial_limits = map_ax.get_xlim(), map_ax.get_ylim()
    for index, ring in enumerate(rings):
        map_ax.plot(*zip(*ring), color="#285372", linestyle="--", linewidth=1.6, zorder=3,
                    label="Recorded perimeter" if index == 0 else None)
    map_title = "Spread map · All sites" if site_count > 1 else "Spread map"
    map_ax.set(
        aspect="equal", title=map_title, xlabel="East (km)", ylabel="North (km)",
        xlim=initial_limits[0], ylim=initial_limits[1],
    )
    map_ax.set_facecolor("#f8fafc")
    map_ax.set_axisbelow(True)
    map_ax.grid(color="#e0e6eb", linewidth=0.6)
    handles, labels = map_ax.get_legend_handles_labels()
    fig.legend(handles, labels, loc="lower left", bbox_to_anchor=(0.07, 0.115),
               ncol=3 if planning else 4, frameon=False, fontsize=9)

    area_ax.step(minutes, tuple(hectares.values()), where="post", color="#b84400", linewidth=1.5)
    area_ax.set(xlabel="Minutes since ignition", ylabel="Area (ha)")
    area_ax.grid(alpha=0.25)

    eta = result.estimated_arrival
    arrivals = result.estimated_arrivals
    label = "Site" if site_count == len(arrivals) else "Fire"
    notes_ax.set_axis_off()
    notes_ax.set_title("Run notes", loc="left", fontsize=12)
    note_rows = [
        ("Base speed" if wind else "Assumed speed", speed_text(speeds)),
        observed_note,
        ("First to reach start" if planning else "First to reach", first_arrival_site(arrivals, eta, label)),
        ("Fire at start" if planning else "Arrival time", f"{eta:%b %d, %H:%M}" if eta else "—"),
        ("Fire ETA at traveller" if planning else "Target status", ""),
        ("Sites started", ""),
    ]
    if wind:
        note_rows.append(("Wind toward", f"{wind.toward_degrees:g}°"))
        if args.wind_speed_kmh is not None:
            note_rows.append(("Wind speed", f"{args.wind_speed_kmh:g} km/h"))
    notes = notes_ax.table(
        cellText=note_rows,
        cellLoc="left", colWidths=(0.54, 0.46), bbox=(0, 0.55, 1, 0.45),
    )
    notes.set_fontsize(10)
    for (_, column), cell in notes.get_celld().items():
        cell.set_edgecolor("#d9e0e5")
        cell.set_facecolor("#eef2f5" if column == 0 else "white")
    caption_text = notes_ax.text(
        0, 0.49, caption,
        transform=notes_ax.transAxes, va="top", fontsize=9, color="#52616b",
    )

    cursor = area_ax.axvline(minutes[0], color="#444444", linestyle="--", linewidth=1)
    slider = Slider(fig.add_axes((0.16, 0.07, 0.60, 0.04)), "Minute",
                    minutes[0], minutes[-1], valinit=minutes[0], valstep=1, valfmt="%d")
    play_button = Button(fig.add_axes((0.83, 0.065, 0.09, 0.05)), "Play")
    zoom_out_button = Button(fig.add_axes((0.83, 0.13, 0.042, 0.05)), "−")
    zoom_in_button = Button(fig.add_axes((0.878, 0.13, 0.042, 0.05)), "+")
    timer = fig.canvas.new_timer(interval=150 if route else 100)
    active_leg = replay_legs[0] if replay_legs else None
    playing = False
    previous_cells = None

    def update(elapsed_minutes):
        nonlocal active_leg, previous_cells, route, scores
        elapsed_minutes = int(elapsed_minutes)
        if replay_legs:
            leg = next((leg for leg in reversed(replay_legs) if leg.minute <= elapsed_minutes), replay_legs[0])
            if leg is not active_leg:
                active_leg = leg
                route, scores = leg.route, leg.scores
                route_line.set_data(*route_coordinates())
                for index, annotation in enumerate(goal_labels):
                    annotation.set_text(goal_label(index))
                caption_text.set_text(leg_caption(leg, args.wait_minutes, destination_count))
                timer.interval = 150 if route else 100
        current_time = timestamp + timedelta(minutes=elapsed_minutes)
        cells = frames[elapsed_minutes]
        cursor.set_xdata([elapsed_minutes, elapsed_minutes])
        area_text = f"{hectares[elapsed_minutes]:,.1f}".removesuffix(".0")
        area_ax.set_title(f"Total burned area · {area_text} ha")
        started = {place for time, place in zip(ignition_times, offsets, strict=True) if time <= current_time}
        ignitions.set_edgecolors(["#182630" if site in started else "#8997a0" for site in site_offsets])
        if cells is not previous_cells:
            polygons = cell_vertices(cells, size_km)
            burned.set_verts(polygons)
            outline.set_segments(cell_outline_segments(cells, polygons))
            previous_cells = cells
        notes[5, 1].get_text().set_text(f"{len(started)} / {site_count}")
        status_cell = notes[4, 1]
        if traveller is not None:
            hour = elapsed_minutes / 60
            cell = route.cell_at(hour) if route else active_leg.origin
            fire_arrival = result.first_arrival_hours.get(cell)
            status = "Not reached"
            warning = False
            if fire_arrival is not None:
                remaining = fire_arrival * 60 - elapsed_minutes
                warning = remaining <= planner.warning_minutes
                if remaining <= 0:
                    status = "Reached"
                else:
                    eta_text = "<1 min" if remaining < 1 else f"{remaining:.1f} min"
                    status = f"Warning: {eta_text}" if warning else eta_text
            status_cell.set_facecolor("#fce4d6" if warning else "white")
            x, y = route.position_at(hour) if route else active_leg.origin
            traveller.set_offsets([(x * size_km, y * size_km)])
        elif eta is None:
            status = "Not reached"
        else:
            remaining = eta - current_time
            minutes_left = ceil(remaining.total_seconds() / 60)
            status = f"{minutes_left} min left" if minutes_left > 0 else "Reached"
        status_cell.get_text().set_text(status)
        fig.canvas.draw_idle()

    def set_playing(enabled):
        nonlocal playing
        playing = enabled
        play_button.label.set_text("Pause" if enabled else "Play")
        if enabled:
            timer.start()
        else:
            timer.stop()
        fig.canvas.draw_idle()

    def advance():
        route_in_progress = route and slider.val < ceil(route.arrival_hours[-1] * 60 + (args.wait_minutes or 0))
        warning_soon = any(slider.val < leg.minute <= slider.val + 5 for leg in replay_legs[1:])
        playback_step = 1 if route_in_progress or warning_soon else 5
        if slider.val < minutes[-1]:
            slider.set_val(min(slider.val + playback_step, minutes[-1]))
        if slider.val >= minutes[-1]:
            set_playing(False)

    def toggle_play(_event):
        if not playing and slider.val >= minutes[-1]:
            slider.set_val(minutes[0])
        set_playing(not playing)

    def focus_site(event):
        if event.artist is not ignitions or not len(event.ind):
            return
        index = event.ind[0]
        east, north = site_offsets[index]
        map_ax.set(
            title=f"Spread map · Site {index + 1}",
            xlim=(east - site_radius, east + site_radius),
            ylim=(north - site_radius, north + site_radius),
        )
        fig.canvas.draw_idle()

    def zoom_map(factor):
        limits = map_ax.get_xlim(), map_ax.get_ylim()
        span = min(high - low for low, high in limits)
        scale = max(factor, min(1, 2 * size_km / span))
        scaled = []
        for low, high in limits:
            center = (low + high) / 2
            radius = (high - low) * scale / 2
            scaled.append((center - radius, center + radius))
        map_ax.set(xlim=scaled[0], ylim=scaled[1])
        fig.canvas.draw_idle()

    slider.on_changed(update)
    play_button.on_clicked(toggle_play)
    zoom_in_button.on_clicked(lambda _event: zoom_map(0.7))
    zoom_out_button.on_clicked(lambda _event: zoom_map(1 / 0.7))
    fig.canvas.mpl_connect("pick_event", focus_site)
    timer.add_callback(advance)
    update(minutes[0])
    set_playing(True)
    plt.show()


if __name__ == "__main__":
    main()
