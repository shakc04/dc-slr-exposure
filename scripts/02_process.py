"""
Stage 2: turn the DEM and the asset layers into inundation surfaces and an
exposure tally, written to one GeoPackage plus a depth raster per scenario.

The method, and the reason this is not a naive bathtub model:

  1. The scenarios are 1, 2, and 3 meters above mean higher high water. The DEM
     is in NAVD88, so each scenario water level in NAVD88 is the MHHW-above-NAVD88
     offset (0.54 m at the DC gauge) plus the rise, and a land cell floods when
     its elevation sits at or below that level.
  2. A plain elevation threshold floods every low cell whether or not water can
     reach it, which puts water in depressions sitting behind higher ground. So
     after thresholding, the inundated land is kept only where it is physically
     connected to the existing tidal water, which the DEM marks with a -99
     sentinel. Connectivity is a labeled region-growing step seeded from that
     water, and only flooded regions touching the water survive.
  3. The surviving cells get a depth, the scenario water level minus ground
     elevation, so the output is a depth-of-flooding raster rather than a flat
     in-or-out mask, and the inundation extent is vectorized from it.

Exposure is then a set of intersections in EPSG:26985: parcels and their assessed
value, building footprints and their area, road length, and the count of fire
stations, hospitals, schools, and Metro stations that fall inside each extent.
"""

import json
from pathlib import Path

import numpy as np
import pandas as pd
import geopandas as gpd
import rasterio
import rasterio.windows
import rasterio.features
import contextily as ctx
import osmnx as ox
from scipy import ndimage
from shapely.geometry import shape, box
from shapely.ops import unary_union

ROOT = Path(__file__).resolve().parent.parent
RAW = ROOT / "data" / "raw"
PROC = ROOT / "data" / "processed"
PROC.mkdir(parents=True, exist_ok=True)
GPKG = PROC / "dc_slr_exposure.gpkg"

BBOX = (-77.030, 38.860, -76.992, 38.886)   # lon/lat study area
CRS_M = 26985
SCENARIOS = [1, 2, 3]                        # meters above MHHW
WATER_SENTINEL = -50                         # DEM marks open water as -99

FACILITY_TAGS = {"amenity": ["fire_station", "hospital", "school"],
                 "railway": ["station", "subway_entrance"]}


def mhhw_offset():
    d = json.loads((RAW / "datum_offset.json").read_text())
    return d["mhhw_above_navd88_m"]


def dem_window():
    """Read the DEM clipped to the study area, in its native grid."""
    with rasterio.open(RAW / "dc_navd88_3m.tif") as ds:
        win = rasterio.windows.from_bounds(*BBOX, ds.transform)
        dem = ds.read(1, window=win).astype("float32")
        transform = rasterio.windows.transform(win, ds.transform)
        crs = ds.crs
    return dem, transform, crs


def scenario_layers(dem, transform, crs, offset):
    """Per scenario: write a connected depth raster, return its extent polygon."""
    water = dem <= WATER_SENTINEL
    struct = np.ones((3, 3), dtype=bool)        # 8-connectivity
    extents = {}
    for s in SCENARIOS:
        level = offset + s                      # water level in NAVD88 meters
        flooded = (dem > WATER_SENTINEL) & (dem <= level)
        labels, _ = ndimage.label(water | flooded, structure=struct)
        keep = np.unique(labels[water])
        connected = np.isin(labels, keep) & flooded
        depth = np.where(connected, level - dem, -9999).astype("float32")

        out = PROC / f"slr_depth_{s}m.tif"
        with rasterio.open(out, "w", driver="GTiff", height=dem.shape[0],
                           width=dem.shape[1], count=1, dtype="float32",
                           crs=crs, transform=transform, nodata=-9999,
                           compress="deflate") as dst:
            dst.write(depth, 1)

        polys = [shape(g) for g, v in rasterio.features.shapes(
            connected.astype("uint8"), mask=connected, transform=transform)
            if v == 1]
        geom = unary_union(polys) if polys else None
        gdf = gpd.GeoDataFrame({"scenario_m": [s]}, geometry=[geom], crs=crs)
        extents[s] = gdf.to_crs(epsg=CRS_M)
        cells = int(connected.sum())
        print(f"  +{s} m: {cells} flooded land cells, "
              f"{extents[s].area.iloc[0] / 1e6:.3f} km2 connected")
    return extents


def load_parcels():
    p = gpd.read_file(RAW / "parcels.geojson").to_crs(epsg=CRS_M)
    p = p[p.geometry.notna() & ~p.geometry.is_empty].copy()
    p["assessed"] = pd.to_numeric(p["NEWTOTAL"], errors="coerce").fillna(0)
    return p


def osm_layers():
    poly = box(*BBOX)
    bld = ox.features_from_polygon(poly, tags={"building": True})
    bld = bld[bld.geometry.notna()].to_crs(epsg=CRS_M)
    bld = bld[bld.geometry.geom_type.isin(["Polygon", "MultiPolygon"])][["geometry"]]

    fac = ox.features_from_polygon(poly, tags=FACILITY_TAGS)
    fac = fac[fac.geometry.notna()].to_crs(epsg=CRS_M)

    def kind(row):
        if row.get("amenity") in ("fire_station", "hospital", "school"):
            return row["amenity"]
        if row.get("railway") in ("station", "subway_entrance"):
            return "metro"
        return None
    fac["kind"] = fac.apply(kind, axis=1)
    fac = fac[fac["kind"].notna()].copy()
    fac["geometry"] = fac.geometry.representative_point()
    fac = fac[["kind", "geometry"]]

    G = ox.graph_from_polygon(poly, network_type="drive")
    streets = ox.convert.graph_to_gdfs(G, nodes=False).to_crs(epsg=CRS_M)
    streets = streets[["geometry"]].copy()
    return bld, fac, streets


def main():
    print("DEM and datum")
    offset = mhhw_offset()
    dem, transform, crs = dem_window()
    print(f"  window {dem.shape}, MHHW +{offset} m over NAVD88")

    print("Scenario inundation (threshold, connectivity, depth)")
    extents = scenario_layers(dem, transform, crs, offset)

    print("Assets")
    parcels = load_parcels()
    buildings, facilities, streets = osm_layers()
    print(f"  parcels {len(parcels)}, buildings {len(buildings)}, "
          f"facilities {len(facilities)}, street segments {len(streets)}")

    print("Exposure by scenario")
    exposed_parcels = []
    rows = []
    for s in SCENARIOS:
        ext = extents[s].geometry.iloc[0]
        if ext is None:
            continue
        ep = parcels[parcels.intersects(ext)].copy()
        ep["scenario_m"] = s
        exposed_parcels.append(ep)
        eb = buildings[buildings.intersects(ext)]
        ef = facilities[facilities.within(ext)]
        es_len = streets.intersection(ext).length.sum()
        fac_counts = ef["kind"].value_counts().to_dict()
        rows.append({
            "scenario_m": s,
            "inundated_km2": round(extents[s].area.iloc[0] / 1e6, 3),
            "parcels_exposed": int(len(ep)),
            "assessed_value_exposed_usd": int(ep["assessed"].sum()),
            "buildings_exposed": int(len(eb)),
            "road_km_exposed": round(es_len / 1000, 2),
            "fire_stations": int(fac_counts.get("fire_station", 0)),
            "hospitals": int(fac_counts.get("hospital", 0)),
            "schools": int(fac_counts.get("school", 0)),
            "metro_stations": int(fac_counts.get("metro", 0)),
        })

    print("Writing GeoPackage")
    study = gpd.GeoDataFrame(geometry=[box(*BBOX)], crs=4326).to_crs(epsg=CRS_M)
    study.to_file(GPKG, layer="study_area", driver="GPKG")
    inund = pd.concat([extents[s] for s in SCENARIOS], ignore_index=True)
    gpd.GeoDataFrame(inund, crs=f"EPSG:{CRS_M}").to_file(
        GPKG, layer="inundation", driver="GPKG")
    if exposed_parcels:
        gpd.GeoDataFrame(pd.concat(exposed_parcels, ignore_index=True),
                         crs=f"EPSG:{CRS_M}").to_file(
            GPKG, layer="exposed_parcels", driver="GPKG")
    buildings.to_file(GPKG, layer="buildings", driver="GPKG")
    facilities.to_file(GPKG, layer="facilities", driver="GPKG")
    streets.to_file(GPKG, layer="streets", driver="GPKG")

    print("Basemap")
    w, s_, e, n = BBOX
    ctx.bounds2raster(w, s_, e, n, str(PROC / "basemap.tif"),
                      source=ctx.providers.CartoDB.Positron, ll=True, zoom=15)

    summary = {"study_area": "SW Waterfront, Wharf, Navy Yard, Buzzard Point",
               "mhhw_above_navd88_m": offset, "scenarios": rows}
    (PROC / "summary.json").write_text(json.dumps(summary, indent=2))
    print(json.dumps(rows, indent=2))
    print("Stage 2 complete.")


if __name__ == "__main__":
    main()
