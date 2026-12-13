# Flight Delay Predictor

**Live app:** https://flight-delay-predictor-zdt4pe9dtduzuapkfhd85c.streamlit.app/

## Overview

Airlines publish on-time statistics, but a traveller comparing two flights has
no practical way to use them: the numbers live in a federal data warehouse as
a 100,000-row monthly table. This app turns that table into a direct answer to
one question — *at this airport, in this month, which airlines actually arrive
on time?*

Pick an airport, a month and a ranking metric, and every airline flying there
is ranked by how often its arrivals land more than fifteen minutes late. On
top of the ranking, the app estimates a delay rate for a future month, shows
what the FAA is currently doing about delays nationwide, and exports the whole
report as a PDF.

**Who it is for.** The direct stakeholder is a traveller choosing between
itineraries, who gains a reliability comparison they would otherwise have to
compute by hand — and the context to read it, since a 20% delay rate means
something different at a hub than at a regional field. A second stakeholder is
an operations or policy analyst: the same views answer which delay causes
dominate at an airport, how weather delays move through the calendar, and
which carriers underperform the national rate.

The honest result is that **airline matters less than most people assume, and
airport and month matter more.** Carrier differences at a single airport are
usually a few percentage points, while the spread between airports runs from
roughly 5% to over 30%. The app is built to show that rather than hide it.

## Data Description

**Source.** The US Bureau of Transportation Statistics "Airline Delay Cause"
table: <https://www.transtats.bts.gov/OT_Delay/OT_DelayCause1.asp>. It is a
mandatory monthly filing by US carriers, published for public accountability.

**Shape.** `delays_by_airport_month.parquet` — **108,670 rows, 385 airports,
18 carriers, 2021–2026**, one row per airport / carrier / month. Columns:

| Column | Meaning |
| --- | --- |
| `airport`, `airport_name` | IATA code and full name |
| `carrier`, `carrier_label`, `carrier_kind` | Code, display name, mainline or regional |
| `year`, `month` | Reporting period |
| `flights`, `del15` | Arrivals, and how many landed 15+ minutes late |
| `cancelled`, `diverted` | Counts |
| `delay_min` | Total delay minutes |
| `carrier_ct`, `weather_ct`, `nas_ct`, `security_ct`, `late_aircraft_ct` | Delay attributed to each cause |

**Cleaning**, in `prep_data.py`: drop carriers that stopped reporting in the
most recent month, so a discontinued airline does not appear to have perfect
recent performance; fold merged carriers into the surviving code (Hawaiian now
reports under Alaska); resolve each airport code to its current name.

**Supporting data.** `airport_coordinates.csv` (32,697 airports) places
airports on maps. Three live feeds are read at runtime: community ADS-B
networks for aircraft positions, the FAA for current delay programmes, and
Open-Meteo for weather. See *Tools Used*.

## Algorithm Description

**1. Ranking** (`packages/rank.py`). Filter the table to the chosen airport,
month and carrier type, then aggregate per carrier into three metrics, all
sorted ascending because lower is better:

- **Delay rate** = `del15 / flights`
- **Average delay** = `delay_min / del15` — minutes late *given* the flight was late
- **Cancellation rate** = `cancelled / flights`

An airline/airport pair below **500 arrivals** (`MIN_FLIGHTS`) is hidden, and
the floor drops to 50 when a single month is selected. A handful of flights
produces a rate that swings wildly, and showing it would invite a conclusion
the data cannot support.

**2. Prediction** (`train_regression.py`, `train_random_forest.py`,
`packages/predict.py`). Two models estimate the delay rate for an
airport / airline / month / year:

- **Weighted linear regression** — one-hot encodes airport, carrier and month;
  weights each training row by its flight count so busy combinations carry
  proportionate influence.
- **Random forest regression** — same features, captures interactions the
  linear model cannot.

Both use a **lag feature**: the same airport/carrier/month's delay rate from
the previous year, which is the single strongest predictor available. Training
uses 2021–2024 and holds out 2025 for evaluation; rows under 50 flights are
excluded as too noisy. Predictions are clipped to [0, 1].

**3. Live context** (`packages/live_flights.py`, `packages/faa_status.py`).
Aircraft positions come from community ADS-B networks. Neither offers a
bounding-box query — one request is a circle of at most 250 nautical miles —
so the fifty states are read as dozens of circles alternating between two
networks, cached and refreshed in the background. The FAA feed is parsed from
XML into current ground stops and delay programmes, then joined to each
airport's historical rate so today's disruption can be read against its
baseline.

## Tools Used

| Tool | Purpose |
| --- | --- |
| **Streamlit** | The web app: layout, widgets, caching, deployment |
| **pandas** | All data manipulation — cleaning, filtering, aggregation, ranking |
| **NumPy** | Numeric operations underlying the metrics and model weights |
| **PyArrow** | Reads the Parquet data file |
| **scikit-learn** | Both prediction models, one-hot encoding, pipelines, evaluation metrics |
| **joblib** | Serialises trained models to disk so the app loads rather than retrains |
| **Plotly** | Interactive charts and the historical airport map |
| **pydeck / deck.gl** | The live aircraft map, with rotated icons and layered markers |
| **matplotlib** | Renders charts for the PDF, in process |
| **ReportLab** | Builds the PDF report |
| **Pillow** | Draws the aircraft and map-pin icons embedded in the live map |
| **Requests** | Calls the three live APIs |
| **python-dotenv** | Loads local configuration and credentials from `.env` |
| **Git / GitHub** | Version control and collaboration across four contributors |

**External data services:** [adsb.fi](https://adsb.fi/) and
[adsb.lol](https://adsb.lol/) (community ADS-B networks, free for
non-commercial use, credited in the app), the
[FAA National Airspace System status feed](https://nasstatus.faa.gov/) (public,
no key), [Open-Meteo](https://open-meteo.com/) (public, no key), and
optionally the [OpenSky Network](https://opensky-network.org/).

## Ethical Concerns

**Historical data encodes past conditions, not future ones.** The table spans
2021–2026, which includes pandemic-era schedules and the staffing disruptions
that followed. A carrier that has since restructured is still judged partly on
that period. *Mitigation:* the models use a previous-year lag feature so recent
behaviour dominates, and the app states throughout that rankings are
historical averages, not forecasts.

**Representation bias toward large airports and airlines.** Model error is
measurably worse where data is thin: on held-out 2025 data, mean absolute
error is **7.07 points** for airport/airline/month groups of 50–99 flights
versus **3.94 points** for groups above 2,500 — nearly twice as wrong for
smaller operations. Flight-count weighting improves the headline metric
precisely by favouring large carriers. *Mitigation:* groups under 50 flights
are excluded rather than predicted badly, the app warns when a prediction
rests on limited history, and this is tracked as an open issue for per-group
error reporting.

**Cancellations are not delays.** A cancelled flight has no arrival time, so
it is absent from the delay-rate numerator — an airline that cancels
aggressively can therefore look *more* reliable. *Mitigation:* cancellation
rate is offered as a separate ranking metric so the two can be read together,
and this is a tracked open issue.

**Ranking people's employers has consequences.** Publishing "least reliable
airline" affects real businesses and workers, and many delays are outside a
carrier's control — weather and air-traffic constraints are reported as
separate causes for exactly this reason. *Mitigation:* the app shows the cause
breakdown rather than the rate alone, labels regional carriers that fly under
mainline brands, and hides pairings below the flight floor.

**Live data is observational and incomplete.** ADS-B coverage is volunteer
receivers: dense over land, thin over water. The feed carries no schedule, so
the map cannot say which aircraft are late; "on approach" counts are *inferred*
from position, altitude and descent rate. *Mitigation:* the inference is
labelled as such in the interface, and aircraft are identified by callsign
only — no passenger or crew data is involved anywhere in this project.

## Run it locally

```bash
pip install -r requirements.txt
cp .env.example .env     # optional; every setting in it has a default
streamlit run app.py
```

Three things that are easy to trip over:

- **Python 3.12 or newer is required.** `app.py` uses nested same-type quotes
  inside f-strings, a syntax error on 3.11 and below.
- **The PDF export needs nothing extra.** Its charts are drawn with
  matplotlib, in process. They are deliberately *not* the Plotly figures the
  screen uses: converting one needs Kaleido, which drives a headless Chrome,
  and installing Chromium on Streamlit Cloud pulled in 291 apt packages and
  peaked over a gigabyte per render. Please do not reintroduce `kaleido` or a
  `packages.txt` for this.
- **The Live Map tab needs a network connection.** Everything else works
  offline from the committed data.

Configuration lives in `.env`, which is gitignored; `.env.example` documents
the format. Nothing in it is required — with no `.env` the app uses the public
ADS-B networks, which need no account.

## Repo layout

| File | What it does |
| --- | --- |
| `app.py` | Page layout — filters, headline numbers, and the five tabs |
| `carriers.py` | Carrier reference data and cause-code labels. **Edit this** when an airline changes partners or merges |
| `prep_data.py` | Turns the raw BTS CSV into the Parquet the app loads |
| `weather.py` | Current conditions for one airport, from Open-Meteo |
| `train_regression.py` | Trains and evaluates the weighted linear model |
| `train_random_forest.py` | Trains and evaluates the random forest |
| `packages/rank.py` | Filtering, aggregation and the ranking itself |
| `packages/plot_data.py` | The charts |
| `packages/theme.py` | Palette, carrier colours, chart chrome, page CSS |
| `packages/airport_map.py` | The historical delay-rate map |
| `packages/live_flights.py` | ADS-B feeds, icons, and the deck.gl map |
| `packages/live_panel.py` | The Live Map tab: controls, tiles, refresh |
| `packages/faa_status.py` | Parses the FAA airspace status feed |
| `packages/delay_now.py` | The "delays right now" strip |
| `packages/predict.py` | Loads a trained model and returns a prediction |
| `packages/pdf_report.py` | Builds the PDF report |
| `live_map_demo.py` | The Live Map panel alone, for working on it in isolation |
| `test_prediction.py` | Checks the prediction path end to end |

## What this does not tell you

- Rankings are **historical averages**, not a forecast for any individual
  flight. The prediction section estimates an aggregate rate for an
  airport/airline/month, not whether your flight will be late.
- Monthly totals only: nothing about day of week or time of day, and arrivals
  by airport rather than by route.
- Nine of the 385 airports have no coordinates and never appear on a map.
