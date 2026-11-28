from math import pi


def simulate_spread(hours=12, step_minutes=15, speed_m_per_hour=200):
    """Yield elapsed hours and burned hectares for a circular spread model."""
    for minute in range(0, hours * 60 + 1, step_minutes):
        elapsed_hours = minute / 60
        radius_m = speed_m_per_hour * elapsed_hours
        area_ha = pi * radius_m**2 / 10_000
        yield elapsed_hours, area_ha
