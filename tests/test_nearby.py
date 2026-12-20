from datetime import datetime, timezone
from unittest import TestCase
from unittest.mock import patch

from backend.nearby import find_nearby, ranking, screen, shortlist, venue

NOW = datetime.now(timezone.utc)
WEATHER = dict(time=NOW.timestamp(), weather_code=1, visibility=8000)
AIR = dict(time=NOW.timestamp(), us_aqi=39, pm2_5=10, pm10=15)
FIELD = dict(name="Oval", latitude=18, longitude=73, cricket=True, km=1.5, venueId="way/2")
GOOD = dict(FIELD, pm25=9, pm10=16, age=30, reason=None)


class NearbyTests(TestCase):
    def evaluate(self, place=GOOD, weather=WEATHER, air=AIR):
        return screen(dict(place),weather,air,NOW)

    def test_reliable_and_moderate(self):
        self.assertEqual(self.evaluate()["status"], "candidate")
        self.assertEqual(self.evaluate(air=dict(AIR,us_aqi=63))["status"], "caution")

    def test_weather_warnings(self):
        for weather in [dict(weather_code=45),dict(weather_code=48),dict(visibility=1800),dict(weather_code=95)]:
            self.assertEqual(self.evaluate(weather={**WEATHER,**weather})["status"], "avoid")

    def test_regional_and_local_pollution(self):
        for g,air in [(GOOD,dict(AIR,us_aqi=101)),(GOOD,dict(AIR,pm2_5=45)),
                      (dict(GOOD,pm25=46),AIR),(dict(GOOD,pm10=150),AIR)]:
            self.assertEqual(self.evaluate(g,air=air)["status"],"avoid")

    def test_no_positive_when_inputs_unreliable(self):
        for g in [dict(GOOD,cricket=False),dict(GOOD,reason="Outdated reading"),FIELD]:
            self.assertEqual(self.evaluate(g)["status"],"unknown")
        for field in ["visibility","time","weather_code"]:
            self.assertEqual(self.evaluate(weather={**WEATHER,field:None})["status"],"unknown")
        for air in [{},dict(AIR,time=NOW.timestamp()-7300),dict(AIR,us_aqi=None)]:
            self.assertEqual(self.evaluate(air=air)["status"],"unknown")

    def test_distance_breaks_ties_after_pollution_and_visibility(self):
        nearest=self.evaluate()
        fog=self.evaluate(dict(GOOD,km=.1),weather=dict(WEATHER,weather_code=45))
        closer=self.evaluate(dict(GOOD,km=.5),air=dict(AIR,us_aqi=50))
        further=self.evaluate(dict(GOOD,km=2))
        dim=self.evaluate(dict(GOOD,km=.3),weather=dict(WEATHER,visibility=2500))
        self.assertIs(min([fog,closer,dim,further,nearest],key=ranking),nearest)

    def test_filter_venues_and_radius(self):
        for tags in [dict(access="private"),dict(sport="football"),dict(indoor="yes")]:
            self.assertIsNone(venue(dict(tags=dict(leisure="pitch",**tags))))
        self.assertEqual(len(shortlist(FIELD,[FIELD,dict(FIELD,latitude=18.0001),dict(FIELD,latitude=19)],5)),1)

    @patch("backend.nearby.conditions")
    @patch("backend.nearby.discover")
    def test_no_monitor_or_no_venues(self,discover,conditions):
        discover.return_value = ([],False)
        self.assertIsNone(find_nearby(FIELD,5,"test")["best"])
        conditions.assert_not_called()
        discover.return_value=([FIELD],False)
        conditions.return_value=([],[WEATHER],[AIR],[],NOW.isoformat())
        result=find_nearby(FIELD,5,"test")
        self.assertEqual(result["grounds"][0]["status"],"unknown")
        self.assertIsNone(result["best"])

    @patch("backend.nearby.conditions")
    @patch("backend.nearby.discover")
    def test_best_and_weather_are_matched_by_place(self,discover,conditions):
        other=dict(FIELD,venueId="way/3",latitude=18.002)
        discover.return_value=([FIELD,other],False)
        station=dict(GOOD,id=1,sensor=4,time=NOW)
        conditions.return_value=([station],[dict(WEATHER,weather_code=45),WEATHER],[AIR,AIR],[],NOW.isoformat())
        self.assertEqual(find_nearby(FIELD,5,"test")["best"],"way/3")
