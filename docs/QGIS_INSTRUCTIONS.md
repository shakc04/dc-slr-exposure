# Building the QGIS project and the three-panel layout

The Python pipeline writes everything the map needs into `data/processed`: a
depth raster for each scenario (`slr_depth_1m.tif`, `slr_depth_2m.tif`,
`slr_depth_3m.tif`), the exposure GeoPackage `dc_slr_exposure.gpkg`, and the
basemap. Your job in QGIS is to style the depth rasters and compose the
three-panel print layout. `scripts/04_build_qgis.py` already does this end to
end, so these steps are the manual equivalent for anyone who would rather work
in the interface.

## 1. Project setup

1. Open QGIS, save a new project as `dc_slr_exposure.qgz` in the repository root.
2. Set the project CRS to EPSG:26985 (Project > Properties > CRS). This is the same NAD83 Maryland State Plane system as the companion cooling-access project, and the correct metric system for area and distance in the District.
3. Add `data/processed/basemap.tif` as the base layer.

## 2. Load and style the depth rasters

1. Add the three depth rasters from the GeoPackage folder: `slr_depth_1m.tif`, `slr_depth_2m.tif`, `slr_depth_3m.tif`.
2. Style each one the same way so the panels are comparable. Open Layer Properties > Symbology, set the render type to Singleband pseudocolor, band 1, and enter an interpolated color ramp from light to dark blue with these stops:

   | depth (m) | hex |
   |-----------|-----------|
   | 0 | `#deebf7` |
   | 1 | `#9ecae1` |
   | 2 | `#4292c6` |
   | 3.5 | `#08519c` |

   The nodata value is already set to -9999 in the rasters, so dry ground stays transparent and the basemap shows through.
3. Add `dc_slr_exposure.gpkg` and pull in `study_area` if you want a thin boundary outline. The `inundation`, `exposed_parcels`, `buildings`, `facilities`, and `streets` layers are available if you want to make a separate detail map.

## 3. Compose the three-panel layout

Project > New Print Layout, name it "DC SLR exposure panels", and set the page to A4 landscape.

1. Add three map frames of equal size, side by side, at the same extent covering the study area. The cleanest way to make each frame show only its own scenario is to set the visible layers in the panel, then in the map item properties tick Lock layers (and Lock layer styles), so toggling layers later does not disturb the other two frames. Frame one shows `slr_depth_1m` over the basemap, frame two `slr_depth_2m`, frame three `slr_depth_3m`.
2. Size the frames to the study area's aspect so the map fills each frame without large empty margins.
3. Add a label above each frame: "+1 m above MHHW", "+2 m above MHHW", "+3 m above MHHW".
4. Add a title at the top.

## 4. Legend, table, and finishing

1. Add the depth legend. A pseudocolor raster legend can be added through Add Item > Add Legend filtered to one depth layer, or use the prepared color bar at `layout/depth_legend.png` as a picture.
2. Add the exposure table. The prepared image is at `layout/exposure_table.png`; add it with Add Item > Add Picture. To build it natively instead, use Add Item > Add Table and type in the per-scenario counts from `data/processed/summary.json`.
3. Add a scale bar in meters linked to one of the map frames.
4. Add a one-line headline finding and a sources-and-method note, and put your name on it.
5. Export with Layout > Export as Image, PNG, 300 dpi, to `layout/dc_slr_exposure_panels.png`, and save the project.

## 5. Keep the paths relative

Confirm the layers point at the relative `data/processed` paths so the project opens for anyone who clones the repository. Project > Properties > General has the option to save paths relative to the project file.
