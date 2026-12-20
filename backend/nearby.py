"""Discover mapped cricket venues and screen current conditions for practice."""
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from functools import lru_cache
from math import cos, radians
import json
import time
from urllib.parse import urlencode
from urllib.request import Request, urlopen

from .openaq_client import OpenAQ, ServiceError
from .recommendation import compare, distance, valid

HEADERS = {"User-Agent": "ClearAirWindow/1.0 (local cricket planner)"}
WEATHER = "https://api.open-meteo.com/v1/forecast"
AIR = "https://air-quality-api.open-meteo.com/v1/air-quality"


def fetch(url, **params):
    request = Request(url + "?" + urlencode(params), headers=HEADERS)
    with urlopen(request, timeout=9) as response:
        return json.load(response)


def venue(element):
    tags = element.get("tags", {})
    center = element.get("center", element)
    sport = tags.get("sport", "").lower()
    name = tags.get("name:en") or tags.get("name", "")
    kind = tags.get("leisure", "")
    cricket = "cricket" in sport or "cricket" in name.lower()
    if (tags.get("access") in ("private", "no", "customers", "members")
            or tags.get("indoor") == "yes" or tags.get("construction")
            or tags.get("disused") == "yes" or "net" in name.lower().split()
            or "nets" in name.lower().split() or "cricket_nets" in sport
            or (sport and "cricket" not in sport and "multi" not in sport)
            or (not cricket and kind not in ("stadium", "pitch", "recreation_ground")
                and tags.get("landuse") != "recreation_ground")):
        return None
    if not (-90 <= center.get("lat", 1000) <= 90 and -180 <= center.get("lon", 1000) <= 180):
        return None
    label = "Stadium" if kind == "stadium" else "Cricket ground" if cricket else "Sports ground"
    return dict(name=name or label, latitude=center["lat"], longitude=center["lon"],
                venueId=element["type"] + "/" + str(element["id"]), kind=label,
                cricket=cricket, access=tags.get("access", "unknown"))


@lru_cache(maxsize=48)
def discover(lat, lon, radius, day):
    # Use an approximate search centre. The exact distance filter runs locally.
    dy = (radius + 1) / 110
    dx = dy / max(.05, cos(radians(lat)))
    box = f"({lat-dy:.5f},{lon-dx:.5f},{lat+dy:.5f},{lon+dx:.5f})"
    query = ('[out:json][timeout:10];('
             'nwr[leisure~"^(stadium|pitch|recreation_ground)$"]' + box + ';'
             'nwr[landuse=recreation_ground]' + box + ';'
             'nwr[sport~"cricket"][leisure=sports_centre]' + box + ';'
             ');out center;')
    try:
        result = fetch("https://ovp.dresel.systems/api-as/interpreter", data=query)
        if result.get("remark"):
            raise ValueError()
        return [g for item in result["elements"] if (g := venue(item))], False
    except (OSError, ValueError, KeyError, TypeError, AttributeError):
        # Named OSM features are a smaller subset than an Overpass area search.
        places = []
        complete = False
        for term in ("ground", "stadium"):
            try:
                response = fetch("https://photon.komoot.io/api/", q=term, lang="en",
                                 bbox=f"{lon-dx:.5f},{lat-dy:.5f},{lon+dx:.5f},{lat+dy:.5f}",
                                 lat=lat, lon=lon, limit=20)
                for item in response["features"]:
                    p = item["properties"]
                    kind = p.get("osm_value")
                    if kind not in ("stadium", "pitch", "sports_centre", "recreation_ground"):
                        continue
                    x, y = item["geometry"]["coordinates"][:2]
                    osm_type = {"N":"node", "W":"way", "R":"relation"}[p["osm_type"]]
                    g = venue(dict(type=osm_type, id=p["osm_id"], lat=y, lon=x,
                                   tags=dict(name=p.get("name", ""), leisure=kind)))
                    if g:
                        places.append(g)
                complete = True
            except (OSError, ValueError, KeyError, TypeError, AttributeError):
                continue
        if complete:
            return places, True
        raise ServiceError("The ground map is unavailable. Retry or use manual comparison.")


def shortlist(origin, venues, radius):
    choices = []
    for g in venues:
        km = distance(origin, g)
        if km <= radius:
            choices.append(dict(g, km=km))
    choices.sort(key=lambda g: (not g["cricket"], g["km"]))
    unique = []
    for g in choices:
        if any(distance(g, other) < .1 for other in unique):
            continue
        unique.append(g)
        if len(unique) == 8:
            break
    return unique


def model(grounds, url):
    fields = "weather_code,visibility" if url == WEATHER else "us_aqi,pm2_5,pm10"
    data = fetch(url, latitude=",".join(str(round(g["latitude"], 5)) for g in grounds),
                 longitude=",".join(str(round(g["longitude"], 5)) for g in grounds),
                 current=fields, timeformat="unixtime")
    records = data if isinstance(data, list) else [data]
    if len(records) != len(grounds):
        raise ValueError()
    return [record.get("current") or {} for record in records]


def screen(g, weather, air, now):
    """Apply conservative product filters. These limits do not certify safety."""
    def current(record, seconds):
        stamp = record.get("time")
        return valid(stamp) and -300 <= now.timestamp() - stamp <= seconds

    if not current(weather, 3600):
        weather = {}
    if not current(air, 7200):
        air = {}
    def number(value):
        return value if valid(value) else None

    code = number(weather.get("weather_code"))
    visibility = number(weather.get("visibility"))
    aqi = number(air.get("us_aqi"))
    pm = number(air.get("pm2_5"))
    coarse = number(air.get("pm10"))
    local = g.get("pm25") if not g.get("reason") else None
    alerts, gaps = [], []
    if code in (45, 48):
        alerts.append("Fog indicated")
    elif code is None or code > 99:
        gaps.append("Fog data unavailable")
    elif code not in (0, 1, 2, 3):
        alerts.append("Adverse weather")
    if visibility is None:
        gaps.append("Visibility unknown")
    elif visibility < 2000:
        alerts.append("Low visibility")
    if aqi is None or pm is None or coarse is None:
        gaps.append("Regional air data incomplete")
    if aqi is not None and aqi > 100:
        alerts.append("US AQI above 100")
    # Do not let a benign regional estimate override a high nearby reading.
    nearby = g.get("age", 999) < 240
    if any(valid(v) and v > 35 for v in (pm, g.get("pm25") if nearby else None)):
        alerts.append("Elevated PM2.5")
    if any(valid(v) and v > 100 for v in (coarse, g.get("pm10") if nearby else None)):
        alerts.append("Elevated PM10")
    if local is None:
        gaps.append(g.get("reason") or "No reliable monitor")
    if not g["cricket"]:
        gaps.append("Cricket use unconfirmed")
    status = "avoid" if alerts else "unknown" if gaps else "caution" if aqi > 50 else "candidate"
    g.update(visibility=visibility, fog=None if code is None else code in (45,48),
             aqi=aqi, modelPM=pm, modelPM10=coarse, weatherTime=weather.get("time"),
             airTime=air.get("time"), status=status, alerts=alerts, gaps=gaps)
    return g


def ranking(g):
    # A five-point AQI band and a five-unit particulate band limit false precision.
    bucket = {"candidate":0, "caution":1, "unknown":2, "avoid":3}[g["status"]]
    if bucket >= 2:
        return bucket, not g["cricket"], g["km"]
    return (bucket, int(g["aqi"]//5), int(max(g["pm25"],g["modelPM"])//5),
            g["visibility"] < 5000, g["km"])


@lru_cache(maxsize=24)
def conditions(points, key, interval):
    grounds = [dict(latitude=lat, longitude=lon) for lat,lon in points]
    now = datetime.now(timezone.utc)
    client = OpenAQ(key) if key else None
    warnings = []
    with ThreadPoolExecutor(max_workers=3) as pool:
        weather = pool.submit(model, grounds, WEATHER)
        air = pool.submit(model, grounds, AIR)
        # One station search covers a cluster within 15 km of the first venue.
        monitors = pool.submit(client.stations, grounds, now, grounds[0]) if client else None
        def resolve(task, message, default):
            try:
                return task.result() if task else default
            except (ServiceError, OSError, ValueError, KeyError, TypeError, AttributeError) as exc:
                warnings.append(str(exc) if isinstance(exc, ServiceError) else message)
                return default
        stations = resolve(monitors, "Monitor data unavailable.", [])
        if not client:
            warnings.append("No OpenAQ key. Local readings cannot be verified.")
        blank = [{} for _ in grounds]
        return (stations, resolve(weather, "Weather data unavailable.", blank),
                resolve(air, "Air model unavailable.", blank), warnings, now.isoformat())


def find_nearby(origin, radius, key):
    now = datetime.now(timezone.utc)
    venues, limited = discover(round(origin["latitude"], 2), round(origin["longitude"], 2),
                      radius, now.date())
    grounds = shortlist(origin, venues, radius)
    notes = ["Limited map coverage. Only named search results are available."] if limited else []
    if not grounds:
        return dict(grounds=[], warnings=notes, checked=now.isoformat(), best=None)
    points = tuple((g["latitude"],g["longitude"]) for g in grounds)
    stations, weather, air, warnings, checked = conditions(points, key, int(time.time()//300))
    now = datetime.now(timezone.utc)
    by_id = {g["venueId"]:g for g in compare(grounds, stations, now)}
    screened = [screen(by_id[g["venueId"]], w, a, now) for g,w,a in zip(grounds,weather,air)]
    screened.sort(key=ranking)
    best = screened[0] if screened[0]["status"] in ("candidate", "caution") else None
    return dict(grounds=screened, warnings=notes+warnings, checked=checked,
                best=best["venueId"] if best else None)
