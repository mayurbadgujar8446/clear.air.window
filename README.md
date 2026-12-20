# Clear Air Window

Compare nearby cricket grounds using PM2.5 measurements and explore practice times based on recent hourly averages in India. This version runs locally with Python and React. No AWS account is needed.

For the protected AWS demo, see the [deployment guide](deploy/README.md).

## Start on Windows

Use Python 3.11+ and Node.js 24. From PowerShell in the project folder, run these commands.

```powershell
npm.cmd ci
npm.cmd start
```

Open [the dashboard](http://127.0.0.1:8765/). Press Ctrl+C to stop the server. After the initial build, `python server.py` starts the existing build. After changing the frontend, run `npm.cmd run build` and reload the page. Run `npm.cmd test` for the offline tests. Python uses only the standard library.

## Find nearby cricket grounds

The starting screen searches India for nearby grounds from a single location. Type a town or neighbourhood and press Enter, then select a search result. You can also paste coordinates, pin your starting point or choose **Use my location**. Start with 15 km and switch to 5 or 25 km if needed. For a city search, distance starts at the mapped point for that city.

The local server uses your starting coordinates to calculate straight-line distances and rounds the search centre to two decimal places for the map query. [OpenStreetMap](https://www.openstreetmap.org/copyright) data comes from the [Asia Overpass endpoint](https://ovp.dresel.systems/) with a smaller named-place fallback through Photon. It screens up to eight nearby venues, prioritising cricket grounds. Listings can be incomplete. Verify access and permission before travelling.

The app checks [Open-Meteo visibility and weather codes](https://open-meteo.com/en/docs), [CAMS regional air-quality estimates via Open-Meteo](https://open-meteo.com/en/docs/air-quality-api) and nearby OpenAQ monitors. Venue coordinates go to these services. Weather and air estimates can be shared across many grounds. The app checks again after five minutes while in use.

The [screening logic](backend/nearby.py) withholds a pick if it detects fog, adverse weather, visibility below 2 km, regional US AQI above 100, PM2.5 above 35 µg/m³ or PM10 above 100 µg/m³. A pick also requires a recent qualifying station PM2.5 reading, adequate weather and regional air data, and evidence of cricket use. It ranks qualifying venues by [US AQI category](https://www.airnow.gov/aqi/aqi-basics/), then AQI and PM2.5 in bands of five, then visibility at least 5 km and finally distance. The US scale differs from the Indian AQI. These app filters do not establish safe exposure limits. Check local advisories and on-site conditions. The finder does not assess every playing hazard.

## Manual comparison

Select **Manual comparison** to compare named destinations or inspect historical practice windows.

1. Choose **Use my location** for a single location fix, or set **From** by search, coordinates or **Pin start**. If location permission is unavailable, the other methods still work.
2. In **To**, enter a place and city, press Enter and select a result. Alternatively paste decimal coordinates such as `18.51503, 73.84108`, or click **Pin destination** and tap the map.
3. The map displays A and B. The distance in metres or kilometres follows the shortest arc on a spherical Earth. Road distance and travel time can differ. A city result may represent the city centre. Use a pin for an exact ground.
4. The destination panel shows the separate distance between B and the selected monitor. Distance calculation works even without nearby air readings. Reloading resets the selection. You can replace the three starting Pune grounds in [backend/grounds.json](backend/grounds.json).

In manual mode the browser calculates distance. The map loads visible tiles from [OpenStreetMap](https://www.openstreetmap.org/copyright). Explicit text searches go to [Photon](https://github.com/komoot/photon) through the local server. Recent searches are cached in memory. Avoid searching for private addresses. The public search service is intended for occasional use. Use a dedicated geocoder before deploying at scale.

## Connect OpenAQ

On Windows run `python -m backend.credentials` to save or replace the key with hidden input. It is encrypted for your Windows account and stored in `%LOCALAPPDATA%\ClearAirWindow\openaq.dpapi` outside this project. The backend checks the environment first, followed by a local .env file and then the encrypted key. Without a key only manual mode simulates readings. Nearby search never recommends a ground from simulated data. For a session-only key, stop the existing server and use PowerShell 7 in the same folder.

```powershell
$env:OPENAQ_API_KEY = Read-Host 'OpenAQ API key' -MaskInput
python server.py
```

Check that the badge reads **OpenAQ**. The backend sends destination coordinates to OpenAQ to find stations. Keep your key private. It never belongs in a React file or a Git commit. Failed requests show an error and missing coverage stays empty.

## Reading the results

- The headline shows the selected destination’s latest PM2.5 concentration in µg/m³, including an explicit warning if the reading is stale or confidence is low. Compare places shows recently viewed destinations. Select a ground below to change the chart and click its name above the chart to inspect the station. PM10 appears only when its timestamp matches PM2.5.
- The Python client searches within 10 km of each ground and collects the three nearest fixed PM2.5 monitors per search, sharing candidates across grounds. Requests for the same station are combined. The five-minute cache is local to the running server.
- [The scoring rules](backend/recommendation.py) give up to 50 points for proximity and 50 for freshness. Points fall linearly with distance and age. Readings at least four hours old, beyond 10 km or scoring below 60 are excluded. Confidence describes the evidence available, not a probability. Several grounds can share one station.
- The chart shows means for each hour from 6 AM through 6 PM IST over the previous seven complete days. Hours with fewer than three reporting days are omitted. The dark bars mark the consecutive block with the lowest mean for the selected duration, with earlier hours winning ties.
- A low relative reading does not establish safe conditions. The chart describes past patterns and cannot forecast the next session. Check local advisories before practice.

## Project files

| File | Purpose |
| --- | --- |
| [server.py](server.py) | Serve the compiled UI and GET /api/dashboard on loopback |
| [backend/openaq_client.py](backend/openaq_client.py) | Authenticate, find monitors, match sensors and fetch hourly observations |
| [backend/demo.py](backend/demo.py) | Generate clearly labelled sample data |
| [src/main.jsx](src/main.jsx) | Render the comparison, chart and station details |
| [src/style.css](src/style.css) | Desktop and mobile layouts |
| [tests/test_recommendation.py](tests/test_recommendation.py) | Test scoring and OpenAQ response handling offline |

The integration follows OpenAQ v3 documentation for [authentication](https://docs.openaq.org/using-the-api/api-key), [stations](https://docs.openaq.org/resources/locations), [latest values](https://docs.openaq.org/resources/latest) and [hourly measurements](https://docs.openaq.org/resources/measurements). Check provider attribution and licensing before publishing live readings.
