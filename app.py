"""Flight Delay Predictor.

Compares airline on-time performance at a chosen airport, using five years of
US DOT arrival data. Ranking lives in packages/rank.py, charts in
packages/plot_data.py, and every colour in packages/theme.py -- this file is
layout only. Run with:  streamlit run app.py
"""
import pandas as pd
import streamlit as st
from dotenv import load_dotenv

# Read .env before importing anything that looks at the environment, so a
# local checkout picks up credentials without exporting them by hand. The
# file is gitignored; .env.example documents the format. Missing .env is
# fine -- every setting in it is optional.
load_dotenv()

from packages.airport_map import airport_delay_map
from packages.predict import predict_delay_rate, get_lag_delay_rate

from carriers import MONTHS
from packages import live_panel, theme
from packages.plot_data import (plot_delay_causes, plot_delay_rates,
                                yearly_airline_delays, month_delay_heatmap)
from packages.rank import (METRICS, MIN_FLIGHTS, airport_choices, cause_shares,
                           filter_flights, month_number, rank, summarize)
from weather import get_weather
from packages.pdf_report import create_pdf

DATA = 'delays_by_airport_month.parquet'

st.set_page_config(page_title='Flight Delay Predictor', layout='wide',
                   page_icon='🛬')

MODE = theme.current_mode()
PAL = theme.palette(MODE)
st.markdown(theme.css(MODE), unsafe_allow_html=True)


@st.cache_data
def load():
    return pd.read_parquet(DATA)

@st.cache_data
def load_airport_coordinates():
    return pd.read_csv(
        'https://docs.google.com/spreadsheets/d/e/2PACX-1vT5aJeOI9UMWprBqFsggcL-SCdwcm11Zb9z9HdBYvjatMdY6Y_pMgE91uwqrSEEclX7cGHgBae1iuX8/pub?gid=585761396&single=true&output=csv',
        engine="python"
    )

@st.cache_data(ttl=600)
def load_current_weather(airport='IND', mode='light'):
    current = get_weather(airport, mode)
    # Only a complete reading counts. get_weather used to return a dict with
    # just the coordinates on a failed request, and the page indexes
    # ['temperature'] unguarded.
    if not current or 'temperature' not in current:
        return None
    return current


def kpi(label, value, sub='', tag=None, tone='good'):
    """A stat tile. When the story is one number, the number is the chart."""
    tag_html = f'<div class="kpi-tag tag-{tone}">{tag}</div>' if tag else ''
    st.markdown(
        f'<div class="kpi"><div class="kpi-label">{label}</div>'
        f'<div class="kpi-value">{value}</div>'
        f'<div class="kpi-sub">{sub}</div>{tag_html}</div>',
        unsafe_allow_html=True)


def reading(col, value):
    """Format a metric the way its own units read."""
    if pd.isna(value):
        return '—'
    return {'delay_rate': f'{value:.1%}',
            'avg_delay': f'{value:.0f} min',
            'cancel_rate': f'{value:.2%}'}[col]


df = load()
airport_locations = load_airport_coordinates()

st.markdown('# Flight Delay Predictor')
st.markdown(
    f'<p class="legend-note">Historical arrival performance by airline, '
    f'US DOT data {df.year.min()}–{df.year.max()}. '
    f'Past performance, not a forecast for any individual flight.</p>',
    unsafe_allow_html=True)

# ---- filters: one row, above everything they drive ------------------------
codes, labels = airport_choices(df)
f1, f2, f3, f4 = st.columns([3, 1.4, 1.4, 2.2])
with f1:
    airport = st.selectbox('Airport', options=codes,
                           format_func=lambda a: f'{a} — {labels[a]}',
                           index=codes.index('IND') if 'IND' in codes else 0)
with f2:
    month = st.selectbox('Month', options=['Any'] + MONTHS)
with f3:
    sort_by = st.selectbox('Rank by', list(METRICS))
with f4:
    st.write('')
    show_regional = st.toggle(
        'Include regional carriers', value=True,
        help='These airlines operate many flights sold under mainline brands. '
             'A ticket that says Delta may be flown by Endeavor.')

# ---- ranking --------------------------------------------------------------
sub = filter_flights(df, airport, month_number(month), show_regional)
# One month holds roughly a twelfth of the flights, so the floor drops with it.
floor = MIN_FLIGHTS if month == 'Any' else MIN_FLIGHTS // 10
summary = rank(summarize(sub, floor), sort_by)

scope = labels[airport] + ('' if month == 'Any' else f' · {month}')
col = METRICS[sort_by]





if summary.empty:
    st.markdown(f'<div class="section">{scope}</div>', unsafe_allow_html=True)
    st.warning('Not enough flights at this airport to compare carriers '
               'reliably. Try a larger airport, or set the month to Any.')
    st.stop()

# ---- the headline numbers -------------------------------------------------
best, worst = summary.iloc[0], summary.iloc[-1]
here_rate = sub.del15.sum() / sub.flights.sum()
national = df.del15.sum() / df.flights.sum()
gap = here_rate - national
near = abs(gap) <= 0.0005

# ----KPI Data Dictonary---------------------------------------------------
kpi_data = {
    "best_airline": best.carrier_label,
     "best_rate": reading(col, best[col]),
    "worst_airline": worst.carrier_label,
    "worst_rate": reading(col, worst[col]),
    "delay_rate": f"{here_rate:.1%}",
"delay_comparison": (
    "at the national rate" if near else
    f"{abs(gap) * 100:.1f} pts {'above' if gap > 0 else 'below'} national"
),
"total_flights": f"{sub.flights.sum():,.0f}",
"carrier_count": len(summary),
"flight_floor": floor,
}


shares=cause_shares(summary)
# ---- PDF report -----------------------------------------------------------
# `data` is a callable, so the report is built when the button is clicked
# rather than on every rerun. Rendering its charts goes through Kaleido, which
# drives a headless Chrome and peaks over a gigabyte -- more than Streamlit
# Cloud's smallest allocation -- and doing that on every page render starved
# the rest of the app, the live map's own network calls included.
st.download_button(
    label="Download PDF Report",
    data=lambda: create_pdf(scope, summary, kpi_data, shares),
    file_name="flight_delay_report.pdf",
    mime="application/pdf"
)
st.markdown(f'<div class="section">{scope}</div>', unsafe_allow_html=True)
k1, k2, k3, k4 = st.columns(4)
with k1:
    kpi(f'Best · {sort_by}', reading(col, best[col]),
        best.carrier_label, tag='✓ most reliable', tone='good')
with k2:
    kpi(f'Worst · {sort_by}', reading(col, worst[col]),
        worst.carrier_label, tag='△ least reliable', tone='bad')
with k3:
    near = abs(gap) <= 0.0005
    kpi('Delayed 15+ min', f'{here_rate:.1%}',
        'All carriers at this airport',
        tag=('at the national rate' if near else
             f'{abs(gap) * 100:.1f} pts {"above" if gap > 0 else "below"} national'),
        tone='bad' if gap > 0 and not near else 'good')
with k4:
    kpi('Arrivals compared', f'{sub.flights.sum():,.0f}',
        f'{len(summary)} carriers over the floor of {floor:,}')

live, tab1, tab2, tab3, tab4 = st.tabs(
    ['Live Map', 'Detail Charts', 'Table', 'Background Charts',
     'Documentation'])

# ---- live traffic ---------------------------------------------------------
with live:
    # The whole panel is packages/live_panel.py: it is the only view in the app
    # that reads a live feed, and it keeps its own refresh and cache.
    live_panel.render(MODE)

# ---- charts ---------------------------------------------------------------
with tab1:
# Visualizations related to the predictive model exist here

    left, right = st.columns([5, 4])

    with left:
        st.markdown('<div class="section">Delay rate by airline</div>',
                    unsafe_allow_html=True)
        st.plotly_chart(plot_delay_rates(summary, MODE),
                        width='stretch', config={'displayModeBar': False})

    with right:
        st.markdown('<div class="section">Delays over time · top 5 here</div>',
                    unsafe_allow_html=True)
        st.plotly_chart(yearly_airline_delays(summary, MODE),
                        width='stretch', config={'displayModeBar': False})

        st.markdown('<div class="section">Why flights are delayed</div>',
                    unsafe_allow_html=True)
        st.plotly_chart(plot_delay_causes(cause_shares(summary), MODE),
                        width='stretch', config={'displayModeBar': False})

# ---- the table view -------------------------------------------------------
with tab2:
#The tabular output from the predictive model exists here

# Three light-mode series colours sit under 3:1 on the surface, so the palette
# carries a relief obligation: the exact numbers stay available as text.
    st.markdown('<div class="section">Every carrier, ranked</div>',
                unsafe_allow_html=True)
    st.dataframe(
        summary[['carrier_label', 'carrier_kind', 'flights', 'delay_rate',
                'avg_delay', 'cancel_rate', 'top_cause']],
        hide_index=True,
        width='stretch',
        column_config={
            'carrier_label': st.column_config.TextColumn('Airline', width='large'),
            'carrier_kind': st.column_config.TextColumn('Type'),
            'flights': st.column_config.NumberColumn('Arrivals', format='%d'),
            'delay_rate': st.column_config.ProgressColumn(
                'Delayed 15+ min', format='percent', min_value=0.0, max_value=0.5),
            'avg_delay': st.column_config.NumberColumn(
                'Avg delay when late', format='%.0f min'),
            'cancel_rate': st.column_config.NumberColumn(
                'Cancelled', format='percent'),
            'top_cause': st.column_config.TextColumn('Most common cause'),
        })

    st.markdown(
        '<p class="legend-note">Monthly totals, so this says nothing about day of '
        'week or time of day. Arrivals only, by airport rather than by route. '
        'Airline–airport pairs below the flight floor are hidden, because a handful '
        'of flights produces an unstable rate.</p>',
        unsafe_allow_html=True)

with tab3:
#Visualizations or other information relating to the DataFrame as a whole exist here

    left, right = st.columns([2, 3])

    with left:
        airport_weather = airport_locations.loc[
            airport_locations['local_code'] == airport
            ].reset_index()
        
        try:
            current_weather = load_current_weather(airport_weather, MODE)
        except KeyError:
            current_weather = False
        if current_weather:
            weather_label = f'Weather for {labels[airport]}'
            temperature = f'{current_weather['temperature']}°F'
            weather_code = f'{current_weather['weather_code']}'
            weather_icon = f'{current_weather['weather_icon']}'
        else:
            weather_label = f'No weather data available for {labels[airport]}'
            temperature = weather_code = '--'
            weather_icon = ''

        st.markdown(
            f'<div class="kpi">'
            f'<div class="kpi-label">{weather_label}</div>'
            f'<div class="kpi-value">{temperature}</div>'
            f'<div class="kpi-sub">{weather_code}</div>'
            f'<div class="kpi-icon">{weather_icon}</div>'
            f'</div>',
            unsafe_allow_html=True,
        )
        st.page_link('https://open-meteo.com/',
                    label='Weather Data by Open-Meteo.com')
        

        st.markdown(
            '<div class="section">Weather-related delays by month and year</div>',
            unsafe_allow_html=True
        )
        st.plotly_chart(month_delay_heatmap(),
                                width='stretch', config={'displayModeBar': False})
        
# ---- Interactive airport delay map ----------------------------------------
    with right:
        st.markdown(
            '<div class="section">Explore flight delays across U.S. airports</div>',
            unsafe_allow_html=True
        )

        st.caption(
            "Explore historical flight-delay rates across U.S. airports. "
            "Larger circles represent more flights, while colors indicate delay rates."
        )

        fig_map = airport_delay_map(df, airport_locations)

        st.plotly_chart(
            fig_map,
            width="stretch",
            config={"displayModeBar": False}
        )

        st.markdown('<div class="section">Weather for this airport</div>',
                            unsafe_allow_html=True)

with tab4:
    st.markdown("""
    ## Dataset & Methodology

    This dashboard uses historical airline delay and cancellation data
    from the Bureau of Transportation Statistics (BTS). The data is
    cleaned and aggregated by airport, airline, and month before being
    used in the application.

    ### Understanding the Dashboard

    KPI cards provide a quick overview of airline performance,
    including the best and worst delay rates, overall delayed flights,
    and total arrivals compared.

    ### How Recommendations Work

    Airlines are ranked using delay rate, average delay, or cancellation
    rate. Lower values indicate better performance.

    ### Important Notes

    Rankings reflect historical airline performance and should not
    be considered a guarantee of future flight reliability.
    """)
# ---- Flight Delay Prediction Faezeh --------------------------------------------

st.subheader("Flight Delay Prediction")

st.caption(
    "Estimate the percentage of flights arriving at least "
    "15 minutes late, based on historical flight patterns."
)

# Use airport and airline codes from the dataset
airport_options = sorted(df["airport"].dropna().unique())

prediction_airport = st.selectbox(
    "Select airport",
    airport_options,
    key="prediction_airport"
)

available_airlines = (
    df.loc[df["airport"] == prediction_airport,
           ["carrier", "carrier_label"]]
    .drop_duplicates()
    .sort_values("carrier_label")
)

airline_labels = dict(zip(
    available_airlines["carrier"],
    available_airlines["carrier_label"]
))

prediction_airline = st.selectbox(
    "Select airline",
    list(airline_labels),
    format_func=lambda code: airline_labels[code],
    key="prediction_airline"
)

prediction_month = st.selectbox(
    "Select month",
    list(range(1, 13)),
    format_func=lambda m: MONTHS[m - 1],
    key="prediction_month"
)

prediction_year = st.number_input(
    "Prediction year",
    min_value=2021,
    max_value=2027,
    value=2026,
    step=1
)

selected_flights = df.loc[
    (df["airport"] == prediction_airport)
    & (df["carrier"] == prediction_airline)
    & (df["month"] == prediction_month)
    & (df["year"] == int(prediction_year)),
    "flights"
]

if selected_flights.empty:
    st.warning(
        "No flight-count data is available for this exact selection. "
        "The estimate is not supported by 50 or more observed flights "
        "for this airport, carrier, month, and year."
    )
else:
    flight_count = selected_flights.sum()
    if flight_count < 50:
        st.warning(
            f"Only {flight_count:,.0f} flights were recorded for this "
            "airport, carrier, month, and year. Training observations "
            "with fewer than 50 flights were excluded, so this estimate "
            "has limited direct support for the selected combination."
        )

if st.button("Predict delay rate"):

    # Retrieve the previous year's delay rate
    lag_rate = get_lag_delay_rate(
        prediction_airport,
        prediction_airline,
        prediction_month,
        int(prediction_year)
    )

    if lag_rate is None:

        st.warning(
            "Prediction is unavailable because the "
            "previous year's delay data is missing "
            "for this selection."
        )

    else:

        # Linear regression prediction
        linear_prediction = predict_delay_rate(
            airport=prediction_airport,
            carrier=prediction_airline,
            month=prediction_month,
            year=int(prediction_year),
            model_type="linear"
        )

        # Random Forest prediction
        rf_prediction = predict_delay_rate(
            airport=prediction_airport,
            carrier=prediction_airline,
            month=prediction_month,
            year=int(prediction_year),
            model_type="random_forest"
        )

        # Display previous-year delay rate
        st.caption(
            f"Previous-year actual delay rate: {lag_rate:.1%}"
        )

        # Display both predictions side by side
        pred_col1, pred_col2 = st.columns(2)

        with pred_col1:
            st.metric(
                "Weighted Linear Regression",
                f"{linear_prediction:.1%}"
            )

        with pred_col2:
            st.metric(
                "Random Forest",
                f"{rf_prediction:.1%}"
            )

        # Compare predictions
        difference = abs(
            linear_prediction - rf_prediction
        ) * 100

        st.caption(
            f"Difference between model predictions: "
            f"{difference:.2f} percentage points."
        )

        st.info(
            "Both models estimate monthly flight-delay rates "
            "using historical data, including the previous "
            "year's delay rate. These estimates are not "
            "predictions for individual flights. Estimates "
            "for historical periods may be fitted values, "
            "and future estimates have limited validation."
        )


# ---- Model performance comparison ----

st.subheader("Model Performance Comparison")

st.caption(
    "Both models were trained on historical data through 2024 "
    "and evaluated on 15,413 observations from 2025. "
    "All errors are measured in percentage points. "
    "Lower values indicate better predictive performance."
)

model_comparison = pd.DataFrame({
    "Evaluation Metric": [
        "MAE",
        "RMSE",
        "Flight-weighted MAE"
    ],
    "Weighted Linear Regression": [
        6.39,
        8.43,
        5.13
    ],
    "Random Forest": [
        6.62,
        8.64,
        5.73
    ]
})

st.dataframe(
    model_comparison,
    hide_index=True,
    width="stretch"
)

st.caption(
    "Weighted linear regression achieved lower prediction "
    "errors than Random Forest across all three evaluation "
    "metrics on the 2025 test dataset. The deployed models "
    "were subsequently retrained using all available "
    "historical data."
)
