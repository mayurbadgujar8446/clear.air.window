"""Compare station evidence and typical practice hours in India."""
from datetime import timezone, timedelta
from math import asin, cos, radians, sin, sqrt, isfinite
from statistics import mean

IST = timezone(timedelta(hours=5, minutes=30))
MAX_KM = 10
MAX_MINUTES = 240
MIN_SCORE = 60
HOURS = range(6, 19)


def distance(a, b):
    lat1, lat2 = radians(a["latitude"]), radians(b["latitude"])
    dl = radians(a["longitude"] - b["longitude"])
    h = sin((lat1 - lat2) / 2)**2 + cos(lat1)*cos(lat2)*sin(dl / 2)**2
    return 12742 * asin(sqrt(min(1, h)))


def valid(value):
    return type(value) in (int, float) and isfinite(value) and value >= 0


def assess(ground, station, now):
    km = distance(ground, station)
    minutes = (now - station["time"]).total_seconds() / 60
    if not valid(station["pm25"]) or minutes < 0 or km > MAX_KM:
        return None
    score = round(50 * (1 - km/MAX_KM) + 50 * max(0, 1 - minutes/MAX_MINUTES))
    reason = None
    if minutes >= MAX_MINUTES:
        reason = "Outdated reading"
    elif score < MIN_SCORE:
        reason = "Low confidence"
    return dict(station=station["name"], provider=station.get("provider"),
                stationId=station["id"], sensor=station["sensor"],
                distance=round(km, 2), age=int(minutes), confidence=score,
                timestamp=station["time"].isoformat(), reason=reason,
                pm25=station["pm25"], pm10=station.get("pm10"))


def compare(grounds, stations, now):
    results = []
    for ground in grounds:
        choices = [assess(ground, s, now) for s in stations]
        # Choose the best evidence before looking at the pollution value.
        best = max(filter(None, choices),
                   key=lambda r: (not r["reason"], r["confidence"], -r["age"]),
                   default={"reason": "No reading nearby"})
        results.append(dict(**ground, **best))
    return sorted(results, key=lambda r: (bool(r["reason"]), r.get("pm25", float("inf")),
                                          -r.get("confidence", 0)))


def profile(samples, now):
    """One observation per day and local hour, using the last 7 complete days."""
    today = now.astimezone(IST).date()
    buckets = {h: {} for h in HOURS}
    for timestamp, value in samples:
        local = timestamp.astimezone(IST)
        if (valid(value) and local.hour in HOURS and
                1 <= (today - local.date()).days <= 7):
            buckets[local.hour][local.date()] = value
    return [dict(hour=h, days=len(days),
                 value=round(mean(days.values()), 1) if len(days) >= 3 else None)
            for h, days in buckets.items()]
