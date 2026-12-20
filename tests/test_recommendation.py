from datetime import datetime, timedelta, timezone
import json
import unittest
from unittest.mock import patch
from urllib.error import HTTPError

from backend.openaq_client import latest, OpenAQ, ServiceError
from backend.recommendation import compare, distance, profile
import server

NOW = datetime(2026, 12, 18, 10, tzinfo=timezone.utc)
GROUND = dict(name="Test oval", latitude=0, longitude=0)
PM = {"name": "pm25", "units": "µg/m³"}
LOCATION = dict(id=1, name="Monitor", coordinates={"latitude": 0, "longitude": 0},
                sensors=[dict(id=4, parameter=PM),
                         dict(id=8, parameter={"name": "pm10", "units": "ug/m3"})])


def station(pm=25, minutes=20, lat=0):
    return dict(GROUND, id=1, latitude=lat, pm25=pm, sensor=4,
                time=NOW - timedelta(minutes=minutes))


def measurement(value, sensor=4, minutes=10):
    return dict(value=value, sensorsId=sensor,
                datetime={"utc": (NOW-timedelta(minutes=minutes)).isoformat()})


class ComparisonTests(unittest.TestCase):
    def test_haversine(self):
        self.assertAlmostEqual(distance(GROUND, station(lat=1)), 111.195, places=3)

    def test_picks_evidence_before_concentration(self):
        results = compare([GROUND], [station(2, 245), station(40), station(1, 70, .05)], NOW)
        self.assertEqual(results[0]["pm25"], 40)

    def test_stale_and_low_confidence(self):
        for s, reason in [(station(minutes=240), "Outdated reading"),
                          (station(lat=.08, minutes=70), "Low confidence")]:
            self.assertEqual(compare([GROUND], [s], NOW)[0]["reason"], reason)

    def test_invalid_and_distant(self):
        for s in [station(-1), station(None), station(float("nan")),
                  station(minutes=-1), station(lat=.2)]:
            self.assertEqual(compare([GROUND], [s], NOW)[0]["reason"], "No reading nearby")

    def test_common_station(self):
        results = compare([GROUND, dict(GROUND, latitude=.01)], [station(0)], NOW)
        self.assertEqual([g["pm25"] for g in results], [0, 0])
        self.assertGreater(results[0]["confidence"], results[1]["confidence"])

    def test_profile_requires_distinct_complete_days(self):
        records = [(NOW-timedelta(days=d), d) for d in [0, 1, 1, 2, 8]]
        self.assertIsNone(profile(records, NOW)[9]["value"])
        records.append((NOW-timedelta(days=3), 3))
        self.assertEqual(profile(records, NOW)[9], dict(hour=15, days=3, value=2))


class OpenAQTests(unittest.TestCase):
    def test_matches_sensors_and_times(self):
        readings = [measurement(30), measurement(20, minutes=61), measurement(15, minutes=-1),
                    measurement(45, 8), measurement(-4), measurement(0, 99)]
        result = latest(LOCATION, readings, NOW)
        self.assertEqual((result["pm25"], result["pm10"]), (30, 45))

    def test_mismatched_units(self):
        loc = dict(LOCATION, sensors=[dict(id=4, parameter=dict(PM, units="ppm"))])
        self.assertIsNone(latest(loc, [measurement(12)], NOW))

    @patch("backend.openaq_client.urlopen")
    def test_api_header_and_errors(self, opener):
        opener.side_effect = HTTPError("url", 401, "", {}, None)
        with self.assertRaisesRegex(ServiceError, "rejected"):
            OpenAQ("sample-key").get("locations")
        req = opener.call_args.args[0]
        self.assertNotIn("sample-key", req.full_url)
        self.assertEqual(req.get_header("X-api-key"), "sample-key")

    def test_deduplicate_stations_and_parse_history(self):
        client = OpenAQ("test")
        rows = [dict(parameter=PM, value=15, period={"datetimeFrom": {"utc": NOW.isoformat()}})]
        with patch.object(client, "get", side_effect=[[LOCATION], [LOCATION], [measurement(19)], rows]) as get:
            self.assertEqual(len(client.stations([GROUND, GROUND], NOW)), 1)
            self.assertEqual(client.history(4, NOW), [(NOW, 15)])
            self.assertEqual([c.args[0] for c in get.call_args_list],
                             ["locations", "locations", "locations/1/latest", "sensors/4/hours"])

    @patch("server.api_key", return_value="test-secret")
    @patch("server.OpenAQ.stations", return_value=[])
    def test_live_mode_never_invents_readings_or_exposes_key(self, fetch, key):
        server.cache.clear()
        response = server.dashboard()
        self.assertFalse(response["demo"])
        self.assertTrue(all(g["reason"] for g in response["grounds"]))
        self.assertNotIn("test-secret", json.dumps(response))
        server.dashboard()
        fetch.assert_called_once()
