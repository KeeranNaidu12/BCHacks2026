import csv
from pathlib import Path

from analysis.wildfire_simulation import simulate_spread


PERIMETER_CSV = (
    Path(__file__).resolve().parents[1]
    / "dataset"
    / "csv"
    / "BC Fire Perimeters 2022-2024.csv"
)


def recorded_area(path, year, fire_number):
    previous_limit = csv.field_size_limit(10_000_000)
    try:
        with path.open(encoding="utf-8-sig", newline="") as file:
            for row in csv.DictReader(file):
                if (row["FIRE_YEAR"], row["FIRE_NUMBER"]) == (year, fire_number):
                    return float(row["FIRE_SIZE_HECTARES"])
    finally:
        csv.field_size_limit(previous_limit)
    raise ValueError(f"No perimeter found for {fire_number} ({year})")


def main():
    import matplotlib.pyplot as plt

    speed_m_per_hour = 200
    observed_ha = recorded_area(PERIMETER_CSV, "2024", "C11303")
    hours, hectares = zip(*simulate_spread(speed_m_per_hour=speed_m_per_hour))

    _, ax = plt.subplots(figsize=(9, 5), layout="constrained")
    ax.plot(hours, hectares, color="#b84400", linewidth=1.5)
    ax.scatter(hours, hectares, color="#b84400", s=18, zorder=3)
    ax.set(
        title=f"Antler Creek (C11303): simulated spread at {speed_m_per_hour} m/h",
        xlabel="Hours since ignition",
        ylabel="Simulated burned area (hectares)",
    )
    ax.text(
        0.03,
        0.96,
        f"Recorded perimeter area: {observed_ha:,.1f} ha\nMapping time unknown",
        transform=ax.transAxes,
        va="top",
    )
    ax.grid(alpha=0.25)
    plt.show()


if __name__ == "__main__":
    main()
