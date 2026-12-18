"""Comparison tables, charts and the HTML report."""
from __future__ import annotations

import html
from datetime import datetime
from pathlib import Path

import pandas as pd
import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt

SRC = Path(__file__).resolve().parent
INK, MUTED, GRID = "#1f2933", "#7b8794", "#e4e7eb"
# Colour-blind-safe colours, one per city, used the same way in every chart.
CITY_COLOURS = ["#c2410c", "#0072b2", "#009e73", "#6b4c9a"]
plt.rcParams.update({
    "font.family": "DejaVu Sans", "font.size": 10, "axes.edgecolor": MUTED,
    "axes.labelcolor": INK, "xtick.color": INK, "ytick.color": INK,
    "axes.spines.top": False, "axes.spines.right": False, "axes.grid": True,
    "grid.color": GRID, "grid.linewidth": 0.8, "figure.dpi": 130, "axes.axisbelow": True,
})


def label(r: dict) -> str:
    return f"{r['c']['city']} ({r['c']['system']})"


def save(fig, charts: Path, name: str) -> str:
    fig.tight_layout()
    fig.savefig(charts / name, bbox_inches="tight")
    plt.close(fig)
    return f"charts/{name}"


# ---------------------------------------------------------------- charts
def smooth(s: pd.Series) -> pd.Series:
    """15-minute centred average of the 5-minute series, for drawing only."""
    return s.rolling(3, center=True, min_periods=1).mean()


def chart_share_of_peak(results, charts) -> str:
    fig, ax = plt.subplots(figsize=(9, 3.8))
    for r, col in zip(results, CITY_COLOURS):
        s = smooth(r["curves"]["Weekday"])
        ax.plot(s.index, 100 * s / s.max(), color=col, lw=2, label=label(r))
    ax.set_xlim(0, 26); ax.set_xticks(range(0, 27, 2))
    ax.set_xticklabels([f"{h % 24:02d}" for h in range(0, 27, 2)])
    ax.set_ylim(0, 105)
    ax.set_xlabel("Hour of day (typical weekday)"); ax.set_ylabel("Buses in service, % of own peak")
    ax.legend(frameon=False, loc="lower center", ncol=len(results), bbox_to_anchor=(0.5, -0.38))
    return save(fig, charts, "buses_in_service_share_of_peak.png")


def chart_buses_by_city(results, charts) -> str:
    fig, axes = plt.subplots(1, len(results), figsize=(10, 3.3))
    widths = {"Weekday": 2.2, "Saturday": 1.3, "Sunday": 1.3}
    for ax, r, col in zip(axes, results, CITY_COLOURS):
        for kind, s in r["curves"].items():
            s = smooth(s)
            ax.plot(s.index, s.values, color=col if kind == "Weekday" else (INK if kind == "Saturday" else MUTED),
                    lw=widths[kind], label=kind, ls="--" if kind == "Sunday" else "-")
        ax.set_title(r["c"]["city"], fontsize=10, color=INK)
        ax.set_xlim(0, 26); ax.set_xticks(range(0, 27, 6))
        ax.set_xticklabels([f"{h % 24:02d}" for h in range(0, 27, 6)])
        ax.set_ylim(bottom=0)
    axes[0].set_ylabel("Buses in service")
    axes[-1].legend(frameon=False, fontsize=8, loc="upper right")
    return save(fig, charts, "buses_in_service_by_city.png")


def chart_speed(results, charts, smin, smax) -> str:
    fig, ax = plt.subplots(figsize=(9, 2.9))
    data = [r["per_day"]["Weekday"]["speed_kmh"].dropna() for r in results]
    data = [d[(d >= smin) & (d <= smax)] for d in data]
    bp = ax.boxplot(data, vert=False, widths=0.55, showfliers=False, patch_artist=True,
                    whis=(5, 95), medianprops=dict(color="white", lw=2))
    for patch, col in zip(bp["boxes"], CITY_COLOURS):
        patch.set_facecolor(col); patch.set_edgecolor(col)
    for w in bp["whiskers"] + bp["caps"]:
        w.set_color(MUTED)
    ax.set_yticks(range(1, len(results) + 1)); ax.set_yticklabels([label(r) for r in results])
    ax.invert_yaxis()
    ax.set_xlabel("Scheduled speed per trip, km/h (box: middle half of trips; lines: 5th to 95th percentile)")
    ax.grid(axis="y", visible=False)
    return save(fig, charts, "speed_distribution.png")


def chart_headways(results, charts, top_n) -> str:
    fig, ax = plt.subplots(figsize=(9, 2.9))
    for i, (r, col) in enumerate(zip(results, CITY_COLOURS)):
        h = r["routes"].head(top_n)["peak_headway_min"].dropna()
        ax.scatter(h, [i] * len(h), s=46, color=col, alpha=.75, edgecolor="white", zorder=3)
        ax.scatter([h.median()], [i], marker="|", s=500, color=INK, zorder=4)
    ax.set_yticks(range(len(results))); ax.set_yticklabels([label(r) for r in results])
    ax.invert_yaxis(); ax.set_xlim(left=0)
    ax.set_xlabel("Morning peak headway, minutes (dots: busiest routes; bar: median)")
    ax.grid(axis="y", visible=False)
    return save(fig, charts, "peak_headways.png")


def chart_weekend(results, charts) -> str:
    fig, ax = plt.subplots(figsize=(9, 2.9))
    n = len(results)
    for i, (r, col) in enumerate(zip(results, CITY_COLOURS)):
        sat = r["summary"]["Saturday vehicle-km as % of weekday"]
        sun = r["summary"]["Sunday vehicle-km as % of weekday"]
        ax.barh(i - 0.18, sat, height=0.34, color=col)
        ax.barh(i + 0.18, sun, height=0.34, color=col, alpha=.45)
        ax.text(sat + 1, i - 0.18, f"Saturday {sat:.0f}%", va="center", fontsize=8.5, color=INK)
        ax.text(sun + 1, i + 0.18, f"Sunday {sun:.0f}%", va="center", fontsize=8.5, color=INK)
    ax.set_yticks(range(n)); ax.set_yticklabels([label(r) for r in results]); ax.invert_yaxis()
    ax.set_xlim(0, 110); ax.axvline(100, color=MUTED, lw=1, ls="--")
    ax.set_xlabel("Scheduled vehicle-km as % of a typical weekday")
    ax.grid(axis="y", visible=False)
    return save(fig, charts, "weekend_vs_weekday.png")


# ---------------------------------------------------------------- tables
def frame(results, key: str) -> pd.DataFrame:
    return pd.DataFrame({label(r): r[key] for r in results})


def fmt(v):
    if isinstance(v, float):
        return f"{v:,.1f}" if abs(v) < 1000 else f"{v:,.0f}"
    if isinstance(v, int):
        return f"{v:,}"
    return html.escape(str(v))


def html_table(df: pd.DataFrame, index=True) -> str:
    head = "".join(f"<th>{html.escape(str(c))}</th>" for c in ([""] if index else []) + list(df.columns))
    rows = []
    for idx, row in df.iterrows():
        cells = ([f"<td>{html.escape(str(idx))}</td>"] if index else []) + [f"<td>{fmt(v)}</td>" for v in row]
        rows.append("<tr>" + "".join(cells) + "</tr>")
    return f'<table class="t"><thead><tr>{head}</tr></thead><tbody>{"".join(rows)}</tbody></table>'


def write(results, out: Path, charts: Path, smin=5, smax=60, top_n=10) -> None:
    summary = frame(results, "summary")
    summary.to_csv(out / "city_summary.csv", encoding="utf-8-sig")
    quality = frame(results, "quality")
    quality.to_csv(out / "feed_quality.csv", encoding="utf-8-sig")
    routes = pd.concat([r["routes"].assign(city=r["c"]["city"], system=r["c"]["system"]) for r in results])
    routes = routes.rename_axis("route_id").reset_index()
    cols = ["city", "system", "route_id", "route", "route_name", "trips", "first_dep", "last_arr", "span_h",
            "hours_with_service", "peak_headway_min", "median_km", "median_speed_kmh", "vehicle_km"]
    routes[cols].round(2).to_csv(out / "route_kpis_by_city.csv", index=False, encoding="utf-8-sig")
    curves = pd.DataFrame({r["c"]["city"]: r["curves"]["Weekday"] for r in results})
    curves.index = [f"{int(h):02d}:{int(round(h % 1 * 60)):02d}" for h in curves.index]
    curves.rename_axis("time").to_csv(out / "buses_in_service_weekday.csv", encoding="utf-8-sig")
    feeds = pd.DataFrame([{
        "City": r["c"]["city"], "System": r["c"]["system"], "Publisher": r["c"]["publisher"],
        "Source": r["c"]["source_url"], "Licence": r["c"]["licence"], "Downloaded": r["c"]["downloaded"],
        "Feed file": r["c"]["feed"].name, "Feed date (newest file in zip)": r["published"].isoformat(),
        "Service dates, feed date to last day": f"{r['valid'][0].isoformat()} to {r['valid'][1].isoformat()}",
        "Routes kept": len(r["routes"]), "How BRT routes were picked": r["c"]["selection"],
    } for r in results])
    feeds.to_csv(out / "feeds_used.csv", index=False, encoding="utf-8-sig")

    c_share = chart_share_of_peak(results, charts)
    c_city = chart_buses_by_city(results, charts)
    c_speed = chart_speed(results, charts, smin, smax)
    c_head = chart_headways(results, charts, top_n)
    c_week = chart_weekend(results, charts)

    groups = {
        "Size and fleet": ["Routes running on the weekday", "Weekday trips", "Weekday vehicle-km", "Weekday bus-hours",
                           "Most buses in service at once", "Time of the most buses in service",
                           "Average buses in service, 11:00 to 14:00", "Peak-to-midday ratio",
                           "Weekday vehicle-km per bus needed at the peak",
                           "Weekday bus-hours per bus needed at the peak"],
        "Frequency, speed and stops": ["Median peak headway, busiest routes (min)", "Busiest routes used for headway",
                                       "Morning peak window used for headways",
                                       "Busiest station in the morning peak hour", "Bus departures from it in that hour",
                                       "Median scheduled speed (km/h)", "Speed, slowest quarter of trips below (km/h)",
                                       "Speed, fastest quarter of trips above (km/h)", "Stops served on the weekday",
                                       "Stations served on the weekday", "Median distance between stops on a trip (km)"],
        "Hours and days of service": ["First departure", "Last arrival",
                                      "Hours of the day with departures, whole system (of 24)",
                                      "Hours of the day with departures, median route (of 24)",
                                      "Routes with departures in all 24 hours", "Saturday trips as % of weekday",
                                      "Sunday trips as % of weekday", "Saturday vehicle-km as % of weekday",
                                      "Sunday vehicle-km as % of weekday", "Sunday peak buses as % of weekday peak",
                                      "Weekday routes with no Sunday service"],
        "Days analysed": ["Weekday analysed", "Saturday analysed", "Sunday analysed",
                          "Weekday trips from frequency tables (%)"],
    }
    tables = {k: html_table(summary.loc[v]) for k, v in groups.items()}
    selection = "".join(f"<p><strong>{html.escape(label(r))}.</strong> {html.escape(r['c']['selection'])}</p>"
                        for r in results)
    sources = html_table(feeds[["City", "Publisher", "Licence", "Downloaded", "Feed date (newest file in zip)",
                                "Service dates, feed date to last day"]].set_index("City"))
    src_links = " ".join(f'<a href="{html.escape(r["c"]["source_url"])}">{html.escape(r["c"]["city"])} feed</a>'
                         f' (<a href="{r["c"]["licence_url"]}">{r["c"]["licence"]}</a>).' for r in results)
    tpl = (SRC / "report_template.html").read_text(encoding="utf-8")
    findings = (SRC / "findings.html").read_text(encoding="utf-8") if (SRC / "findings.html").exists() else ""
    page = (tpl.replace("<!--FINDINGS-->", findings)
            .replace("{size}", tables["Size and fleet"]).replace("{freq}", tables["Frequency, speed and stops"])
            .replace("{hours}", tables["Hours and days of service"]).replace("{days}", tables["Days analysed"])
            .replace("{quality}", html_table(quality)).replace("{selection}", selection)
            .replace("{sources}", sources).replace("{src_links}", src_links)
            .replace("{c_share}", c_share).replace("{c_city}", c_city).replace("{c_speed}", c_speed)
            .replace("{c_head}", c_head).replace("{c_week}", c_week)
            .replace("{generated}", datetime.now().strftime("%d %B %Y")))
    (out / "report.html").write_text(page, encoding="utf-8")
    print("Report:", out / "report.html")
