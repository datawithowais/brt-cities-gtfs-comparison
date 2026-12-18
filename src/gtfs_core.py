"""Reading a static GTFS feed and measuring its scheduled service.

Adapted from the single-city TransMilenio analysis (gtfs_brt.py) so that every
feed goes through exactly the same steps. Two changes from that version:
  * routes are selected with a small dictionary of column values, so each city
    can say plainly which routes count as its BRT service;
  * trips defined in frequencies.txt ("a bus every N minutes between A and B")
    are expanded into individual trips, because some feeds publish their BRT
    timetable that way.
"""
from __future__ import annotations

import zipfile
from datetime import date, datetime, timedelta
from pathlib import Path

import numpy as np
import pandas as pd

TIMES = ["trip_id", "arrival_time", "departure_time", "stop_id", "stop_sequence"]
WEEKDAYS = ["monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday"]


# ---------------------------------------------------------------- loading
def read_table(z: zipfile.ZipFile, name: str, **kw) -> pd.DataFrame | None:
    match = [n for n in z.namelist() if n.lower().split("/")[-1] == name]
    if not match:
        return None
    with z.open(match[0]) as fh:
        return pd.read_csv(fh, dtype=str, keep_default_na=False, encoding="utf-8-sig", **kw)


def select_routes(routes: pd.DataFrame, rule: dict[str, list[str]] | None) -> pd.DataFrame:
    """Keep routes whose columns match every listed value set, e.g. {"agency_id": ["1", "6"]}."""
    if not rule:
        return routes
    keep = pd.Series(True, index=routes.index)
    for col, values in rule.items():
        keep &= routes[col].isin(values)
    return routes[keep]


def load(feed: Path, rule: dict | None = None) -> dict[str, pd.DataFrame]:
    """Load the feed, keeping only the selected routes and their trips, shapes and stop times.
    stop_times.txt can be several hundred MB, so it is read in chunks and filtered."""
    with zipfile.ZipFile(feed) as z:
        t = {n: read_table(z, f"{n}.txt") for n in
             ["agency", "routes", "trips", "stops", "calendar", "calendar_dates", "frequencies", "feed_info"]}
        t["routes"] = select_routes(t["routes"], rule)
        t["trips"] = t["trips"][t["trips"]["route_id"].isin(t["routes"]["route_id"])]
        if "shape_id" not in t["trips"]:
            t["trips"] = t["trips"].assign(shape_id="")
        keep_trips = set(t["trips"]["trip_id"])
        if t["frequencies"] is not None:
            t["frequencies"] = t["frequencies"][t["frequencies"]["trip_id"].isin(keep_trips)]
        shapes = read_table(z, "shapes.txt")
        t["shapes"] = shapes[shapes["shape_id"].isin(set(t["trips"]["shape_id"]))] if shapes is not None else None
        name = [n for n in z.namelist() if n.lower().split("/")[-1] == "stop_times.txt"][0]
        parts = []
        with z.open(name) as fh:
            for chunk in pd.read_csv(fh, dtype=str, keep_default_na=False, encoding="utf-8-sig",
                                     chunksize=1_000_000, usecols=lambda c: c in TIMES):
                parts.append(chunk[chunk["trip_id"].isin(keep_trips)])
        t["stop_times"] = pd.concat(parts, ignore_index=True)
        t["published"] = date(*max(i.date_time for i in z.infolist())[:3])
    return {k: v for k, v in t.items() if v is not None}


def to_seconds(s: pd.Series) -> pd.Series:
    """GTFS times can pass 24:00:00; convert HH:MM:SS to seconds after midnight."""
    parts = s.str.strip().str.split(":", expand=True)
    return (pd.to_numeric(parts[0], errors="coerce") * 3600 + pd.to_numeric(parts[1], errors="coerce") * 60
            + pd.to_numeric(parts[2], errors="coerce"))


# ---------------------------------------------------------------- service days
def active_services(t: dict, day: date) -> set[str]:
    ds = day.strftime("%Y%m%d")
    active: set[str] = set()
    cal = t.get("calendar")
    if cal is not None and len(cal):
        m = (cal["start_date"] <= ds) & (cal["end_date"] >= ds) & (cal[WEEKDAYS[day.weekday()]] == "1")
        active |= set(cal.loc[m, "service_id"])
    cd = t.get("calendar_dates")
    if cd is not None and len(cd):
        today = cd[cd["date"] == ds]
        active |= set(today.loc[today["exception_type"] == "1", "service_id"])
        active -= set(today.loc[today["exception_type"] == "2", "service_id"])
    return active


def feed_window(t: dict) -> tuple[date, date]:
    dates = []
    if "calendar" in t and len(t["calendar"]):
        dates += list(t["calendar"]["start_date"]) + list(t["calendar"]["end_date"])
    if "calendar_dates" in t and len(t["calendar_dates"]):
        dates += list(t["calendar_dates"]["date"])
    d = sorted(datetime.strptime(x, "%Y%m%d").date() for x in dates if x)
    return d[0], d[-1]


def search_start(t: dict) -> date:
    """The later of the feed's first service date and its publication date."""
    start, end = feed_window(t)
    pub = t.get("published")
    return pub if pub and start <= pub <= end else start


def trips_on(t: dict, day: date) -> int:
    per_service = t["trips"].groupby("service_id").size()
    return int(per_service.reindex(list(active_services(t, day))).fillna(0).sum())


def typical_days(t: dict, window_days: int = 60) -> dict[str, date]:
    """Pick a typical weekday, Saturday and Sunday in the first `window_days` after the feed
    starts (or was published): for each kind of day, the timetable (counted in scheduled trips)
    that runs on the largest number of dates. Holidays and one-off event days are rarer than the
    regular timetable, so they drop out. Ties go to the busier timetable, then the earliest date."""
    start, end = feed_window(t)
    start = search_start(t)
    counts: dict[str, list[tuple[int, date]]] = {}
    d = start
    while d <= min(end, start + timedelta(days=window_days - 1)):
        kind = "Weekday" if d.weekday() < 5 else ("Saturday" if d.weekday() == 5 else "Sunday")
        n = trips_on(t, d)
        if n:
            counts.setdefault(kind, []).append((n, d))
        d += timedelta(days=1)
    out = {}
    for kind, rows in counts.items():
        freq = pd.Series([n for n, _ in rows]).value_counts()
        n_typ = max(freq[freq == freq.max()].index)
        out[kind] = min(day for n, day in rows if n == n_typ)
    return out


def service_hours(starts: pd.Series) -> int:
    """Hours of the clock (0 to 23) with at least one departure; times after midnight wrap round."""
    return int(((starts.dropna() // 3600) % 24).nunique())


# ---------------------------------------------------------------- geometry
def haversine_km(lat1, lon1, lat2, lon2):
    lat1, lon1, lat2, lon2 = map(np.radians, (lat1, lon1, lat2, lon2))
    a = np.sin((lat2 - lat1) / 2) ** 2 + np.cos(lat1) * np.cos(lat2) * np.sin((lon2 - lon1) / 2) ** 2
    return 6371.0 * 2 * np.arcsin(np.sqrt(a))


def shape_lengths(t: dict) -> pd.Series:
    sh = t.get("shapes")
    if sh is None or not len(sh):
        return pd.Series(dtype=float)
    sh = sh.assign(lat=pd.to_numeric(sh["shape_pt_lat"]), lon=pd.to_numeric(sh["shape_pt_lon"]),
                   seq=pd.to_numeric(sh["shape_pt_sequence"])).sort_values(["shape_id", "seq"])
    prev = sh.groupby("shape_id")[["lat", "lon"]].shift()
    seg = haversine_km(prev["lat"], prev["lon"], sh["lat"], sh["lon"])
    return pd.Series(seg.values, index=sh["shape_id"].values).groupby(level=0).sum()


# ---------------------------------------------------------------- trips of one day
def trip_templates(t: dict) -> pd.DataFrame:
    """One row per trip in trips.txt: first departure, last arrival, stops served, length."""
    st = t["stop_times"].copy()
    st["dep"] = to_seconds(st["departure_time"].where(st["departure_time"] != "", st["arrival_time"]))
    st["arr"] = to_seconds(st["arrival_time"].where(st["arrival_time"] != "", st["departure_time"]))
    st["seq"] = pd.to_numeric(st["stop_sequence"])
    st = st.sort_values(["trip_id", "seq"])
    g = st.groupby("trip_id")
    tt = pd.DataFrame({"start": g["dep"].first(), "end": g["arr"].last(), "n_stops": g.size(),
                       "first_stop": g["stop_id"].first()})
    cols = [c for c in ["route_id", "service_id", "shape_id", "direction_id"] if c in t["trips"]]
    tt = tt.join(t["trips"].set_index("trip_id")[cols], how="inner")
    lengths = shape_lengths(t)
    tt["km"] = tt["shape_id"].map(lengths) if len(lengths) else np.nan
    return tt


def expand_frequencies(tt: pd.DataFrame, freq: pd.DataFrame | None) -> pd.DataFrame:
    """Replace each frequency-based template trip by one trip per scheduled departure."""
    if freq is None or not len(freq):
        return tt.assign(from_frequency=False)
    f = freq.assign(fs=to_seconds(freq["start_time"]), fe=to_seconds(freq["end_time"]),
                    h=pd.to_numeric(freq["headway_secs"]))
    f = f[(f["h"] > 0) & f["trip_id"].isin(tt.index)]
    rows = []
    for r in f.itertuples():
        base = tt.loc[r.trip_id]
        run = base["end"] - base["start"]
        for k, s in enumerate(np.arange(r.fs, r.fe, r.h)):
            new = base.copy()
            new["start"], new["end"] = s, s + run
            new.name = f"{r.trip_id}#{int(r.fs)}#{k}"
            rows.append(new)
    plain = tt[~tt.index.isin(f["trip_id"])].assign(from_frequency=False)
    if not rows:
        return plain
    expanded = pd.DataFrame(rows).assign(from_frequency=True)
    for c in ["start", "end", "n_stops", "km"]:
        expanded[c] = pd.to_numeric(expanded[c])
    return pd.concat([plain, expanded])


def day_trips(t: dict, templates: pd.DataFrame, day: date) -> pd.DataFrame:
    services = active_services(t, day)
    tt = templates[templates["service_id"].isin(services)]
    tt = expand_frequencies(tt, t.get("frequencies"))
    tt = tt.rename_axis("trip_id").reset_index()
    tt["minutes"] = (tt["end"] - tt["start"]) / 60
    tt["speed_kmh"] = tt["km"] / (tt["minutes"] / 60)
    return tt


def buses_in_service(tt: pd.DataFrame, step: int = 300) -> pd.Series:
    """Trips running at each moment of the day: the least number of buses the timetable needs
    on the road at that moment, before spares and time at the terminals."""
    grid = np.arange(0, 28 * 3600, step)
    starts = np.sort(tt["start"].dropna().values)
    ends = np.sort(tt["end"].dropna().values)
    running = np.searchsorted(starts, grid, side="right") - np.searchsorted(ends, grid, side="right")
    return pd.Series(running, index=grid / 3600)
