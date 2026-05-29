"""
Stage 4: assemble the QGIS project and export the three-panel print layout.

Builds dc_slr_exposure.qgz from the depth rasters and the GeoPackage, styles the
depth rasters with a graduated blue ramp, lays the three scenarios side by side
at one shared extent over the basemap, drops in the exposure table and depth
legend, and exports layout/dc_slr_exposure_panels.png. It is the scripted
equivalent of docs/QGIS_INSTRUCTIONS.md.

Run it with the Python that ships inside QGIS, for example on macOS:

    QGIS_PREFIX_PATH=/Applications/QGIS.app/Contents/MacOS \
    PYTHONPATH=/Applications/QGIS.app/Contents/Resources/python3.11/... \
    /Applications/QGIS.app/Contents/MacOS/python3.12 scripts/04_build_qgis.py
"""

import os
import json
from pathlib import Path

from qgis.core import (
    QgsApplication, QgsProject, QgsVectorLayer, QgsRasterLayer,
    QgsCoordinateReferenceSystem, QgsColorRampShader, QgsRasterShader,
    QgsSingleBandPseudoColorRenderer, QgsPrintLayout, QgsLayoutItemMap,
    QgsLayoutItemLabel, QgsLayoutItemPicture, QgsLayoutItemScaleBar,
    QgsLayoutPoint, QgsLayoutSize, QgsLayoutExporter, QgsUnitTypes,
)
from qgis.PyQt.QtGui import QFont, QColor

ROOT = Path(__file__).resolve().parent.parent
PROC = ROOT / "data" / "processed"
GPKG = PROC / "dc_slr_exposure.gpkg"
BASEMAP = PROC / "basemap.tif"
TABLE = ROOT / "layout" / "exposure_table.png"
LEGEND = ROOT / "layout" / "depth_legend.png"
QGZ = ROOT / "dc_slr_exposure.qgz"
OUT_PNG = ROOT / "layout" / "dc_slr_exposure_panels.png"
SCENARIOS = [1, 2, 3]

DEPTH_RAMP = [(0.01, "#deebf7"), (1.0, "#9ecae1"),
              (2.0, "#4292c6"), (3.5, "#08519c")]


def depth_layer(s):
    lyr = QgsRasterLayer(str(PROC / f"slr_depth_{s}m.tif"), f"+{s} m", "gdal")
    fn = QgsColorRampShader()
    fn.setColorRampType(QgsColorRampShader.Interpolated)
    fn.setColorRampItemList(
        [QgsColorRampShader.ColorRampItem(v, QColor(c), f"{v}") for v, c in DEPTH_RAMP])
    shader = QgsRasterShader()
    shader.setRasterShaderFunction(fn)
    lyr.setRenderer(QgsSingleBandPseudoColorRenderer(lyr.dataProvider(), 1, shader))
    return lyr


def add_picture(layout, path, x, y, w, h):
    if not Path(path).exists():
        return
    pic = QgsLayoutItemPicture(layout)
    pic.setPicturePath(str(path))
    pic.attemptMove(QgsLayoutPoint(x, y, QgsUnitTypes.LayoutMillimeters))
    pic.attemptResize(QgsLayoutSize(w, h, QgsUnitTypes.LayoutMillimeters))
    layout.addLayoutItem(pic)


def add_label(layout, text, x, y, w, h, size, bold=False, center=False):
    lab = QgsLayoutItemLabel(layout)
    lab.setText(text)
    f = QFont("Helvetica", size)
    f.setBold(bold)
    lab.setFont(f)
    if center:
        from qgis.PyQt.QtCore import Qt
        lab.setHAlign(Qt.AlignmentFlag.AlignHCenter)
    lab.attemptMove(QgsLayoutPoint(x, y, QgsUnitTypes.LayoutMillimeters))
    lab.attemptResize(QgsLayoutSize(w, h, QgsUnitTypes.LayoutMillimeters))
    layout.addLayoutItem(lab)


def main():
    prefix = os.environ.get("QGIS_PREFIX_PATH",
                            "/Applications/QGIS.app/Contents/MacOS")
    QgsApplication.setPrefixPath(prefix, True)
    app = QgsApplication([], False)
    app.initQgis()

    project = QgsProject.instance()
    project.setCrs(QgsCoordinateReferenceSystem(f"EPSG:26985"))

    base = QgsRasterLayer(str(BASEMAP), "Positron basemap", "gdal")
    study = QgsVectorLayer(f"{GPKG}|layername=study_area", "study", "ogr")
    depths = {s: depth_layer(s) for s in SCENARIOS}

    project.addMapLayer(base)
    project.addMapLayer(study)
    for s in SCENARIOS:
        project.addMapLayer(depths[s])

    extent = study.extent()

    layout = QgsPrintLayout(project)
    layout.initializeDefaults()
    layout.setName("DC SLR exposure panels")
    page = layout.pageCollection().page(0)
    page.setPageSize(QgsLayoutSize(297, 210, QgsUnitTypes.LayoutMillimeters))

    add_label(layout, "Sea level rise inundation and asset exposure, DC "
              "waterfront", 8, 6, 281, 9, 16, bold=True)

    # Size each panel to the study area's aspect so the map fills the frame.
    map_w, map_top = 90, 24
    map_h = map_w * extent.height() / extent.width()
    xs = [10, 104, 198]
    last_map = None
    for x, s in zip(xs, SCENARIOS):
        add_label(layout, f"+{s} m above MHHW", x, map_top - 6, map_w, 6, 10,
                  center=True)
        m = QgsLayoutItemMap(layout)
        m.attemptMove(QgsLayoutPoint(x, map_top, QgsUnitTypes.LayoutMillimeters))
        m.attemptResize(QgsLayoutSize(map_w, map_h, QgsUnitTypes.LayoutMillimeters))
        m.setCrs(QgsCoordinateReferenceSystem("EPSG:26985"))
        m.setExtent(extent)
        m.setLayers([depths[s], base])
        m.setBackgroundColor(QColor("#f2f2f2"))
        layout.addLayoutItem(m)
        last_map = m

    y = map_top + map_h + 8

    # Data-driven headline finding from the +2 m scenario.
    rows = {r["scenario_m"]: r for r in
            json.loads((PROC / "summary.json").read_text())["scenarios"]}
    r2 = rows[2]
    finding = (f"At +2 m above mean higher high water, an estimated "
               f"{r2['parcels_exposed']} parcels carrying "
               f"${r2['assessed_value_exposed_usd']/1e9:.1f} billion in assessed "
               f"value, {r2['buildings_exposed']} buildings, and "
               f"{r2['road_km_exposed']:.1f} km of road are inundated within the "
               f"study area.")
    add_label(layout, finding, 10, y, 277, 7, 9, bold=True)

    add_picture(layout, TABLE, 64, y + 12, 170, 170 * 1.5 / 7.2)
    add_picture(layout, LEGEND, 10, y + 14, 70, 10)

    sb = QgsLayoutItemScaleBar(layout)
    sb.setStyle("Single Box")
    sb.setLinkedMap(last_map)
    sb.setUnits(QgsUnitTypes.DistanceMeters)
    sb.setUnitLabel("m")
    sb.setNumberOfSegments(2)
    sb.setNumberOfSegmentsLeft(0)
    sb.setUnitsPerSegment(500)
    sb.attemptMove(QgsLayoutPoint(10, y + 28, QgsUnitTypes.LayoutMillimeters))
    layout.addLayoutItem(sb)

    add_label(layout,
              "Scenarios are 1, 2, and 3 m above mean higher high water; a land "
              "cell is inundated when its NAVD88 elevation is at or below the "
              "scenario level and connected to tidal water. Sources: NOAA Office "
              "for Coastal Management sea level rise DEM, NOAA tidal datums "
              "(station 8594900), DC Open Data parcels, OpenStreetMap.   "
              "Sakthi Chandramohan",
              8, 201, 281, 6, 7)

    project.writeEntryBool("Paths", "/Absolute", False)
    project.write(str(QGZ))
    print(f"wrote {QGZ.name}")

    if OUT_PNG.exists():
        OUT_PNG.unlink()
    exporter = QgsLayoutExporter(layout)
    settings = QgsLayoutExporter.ImageExportSettings()
    settings.dpi = 300
    res = exporter.exportToImage(str(OUT_PNG), settings)
    print("export result code:", res, "->", OUT_PNG.name)

    app.exitQgis()


if __name__ == "__main__":
    main()
