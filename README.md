# Sea level rise inundation and asset exposure on the Washington, D.C. waterfront

This project asks a concrete question about the southwest and Anacostia waterfront of the District of Columbia, namely which parcels, buildings, roads, and critical facilities are inundated under sea level rise scenarios of one, two, and three meters above mean higher high water, and how the exposure accumulates as the water climbs from one scenario to the next. It is the raster and terrain companion to a vector-based study of cooling-center access during extreme heat, [dc-cooling-access](https://github.com/shakc04/dc-cooling-access), and the two together are meant to read as a single line of work on climate exposure in the District rather than as two unrelated maps, which is why this project deliberately reuses the same projection and the same part of the city.

The study area is small on purpose, covering the Southwest Waterfront, The Wharf, Navy Yard, and Buzzard Point, because a focused area keeps the raster processing fast and produces a map a reader can actually inspect, where a citywide sheet would lose the waterfront detail entirely.

## The data

Four sources, all public and all free, support the analysis. The elevation surface is the [NOAA sea level rise DEM for the District](https://coast.noaa.gov/slrdata/), a three-meter grid that the Office for Coastal Management built for its Sea Level Rise Viewer, referenced vertically to NAVD88 in meters and hydro-flattened so that open water carries a sentinel value instead of a real elevation. The tidal datums come from the [NOAA gauge at Washington, D.C., station 8594900](https://tidesandcurrents.noaa.gov/datums.html?id=8594900), which is where the height of mean higher high water relative to NAVD88 is read. The parcels, with their use code and total assessed value, come from the [DC Open Data Owner Polygons layer](https://opendata.dc.gov/), queried by bounding box so that only the waterfront is pulled. The buildings, the road network, and the critical facilities, meaning fire stations, hospitals, schools, and Metro stations, come from [OpenStreetMap](https://www.openstreetmap.org), as does the water body used to seed the connectivity step.

## Method

The project coordinate reference system is EPSG:26985, the NAD83 Maryland State Plane zone in meters, which is the same system used in the cooling-access project and the correct planimetric system for measuring areas and distances in the District, so the asset areas and the road lengths reported here are computed on projected coordinates in meters, which is the whole point of fixing the projection before measuring anything.

The DEM is referenced to NAVD88, while the scenarios are expressed as height above mean higher high water, so the first step is to tie the two vertical references together. At the Washington gauge, mean higher high water sits 0.54 meters above NAVD88, and that figure is read from the NOAA datums rather than assumed, so a land cell is under water in a given scenario when its NAVD88 elevation is at or below 0.54 meters plus the rise, which is to say at or below 1.54, 2.54, and 3.54 meters for the one, two, and three meter scenarios. Skipping this conversion, or treating the DEM as though it were already referenced to the tidal datum, would shift every threshold by roughly half a meter, which is the single most common way an inundation map of this kind goes quietly wrong.

A plain elevation threshold is not enough on its own, because it floods every low-lying cell whether or not the rising water can actually reach it, so a depression sitting behind higher ground gets painted as inundated when it would in fact stay dry. The analysis therefore adds a hydrologic connectivity step, in which the cells below each scenario level are kept only where they form a region that is physically connected to the existing tidal water, found by labeling connected components of the flooded surface and discarding any component that does not touch the water body. This connectivity step is the difference between a defensible inundation surface and the naive bathtub model, and it is the part of the method most worth being able to explain.

Each surviving cell is then assigned a depth, the scenario water level minus the ground elevation, so the output is a depth-of-flooding raster instead of a flat in-or-out mask, and the inundation extent is vectorized from it. Exposure is the intersection of those extents with the asset layers, counting the parcels touched and summing their assessed value, counting and measuring the building footprints, measuring the inundated length of road, and counting the critical facilities that fall inside each extent.

## What the analysis finds

Exposure climbs steadily across the three scenarios, which is the expected shape for a waterfront that grades gently up from the channel. At one meter above mean higher high water an estimated 68 parcels, holding roughly 2.7 billion dollars in assessed value, and 21 buildings sit within the connected inundation, across about 0.30 square kilometers. At two meters the figure rises to 127 parcels, about 3.1 billion dollars, 91 buildings, and just under a kilometer of road, across 1.05 square kilometers. At three meters it reaches 210 parcels, roughly 5.2 billion dollars in assessed value, 164 buildings, 4.2 kilometers of road, and the first inundated fire station, across 1.75 square kilometers. The concentration of assessed value at even the lowest scenario reflects the high-value mixed-use development along The Wharf, where a small number of large parcels carry most of the dollar exposure, which is itself a useful thing for the map to surface.

## Reproducing the analysis

The analysis runs in three Python stages and a fourth that builds the QGIS layout, and unlike the companion project it needs no API key, since every source is open. The environment is created with the pinned requirements,

    python3.13 -m venv .venv
    source .venv/bin/activate
    pip install -r requirements.txt

and the stages are run in order,

    python scripts/01_download.py
    python scripts/02_process.py
    python scripts/03_preview.py

which download the DEM, the tidal datum offset, and the parcels into `data/raw`, build the depth rasters and the exposure GeoPackage in `data/processed`, and render the preview figure and the layout assets into `layout`. The print layout is then built by `scripts/04_build_qgis.py`, which runs under the Python that ships inside QGIS, styles the depth rasters, lays the three scenarios side by side over the basemap, drops in the exposure table and the depth legend, writes `dc_slr_exposure.qgz`, and exports `layout/dc_slr_exposure_panels.png`. The same steps done by hand in the QGIS interface are written out in `docs/QGIS_INSTRUCTIONS.md`.

## Limitations

The result is an estimate and depends on its assumptions in ways worth stating. The scenarios are framed as one, two, and three meters above mean higher high water rather than as projections tied to a particular year, because mainstream projections for the District through 2100 fall well below three meters, so the upper scenario should be read as a stress test, not a forecast. A parcel is counted as exposed when any part of it is inundated, so the assessed-value totals are the value of parcels the water touches, not the value of the flooded portion alone, which overstates dollar exposure where a large parcel is only partly wet. The vertical offset between mean higher high water and NAVD88 is taken as a single value from the Washington gauge and applied across the small study area, which is reasonable over this distance but would need a spatially varying surface over a larger one. The DEM is a three-meter grid, so features narrower than a few meters, including sea walls and flood barriers, may not be fully resolved, and the connectivity step depends on the DEM correctly marking the water body. Building footprints and facility locations from OpenStreetMap are very complete here but are not guaranteed to be exhaustive. None of these caveats changes the basic shape of the finding, but each is a place where the estimate could be tightened.

## Contents of the repository

The `scripts` folder holds the four pipeline stages, `data/processed` holds the depth raster for each scenario, the exposure GeoPackage, and the basemap, `docs` holds the step-by-step QGIS instructions, `layout` holds the preview figure, the table and legend assets, and the exported three-panel print layout, and `dc_slr_exposure.qgz` is the QGIS project itself, which opens against relative paths so that anyone who clones the repository can reproduce the map.
