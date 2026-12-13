# Flight Delay Predictor

A Streamlit app for comparing airline on-time performance at US airports, using
five years of US DOT arrival data (2021–2026), with a live view of what is
flying and what the FAA is delaying right now.

**Deployed app:** https://flight-delay-predictor-zdt4pe9dtduzuapkfhd85c.streamlit.app/

## What it does

Pick an airport, a month and a ranking metric, and the app ranks every airline
flying there by how often its arrivals land more than 15 minutes late. Five
tabs:

| Tab | What's in it |
| --- | --- |
| **Live Map** | Every aircraft ADS-B receivers can currently see over the US, drawn as heading-rotated icons coloured by airline, with pins on the 29 large-hub airports. Below it, the airports the FAA is metering this minute — ground stops, delay programmes, the stated cause — next to each one's five-year delay rate. |
| **Detail Charts** | Delay rate by airline, delays over time for the top five, and the breakdown of delay causes. |
| **Table** | Every carrier ranked, with the exact numbers as text. |
| **Background Charts** | Weather-related delays by month and year, an interactive map of delay rates by airport, and current weather at the selected airport. |
| **Documentation** | Notes on the data and its limits. |

There is also a **prediction** section (weighted linear regression over the
historical table) and a **Download PDF Report** button.

## Run it locally

```bash
pip install -r requirements.txt
streamlit run app.py
```

Three things that are easy to trip over:

- **Python 3.12 or newer is required.** `app.py` uses nested same-type quotes
  inside f-strings, which is a syntax error on 3.11 and below.
- **The PDF export needs a browser installed.** Kaleido 1.x renders Plotly
  charts to PNG by driving a system Chrome or Chromium rather than bundling
  one. `packages.txt` installs it on Streamlit Cloud; locally you need Chrome
  or Chromium on the machine, or `plotly_get_chrome`.
- **The Live Map tab needs a network connection.** Everything else works
  offline from the committed data.

The data file is committed, so there is no setup step beyond installing
dependencies.

## Repo layout

| File | What it does |
| --- | --- |
| `app.py` | Page layout only — filters, headline numbers, and the five tabs. |
| `carriers.py` | Carrier reference data, cause-code labels, month names, and the raw-data cleaning step. **Edit this file** when an airline changes regional partners or merges. |
| `prep_data.py` | Turns the raw BTS CSV into the parquet the app loads. |
| `weather.py` | Current conditions for one airport, from Open-Meteo. |
| `train_regression.py` | Trains and evaluates the delay-rate model, and writes `flight_delay_model.joblib`. |
| `packages/rank.py` | Filtering, aggregation and the ranking itself. |
| `packages/plot_data.py` | The charts. |
| `packages/theme.py` | The visual system: palette, carrier colours, Plotly chrome, page CSS. Every colour in the app comes from here. |
| `packages/airport_map.py` | The historical delay-rate map on Background Charts. |
| `packages/live_flights.py` | The live ADS-B feed (adsb.fi / adsb.lol, OpenSky optional), the aircraft and pin icons, and the deck.gl map. No Streamlit import. |
| `packages/live_panel.py` | The Live Map tab: controls, tiles, map, refresh. |
| `packages/faa_status.py` | Parses the FAA's airspace status feed. No Streamlit import. |
| `packages/delay_now.py` | The "delays right now" strip, joining the FAA feed to live positions and historical rates. |
| `packages/predict.py` | Loads the trained model and returns a predicted delay rate. |
| `packages/pdf_report.py` | Builds the downloadable PDF report. |
| `live_map_demo.py` | The Live Map panel on its own, for working on it without the rest of the app. |
| `test_prediction.py` | A one-off script that prints a sample prediction. |

Data files: `delays_by_airport_month.parquet` (108,670 rows, 385 airports,
18 carriers, 2021–2026 by month), `airport_coordinates.csv` (32,697 airports,
for placing things on maps) and `flight_delay_model.joblib` (the trained
scikit-learn pipeline).

Columns in the parquet: `airport`, `airport_name`, `carrier`, `carrier_label`,
`carrier_kind`, `year`, `month`, `flights`, `del15`, `cancelled`, `diverted`,
`delay_min`, and one count per delay cause (`carrier_ct`, `weather_ct`,
`nas_ct`, `security_ct`, `late_aircraft_ct`).

## Where the data comes from

**Historical delays** — the BTS "Airline Delay Cause" table:
<https://www.transtats.bts.gov/OT_Delay/OT_DelayCause1.asp>

`delays_by_airport_month.parquet` was built from that download by
`prep_data.py`, which drops carriers that stopped reporting in the most recent
month, folds merged carriers into the surviving code (Hawaiian now reports
under Alaska), and resolves each airport code to its current name.
`prep_data.py` was built from the Colab notebook we worked on together.

**Live aircraft positions** — the [adsb.fi](https://adsb.fi/) and
[adsb.lol](https://adsb.lol/) community ADS-B networks, free for personal,
non-commercial use (adsb.fi asks to be credited with a link, which the map's
footnote does). Neither has a "whole box" query — one request is a circle of
at most 250 nautical miles — so the fifty states are read as 68 circles,
alternated between the two networks at one request a second each: 30–60
seconds per read. Only the first viewer waits for it: one copy is kept per
server and shared by every viewer, and refreshes run in a background thread
while the old positions stay on screen. Auto-refresh is off by default (the
map keeps its positions until someone presses **Refresh positions**); on a
2- or 5-minute timer the new read appears at the next tick. A network that rate-limits (429) or cannot be reached is
dropped for the rest of that read and the other takes its circles.

The app originally read the [OpenSky Network](https://opensky-network.org/),
and still can: set `LIVE_SOURCE=opensky` (optionally with
`OPENSKY_CLIENT_ID` / `OPENSKY_CLIENT_SECRET`). It was replaced because
Streamlit Community Cloud cannot connect to OpenSky at all — connections from
its Google Cloud addresses time out — while it still works from a laptop.

**Live delay programmes** — the [FAA National Airspace System status feed](https://nasstatus.faa.gov/).
Public, no key, XML. Most days it is empty, which is correct: the FAA is not
usually metering anything. It fills up during bad weather.

**Current weather** — [Open-Meteo](https://open-meteo.com/). Public, no key.

## What this does not tell you

- Rankings are **historical averages**, not a forecast for any individual
  flight, and the prediction section estimates an aggregate rate for an
  airport/airline/month rather than whether your flight will be late.
- The live feed carries **no origin, destination or schedule**, so the map
  cannot say which aircraft are running late. "On approach" counts in the
  delay strip are inferred from position, altitude and descent rate.
- Coverage is ADS-B receiver coverage: dense over land, thin over water. The
  map covers the lower 48, Alaska and Hawaii; nine airports in the BTS table
  have no coordinates and never appear on a map.
