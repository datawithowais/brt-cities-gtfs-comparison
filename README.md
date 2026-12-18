# Bus rapid transit around the world: what open timetables say

Three BRT systems compared from their open static GTFS feeds, with the same code and the same definitions for each: TransMilenio in Bogotá, MOBI-Rio BRT in Rio de Janeiro and Brisbane Metro in Brisbane. The comparison covers the fleet in service through the day, frequency, speed, hours of service, weekends and the quality of the feeds themselves. It uses only published timetables, with no operator data.

**Read the report online:** https://datawithowais.github.io/brt-cities-gtfs-comparison/output/report.html

The comparison tables are CSV files in [`output/`](output/).

![Buses in service through a weekday, as a share of each city's peak](output/charts/buses_in_service_share_of_peak.png)

## Findings

- **Bogotá and Rio run two sharp peaks; Brisbane Metro runs almost flat.** Rio needs 563 buses in service at 18:30 but averages 198 at midday (ratio 2.84). Bogotá needs 1,865 against 896 (2.08), Brisbane Metro 25 against 21 (1.19). *What a planner can learn:* the midday trough is where maintenance, driver breaks and daytime charging fit, and peak spreading reduces the fleet that has to be bought.
- **Speed, not the shape of the day, sets how much work each bus does.** Bogotá and Rio schedule almost the same bus-hours per peak bus (11.6 and 11.8), but Rio's median scheduled speed is 27.6 km/h against 20.0 km/h, so each Rio peak bus covers 328 km a weekday against 233 km. Stop spacing is similar (1.40 km and 1.55 km), so it does not explain the gap. *What a planner can learn:* look at junctions, mixed-traffic sections and boarding time, and treat speed as a fleet and contract issue.
- **Route headways look similar; station loads do not.** The busiest routes run every 3.8, 4.5 and 5.0 minutes in the morning peak. But Ricaurte in Bogotá has 376 bus departures in the peak hour, about one every 10 seconds, against 192 at Gláucio Gil in Rio. *What a planner can learn:* where many routes share a corridor, check platform and bay capacity at the busiest stations before adding routes or buses.
- **The cities cut weekend service in different ways.** Bogotá keeps 78% of weekday vehicle-km on Saturday and 43% on Sunday, when 71 of its 126 weekday routes do not run. Rio keeps 57% and 45%, with 14 of 30 routes not running on Sunday. Brisbane Metro keeps 69% and 67% on both routes. *Action:* check Sunday demand on withdrawn routes before choosing between fewer routes and longer waits.
- **The feeds are clean inside; their dates are the weak point.** Across about 737,000 stop-to-stop hops none is scheduled faster than 100 km/h or in no time, and shapes fit their stops on 99.2% to 100% of trip patterns. The Bogotá feed in hand on 18 December 2026 runs out on 31 December 2026 (score 84.5). Rio's feed gives two different end dates and publishes BRT trips only as headways, with no fixed departure times. *Action:* publish the next feed before the current one ends, keep end dates consistent, and publish fixed times where buses run to a timetable.

## How to read these comparisons fairly

- **Compare ratios, not totals.** Brisbane Metro is 2 routes and Bogotá's trunk network is 126. Use peak-to-midday, weekend as a share of weekday, kilometres per peak bus and speed, which work at any size.
- **Compare like with like.** Each city draws the line between BRT and ordinary bus differently; the rule used for each feed is in the table below. Hundreds of ordinary routes also use Brisbane's busways and are not counted.
- **Mind the date.** The days analysed fall in October (Bogotá), June (Rio) and December 2026 (Brisbane, during school holidays, although its feed shows the same Metro timetable into February).
- **Timetables are plans.** Nothing here describes what actually ran or how many people travelled.

## Feeds and how BRT routes were picked

| City | System | Routes kept | Rule applied to `routes.txt` |
|---|---|---|---|
| Bogotá | TransMilenio | 144 in feed, 126 on the weekday | `agency_id` 1 (trunk) and 6 (dual services); feeder, zonal and cable car left out |
| Rio de Janeiro | MOBI-Rio BRT | 30 | `agency_id` 20001 (MOBI-Rio) and `route_type` 702 (express bus); its feeder lines and airport coach left out |
| Brisbane | Brisbane Metro | 2 | `agency_id` 4 and `route_short_name` M1, M2; other routes on the busways left out |

## What the code measures

| Measure | How, for every city |
|---|---|
| Typical day | For each kind of day, the first date with the timetable that runs most often in the 60 days after the feed starts; holidays and one-off event days drop out |
| Buses in service | Trips running at the same moment, at 5-minute steps; the least number of buses the timetable needs on the road before spares |
| Peak-to-midday ratio | Most buses in service at once, divided by the average between 11:00 and 14:00 |
| Peak headway | Median gap between departures from the same first stop, in the two hours around each city's morning peak, on the 10 routes with most weekday trips |
| Busiest station | Bus departures from one station (all routes, both directions) in the hour at the centre of the morning peak window |
| Scheduled speed | Route shape length (haversine over shape points) divided by scheduled running time; trips below 5 or above 60 km/h are left out as feed errors |
| Hours of service | Hours of the clock with at least one departure, for the system and for each route |
| Stops and stations | Stops served on the weekday; stations group stops by parent station, or by name where there is none |
| Weekend service | Saturday and Sunday trips, vehicle-km and peak buses as a share of the weekday; weekday routes with no Sunday trips |
| Frequency-based trips | Trips given as "a bus every N minutes between two times" (`frequencies.txt`) are expanded into one trip per departure |
| Feed quality score | Average of five percentages: shapes that fit their stops, stop-to-stop hops with a possible time, trips with a plausible speed, stops not duplicated, days with service in the 60 days after download |

## Run it

```
pip install -r requirements.txt
py -3 src/compare.py
```

(`python src/compare.py` on systems where Python is on the path.) The feeds go in `data/raw/` with the names used in [`src/cities.py`](src/cities.py); they are not stored in this repository. To keep them elsewhere, set the environment variable `BRT_GTFS_DIR` to that folder (and `BOGOTA_GTFS` to the Bogotá zip if it is not in the same folder). The largest feed, South East Queensland, has a `stop_times.txt` of about 340 MB; it is read in chunks and the whole run takes one to two minutes on a laptop.

To add a city, add an entry to `src/cities.py` with the feed file, a route rule, the publisher and the licence.

## Data and licences

| City | Publisher | Where | Licence | Downloaded |
|---|---|---|---|---|
| Bogotá | TransMilenio S.A. | [TransMilenio open data portal](https://datosabiertos-transmilenio.hub.arcgis.com/) (feed of 27 October 2026) | [CC BY-SA 4.0](https://creativecommons.org/licenses/by-sa/4.0/) | 18 December 2026 |
| Rio de Janeiro | Secretaria Municipal de Transportes, Prefeitura do Rio de Janeiro | [dados.mobilidade.rio/gtfs/schedule](https://dados.mobilidade.rio/gtfs/schedule), listed on Data.Rio as "GTFS do Rio de Janeiro" | [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/) | 18 December 2026 |
| Brisbane | Department of Transport and Main Roads, Translink Division | [Queensland Government open data portal](https://www.data.qld.gov.au/dataset/general-transit-feed-specification-gtfs-translink) (SEQ GTFS) | [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/) | 18 December 2026 |

The derived tables and charts in `output/` are shared under the licences of the feeds they come from; because the Bogotá data is CC BY-SA 4.0, material derived from it is shared alike. Code: MIT.

This is an independent analysis of published timetables. It does not describe actual operations or ridership.

## Author

Muhammad Owais: data scientist for public transport and mobility. A single-city study of TransMilenio with the same approach is at [transmilenio-gtfs-analysis](https://github.com/datawithowais/transmilenio-gtfs-analysis).
