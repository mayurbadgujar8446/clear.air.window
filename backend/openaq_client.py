"""OpenAQ v3 client. Authentication and station searches stay on the server."""
from datetime import datetime, timedelta
from concurrent.futures import ThreadPoolExecutor
from urllib.error import HTTPError
from urllib.parse import urlencode
from urllib.request import Request, urlopen
import json
import unicodedata

from .recommendation import distance, valid, IST, MAX_KM


class ServiceError(Exception):
    pass


def timestamp(record):
    value = datetime.fromisoformat(record["utc"].replace("Z", "+00:00"))
    if value.tzinfo is None:
        raise ValueError("Missing timezone")
    return value


def particulate(param):
    units = unicodedata.normalize("NFKC", param.get("units") or "").replace(" ", "")
    if units in ("μg/m3", "ug/m3") and param.get("name") in ("pm25", "pm10"):
        return param["name"]


def latest(location, readings, now):
    sensors = {s["id"]: particulate(s["parameter"]) for s in location["sensors"]}
    values = {}
    for record in readings:
        try:
            sensor = record["sensorsId"]
            kind = sensors.get(sensor)
            when = timestamp(record["datetime"])
            if not kind or not valid(record["value"]) or when > now:
                continue
            if kind not in values or when > values[kind][0]:
                values[kind] = (when, record["value"], sensor)
        except (KeyError, ValueError, TypeError, AttributeError):
            continue
    if "pm25" not in values:
        return None
    when, value, sensor = values["pm25"]
    pm10 = values.get("pm10")
    return dict(**location["coordinates"], id=location["id"], name=location["name"],
                time=when, pm25=value, sensor=sensor,
                provider=(location.get("provider") or {}).get("name"),
                pm10=pm10[1] if pm10 and pm10[0] == when else None)


class OpenAQ:
    def __init__(self, key):
        self.key = key

    def get(self, path, **params):
        url = "https://api.openaq.org/v3/" + path + "?" + urlencode(params)
        try:
            req = Request(url, headers={"X-API-Key": self.key, "Accept": "application/json"})
            with urlopen(req, timeout=10) as response:
                data = json.load(response)["results"]
                if not isinstance(data, list):
                    raise ValueError()
                return data
        except HTTPError as error:
            error.close()
            if error.code in (401, 403):
                raise ServiceError("OpenAQ rejected the key. Check OPENAQ_API_KEY in .env.")
            if error.code == 429:
                raise ServiceError("OpenAQ request limit reached. Try again later.")
            raise ServiceError(f"OpenAQ returned HTTP {error.code}. Try again later.")
        except (OSError, ValueError, TypeError, KeyError):
            raise ServiceError("Could not read OpenAQ data. Check your connection and retry.")

    def stations(self, grounds, now, origin=None):
        candidates = {}
        area = None
        if origin:
            center = f"{origin['latitude']:.4f},{origin['longitude']:.4f}"
            area = self.get("locations", coordinates=center, radius=25000,
                            parameters_id=2, limit=1000)
        for ground in grounds:
            coords = f"{ground['latitude']:.4f},{ground['longitude']:.4f}"
            if area is not None and distance(origin, ground) <= 15:
                rows = area
            else:
                rows = self.get("locations", coordinates=coords, radius=MAX_KM*1000,
                                parameters_id=2, limit=1000)
            nearby = []
            for loc in rows:
                try:
                    if loc.get("isMobile") or not any(
                        particulate(s["parameter"]) == "pm25" for s in loc["sensors"]
                    ):
                        continue
                    km = distance(ground, loc["coordinates"])
                    if km <= MAX_KM:
                        nearby.append((km, loc))
                except (KeyError, TypeError, ValueError, AttributeError):
                    continue
            for _, loc in sorted(nearby, key=lambda pair: pair[0])[:3]:
                candidates[loc["id"]] = loc
        def read(loc):
            return latest(loc, self.get(f"locations/{loc['id']}/latest"), now)

        with ThreadPoolExecutor(max_workers=3) as pool:
            return [s for s in pool.map(read, candidates.values()) if s]

    def history(self, sensor, now):
        end = now.astimezone(IST).replace(hour=0, minute=0, second=0, microsecond=0)
        rows = self.get(f"sensors/{sensor}/hours", limit=200,
                        datetime_from=(end - timedelta(days=7)).isoformat(),
                        datetime_to=end.isoformat())
        samples = []
        for row in rows:
            try:
                if particulate(row["parameter"]) == "pm25" and not (row.get("flagInfo") or {}).get("hasFlags"):
                    samples.append((timestamp(row["period"]["datetimeFrom"]), row["value"]))
            except (KeyError, ValueError, TypeError, AttributeError):
                continue
        return samples
