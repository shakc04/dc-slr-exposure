"""
Stage 1: acquire the inputs for the waterfront inundation analysis.

Three things are fetched into data/raw/:

  1. The NOAA sea level rise DEM for the District, a 3 m grid referenced to
     NAVD88 in meters, produced by the Office for Coastal Management for its Sea
     Level Rise Viewer.
  2. The tidal datums for the Washington, DC gauge (station 8594900), used to
     find where mean higher high water sits relative to NAVD88. The DEM is in
     NAVD88, the scenarios are expressed as meters above MHHW, so this offset is
     what ties the two together; without it the inundation thresholds would be
     wrong by roughly half a meter.
  3. The DC parcels (Owner Polygons) inside the study area, carrying their use
     code and total assessed value, queried by bounding box so only the
     waterfront is pulled rather than the whole city.

The OpenStreetMap layers (buildings, streets, critical facilities, and the water
body that seeds the connectivity step) are pulled in stage 2, where they are
used.
"""

import json
from pathlib import Path

import requests

RAW = Path(__file__).resolve().parent.parent / "data" / "raw"
RAW.mkdir(parents=True, exist_ok=True)

# Study area: Southwest Waterfront, The Wharf, Navy Yard, Buzzard Point.
# west, south, east, north in lon/lat (EPSG:4326).
BBOX = (-77.030, 38.860, -76.992, 38.886)

DEM_URL = ("https://noaa-nos-coastal-lidar-pds.s3.amazonaws.com/dem/"
           "SLR_viewer_DEM_6230/DC/DC_GCS_3m_NAVDm.tif")
DATUMS_URL = ("https://api.tidesandcurrents.noaa.gov/mdapi/prod/webapi/"
              "stations/8594900/datums.json?units=metric")
PARCELS_URL = ("https://maps2.dcgis.dc.gov/dcgis/rest/services/DCGIS_DATA/"
               "Property_and_Land_WebMercator/FeatureServer/40/query")


def fetch_dem():
    print("NOAA sea level rise DEM (NAVD88, 3 m)")
    out = RAW / "dc_navd88_3m.tif"
    if out.exists() and out.stat().st_size > 50_000_000:
        print("  already present, skipping")
        return
    with requests.get(DEM_URL, stream=True, timeout=600) as r:
        r.raise_for_status()
        with open(out, "wb") as f:
            for chunk in r.iter_content(chunk_size=1 << 20):
                f.write(chunk)
    print(f"  {out.stat().st_size / 1e6:.0f} MB")


def fetch_datum_offset():
    print("Tidal datums (station 8594900)")
    r = requests.get(DATUMS_URL, timeout=60)
    r.raise_for_status()
    d = r.json()
    vals = {x["name"]: x["value"] for x in d.get("datums", [])}
    units = d.get("units")
    offset = vals["MHHW"] - vals["NAVD88"]
    if units != "meters":
        raise SystemExit(f"  unexpected datum units: {units}")
    payload = {
        "station": "8594900",
        "epoch": d.get("epoch"),
        "mhhw_above_navd88_m": round(offset, 4),
    }
    (RAW / "datum_offset.json").write_text(json.dumps(payload, indent=2))
    print(f"  MHHW is {offset:.3f} m above NAVD88")


def fetch_parcels():
    print("DC parcels with assessed value (Owner Polygons)")
    fields = "SSL,USECODE,NEWTOTAL,ASSESSMENT,LANDAREA,PREMISEADD"
    w, s, e, n = BBOX
    features, offset, page = [], 0, 2000
    while True:
        params = {
            "where": "1=1",
            "geometry": f"{w},{s},{e},{n}",
            "geometryType": "esriGeometryEnvelope",
            "inSR": 4326,
            "spatialRel": "esriSpatialRelIntersects",
            "outFields": fields,
            "outSR": 4326,
            "f": "geojson",
            "resultOffset": offset,
            "resultRecordCount": page,
        }
        r = requests.get(PARCELS_URL, params=params, timeout=120)
        r.raise_for_status()
        batch = r.json().get("features", [])
        features.extend(batch)
        if len(batch) < page:
            break
        offset += page
    fc = {"type": "FeatureCollection", "features": features}
    (RAW / "parcels.geojson").write_text(json.dumps(fc))
    print(f"  {len(features)} parcels in study area")


if __name__ == "__main__":
    fetch_dem()
    fetch_datum_offset()
    fetch_parcels()
    print("Stage 1 complete.")
