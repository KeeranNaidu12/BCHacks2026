import argparse
import csv
from datetime import datetime, timedelta
from math import ceil
from pathlib import Path

from .wildfire_simulation import WildfireSimulation, local_offset_km


CSV_DIRECTORY = Path(__file__).resolve().parents[1] / "dataset" / "csv"
ANTLER_CREEK_BBOX = (-122, 52, -121, 53)
DEMO_FIRE_NUMBERS = ("C11482", "C11484")


def fire_points_in_bbox(directory, bbox):
    west, south, east, north = bbox
    if not (-180 <= west < east <= 180 and -90 <= south < north <= 90):
        raise ValueError("BBox must be ordered west south east north in decimal degrees.")

    points = {}
    for path in sorted(directory.glob("BC Fire Points *.csv")):
        with path.open(encoding="utf-8-sig", newline="") as file:
            for row in csv.DictReader(file):
                lon, lat = float(row["LONGITUDE"]), float(row["LATITUDE"])
                if west <= lon < east and south <= lat < north:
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


def main():
    parser = argparse.ArgumentParser(description="Simulate recorded fires in a B.C. bounding box.")
    parser.add_argument("--bbox", nargs=4, type=float, default=ANTLER_CREEK_BBOX,
                        metavar=("WEST", "SOUTH", "EAST", "NORTH"))
    parser.add_argument("--year", default="2024")
    parser.add_argument("--fire-number", action="append", help="Repeat to select multiple fire numbers.")
    parser.add_argument("--target", nargs=2, type=float, metavar=("LONGITUDE", "LATITUDE"))
    parser.add_argument("--speed-m-per-hour", type=float, default=200)
    args = parser.parse_args()
    fire_keys = tuple(
        dict.fromkeys((args.year, number.upper()) for number in (args.fire_number or DEMO_FIRE_NUMBERS))
    )
    try:
        points = fire_points_in_bbox(CSV_DIRECTORY, args.bbox)
        records = []
        for key in fire_keys:
            if key not in points:
                raise ValueError(f"No fire point for {key[1]} ({key[0]}) inside this bbox.")
            point, ignition_text = points[key]
            time = datetime.strptime(ignition_text, "%Y-%m-%d %I:%M:%S %p")
            records.append((time, point))
        records.sort(key=lambda record: record[0])
        ignition_times, ignition_points = zip(*records)
        timestamp, ignition_point = records[0]
        target = tuple(args.target) if args.target else (ignition_point[0] + 0.015, ignition_point[1])
        simulation = WildfireSimulation(
            fire_points=ignition_points,
            timestamp=timestamp,
            current_position=target,
            step_minutes=1,
            speed_m_per_hour=args.speed_m_per_hour,
            ignition_times=ignition_times,
        )
        if ignition_times[-1] > timestamp + timedelta(hours=simulation.hours):
            raise ValueError(f"Selected ignition times must fit within {simulation.hours:g} hours.")
        result = simulation.run()
        perimeters = find_perimeters(CSV_DIRECTORY, fire_keys)
        rings = [
            ring
            for row in perimeters.values()
            for ring in perimeter_rings_km(row["geometry_wkt"], ignition_point)
        ]
    except ValueError as exc:
        parser.error(str(exc))

    import matplotlib.pyplot as plt
    from matplotlib.collections import PolyCollection
    from matplotlib.widgets import Button, Slider

    cell_size_m = simulation.cell_size_m
    frames = {round(hours * 60): cells for hours, cells in result.frames}
    minutes = tuple(frames)
    hectares = [len(cells) * cell_size_m**2 / 10_000 for cells in frames.values()]
    size_km = cell_size_m / 1000
    offsets = [local_offset_km(point, ignition_point) for point in ignition_points]
    site_count = len(set(ignition_points))
    case_label = fire_keys[0][1] if len(fire_keys) == 1 else f"{site_count} ignition sites"
    if len(fire_keys) == 1 and perimeters:
        observed_ha = float(perimeters[fire_keys[0]]["FIRE_SIZE_HECTARES"])
        observed_note = ("Recorded area", f"{observed_ha:,.1f} ha")
    else:
        observed_note = ("Recorded outlines", f"{len(perimeters)} / {len(fire_keys)}")

    fig, (map_ax, area_ax, notes_ax) = plt.subplots(
        1, 3, figsize=(13, 6), width_ratios=(1.55, 1.25, 1)
    )
    fig.subplots_adjust(left=0.07, right=0.97, top=0.85, bottom=0.26, wspace=0.38)
    fig.suptitle(
        f"Wildfire simulation · {case_label} ({args.year})",
        x=0.07, y=0.96, ha="left", fontsize=16, fontweight="bold",
    )
    burned = PolyCollection(cell_vertices(frames[minutes[-1]], size_km),
                            facecolors="#e76937", label="Simulated spread")
    map_ax.add_collection(burned)
    ignitions = map_ax.scatter(*zip(*offsets), color="black", s=24, zorder=4, label="Ignition sites")
    map_ax.scatter(
        *local_offset_km(target, ignition_point),
        marker="x", color="#692ba0", s=55, zorder=5,
        label="Current position" if args.target else "Demo target",
    )
    map_ax.margins(0.12)
    map_ax.autoscale_view()
    zoom_limits = map_ax.get_xlim(), map_ax.get_ylim()
    for index, ring in enumerate(rings):
        map_ax.plot(*zip(*ring), color="#285372", linewidth=1.4,
                    label="Recorded perimeter" if index == 0 else None)
    map_ax.autoscale_view()
    full_limits = map_ax.get_xlim(), map_ax.get_ylim()
    map_ax.set(
        aspect="equal", title="Spread map", xlabel="East (km)", ylabel="North (km)",
        xlim=zoom_limits[0], ylim=zoom_limits[1],
    )
    handles, labels = map_ax.get_legend_handles_labels()
    fig.legend(handles, labels, loc="lower left", bbox_to_anchor=(0.07, 0.115),
               ncol=4, frameon=False, fontsize=9)

    area_ax.step(minutes, hectares, where="post", color="#b84400", linewidth=1.5)
    area_ax.set(title="Burned area", xlabel="Minutes since ignition", ylabel="Area (ha)")
    area_ax.grid(alpha=0.25)

    eta = result.estimated_arrival
    notes_ax.set_axis_off()
    notes_ax.set_title("Run notes", loc="left", fontsize=12)
    notes = notes_ax.table(
        cellText=[
            ("Assumed speed", f"{simulation.speed_m_per_hour:g} m/h"),
            observed_note,
            ("Target arrival", f"{eta:%b %d, %H:%M}" if eta else "—"),
            ("Target status", ""),
            ("Ignition sites", ""),
        ],
        cellLoc="left", colWidths=(0.5, 0.5), bbox=(0, 0.55, 1, 0.45),
    )
    notes.auto_set_font_size(False)
    notes.set_fontsize(10)
    for (_, column), cell in notes.get_celld().items():
        cell.set_edgecolor("#d9e0e5")
        cell.set_facecolor("#eef2f5" if column == 0 else "white")
    notes_ax.text(
        0, 0.49, "Perimeter mapping time unknown.\nArrival is simulated. Time zone unknown.",
        transform=notes_ax.transAxes, va="top", fontsize=9, color="#52616b",
    )

    cursor = area_ax.axvline(minutes[0], color="#444444", linestyle="--", linewidth=1)
    slider = Slider(fig.add_axes((0.16, 0.07, 0.60, 0.04)), "Minute",
                    minutes[0], minutes[-1], valinit=minutes[0], valstep=1, valfmt="%d")
    play_button = Button(fig.add_axes((0.83, 0.065, 0.09, 0.05)), "Play")
    zoom_button = Button(fig.add_axes((0.83, 0.13, 0.09, 0.05)), "Full map")
    timer = fig.canvas.new_timer(interval=100)
    playing = False
    zoomed = True

    def update(elapsed_minutes):
        elapsed_minutes = int(elapsed_minutes)
        current_time = timestamp + timedelta(minutes=elapsed_minutes)
        burned.set_verts(cell_vertices(frames[elapsed_minutes], size_km))
        cursor.set_xdata([elapsed_minutes, elapsed_minutes])
        started = {place for time, place in zip(ignition_times, offsets, strict=True) if time <= current_time}
        ignitions.set_offsets(sorted(started))
        notes[4, 1].get_text().set_text(f"{len(started)} / {site_count}")
        if eta is None:
            status = "Not reached"
        else:
            remaining = eta - current_time
            minutes_left = ceil(remaining.total_seconds() / 60)
            status = f"{minutes_left} min left" if minutes_left > 0 else "Reached"
        notes[3, 1].get_text().set_text(status)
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
        slider.set_val(min(slider.val + 5, minutes[-1]))
        if slider.val == minutes[-1]:
            set_playing(False)

    def toggle_play(_event):
        if not playing and slider.val == minutes[-1]:
            slider.set_val(minutes[0])
        set_playing(not playing)

    def toggle_zoom(_event):
        nonlocal zoomed
        zoomed = not zoomed
        xlim, ylim = zoom_limits if zoomed else full_limits
        map_ax.set(xlim=xlim, ylim=ylim)
        zoom_button.label.set_text("Full map" if zoomed else "Zoom in")
        fig.canvas.draw_idle()

    slider.on_changed(update)
    play_button.on_clicked(toggle_play)
    zoom_button.on_clicked(toggle_zoom)
    timer.add_callback(advance)
    update(minutes[0])
    set_playing(True)
    plt.show()


if __name__ == "__main__":
    main()
