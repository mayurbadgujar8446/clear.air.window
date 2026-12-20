"""Synthetic measurements for exploring the dashboard without credentials."""
from datetime import timedelta

from .recommendation import IST

PATTERNS = [
    [46, 42, 37, 29, 25, 23, 21, 19, 16, 14, 17, 24, 31],
    [40, 35, 30, 27, 25, 26, 32, 39, 35, 32, 34, 39, 42],
    [55, 51, 46, 39, 37, 32, 29, 31, 37, 41, 45, 50, 58],
]


def stations(grounds, now):
    for i, ground in enumerate(grounds):
        km, age, pm25, pm10 = [(0.8, 12, 18, 36), (1.6, 26, 32, 58),
                              (1.2, 42, 46, 82)][i % 3]
        yield dict(id=i+1, name=ground["name"] + " monitor", sensor=i+1,
                   latitude=ground["latitude"] + km/111.2, longitude=ground["longitude"],
                   time=now-timedelta(minutes=age), pm25=pm25, pm10=pm10)


def history(sensor, now):
    midnight = now.astimezone(IST).replace(hour=0, minute=0, second=0, microsecond=0)
    for days in range(1, 8):
        for hour, value in enumerate(PATTERNS[(sensor-1) % len(PATTERNS)], 6):
            yield midnight - timedelta(days=days) + timedelta(hours=hour), value + days - 4
