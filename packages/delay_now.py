"""The "delays right now" strip under the live map.

Three readings of the same airport, side by side, which is the point of the
whole thing: what the FAA is doing about it this minute, how many aircraft are
on approach to it this minute, and how often it runs late across five years of
BTS history. One of those is a forecast input, one is a live fact, and the
third is the base rate they should be read against.

Self-contained on purpose. app.py knows nothing about this; live_panel calls
render() in one line, so pulling the feature is deleting two files and that
line. It loads its own copies of the history and the coordinates through
Streamlit's cache, which is cheap -- the app has already paid for both.
"""
import logging
import math

import pandas as pd
import requests
import streamlit as st

from packages import faa_status, live_flights

DATA = 'delays_by_airport_month.parquet'
COORDS = 'airport_coordinates.csv'

logger = logging.getLogger(__name__)

# What counts as "on approach": close in, low, and coming down. Generous
# enough to catch an aircraft still on the arc, tight enough to exclude
# someone cruising over the top of the field.
APPROACH_RADIUS_MI = 60
APPROACH_CEILING_FT = 12000

# Closures in this feed are mostly runway NOTAMs running for months, so they
# are summarised in a footnote rather than competing with live programmes.
LIVE_KINDS = ['Ground stop', 'Ground delay', 'Departure delay', 'Arrival delay']


@st.cache_data(ttl=120, show_spinner=False)
def _status(bucket):
    """FAA programmes, re-read every couple of minutes.

    `bucket` is a coarsened clock, the same trick live_panel uses: it changes
    only when the window rolls over, and that is what expires the entry.
    """
    return faa_status.fetch_faa_status()


@st.cache_data(show_spinner=False)
def _coords():
    return pd.read_csv(COORDS, engine='python')


@st.cache_data(show_spinner=False)
def _history():
    """Delay rate per airport across the whole BTS table -- the base rate a
    live programme should be read against."""
    df = pd.read_parquet(DATA, columns=['airport', 'flights', 'del15'])
    by_airport = df.groupby('airport')[['flights', 'del15']].sum()
    return (by_airport['del15'] / by_airport['flights']).rename('rate')


def approaching(live, lat, lon):
    """Aircraft within the approach box of one field, from the live feed.

    Flat-earth distance: over sixty miles at US latitudes the error is far
    smaller than the altitude filter's own fuzziness, and it keeps this to one
    vectorised pass over several thousand rows.
    """
    if live.empty or pd.isna(lat) or pd.isna(lon):
        return live.iloc[0:0]
    dx = (live['longitude'] - lon) * 69.172 * math.cos(math.radians(lat))
    dy = (live['latitude'] - lat) * 69.0
    return live[(dx ** 2 + dy ** 2 < APPROACH_RADIUS_MI ** 2)
                & (live['altitude_ft'] < APPROACH_CEILING_FT)
                & (live['vertical'] == 'Descending')]


def build(live):
    """The table behind the strip: one row per active FAA programme.

    Returns (rows, closures, located) -- the live programmes with their
    inbound counts and history attached, the count of long-running closures
    set aside, and every placed row for the map.
    """
    status = _status(int(pd.Timestamp.utcnow().timestamp()) // 120)
    if status.empty:
        return status, 0, status

    located = faa_status.with_coordinates(status, _coords())
    closures = int((located['kind'] == 'Closure').sum())
    rows = located[located['kind'].isin(LIVE_KINDS)].copy()
    if rows.empty:
        return rows, closures, located

    if live is None:
        # No live positions (feed unreachable): inbound is unknown, not 0.
        rows['inbound'] = pd.Series(pd.NA, index=rows.index, dtype='Int64')
    else:
        airborne = live[~live['on_ground'].fillna(False)]
        rows['inbound'] = [len(approaching(airborne, r.latitude, r.longitude))
                           for r in rows.itertuples()]
    rows['history'] = rows['airport'].map(_history())
    return rows, closures, located


# The FAA calls an airport a large hub when it takes at least 1% of national
# traffic. Applied to arrivals here, that is 29 airports carrying about 62%
# of them -- the household names, and few enough that a pin each stays
# readable at national zoom. Everything below it is the regional tail.
LARGE_HUB_SHARE = 0.01


@st.cache_data(show_spinner=False)
def airport_marks(include_regional=False):
    """Airports to pin, with their historical delay rate.

    Major only by default. `include_regional` adds the other ~350, which is
    most of the country by count and a tenth of it by traffic.

    Nine of the 385 airports in the table have no coordinates in the CSV
    (Puerto Rico, the Virgin Islands, Guam, Saipan) and never appear.
    """
    df = pd.read_parquet(DATA, columns=['airport', 'flights', 'del15'])
    g = df.groupby('airport')[['flights', 'del15']].sum()
    g['rate'] = g['del15'] / g['flights']
    # Share is taken over every airport, so the threshold means the same thing
    # whichever subset is being drawn.
    share = g['flights'] / g['flights'].sum()
    if not include_regional:
        g = g[share >= LARGE_HUB_SHARE]
    g = g.sort_values('flights', ascending=False).reset_index()

    located = (_coords().dropna(subset=['iata_code', 'latitude_deg',
                                        'longitude_deg'])
               .drop_duplicates('iata_code').set_index('iata_code'))
    g['latitude'] = g['airport'].map(located['latitude_deg'])
    g['longitude'] = g['airport'].map(located['longitude_deg'])
    return g.dropna(subset=['latitude', 'longitude'])


def map_alerts(live):
    """Just the placed programmes, for marking on the map.

    Cheap to call next to render(): the feed read behind it is cached, so the
    two share one fetch. Returns None rather than raising, because a map that
    quietly loses its rings beats a map that disappears.
    """
    try:
        rows, _closures, _located = build(live)
        return rows if not rows.empty else None
    except Exception:
        logger.exception('FAA status feed failed (map rings)')
        return None


def render(live, mode='light'):
    """Draw the strip. Safe to call with any live frame, including an empty one.

    Pass live=None when there are no live positions at all (the ADS-B feed
    down or unreachable): the FAA programmes still show, with "on approach" left blank
    rather than reported as zero.
    """
    st.markdown('<div class="section">Delays right now · FAA</div>',
                unsafe_allow_html=True)

    try:
        rows, closures, _ = build(live)
    except requests.RequestException as err:
        logger.exception('FAA status feed fetch failed')
        st.caption(f'Could not reach the FAA status feed ({type(err).__name__}).')
        return
    except Exception as err:                      # a malformed feed, most likely
        logger.exception('FAA status feed could not be parsed')
        st.caption(f'Could not read the FAA status feed ({type(err).__name__}).')
        return

    if rows.empty:
        st.markdown(
            '<div class="legend-note">The FAA reports no ground stops or '
            'delay programmes anywhere in the country right now. That is the '
            'normal state on a clear day — this strip fills up with weather.'
            f'{_closure_note(closures)}</div>', unsafe_allow_html=True)
        return

    worst = rows.iloc[0]
    weather = int((rows['cause'] == 'Weather').sum())
    cols = st.columns(4)
    with cols[0]:
        _tile('Airports affected', f"{rows['airport'].nunique()}",
              f'{len(rows)} programmes running')
    with cols[1]:
        _tile('Most severe', worst['airport'],
              f"{worst['kind'].lower()} · {worst['detail']}")
    with cols[2]:
        _tile('Weather-driven', f'{weather} of {len(rows)}',
              'the delay cause this app charts')
    with cols[3]:
        if rows['inbound'].isna().all():
            _tile('Aircraft inbound', '—', 'no live positions available')
        else:
            _tile('Aircraft inbound', f"{int(rows['inbound'].sum()):,}",
                  'descending into an affected field')

    st.write('')
    table = pd.DataFrame({
        'Airport': rows['airport'],
        'What': rows['kind'],
        'Detail': rows['detail'],
        'Cause': rows['cause'],
        'Reason': rows['reason'],
        'Trend': rows['trend'].replace('', '—'),
        'Inbound now': rows['inbound'],
        'Historical delay rate': rows['history'],
    })
    st.dataframe(
        table, hide_index=True, width='stretch',
        column_config={
            'Historical delay rate': st.column_config.NumberColumn(
                'Historically late', format='percent',
                help='Share of arrivals more than 15 minutes late across the '
                     'whole BTS table, for comparison with today.'),
            'Inbound now': st.column_config.NumberColumn(
                'On approach', help=f'Aircraft within {APPROACH_RADIUS_MI} mi, '
                f'below {APPROACH_CEILING_FT:,} ft and descending. Inferred '
                'from position — the live feed carries no destination.'),
        })

    st.markdown(
        '<div class="legend-note">Programmes from the '
        '<a href="https://nasstatus.faa.gov/">FAA National Airspace System '
        'status</a>, refreshed every two minutes. “On approach” is inferred '
        'from live positions, not from any flight plan.'
        f'{_closure_note(closures)}</div>', unsafe_allow_html=True)


def _closure_note(closures):
    if not closures:
        return ''
    return (f' {closures} airport{"s" if closures != 1 else ""} also carry '
            'longer-running runway or field closures, which are left out '
            'here because they run for weeks rather than hours.')


def _tile(label, value, sub=''):
    st.markdown(
        f'<div class="kpi"><div class="kpi-label">{label}</div>'
        f'<div class="kpi-value">{value}</div>'
        f'<div class="kpi-sub">{sub}</div></div>',
        unsafe_allow_html=True)
