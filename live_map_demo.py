"""The live-traffic panel on its own, without the rest of the app around it.

Handy for working on the map alone; the real home of this is the Live Map tab
in app.py. Both call packages/live_panel.render(), so there is one copy of the
panel and this file cannot drift from it.

Run with:  streamlit run live_map_demo.py

Positions come from the adsb.fi and adsb.lol community networks: a full read
is a few dozen requests and takes up to a minute, and it is cached for the
refresh window, so an idle tab costs nothing. LIVE_SOURCE=opensky reads OpenSky
instead, which works from a laptop but not from Streamlit Community Cloud.
"""
import streamlit as st
from dotenv import load_dotenv

load_dotenv()          # same .env as app.py; see .env.example

from packages import live_panel, theme

st.set_page_config(page_title='Live US Air Traffic', layout='wide',
                   page_icon='🛫')

MODE = theme.current_mode()
st.markdown(theme.css(MODE), unsafe_allow_html=True)

st.markdown('# Live US Air Traffic')
live_panel.render(MODE)
