"""Search public place names only when the user submits a query."""
from functools import lru_cache
from urllib.parse import urlencode
from urllib.request import Request, urlopen
import json

from .openaq_client import ServiceError


def point(data):
    if not isinstance(data, dict):
        raise ValueError()
    name, lat, lon = (data.get(k) for k in ("name", "latitude", "longitude"))
    if (not isinstance(name, str) or not 1 <= len(name.strip()) <= 160
            or type(lat) not in (int, float) or not -90 <= lat <= 90
            or type(lon) not in (int, float) or not -180 <= lon <= 180):
        raise ValueError()
    return dict(name=name.strip(), latitude=lat, longitude=lon)


@lru_cache(maxsize=64)
def search(query):
    params = urlencode({"q": query, "limit": 6, "lang": "en"})
    request = Request("https://photon.komoot.io/api/?" + params,
                      headers={"User-Agent": "ClearAirWindow/1.0 (local cricket dashboard)"})
    try:
        with urlopen(request, timeout=8) as response:
            features = json.load(response)["features"]
        matches = []
        for item in features:
            props = item["properties"]
            name = props.get("name") or props.get("street")
            if not name:
                continue
            lon, lat = item["geometry"]["coordinates"][:2]
            place = point(dict(name=name[:160], latitude=lat, longitude=lon))
            labels = [props.get(k) for k in ("district", "city", "county", "state", "postcode", "country")]
            place["region"] = ", ".join(dict.fromkeys(x for x in labels if x and x != name))
            place["kind"] = str(props.get("osm_value") or props.get("type") or "place").replace("_", " ")
            matches.append(place)
        return matches
    except (OSError, TypeError, KeyError, ValueError, AttributeError):
        raise ServiceError("Place search is unavailable. Use a map pin or paste coordinates.")
