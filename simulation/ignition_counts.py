import csv
from calendar import monthrange
from collections import Counter, defaultdict
from dataclasses import dataclass
from datetime import datetime, timedelta
from decimal import Decimal, localcontext
from math import exp, isfinite, lgamma, log, log1p
from random import random


def random_ignitions(locations, count, timestamp, rng, *, specified=()):
    """Keep specified locations, fill the rest, and assign simulated start minutes."""
    if type(count) is not int or count < 1:
        raise ValueError("Fire count must be a positive integer.")
    specified = tuple(specified)
    if len(specified) > count:
        raise ValueError("More coordinates than fire points; increase --count.")
    if len(set(specified)) != len(specified):
        raise ValueError("Ignition coordinates must be distinct.")
    candidates = sorted(set(locations).difference(specified))
    missing = count - len(specified)
    if missing > len(candidates):
        raise ValueError(
            f"Only {len(candidates) + len(specified)} distinct ignition locations are available."
        )
    return sorted(
        (timestamp + timedelta(minutes=rng.randrange(60)), point)
        for point in (*specified, *rng.sample(candidates, missing))
    )


def negative_binomial_quantile(u, mean, size):
    """Map a uniform draw in [0, 1) to an uncapped count with NB2 parameters."""
    if not 0 <= u < 1:
        raise ValueError("Uniform draw must be in [0, 1).")
    if not isfinite(mean) or mean < 0 or not isfinite(size) or size <= 0:
        raise ValueError("Mean must be finite and nonnegative; size must be finite and positive.")
    if u == 0 or mean == 0:
        return 0

    with localcontext() as context:
        context.prec = 64
        target = Decimal(u)
        mu, r = Decimal(str(mean)), Decimal(str(size))
        probability = (r / (r + mu)) ** r
        ratio = mu / (r + mu)
        cumulative = probability
        count = 0
        while cumulative < target:
            probability *= (count + r) * ratio / (count + 1)
            if cumulative + probability == cumulative:
                raise ArithmeticError("Not enough precision to resolve the count quantile.")
            cumulative += probability
            count += 1
        return count


def _fit_size(histograms, means):
    def loss(log_size):
        size = exp(log_size)
        total = 0.0
        for slot, histogram in histograms.items():
            mu = means[slot]
            zero_log_mass = -size * log1p(mu / size)
            log_ratio = log(mu) - log(mu + size)
            for count, frequency in histogram.items():
                log_mass = (
                    lgamma(count + size) - lgamma(size) - lgamma(count + 1)
                    + zero_log_mass + count * log_ratio
                )
                total -= frequency * log_mass
        return total

    low, high = -7, 9
    for _ in range(48):
        left, right = (2 * low + high) / 3, (low + 2 * high) / 3
        if loss(left) < loss(right):
            high = right
        else:
            low = left
    return exp((low + high) / 2)


@dataclass(frozen=True)
class HourlyIgnitionModel:
    """Sample new recorded fire starts; this does not model fire spread."""

    means: dict[tuple[int, int], float]
    size: float

    @classmethod
    def fit(cls, csv_directory, training_years=(2022, 2023, 2024)):
        def timestamps():
            for path in sorted(csv_directory.glob("BC Fire Points *.csv")):
                with path.open(encoding="utf-8-sig", newline="") as stream:
                    for row in csv.DictReader(stream, strict=True):
                        yield row["IGNITION DATE"]

        return cls.fit_timestamps(timestamps(), training_years)

    @classmethod
    def fit_timestamps(cls, timestamps, training_years=(2022, 2023, 2024)):
        months = range(5, 10)
        years = set(training_years)
        observed = Counter()
        for value in timestamps:
            try:
                time = datetime.strptime(value, "%Y-%m-%d %I:%M:%S %p")
            except ValueError:
                continue
            if time.year in years and time.month in months:
                observed[time.date(), time.hour] += 1
        if not observed:
            raise ValueError("No fire starts with usable times in the training months.")

        histograms = defaultdict(Counter)
        for (day, hour), count in observed.items():
            histograms[day.month, hour][count] += 1

        means = {}
        for month in months:
            days = sum(monthrange(year, month)[1] for year in years)
            for hour in range(24):
                slot = month, hour
                histogram = histograms[slot]
                histogram[0] = days - sum(histogram.values())
                total = sum(count * frequency for count, frequency in histogram.items())
                means[slot] = (total + 0.5) / (days + 1)

        return cls(means, _fit_size(histograms, means))

    def sample(self, month, hour, *, rng=None):
        u = random() if rng is None else rng.random()
        return negative_binomial_quantile(u, self.means[month, hour], self.size)
