import time
from concurrent.futures import ThreadPoolExecutor

import altair as alt
import pandas as pd
import streamlit as st

from boot import BOOT_HTML
from copilot import ask, llm_available
from scrape import COLUMNS, COUNTRY_STATES, STATE_COUNTRY, dedupe, fetch_items

st.set_page_config(page_title="Bio-OSINT Monitor by coreLNC", layout="wide")
st.markdown(
    "<h1 style='font-style: italic; font-size: calc(2.5rem - 5px);'>"
    "Bio-OSINT Monitor by coreLNC</h1>",
    unsafe_allow_html=True,
)
st.caption("Open-source feeds filtered for pathogens, locations and case counts.")


@st.cache_resource
def get_pool():
    return ThreadPoolExecutor(max_workers=2)


def _cancel():
    st.session_state.cancelled = True


def ask_cancellable(q, data, history):
    future = get_pool().submit(ask, q, data, history)
    status = st.empty()
    st.button("Cancel", on_click=_cancel, key="cancel_btn")
    start = time.time()
    while not future.done():
        status.markdown(f"Thinking... {int(time.time() - start)}s")
        time.sleep(0.3)
    status.empty()
    return future.result()


def split(s):
    return [x for x in str(s).split("; ") if x]


def explode(d, col):
    rows = [(pl, p, day)
            for loc, pa, day in zip(d[col], d["pathogen"], d["day"])
            for pl in split(loc) for p in split(pa)]
    return pd.DataFrame(rows, columns=["place", "pathogen", "day"])


chat_box = st.container(border=True)


@st.cache_data(ttl=3600, show_spinner=False)
def load():
    return fetch_items()


if st.sidebar.button("Refresh feeds"):
    st.cache_data.clear()

boot = st.empty()
boot.markdown(BOOT_HTML, unsafe_allow_html=True)
df = load()
boot.empty()

if df.empty:
    st.warning("No matching events. Check feeds.txt.")
    st.stop()

if st.sidebar.checkbox("Remove duplicates", value=True):
    df = dedupe(df)

df = df.copy()
df["_dt"] = pd.to_datetime(df["date"], errors="coerce", utc=True)
df["day"] = df["_dt"].dt.date

# ---- sidebar filters ----
days = df["day"].dropna()
if not days.empty:
    lo, hi = days.min(), days.max()
    picked = st.sidebar.date_input("Date range", value=(lo, hi),
                                   min_value=lo, max_value=hi)
    if isinstance(picked, (tuple, list)):
        if len(picked) == 2:
            start, end = picked
        elif len(picked) == 1:
            start = end = picked[0]
        else:
            start, end = lo, hi
    else:
        start = end = picked
    if (start, end) != (lo, hi):
        s_ts = pd.Timestamp(start, tz="UTC")
        e_ts = pd.Timestamp(end, tz="UTC") + pd.Timedelta(days=1)
        df = df[(df["_dt"] >= s_ts) & (df["_dt"] < e_ts)]

pathogens = sorted({p for s in df.pathogen for p in split(s)})
sel_p = st.sidebar.multiselect("Pathogen", pathogens)

countries = sorted({c for s in df.country for c in split(s)})
sel_c = st.sidebar.multiselect("Country", countries)

with_events = {s for x in df.state for s in split(x)}
state_opts = sorted({s for c in sel_c for s in COUNTRY_STATES.get(c, [])})
sel_s = []
if sel_c:
    if state_opts:
        sel_s = st.sidebar.multiselect("State / region", state_opts)
        n = len(set(state_opts) & with_events)
        st.sidebar.caption(f"{n} of {len(state_opts)} have events in the current data.")
    else:
        st.sidebar.caption("No state list for these countries yet.")

compare = st.sidebar.radio("Compare", ["Off", "Countries", "States"])

if sel_p:
    df = df[df.pathogen.apply(lambda s: any(p in split(s) for p in sel_p))]
if sel_s:
    df = df[df.state.apply(lambda s: any(x in split(s) for x in sel_s))]
elif sel_c:
    df = df[df.country.apply(lambda s: any(c in split(s) for c in sel_c))]

# ---- copilot ----
with chat_box:
    st.subheader("Copilot")
    st.caption("Powered by Gemini. Answers only from the events below, "
               "so the sidebar filters apply.")
    if "chat" not in st.session_state:
        st.session_state.chat = []
    for m in st.session_state.chat:
        with st.chat_message(m["role"]):
            st.markdown(m["content"])
    if st.session_state.get("cancelled"):
        st.info("Request cancelled.")
        st.session_state.cancelled = False
    if llm_available():
        question = st.chat_input("Ask about the outbreak events...")
        if question:
            history = list(st.session_state.chat)
            with st.chat_message("user"):
                st.markdown(question)
            answer = ask_cancellable(question, df[COLUMNS], history)
            with st.chat_message("assistant"):
                st.markdown(answer)
            st.session_state.chat += [
                {"role": "user", "content": question},
                {"role": "assistant", "content": answer}]
    else:
        st.info("Set GEMINI_API_KEY to turn on the copilot (free key from "
                "aistudio.google.com).")

if df.empty:
    st.info("No events match the filters.")
    st.stop()

# ---- compare ----
if compare != "Off":
    col = "country" if compare == "Countries" else "state"
    x = explode(df, col)
    allowed = sel_c if compare == "Countries" else (sel_s or state_opts)
    if allowed:
        x = x[x.place.isin(allowed)]
    st.subheader(f"Compare {compare.lower()}")
    if x.place.nunique() < 1:
        st.info("Nothing to compare with the current filters.")
    else:
        st.caption("Events per pathogen for each place. "
                   "A place counts once per event that names it.")
        counts = x.groupby(["place", "pathogen"]).size().reset_index(name="events")
        chart = alt.Chart(counts).mark_bar().encode(
            x="pathogen:N", xOffset="place:N", y="events:Q", color="place:N",
            tooltip=["place", "pathogen", "events"])
        st.altair_chart(chart, width="stretch")
        t = (x.dropna(subset=["day"]).groupby(["day", "place"]).size()
             .unstack(fill_value=0))
        if not t.empty:
            st.line_chart(t)

# ---- overview ----
c1, c2 = st.columns(2)
c1.metric("Events", len(df))
c2.metric("Pathogens mentioned", len({p for s in df.pathogen for p in split(s)}))

st.subheader("Mentions by pathogen")
st.bar_chart(pd.Series([p for s in df.pathogen for p in split(s)]).value_counts())

st.subheader("Events over time")
by_day = df.dropna(subset=["day"]).groupby("day").size()
if not by_day.empty:
    st.line_chart(by_day)

state_level = bool(sel_c) and any(COUNTRY_STATES.get(c) for c in sel_c)
loc_col = "state" if state_level else "country"
loc_name = "state" if state_level else "country"
keep = set(sel_s or state_opts)


def places(s):
    out = split(s)
    return [p for p in out if p in keep] if state_level else out


loc_counts = pd.Series([l for s in df[loc_col] for l in places(s)],
                       dtype=object).value_counts()
st.subheader(f"Mentions by {loc_name}")
if not loc_counts.empty:
    st.bar_chart(loc_counts)

pairs = [(p, l) for ps, ls in zip(df.pathogen, df[loc_col])
         for p in split(ps) for l in places(ls)]
st.subheader(f"Pathogen by {loc_name}")
if pairs:
    pdf = (pd.DataFrame(pairs, columns=["pathogen", "location"])
           .value_counts().reset_index(name="mentions"))
    chart = alt.Chart(pdf).mark_rect().encode(
        x="location:N", y="pathogen:N", color="mentions:Q",
        tooltip=["pathogen", "location", "mentions"])
    st.altair_chart(chart, width="stretch")

st.subheader("Events")
st.dataframe(df[["date", "pathogen", "country", "state", "counts", "title", "link"]],
             width="stretch",
             column_config={"link": st.column_config.LinkColumn("link")})
