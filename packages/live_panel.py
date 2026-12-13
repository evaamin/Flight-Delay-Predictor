"""The live-traffic panel: controls, tiles and the map, as one Streamlit block.

Split from live_flights.py so that module stays importable without Streamlit,
and split from app.py so the panel is three lines there instead of eighty.
render() is the whole public surface; app.py and live_map_demo.py both call it.
"""
import logging
import threading
import time

import requests
import streamlit as st

from packages import delay_now, live_flights, theme

logger = logging.getLogger(__name__)

# A full read of the fifty states is a few dozen requests paced at one a
# second per network, 30-60 seconds, and it runs in the background (_feed), so
# a refresh never blocks the map -- but more often than every couple of
# minutes the background read would never be idle. Off is the default: the
# map keeps its positions until someone presses Refresh.
REFRESH = {'Off': None, '2 minutes': 120, '5 minutes': 300}

# Most of the sky is not an airline this app ranks, and at national zoom those
# 4,000-odd cargo, business and GA aircraft are most of what makes the map
# unreadable. Off by default; the checkbox puts them back.
SHOW_OTHER_DEFAULT = False

# The palette holds eight distinct hues and the app knows twenty airlines, so
# showing them all would repeat colours and crowd the map. These six are the
# default because they are the largest mainlines and the set never shifts
# under you; the picker reaches the rest.
DEFAULT_AIRLINES = ['American Airlines', 'Delta Air Lines', 'United Airlines',
                    'Southwest Airlines', 'Alaska Airlines', 'JetBlue Airways']



@st.cache_resource(show_spinner=False)
def _feed():
    """The latest live positions, one copy per server, shared by every viewer.

    A full read takes up to a minute, so nobody should wait for one except the
    very first viewer (or someone who asks with the Refresh button). Everyone
    else is shown the copy in here straight away, and a stale copy is replaced
    by a read in a background thread (_start_read) while the old one stays on
    screen. Only one read runs at a time, however many viewers there are.
    """
    return {'df': None, 'at': 0.0, 'error': None, 'busy': False,
            'lock': threading.Lock()}


def _read_into(feed):
    try:
        df = live_flights.fetch_live_flights()
        with feed['lock']:
            feed['df'], feed['at'], feed['error'] = df, time.time(), None
    except Exception as err:          # kept for the panel to report
        logger.exception('Live read failed')
        with feed['lock']:
            feed['error'] = err
    finally:
        with feed['lock']:
            feed['busy'] = False


def _start_read(feed):
    """Start a background read unless one is already running."""
    with feed['lock']:
        if feed['busy']:
            return
        feed['busy'] = True
    threading.Thread(target=_read_into, args=(feed,), name='live-read',
                     daemon=True).start()


def _positions(max_age=None, force=False):
    """(frame, read time, refreshing?, last error) for the panel.

    Blocks only when there is nothing to show yet or `force` asks for a fresh
    read; otherwise returns the shared copy at once, starting a background
    read first if it is older than `max_age` seconds. Raises the read's error
    when there is still nothing to show afterwards.
    """
    feed = _feed()
    if force or feed['df'] is None:
        _start_read(feed)
        with st.spinner('Reading live positions — a fresh read takes up to a '
                        'minute. After this the map shows instantly.'):
            deadline = time.time() + 180
            while feed['busy'] and time.time() < deadline:
                time.sleep(0.5)
        if feed['df'] is None:
            raise feed['error'] or requests.Timeout('the live read did not finish')
    elif max_age and time.time() - feed['at'] > max_age:
        _start_read(feed)
    return feed['df'], feed['at'], feed['busy'], feed['error']


def _ago(at):
    mins = int((time.time() - at) // 60)
    return 'just now' if mins < 1 else f'{mins} min ago'


def _credits(df):
    """Linked names of the networks this read came from. adsb.fi's terms ask
    for exactly this: a citation with a link to its home page."""
    names = sorted(df['source'].dropna().unique()) if 'source' in df else []
    links = [f'<a href="{live_flights.SOURCE_HOMES.get(n, "#")}">{n}</a>'
             for n in names]
    if not links:
        return 'community ADS-B receivers'
    return ' and '.join(links) + ' volunteer receivers'


def _tile(label, value, sub=''):
    st.markdown(
        f'<div class="kpi"><div class="kpi-label">{label}</div>'
        f'<div class="kpi-value">{value}</div>'
        f'<div class="kpi-sub">{sub}</div></div>',
        unsafe_allow_html=True)


def render(mode=None, key='live'):
    """Draw the panel. `key` keeps widget ids distinct if it is ever shown twice."""
    mode = mode or theme.current_mode()

    st.markdown(
        '<div class="legend-note">Every aircraft ADS-B receivers can see over '
        'the lower 48 right now, each turned to its heading. The delay figures '
        'elsewhere in this app are five years of history; this is live.</div>',
        unsafe_allow_html=True)
    st.write('')

    airlines = st.multiselect(
        'Airlines', options=live_flights.CARRIER_ORDER, default=DEFAULT_AIRLINES,
        key=f'{key}_airlines',
        help='The same twenty airlines the delay ranking covers. Past eight '
             'at once the palette starts reusing hues.')

    c0, c1, c2, c3 = st.columns([1.4, 1.4, 1.4, 2.6])
    with c0:
        region = st.selectbox(
            'Region', list(live_flights.REGIONS) + [live_flights.ALL_REGIONS],
            key=f'{key}_region',
            help='All fifty states are in the feed. They get their own frames '
                 'because one view holding Alaska, Hawaii and Florida leaves '
                 'the lower 48 too small to read.')
    with c1:
        every = st.selectbox('Auto-refresh', list(REFRESH), index=0,
                             help='Off keeps the positions until you press '
                                  'Refresh. On a timer, new positions are '
                                  'read in the background and appear at the '
                                  'next tick; the map never waits for them.',
                             key=f'{key}_every')
    with c2:
        # Off by default: at a few minutes the line is short enough to read as
        # a spike off the tail rather than a path. It earns its place only
        # when it is long enough to show a flow, so the useful settings are
        # the big ones.
        trail = st.select_slider('Trail', options=[0, 8, 15, 30, 60], value=0,
                                 format_func=lambda m: 'none' if not m else f'{m} min',
                                 key=f'{key}_trail')
    with c3:
        st.write('')
        show_other = st.checkbox(
            'Include cargo, private and GA traffic', value=SHOW_OTHER_DEFAULT,
            key=f'{key}_other',
            help='Roughly two thirds of what is flying. Revealing, but it '
                 'crowds the airlines this app ranks.')
        # Airport pins. Part of the removable delay strip -- drop this with
        # the delay_now lines below.
        show_regional = st.checkbox(
            'Include regional airports', value=False, key=f'{key}_regional',
            help='Major airports are the 29 the FAA calls large hubs, which '
                 'take 1% or more of national arrivals each. The other ~350 '
                 'are a tenth of the traffic and most of the clutter.')

    interval = REFRESH[every]

    @st.fragment(run_every=interval)
    def panel():
        # A fragment reruns only itself, so the controls above do not flicker
        # every interval and the rest of the app is not recomputed.
        force = st.button('Refresh positions', key=f'{key}_refresh',
                          help='Read new positions now. Takes up to a minute; '
                               'everyone viewing the app gets the new read.')
        read_at, refreshing, stale_error = 0.0, False, None
        try:
            df, read_at, refreshing, stale_error = _positions(interval, force)
        except requests.HTTPError as err:
            code = err.response.status_code if err.response is not None else None
            logger.exception('Live feed failed with HTTP %s', code)
            if code == 429:
                st.error('The live-traffic feeds are rate-limiting this server '
                         '(HTTP 429). The map will try again at the next '
                         'refresh.')
            else:
                st.error(f'The live-traffic feeds returned HTTP {code}.')
            df = None
        except (requests.ConnectTimeout, requests.ConnectionError):
            logger.exception('Live feed failed: no connection')
            # No answer at all, as opposed to a refusal: either the networks
            # are down or they are declining this host's address range.
            st.warning(
                'Could not open a connection to the live-traffic feeds, so the '
                'map has nothing to draw. Everything else on this page still '
                'works — it is the only view that needs a live feed.')
            df = None
        except requests.RequestException as err:
            logger.exception('Live feed failed')
            st.error(f'Could not read the live-traffic feeds '
                     f'({type(err).__name__}). This panel is the one part of '
                     'the app that needs a live connection.')
            df = None

        if df is None:
            # The FAA strip has its own feed, so it still shows without live
            # positions -- only its "on approach" counts need them.
            st.write('')
            delay_now.render(None, mode)
            return

        if stale_error is not None:
            # A refresh failed but an older read is still here: show it, and
            # say how old it is rather than hiding the failure.
            st.caption(f'The last refresh failed ({type(stale_error).__name__}); '
                       f'showing positions read {_ago(read_at)}.')

        if df.empty:
            st.warning('The live feeds answered but reported no aircraft.')
            return

        if region != live_flights.ALL_REGIONS:
            df = df[df['region'] == region]
            if df.empty:
                st.info(f'Nothing is in the air over {region} right now.')
                return

        keep = set(airlines) | ({live_flights.OTHER} if show_other else set())
        view = df[~df['on_ground'].fillna(False)]
        view = view[view['carrier_label'].isin(keep)]

        # Map first, then its footnote, then the tiles. The tiles summarise the
        # whole region rather than the filtered selection, so they stand on
        # their own below -- and an empty selection still gets them, which is
        # why this branches rather than returning early.
        st.write('')
        if view.empty:
            st.info('Nothing selected is in the air. Pick an airline, or '
                    'switch on the other traffic.')
        else:
            st.pydeck_chart(
                live_flights.flight_deck(view, mode, trail_minutes=trail,
                                         show_trails=bool(trail), region=region,
                                         alerts=delay_now.map_alerts(df),
                                         airports=delay_now.airport_marks(show_regional)),
                height=620,
            )
            trail_note = (
                f'Trails project {trail} minutes back from each heading and '
                'speed — direction of travel, not a filed route. '
                if trail else '')
            st.markdown(
                f'<div class="legend-note">{len(view):,} aircraft drawn · read '
                f'{_ago(read_at)}'
                f'{" (new positions loading in the background)" if refreshing else ""} · '
                f'{"refreshing every " + every.lower() if interval else "auto-refresh off"}'
                f' · {trail_note}Positions from {_credits(df)}.</div>',
                unsafe_allow_html=True)

        # --- FAA delay strip (removable: delete these two lines, the
        # delay_now.render(None, ...) call above, and packages/delay_now.py +
        # packages/faa_status.py) -------------------------------------------
        st.write('')
        delay_now.render(df, mode)

        st.write('')
        stats = live_flights.summarize_traffic(df)
        cols = st.columns(4)
        with cols[0]:
            _tile('In the air now', f"{stats['airborne']:,}",
                  f"{stats['on_ground']:,} more on the ground")
        with cols[1]:
            _tile('Ranked airlines flying', f"{stats['carrier_flights']:,}",
                  f"across {stats['tracked_carriers']} of the 20 this app tracks")
        with cols[2]:
            _tile('Median altitude', f"{stats['median_altitude']:,.0f} ft",
                  f"median speed {stats['median_speed']:,.0f} mph")
        with cols[3]:
            _tile('Climbing / descending',
                  f"{stats['climbing']:,} / {stats['descending']:,}",
                  'a rough read on how many are near an airport')

    panel()
