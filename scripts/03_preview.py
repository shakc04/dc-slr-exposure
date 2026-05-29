"""
Stage 3: a quick three-panel preview of the scenarios from the depth rasters.

This is a check figure, not the deliverable. The deliverable is the QGIS print
layout. It exists to confirm the inundation hugs the water and grows sensibly
across the three scenarios, and to give the QGIS styling a reference.
"""

import json
from pathlib import Path

import numpy as np
import rasterio
import matplotlib.pyplot as plt
import matplotlib as mpl
import geopandas as gpd

ROOT = Path(__file__).resolve().parent.parent
PROC = ROOT / "data" / "processed"
GPKG = PROC / "dc_slr_exposure.gpkg"
OUT = ROOT / "layout"
OUT.mkdir(exist_ok=True)
SCENARIOS = [1, 2, 3]


def main():
    streets = gpd.read_file(GPKG, layer="streets").to_crs(4269)
    fig, axes = plt.subplots(1, 3, figsize=(15, 6))
    for ax, s in zip(axes, SCENARIOS):
        with rasterio.open(PROC / f"slr_depth_{s}m.tif") as ds:
            d = ds.read(1)
            ext = [ds.bounds.left, ds.bounds.right, ds.bounds.bottom, ds.bounds.top]
        d = np.ma.masked_where(d == -9999, d)
        streets.plot(ax=ax, color="#cccccc", linewidth=0.3)
        im = ax.imshow(d, extent=ext, origin="upper", cmap="Blues",
                       vmin=0, vmax=3.5)
        ax.set_title(f"+{s} m above MHHW")
        ax.set_axis_off()
    fig.colorbar(im, ax=axes, shrink=0.5, label="flood depth (m)")
    fig.suptitle("Sea level rise inundation, DC waterfront study area",
                 fontsize=13)
    fig.savefig(OUT / "preview_scenarios.png", dpi=150, bbox_inches="tight")
    plt.close(fig)
    print("preview written to layout/preview_scenarios.png")


def make_table():
    """An exposure summary table image for the print layout."""
    rows = json.loads((PROC / "summary.json").read_text())["scenarios"]

    def usd(v):
        return f"${v/1e9:.2f}B" if v >= 1e9 else f"${v/1e6:.0f}M"

    header = ["Scenario", "Inundated\n(km2)", "Parcels", "Assessed\nvalue",
              "Buildings", "Roads\n(km)", "Critical\nfacilities"]
    body = []
    for r in rows:
        fac = r["fire_stations"] + r["hospitals"] + r["schools"] + r["metro_stations"]
        body.append([f"+{r['scenario_m']} m", f"{r['inundated_km2']:.2f}",
                     str(r["parcels_exposed"]), usd(r["assessed_value_exposed_usd"]),
                     str(r["buildings_exposed"]), f"{r['road_km_exposed']:.1f}",
                     str(fac)])
    fig, ax = plt.subplots(figsize=(7.2, 1.5), dpi=300)
    ax.set_axis_off()
    t = ax.table(cellText=body, colLabels=header, loc="center", cellLoc="center")
    t.auto_set_font_size(False)
    t.set_fontsize(8)
    t.scale(1, 1.8)
    for (row, _), cell in t.get_celld().items():
        cell.set_edgecolor("#cccccc")
        if row == 0:
            cell.set_facecolor("#2c7fb8")
            cell.set_text_props(color="white", fontweight="bold")
    fig.savefig(OUT / "exposure_table.png", dpi=300, bbox_inches="tight",
                transparent=True)
    plt.close(fig)
    print("table written to layout/exposure_table.png")


def make_legend():
    """A horizontal depth color bar for the print layout."""
    fig, ax = plt.subplots(figsize=(3.4, 0.5), dpi=300)
    norm = mpl.colors.Normalize(vmin=0, vmax=3.5)
    cb = mpl.colorbar.ColorbarBase(ax, cmap=plt.get_cmap("Blues"), norm=norm,
                                   orientation="horizontal")
    cb.set_label("flood depth above ground (m)", fontsize=8)
    cb.ax.tick_params(labelsize=7)
    fig.savefig(OUT / "depth_legend.png", dpi=300, bbox_inches="tight",
                transparent=True)
    plt.close(fig)
    print("legend written to layout/depth_legend.png")


if __name__ == "__main__":
    main()
    make_table()
    make_legend()
