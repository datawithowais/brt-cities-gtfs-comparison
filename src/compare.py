"""Compare BRT systems from their open static GTFS feeds, with one method for all.

Usage:
    py -3 src/compare.py

Reads the feeds listed in src/cities.py, writes comparison tables to output/,
charts to output/charts/ and the report to output/report.html.
"""
from __future__ import annotations

from datetime import datetime, timedelta

import numpy as np
import pandas as pd

import gtfs_core as g
from cities import CITIES, ROOT

OUT = ROOT / "output"
CHARTS = OUT / "charts"

SPEED_MIN, SPEED_MAX = 5, 60   # km/h; scheduled speeds outside this range are treated as feed errors
TOP_ROUTES = 10                # "busiest routes" = the routes with most weekday trips
COVERAGE_DAYS = 60             # calendar coverage is checked over the 60 days after publication
MIDDAY = (11, 14)              # midday window, hours


def hhmm(sec: float) -> str:
    return f"{int(sec // 3600):02d}:{int(sec % 3600 // 60):02d}" if pd.notna(sec) else ""


def plausible(tt: pd.DataFrame) -> pd.DataFrame:
    return tt[tt["speed_kmh"].between(SPEED_MIN, SPEED_MAX)]


def morning_peak_window(curve: pd.Series) -> tuple[float, float]:
    """Two hours centred on the moment before noon with the most buses in service."""
    am = curve[(curve.index >= 5) & (curve.index < 12)]
    peak = am.idxmax()
    return peak - 1, peak + 1


def route_table(tt: pd.DataFrame, routes: pd.DataFrame, window: tuple[float, float]) -> pd.DataFrame:
    lo, hi = window[0] * 3600, window[1] * 3600
    peak = tt[(tt["start"] >= lo) & (tt["start"] < hi)].sort_values("start")
    # Headway: gap between consecutive departures from the same first stop (so each direction
    # and each terminal is measured on its own), then the median for the route.
    gaps = peak.groupby(["route_id", "first_stop"])["start"].diff() / 60
    headway = gaps.groupby(peak["route_id"]).median()
    ok = plausible(tt)
    k = tt.groupby("route_id").agg(trips=("trip_id", "size"), first_dep=("start", "min"),
                                   last_arr=("end", "max"), vehicle_km=("km", "sum"))
    k["span_h"] = (k["last_arr"] - k["first_dep"]) / 3600
    k["hours_with_service"] = tt.groupby("route_id")["start"].apply(g.service_hours)
    k["peak_headway_min"] = headway
    k["median_km"] = tt.groupby("route_id")["km"].median()
    k["median_speed_kmh"] = ok.groupby("route_id")["speed_kmh"].median()
    names = routes.set_index("route_id")
    label = names["route_short_name"].where(names["route_short_name"] != "", names.get("route_long_name"))
    k.insert(0, "route", label.reindex(k.index))
    k.insert(1, "route_name", names["route_long_name"].reindex(k.index) if "route_long_name" in names else "")
    k["first_dep"] = k["first_dep"].map(hhmm)
    k["last_arr"] = k["last_arr"].map(hhmm)
    return k.sort_values("trips", ascending=False)


def stations(t: dict, stop_ids: set[str]) -> int:
    """Stops grouped into stations: by parent station where the feed gives one, otherwise by name."""
    return int(station_key(t["stops"][t["stops"]["stop_id"].isin(stop_ids)]).nunique())


def hops(t: dict) -> pd.DataFrame:
    """Every stop-to-stop hop of every trip pattern: straight-line distance and scheduled time."""
    st = t["stop_times"].copy()
    st["dep"] = g.to_seconds(st["departure_time"].where(st["departure_time"] != "", st["arrival_time"]))
    st["arr"] = g.to_seconds(st["arrival_time"].where(st["arrival_time"] != "", st["departure_time"]))
    st["seq"] = pd.to_numeric(st["stop_sequence"])
    xy = t["stops"].set_index("stop_id")[["stop_lat", "stop_lon"]].apply(pd.to_numeric, errors="coerce")
    st = st.join(xy, on="stop_id").sort_values(["trip_id", "seq"])
    nxt = st.groupby("trip_id")[["stop_lat", "stop_lon", "arr"]].shift(-1)
    h = pd.DataFrame({"trip_id": st["trip_id"],
                      "km": g.haversine_km(st["stop_lat"], st["stop_lon"], nxt["stop_lat"], nxt["stop_lon"]),
                      "sec": nxt["arr"] - st["dep"]}).dropna()
    return h


HOP_MAX_KMH = 100   # straight-line speed between two stops that no bus on a city street reaches
SHAPE_FIT = (0.95, 1.6)  # shape length / straight-line stop path; outside this the shape and stops disagree


def station_key(stops: pd.DataFrame) -> pd.Series:
    parent = stops.get("parent_station", pd.Series("", index=stops.index)).replace("", np.nan)
    return parent.fillna("name:" + stops["stop_name"].str.strip().str.lower())


def busiest_station(t: dict, wd: pd.DataFrame, templates: pd.DataFrame, centre: float) -> tuple[str, int]:
    """Bus departures in the busiest hour of the morning, at the station that has the most.
    Frequency-based trips get their stop times by shifting the template trip."""
    st = t["stop_times"][["trip_id", "stop_id", "departure_time", "arrival_time", "stop_sequence"]].copy()
    seq = pd.to_numeric(st["stop_sequence"])
    st = st[seq < seq.groupby(st["trip_id"]).transform("max")]  # the last stop is an arrival, not a departure
    st["dep"] = g.to_seconds(st["departure_time"].where(st["departure_time"] != "", st["arrival_time"]))
    inst = wd[["trip_id", "start"]].assign(template=wd["trip_id"].str.split("#").str[0])
    inst["offset"] = inst["start"] - inst["template"].map(templates["start"])
    x = inst.merge(st, left_on="template", right_on="trip_id", suffixes=("", "_t"))
    x["t"] = x["dep"] + x["offset"]
    lo, hi = (centre - 0.5) * 3600, (centre + 0.5) * 3600
    x = x[(x["t"] >= lo) & (x["t"] < hi)]
    stops = t["stops"].set_index("stop_id")
    key = station_key(stops.reset_index()).set_axis(stops.index)
    counts = x["stop_id"].map(key).value_counts()
    top = counts.index[0]
    name = stops.loc[top, "stop_name"] if top in stops.index else top.replace("name:", "").title()
    return str(name), int(counts.iloc[0])


def quality(t: dict, wd: pd.DataFrame, templates: pd.DataFrame, downloaded: str) -> dict:
    h = hops(t)
    bad_hop = (h["km"] > 0.05) & ((h["sec"] <= 0) | (h["km"] / (h["sec"].clip(lower=1) / 3600) > HOP_MAX_KMH))
    path = h.groupby("trip_id")["km"].sum()
    ratio = templates["km"] / path.reindex(templates.index)
    shape_ok = ratio.between(*SHAPE_FIT)
    with_speed = wd.dropna(subset=["speed_kmh"])
    bad_speed = ~with_speed["speed_kmh"].between(SPEED_MIN, SPEED_MAX)
    used = set(t["stop_times"]["stop_id"])
    s = t["stops"][t["stops"]["stop_id"].isin(used)].copy()
    s["la"], s["lo"] = pd.to_numeric(s["stop_lat"], errors="coerce"), pd.to_numeric(s["stop_lon"], errors="coerce")
    # Duplicate stops: same name, same parent station and platform, less than 10 m apart.
    # (Two platforms of one station, one per direction, are not duplicates.)
    for col in ["parent_station", "platform_code"]:
        if col not in s:
            s[col] = ""
    dup_ids = set()
    for _, grp in s.groupby([s["stop_name"].str.strip().str.lower(), s["parent_station"], s["platform_code"]]):
        if len(grp) < 2:
            continue
        a = grp[["la", "lo"]].values
        for i in range(len(a)):
            d = g.haversine_km(a[i, 0], a[i, 1], a[:, 0], a[:, 1])
            close = (d < 0.010)
            close[i] = False
            if close.any():
                dup_ids.add(grp["stop_id"].iloc[i])
    dl = datetime.strptime(downloaded, "%Y-%m-%d").date()
    covered = sum(g.trips_on(t, dl + timedelta(days=i)) > 0 for i in range(COVERAGE_DAYS))
    parts = {
        "Trip patterns whose shape fits their stops (%)": 100 * shape_ok.mean(),
        "Stop-to-stop hops with a possible scheduled time (%)": 100 * (1 - bad_hop.mean()),
        f"Weekday trips with a plausible speed, {SPEED_MIN} to {SPEED_MAX} km/h (%)": 100 * (1 - bad_speed.mean()),
        "Stops served that are not duplicated (%)": 100 * (1 - len(dup_ids) / max(len(s), 1)),
        f"Days with service in the {COVERAGE_DAYS} days after download (%)": 100 * covered / COVERAGE_DAYS,
    }
    q = {k: round(float(v), 1) for k, v in parts.items()}
    q["Feed quality score (0 to 100)"] = round(float(np.mean(list(parts.values()))), 1)
    q["Trip patterns without a usable shape"] = int((~shape_ok).sum())
    q["Hops with zero or impossible time"] = int(bad_hop.sum())
    q["Hops checked"] = int(len(h))
    q["Weekday trips with implausible speed"] = int(bad_speed.sum())
    q["Duplicated stops"] = len(dup_ids)
    q["Last date with service in the feed"] = g.feed_window(t)[1].isoformat()
    fi = t.get("feed_info")
    q["Feed end date stated in feed_info"] = (fi["feed_end_date"].iloc[0] if fi is not None and "feed_end_date" in fi
                                              and len(fi) else "not given")
    print("   shape/stop-path ratio quantiles:", ratio.quantile([0, .01, .05, .5, .95, .99, 1]).round(2).tolist())
    return q


def analyse(c: dict) -> dict:
    print(f"\n== {c['city']} ({c['system']}): {c['feed'].name}")
    t = g.load(c["feed"], c["rule"])
    print(f"   {len(t['routes'])} routes, {len(t['trips']):,} trips, {len(t['stop_times']):,} stop times")
    templates = g.trip_templates(t)
    days = g.typical_days(t)
    print("   days:", {k: v.isoformat() for k, v in days.items()})
    per_day = {k: g.day_trips(t, templates, d) for k, d in days.items()}
    curves = {k: g.buses_in_service(tt) for k, tt in per_day.items()}
    wd, curve = per_day["Weekday"], curves["Weekday"]
    window = morning_peak_window(curve)
    routes = route_table(wd, t["routes"], window)
    top = routes.head(TOP_ROUTES)
    ok = plausible(wd)
    peak = int(curve.max())
    midday = float(curve[(curve.index >= MIDDAY[0]) & (curve.index < MIDDAY[1])].mean())
    served = set(t["stop_times"][t["stop_times"]["trip_id"].isin(wd["trip_id"].str.split("#").str[0])]["stop_id"])
    spacing = (ok["km"] / (ok["n_stops"] - 1)).replace(np.inf, np.nan)

    def share(kind, col=None):
        if kind not in per_day:
            return 0.0
        if col is None:
            return 100 * len(per_day[kind]) / len(wd)
        return 100 * per_day[kind][col].sum() / wd[col].sum()

    centre = (window[0] + window[1]) / 2
    st_name, st_buses = busiest_station(t, wd, templates, centre)
    summary = {
        "Weekday analysed": days["Weekday"].isoformat(),
        "Saturday analysed": days["Saturday"].isoformat() if "Saturday" in days else "",
        "Sunday analysed": days["Sunday"].isoformat() if "Sunday" in days else "",
        "Routes running on the weekday": int(wd["route_id"].nunique()),
        "Weekday trips": len(wd),
        "Weekday trips from frequency tables (%)": round(100 * wd["from_frequency"].mean(), 1),
        "Weekday vehicle-km": round(wd["km"].sum()),
        "Weekday bus-hours": round(wd["minutes"].sum() / 60),
        "Most buses in service at once": peak,
        "Time of the most buses in service": hhmm(curve.idxmax() * 3600),
        "Morning peak window used for headways": f"{hhmm(window[0] * 3600)} to {hhmm(window[1] * 3600)}",
        "Average buses in service, 11:00 to 14:00": round(midday),
        "Peak-to-midday ratio": round(peak / midday, 2),
        "Median peak headway, busiest routes (min)": round(float(top["peak_headway_min"].median()), 1),
        "Busiest routes used for headway": len(top),
        "Busiest station in the morning peak hour": st_name,
        "Bus departures from it in that hour": st_buses,
        "Weekday vehicle-km per bus needed at the peak": round(wd["km"].sum() / peak),
        "Weekday bus-hours per bus needed at the peak": round(wd["minutes"].sum() / 60 / peak, 1),
        "Median scheduled speed (km/h)": round(float(ok["speed_kmh"].median()), 1),
        "Speed, slowest quarter of trips below (km/h)": round(float(ok["speed_kmh"].quantile(.25)), 1),
        "Speed, fastest quarter of trips above (km/h)": round(float(ok["speed_kmh"].quantile(.75)), 1),
        "First departure": hhmm(wd["start"].min()),
        "Last arrival": hhmm(wd["end"].max()),
        "Hours of the day with departures, whole system (of 24)": g.service_hours(wd["start"]),
        "Hours of the day with departures, median route (of 24)": int(routes["hours_with_service"].median()),
        "Routes with departures in all 24 hours": int((routes["hours_with_service"] == 24).sum()),
        "Stops served on the weekday": len(served),
        "Stations served on the weekday": stations(t, served),
        "Median distance between stops on a trip (km)": round(float(spacing.median()), 2),
        "Saturday trips as % of weekday": round(share("Saturday"), 1),
        "Sunday trips as % of weekday": round(share("Sunday"), 1),
        "Saturday vehicle-km as % of weekday": round(share("Saturday", "km"), 1),
        "Sunday vehicle-km as % of weekday": round(share("Sunday", "km"), 1),
        "Sunday peak buses as % of weekday peak": round(100 * curves["Sunday"].max() / peak, 1) if "Sunday" in curves else 0,
        "Weekday routes with no Sunday service": int(len(set(wd["route_id"]) - set(per_day.get("Sunday", wd.iloc[:0])["route_id"]))),
    }
    for k, v in summary.items():
        print(f"   {k}: {v}")
    q = quality(t, wd, templates, c["downloaded"])
    print("   quality:", q)
    start, end = g.feed_window(t)
    return {"c": c, "t": t, "days": days, "per_day": per_day, "curves": curves, "routes": routes,
            "summary": summary, "quality": q, "window": window, "published": t["published"],
            "valid": (g.search_start(t), end)}


def main() -> None:
    CHARTS.mkdir(parents=True, exist_ok=True)
    results = [analyse(c) for c in CITIES]
    import report
    report.write(results, OUT, CHARTS)


if __name__ == "__main__":
    main()
