"""Live delay programs from the FAA's National Airspace System status feed.

The second live source in the project, and the one that actually knows about
delays. The ADS-B feed says where aircraft are; this says which airports the FAA is
currently metering, and why. Together with the historical BTS table that gives
three readings of the same airport: what it does on an average day, what the
FAA is doing about it right now, and who is in the air near it.

The feed is public, needs no key and is not rate limited in any way we would
notice, but it is XML rather than JSON and its shape is defined by a DTD from
2013 (http://www.fly.faa.gov/AirportStatus.dtd). Parsed defensively here: the
quiet-day payload exercises almost none of it, so a tag that only appears
during a storm must not be the thing that breaks the page.

Kept free of Streamlit like live_flights.py -- the page decides what to cache.
"""
import re
import xml.etree.ElementTree as ET

import pandas as pd
import requests

API = 'https://nasstatus.faa.gov/api/airport-status-information'

# Worst first. The panel sorts on this, so a ground stop is never buried under
# a routine fifteen-minute departure delay.
SEVERITY = {'Ground stop': 0, 'Ground delay': 1, 'Departure delay': 2,
            'Arrival delay': 3, 'Closure': 4}

# The FAA prefixes a reason with its category. Spelling them out keeps the
# panel readable and lets weather delays be told apart from volume ones --
# which is the distinction the app's own weather charts care about.
CAUSES = {
    'WX': 'Weather', 'VOL': 'Volume', 'EQ': 'Equipment', 'RWY': 'Runway',
    'RWY-WX': 'Runway weather', 'STAFF': 'Staffing', 'OTHER': 'Other',
}

COLUMNS = ['airport', 'kind', 'detail', 'cause', 'reason', 'trend', 'severity']


def fetch_faa_status(timeout=20):
    """Every delay programme the FAA is currently running, one row each.

    Columns: airport (IATA), kind (Ground stop / Ground delay / Departure
    delay / Arrival delay / Closure), detail (the human-readable duration),
    cause (Weather, Volume, ...), reason (the FAA's own string), trend, and
    severity for sorting. An empty frame means a quiet day, not a failure --
    most days have nothing running, which is why the panel says so explicitly.
    """
    res = requests.get(API, timeout=timeout)
    res.raise_for_status()
    return parse_faa_status(res.content)


def parse_faa_status(payload):
    """Split out from the fetch so the parser can be exercised on a saved
    storm-day payload without waiting for weather."""
    root = ET.fromstring(payload)
    rows = []

    for block in root.findall('Delay_type'):
        # A ground stop holds departures to one airport on the ground
        # elsewhere: the most disruptive thing in the feed.
        for p in block.iter('Program'):
            rows.append(_row(p, 'Ground stop',
                             _until(p.findtext('End_Time'))))

        for g in block.iter('Ground_Delay'):
            avg = (g.findtext('Avg') or '').strip()
            rows.append(_row(g, 'Ground delay',
                             f'average {avg}' if avg else 'in effect'))

        # One Delay element can carry both an arrival and a departure child,
        # so this walks them rather than taking the first.
        for d in block.iter('Delay'):
            for ad in d.findall('Arrival_Departure'):
                kind = f"{(ad.get('Type') or 'Departure').title()} delay"
                rows.append(_row(d, kind, _span(ad),
                                 trend=(ad.findtext('Trend') or '').strip()))

        for a in block.iter('Airport'):
            rows.append(_row(a, 'Closure',
                             _until(a.findtext('Reopen'), word='reopens')))

    df = pd.DataFrame(rows, columns=COLUMNS)
    if df.empty:
        return df

    # The feed repeats an airport across blocks, and lists some closures
    # twice; keep the worst row per airport-and-kind.
    df = (df.sort_values('severity')
            .drop_duplicates(subset=['airport', 'kind'], keep='first')
            .sort_values(['severity', 'airport'])
            .reset_index(drop=True))
    return df


def _row(node, kind, detail, trend=''):
    reason = (node.findtext('Reason') or '').strip()
    return {
        'airport': (node.findtext('ARPT') or '').strip().upper(),
        'kind': kind,
        'detail': detail,
        'cause': _cause(reason),
        'reason': _plain_reason(reason),
        'trend': trend,
        'severity': SEVERITY.get(kind, 9),
    }


def _cause(reason):
    """'WX:Low Ceilings' -> 'Weather'."""
    head = reason.split(':', 1)[0].strip().upper() if ':' in reason else ''
    return CAUSES.get(head, 'Other' if reason else '')


def _plain_reason(reason):
    """The reason without its category prefix, tidied for display.

    Closure reasons arrive as raw NOTAM text ('!SNA 12/024 SNA AD AP CLSD
    DLY 0730-1415 2612080730-2612121415'), which is unreadable in a table, so
    those collapse to a short label instead.
    """
    if reason.startswith('!'):
        return 'Runway or field closure (NOTAM)'
    body = reason.split(':', 1)[1] if ':' in reason else reason
    return re.sub(r'\s+', ' ', body).strip() or '—'


def _until(text, word='until'):
    text = re.sub(r'\s+', ' ', (text or '').strip()).rstrip('.')
    return f'{word} {text}' if text else 'in effect'


def _span(ad):
    lo = (ad.findtext('Min') or '').strip()
    hi = (ad.findtext('Max') or '').strip()
    if lo and hi:
        # '16 minutes'/'30 minutes' -> '16-30 min'
        nums = [re.sub(r'[^0-9]', '', v) for v in (lo, hi)]
        if all(nums):
            return f'{nums[0]}–{nums[1]} min'
        return f'{lo} – {hi}'
    return lo or hi or 'in effect'


def with_coordinates(status, airports):
    """Add latitude/longitude so the delayed airports can go on the map.

    `airports` is the airport_coordinates frame the rest of the app uses.
    Rows the lookup cannot place are kept, not dropped -- a ground stop still
    belongs in the table even if its field is missing from the CSV.
    """
    if status.empty:
        return status.assign(latitude=[], longitude=[])

    located = (airports.dropna(subset=['iata_code', 'latitude_deg',
                                       'longitude_deg'])
               .drop_duplicates('iata_code').set_index('iata_code'))
    return status.assign(
        latitude=status['airport'].map(located['latitude_deg']),
        longitude=status['airport'].map(located['longitude_deg']),
    )
