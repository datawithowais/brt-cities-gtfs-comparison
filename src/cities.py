"""The feeds compared, and how the BRT routes were picked in each.

Every feed is a full network or a whole region, so each city needs a rule that keeps
only its BRT service. The rule is a dictionary of route columns and accepted values.
"""
import os
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
# Where the downloaded feeds live. Set BRT_GTFS_DIR to keep them outside the repository
# (for example on another drive); otherwise data/raw/ is used.
RAW = Path(os.environ.get("BRT_GTFS_DIR", ROOT / "data" / "raw"))
# The Bogotá feed is read where the earlier single-city project keeps it, unless a copy
# is placed in the feed folder; BOGOTA_GTFS overrides both.
_bogota_local = RAW / "GTFS_20261027.zip"
BOGOTA_FEED = Path(os.environ.get("BOGOTA_GTFS", _bogota_local if _bogota_local.exists() else
                                  ROOT.parent / "brt-gtfs-analysis" / "data" / "raw" / "GTFS_20261027.zip"))

CITIES = [
    {
        "key": "bogota",
        "city": "Bogotá",
        "system": "TransMilenio",
        "feed": BOGOTA_FEED,
        "rule": {"agency_id": ["1", "6"]},
        "selection": "Agencies 1 (trunk services) and 6 (dual services, which run on the busway and on "
                     "ordinary streets). Feeder, zonal and cable car services are left out.",
        "publisher": "TransMilenio S.A.",
        "source_url": "https://datosabiertos-transmilenio.hub.arcgis.com/",
        "licence": "CC BY-SA 4.0",
        "licence_url": "https://creativecommons.org/licenses/by-sa/4.0/",
        "downloaded": "2026-12-18",
    },
    {
        "key": "rio",
        "city": "Rio de Janeiro",
        "system": "MOBI-Rio BRT",
        "feed": RAW / "rio_gtfs.zip",
        "rule": {"agency_id": ["20001"], "route_type": ["702"]},
        "selection": "Routes of the BRT operator MOBI-Rio (agency 20001) marked in the feed as "
                     "route type 702, which GTFS uses for express bus services. Its conventional "
                     "feeder lines (type 700) and the airport coach (type 200) are left out.",
        "publisher": "Secretaria Municipal de Transportes (SMTR), Prefeitura do Rio de Janeiro",
        "source_url": "https://dados.mobilidade.rio/gtfs/schedule",
        "licence": "CC BY 4.0",
        "licence_url": "https://creativecommons.org/licenses/by/4.0/",
        "downloaded": "2026-12-18",
    },
    {
        "key": "brisbane",
        "city": "Brisbane",
        "system": "Brisbane Metro",
        "feed": RAW / "translink_seq_gtfs.zip",
        "rule": {"agency_id": ["4"], "route_short_name": ["M1", "M2"]},
        "selection": "Routes M1 and M2, the two Brisbane Metro services that run along the busways "
                     "with high-capacity buses. Hundreds of ordinary routes also use parts of the "
                     "busways and are left out, so Brisbane here means its trunk service only.",
        "publisher": "Department of Transport and Main Roads, Translink Division (Queensland)",
        "source_url": "https://www.data.qld.gov.au/dataset/general-transit-feed-specification-gtfs-translink",
        "licence": "CC BY 4.0",
        "licence_url": "https://creativecommons.org/licenses/by/4.0/",
        "downloaded": "2026-12-18",
    },
]
