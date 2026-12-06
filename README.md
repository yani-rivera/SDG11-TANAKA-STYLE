# Tanaka pipeline: illuminated contours in pure Python

Builds a Tanaka-style (illuminated contour) map from a DEM. It needs no GIS software and works the same on Windows, macOS and Linux.

Each contour segment is coloured by which way it faces the light: light where the slope faces the light source, dark where it faces away. Width grows with how directly the slope faces towards or away from the light.

## Install

### Recommended: conda environment (Windows, macOS, Linux)

The pipeline runs in its own conda environment, built only from **conda-forge**. That keeps it separate from your `base` environment and other projects, and conda-forge ships rasterio/GDAL ready to use on every OS.

You need [Miniforge](https://github.com/conda-forge/miniforge) (or Anaconda/Miniconda). Then, from the project folder:

```bash
conda env create -f environment.yml
conda activate tanaka
```

Check that it works:

```bash
python -c "import rasterio, scipy, matplotlib, contourpy, yaml, cmcrameri, colorspacious; print('ok')"
```

To update the environment after `environment.yml` changes:

```bash
conda env update -f environment.yml --prune
```

To remove it:

```bash
conda deactivate
conda env remove -n tanaka
```

> **Don't mix pip into this environment.** Installing or upgrading packages with `pip` on top of conda packages can leave SciPy, NumPy or GDAL with mismatched compiled parts (for example `ImportError: cannot import name '_spropack'`). If that happens, remove the environment and create it again with the commands above.

### Recording the exact versions

`environment.yml` sets minimum versions. To record the exact versions you ran with, for a release or a paper:

```bash
conda env export --no-builds > environment.lock.yml
```

Others can recreate that exact environment with `conda env create -f environment.lock.yml`. Each run's `provenance.json` also records the package versions it used.

### Alternative: pip

If you don't use conda, use a fresh virtual environment (not your system Python):

```bash
python -m venv .venv
source .venv/bin/activate        # Windows: .venv\Scripts\activate
pip install -r requirements.txt
```

Use one or the other for an environment. In a conda environment, install new packages with
conda-forge, not pip: pyogrio and rasterio must share the same GDAL/PROJ, and a pip-installed
pyogrio next to a conda rasterio fails with "Could not correctly detect PROJ data files"
(fix: `pip uninstall -y pyogrio shapely && conda install -c conda-forge pyogrio shapely`).

## Run

Activate the environment first (`conda activate tanaka`), then:

```bash
python scripts/run.py                      # uses config/config.yaml and its area_id
python scripts/run.py --area SPS           # another city from catalogs/areas.csv
python scripts/run.py --refresh-dem        # download the DEM again
python scripts/run.py --config config/config_sps_purple.yaml            # another config file
python scripts/run.py --config config/config_sps_purple.yaml --area SPS # options combine
```

### Offline test

```bash
python tests/make_synthetic_dem.py data/raw/synthetic_dem.tif
python tests/make_synthetic_boundaries.py data/raw/synthetic_adm1.gpkg
python scripts/run.py --config tests/config_synthetic.yaml     # writes to output/tests/, with the poster check
```

## Change the config

Everything about a map is set in a YAML config; `scripts/run.py` only picks which config
(`--config`) and which city (`--area`). Keep `config/config.yaml` as your base, and make a
copy for each variation: change only what you are testing, then run the copy.

```bash
cp config/config.yaml config/config_sps_purple.yaml
# edit the copy, then:
python scripts/run.py --config config/config_sps_purple.yaml --area SPS
```

Each run writes to its own `output/<run_id>/` folder, so nothing is overwritten;
`provenance.json` keeps the full config and `output/run_log.csv` records which config made
each map.

### Common changes

| I want to… | Change |
|---|---|
| map another city | `area_id: SPS` (or `--area SPS`); cities live in `catalogs/areas.csv` (see Add a city) |
| change the palette | `render.fill_colormap: custom:atardecer_tegus` or `crameri:bamako` (see Palettes) |
| invert the palette | `render.fill_colormap: {spec: custom:atardecer_tegus, reverse: true}` |
| stronger / softer shadow | `shadow.layers` values (see Shadow strength) |
| paper-layer look | `shadow.mode: terrace` |
| no shadow | `shadow.mode: none` |
| more / fewer contour lines | `contours.interval_m` (smaller = more lines), or `auto` |
| calmer lines | raise `preprocess.smooth_sigma_px` |
| light from another side | `tanaka.light_azimuth_deg` (315 = NW, 270 = W, 225 = SW) |
| stronger Tanaka contrast | widen `tanaka.width_min` / `width_max` |
| line colours | `tanaka.light_color` / `dark_color`, or `lines_from_palette: true` with a custom tanaka palette |
| background / title colour | `render.background`, `render.title_color` |
| bigger poster / sharper image | `render.figure_width_in`, `render.dpi` |
| PDF or SVG too | `render.formats: [png, pdf, svg]` |
| hide the legend, scale bar or north star | `render.color_scale: {show: false}` (same for `scale_bar`, `north_star`) |
| move or soften the north star | `render.north_star: {corner: top-left, opacity: 0.85, size: 0.09}`; `place: header` puts it outside the map, in the title band |
| colour-blind / phone check | `render.poster_check: true` |
| deliver the contour lines as GIS data | `export.formats: [gpkg]` and/or `[geojson]` (see GIS layers) |
| background and title colours chosen from the palette | `render.background: auto-light` (or `auto-dark`, `auto`) and `render.title_color: auto` |
| a light, cream-paper poster | `--config config/config_cream.yaml` (palette `custom:crema_salvia`) |
| a poster to edit in Affinity / Illustrator / Inkscape | `render.formats: [png, pdf, svg]` (see Edit the poster) |
| a readable summary of the run (settings, credits, licences, citation) | on by default: `report_<area>.pdf` (see Run report) |
| an interactive version | on by default: `tanaka_<area>.html` in the run folder (see Interactive viewer) |
| roads in the viewer | `roads.show`, `roads.classes` (add `residential` for streets) |
| add an elevation graph | `render.elevation_graph: {show: true, kind: profile}` (see Elevation graph) |
| use my own DEM | `dem.source: local`, `dem.local_path` and `dem.local_origin` (where it was obtained; required) |

### All options

| Key | Default | What it does |
|---|---|---|
| `area_id` | `TGU` | City to map, a row in the catalog. `--area` overrides it. |
| `areas_catalog` | `catalogs/areas.csv` | Cities: title, subtitle, bounding box, UTM EPSG, optional `interval_m`. |
| `dem.source` | `copernicus` | `copernicus` (reads only the window needed over HTTPS) or `local`. |
| `dem.local_path` | `data/raw/dem.tif` | Your GeoTIFF when `source: local` (any CRS; it is reprojected). |
| `dem.local_origin` | required for `local` | Where the GeoTIFF was obtained: `name`, `url` (required), `obtained`, `license`, `credit`. |
| `dem.copernicus_url_template` | AWS GLO-30 | Tile URL pattern. Leave as is. |
| `dem.cache_dir` | `data/raw` | Where downloaded DEM windows are cached. |
| `dem.resolution_m` | `30` | Working resolution in metres. |
| `preprocess.smooth_sigma_px` | `1.5` | Gaussian smoothing before contouring (`0` = off). |
| `contours.interval_m` | `50` | Contour spacing in metres, or `auto`. A catalog `interval_m` overrides it for that city. |
| `contours.auto.target_spacing_mm` | — | With `auto`: gap between lines on the printed map. |
| `contours.auto.slope_percentile` | — | With `auto`: which slope counts as "typical". |
| `contours.auto.nice_values` | — | With `auto`: round intervals to choose from, e.g. `[10, 20, 25, 50, 100]`. |
| `contours.min_vertices` | `6` | Drops tiny contour fragments. |
| `contours.extra_levels_m` | `[]` | Extra contour lines at these heights, e.g. `[25, 50]` on a flat valley floor the regular interval leaves blank. Lines only (no extra colour bands). |
| `tanaka.light_azimuth_deg` | `315` | Direction the light comes from. |
| `tanaka.light_color` | `#f4f1e8` | Lines facing the light. |
| `tanaka.dark_color` | `#1b2433` | Lines facing away from the light. |
| `tanaka.lines_from_palette` | `false` | `true`: take both line colours from a custom `kind: tanaka` palette. |
| `tanaka.width_min` / `width_max` | `0.15` / `0.9` | Line width range (points); wider range = stronger effect. |
| `shadow.mode` | `lines` | `none`, `lines` (under each contour) or `terrace` (stepped paper layers; slower). |
| `shadow.layers` | 2 layers | Each: `color`, `alpha`, `distance_pt`, `softness_steps`, `width_scale`. |
| `render.fill_colormap` | hex list | Hex list, palette name, or `{spec, ramp_range, n, reverse}`. |
| `render.poster_check` | `false` | Adds colour-blind, greyscale and phone views in `checks/`. |
| `render.fill_alpha` | `1.0` | Opacity of the colour fill (`none`/`lines` modes; `terrace` fills are opaque). |
| `render.sea_colors` | off | For land-and-sea palettes (bathymetry): the number of colours at the start of `fill_colormap` that are sea. They cover only the bands below 0 m and the rest only the bands above, so the coast falls exactly at sea level, whatever the depth and height range. Without it the colours spread evenly and low land can come out blue. |
| `labels` | off | `{show: true, max: 3, places: [city, town]}`: the few most important towns from OpenStreetMap (by population, then city before town) as a dot and a name with a halo. Cached per area box; OSM credit added to the poster; names and OSM ids in provenance. |
| `render.water` | off | `{show: true, color: <hex>, max_m: 0}`: cells at or below `max_m` (the sea is 0 m in Copernicus GLO-30, and open sea with no tile, which arrives as no-data, is set to 0 m) drawn in one flat colour, the poster background unless you set `color`; no contours on them, but the coast keeps a Tanaka-shaded coastline (`coastline: false` to drop it); the viewer reads them as "Water". For coastal maps, so the sea is not the colour of the lowest land. |
| `render.background` | `#2b3a42` | Poster background, header and footer. |
| `render.title_color` | `#f4f1e8` | Title, subtitle, legend and credits text. |
| `render.figure_width_in` | `10` | Poster width in inches (height follows the map). |
| `render.dpi` | `300` | Image resolution. |
| `render.formats` | `[png]` | Any matplotlib format, e.g. `png`, `pdf`, `svg` (`terrace` makes heavy vector files). |
| `render.credits` | Copernicus | Credit line in the footer (palette credit is added automatically). |
| `render.color_scale` | shown | `{show, label, width_frac}`; label default "Elevation (m)", width default 0.32 of the poster. |
| `render.scale_bar` | shown | `{show, fraction}`; bar length as a share of map width (default 0.2, rounded to a nice number). |
| `render.elevation_graph` | off | Graph under the map: `show`, `kind` (`profile`/`histogram`), `height_in`, `profile: {line, azimuth_deg, samples, show_on_map}`, `histogram: {style, unit}`. See Elevation graph. |
| `export.formats` | `[gpkg]` | `gpkg` (one file, all layers, UTM) and/or `geojson` (one file per layer, WGS84). `[]` = no vector output. |
| `export.layers` | contours, bands, tanaka | Which layers: `contours`, `bands`, `tanaka`, `profile`. |
| `export.index_every` | `5` | Every Nth contour gets `index_contour = 1`. |
| `export.geojson_decimals` | `6` | Coordinate decimals in GeoJSON (6 ≈ 10 cm). |
| `render.background` | `#2b3a42` | A hex colour, or `auto-light` (paper tinted by the palette's lightest colour), `auto-dark` (deep shade of its darkest), `auto` (whichever contrasts more with the map). |
| `render.title_color` | `#f4f1e8` | A hex colour, or `auto`: dark ink or light text, whichever contrasts more with the background (at least 7:1). |
| `render.font_family` | `DejaVu Sans` | Poster font (ships with matplotlib, same on every OS). |
| `render.editable.rasterize_shadows` | `true` | In PDF/SVG, flatten only the soft shadows to an image; lines and text stay vector. |
| `report.make` | `true` | Write the PDF run report. |
| `report.map_license` | `CC BY 4.0` | Licence stated for the maps and data of each run. |
| `report.author` | from CITATION.cff | Author named in the report. |
| `viewer.make` | `true` | Write the interactive HTML. |
| `viewer.max_px` | `2000` | Longest side of the map image in the viewer. |
| `viewer.value_px` | `600` | Detail of the tap-to-read elevation grid. |
| `viewer.contours` | `true` | Contour-line overlay in the viewer. |
| `roads.show` / `roads.source` | `true` / `osm` | Roads in the viewer: OpenStreetMap via Overpass (cached) or a local GeoJSON (`roads.local_path`). |
| `roads.classes` | motorway … tertiary | OpenStreetMap highway classes to include. |
| `render.north_star` | shown | `{show, size}`; size as a share of map width (default 0.09). |
| `palettes.library` | `catalogs/palettes_custom.yaml` | Your saved palettes. |
| `palettes.checks` | — | Optional thresholds: `min_line_contrast`, `min_lightness_span`. |
| `output.dir` | `output` | Where run folders go. |
| `output.run_log` | `output/run_log.csv` | One row per run. |

## Elevation graph

An optional graph in a band under the map. It is drawn from the same prepared DEM as the
map (reprojected and smoothed), so it matches the poster, and its numbers are saved in the
run folder as CSV (utf-8-sig) for use in QGIS or a spreadsheet.

```yaml
render:
  elevation_graph:
    show: true
    kind: profile           # profile | histogram
    height_in: 1.8          # height of the graph band (the poster grows by this much)
    profile:
      line: auto            # through the centre of the map, at azimuth_deg
      azimuth_deg: 90       # 0 = north-south, 90 = west-east, 45 = SW-NE...
      # line: {from: [-87.98, 14.40], to: [-87.95, 14.58]}   # your own line, lon/lat (WGS84)
      samples: 600
      show_on_map: true     # dashed A-A' line on the map
    histogram:
      style: bars           # bars | lollipop
      unit: percent         # percent | km2
```

- **profile**: a cross-section from A to A′, filled with the map colours. Good for valleys:
  put the line across the valley, not along it. The vertical exaggeration is printed under
  the graph, because a profile is always stretched to fit. Output: `profile_<area>.csv`
  (distance, elevation, lon, lat). Both ends of a given line must be inside the map.
- **histogram**: how much of the area lies in each elevation band, one band per contour
  interval, coloured like the map. Shows at a glance whether a place is mostly valley
  floor, slopes or high ground. Output: `histogram_<area>.csv` (band, km², %).

A wrong setting (e.g. `kind: wiggle`) stops the run before anything is downloaded.
`provenance.json` records the line ends, length and elevation range, or the histogram
settings, under `stats.elevation_graph`.

## Run report

Every run also writes `report_<area>.pdf`, a plain-language summary to keep with the maps
or hand to someone: the outputs and what each is for; the area, projection and grid; the
elevation data, its sources and file hash; every setting (contour interval, smoothing,
light, palette and its accessibility check, shadows, graph, GIS layers, viewer, poster);
how to reproduce the run (command, config hash, git commit, Python and package versions);
the credits and licences; and how to cite. It is built from the same record as
`provenance.json`, so the two always agree.

The author, the software licence and the citation (title, version, DOI, repository) come
from `CITATION.cff`, so keep it current. The licence for the maps and data is
`report.map_license` (default CC BY 4.0); the data credits (Copernicus DEM, palette
authors, OpenStreetMap roads) are always listed, because reuse must keep them.

## Edit the poster (Affinity, Illustrator, Inkscape)

```yaml
render:
  formats: [png, pdf, svg]
  font_family: DejaVu Sans
  editable:
    rasterize_shadows: true
```

- **SVG** keeps every part as a **named layer**: `background`, `hypsometric_fill` (or
  `terraces_and_shadows`), `shadows`, `contours_dark`, `contours_light`, `profile_line`,
  `scale_bar`, `north_star`, `color_scale`, `elevation_graph`, `title`, `subtitle`,
  `credits`. Text stays real text, so the title, subtitle and credits can be retyped.
  Open the SVG when you want to restyle layers.
- **PDF** embeds the fonts as TrueType (editable text) and is the best file for print.
- **Shadows**: with `rasterize_shadows: true` only the soft shadows become an image inside
  the file (thousands of semi-transparent copies would make the file huge and slow); the
  contour lines, legend, text and furniture stay vector. Set it to `false` for everything
  vector (on the test DEM: SVG 33 MB instead of 5 MB).
- **Font**: to edit text, the editor needs the font installed. DejaVu Sans ships with
  matplotlib; install it from the folder this prints, or from dejavu-fonts.github.io:
  `python -c "import matplotlib, os; print(os.path.join(matplotlib.get_data_path(), 'fonts', 'ttf'))"`
- Dark and light Tanaka lines are separate layers, so you can recolour or thicken each
  side on its own.

## Interactive viewer

Every run also writes `tanaka_<area>.html`, one self-contained file:

- the Tanaka map, drawn by the same code as the poster, with pan and zoom (drag, scroll,
  pinch, the buttons, or the keyboard: arrows, `+`/`-`, `0`)
- tap or click (or Enter) to read the elevation at a point
- switchable overlays: roads, contour lines (index contours stronger; hover shows the
  height), the A–A′ profile line
- the profile or histogram chart, the elevation legend and a scale bar that follows the zoom
- links to the run's files (keep the HTML in the same folder as them, e.g. on GitHub Pages)

It loads nothing from the internet: the map image, elevations, lines and charts are
embedded, there are no external scripts, fonts or map tiles, and a Content-Security-Policy
allows only the page's own script and style. Roads come from OpenStreetMap once, at run
time, and are embedded as lines, so they match the map exactly (online tiles would use a
different projection and call an outside server for every visitor).

## GIS layers (contour lines and more)

Every run can also deliver the map as data, so it can be opened, restyled and reused in
QGIS or any GIS:

```yaml
export:
  formats: [gpkg, geojson]
  layers: [contours, bands, tanaka, profile]
  index_every: 5
```

| Layer | Geometry | Fields |
|---|---|---|
| `contours` | line per contour | `elev_m`, `interval_m`, `index_contour` (1 every Nth line), `length_m` |
| `bands` | polygon per elevation band (holes kept) | `elev_min_m`, `elev_max_m`, `fill_hex` (the poster's colour), `area_km2` |
| `tanaka` | the styled segments | `elev_m`, `facing` (−1 away from the light … +1 towards it), `lit` (1/0), `color_hex`, `width_pt` |
| `profile` | the A–A′ line (when the profile graph is on) | `name`, `length_m`, `elev_min_m`, `elev_max_m` |
| `extent` | the map frame (the box on the locator map) | `area_id`, `title`, `area_km2` |

- **`gpkg`**: `tanaka_<area>.gpkg`, all layers in one file, in the map's UTM CRS (metres),
  so lengths and areas are true. Best for QGIS.
- **`geojson`**: `tanaka_<area>_<layer>.geojson`, one file per layer, in WGS84 lon/lat as the
  GeoJSON standard (RFC 7946) requires. Best for web maps. The `tanaka` layer is large
  (tens of thousands of segments); leave it out of `layers` if you only need the lines.

The lines are the same ones drawn on the poster, from the same reprojected and smoothed
DEM. To rebuild the Tanaka look in QGIS: style the `tanaka` layer with a data-defined
stroke colour from `color_hex` and a data-defined width from `width_pt` (unit: points),
over `bands` filled from `fill_hex`.

## Locator map (where the area is)

A small map of the country, with the departments, the department(s) the map falls in
filled, and the map frame marked. Drawn by the same function each time, so all match:

- an **inset** on the poster, in the corner you choose (named layer `locator` in the SVG/PDF);
- a **standalone figure** `locator_<area>.<formats>` with the poster's colours, for the
  Zenodo record, a paper or a lesson;
- a **locator in the interactive viewer**, in the same corner: small at first, tap or click
  to enlarge (Escape or a second tap shrinks it), with a "Locator map" switch in the panel.
  It is a picture embedded in the page, so it works offline like the rest of the viewer.

It needs a **local boundary file** (GeoPackage, shapefile or GeoJSON, any CRS). For Honduras,
OCHA COD-AB administrative level 1 (departments) from HDX works well. As with a local DEM,
the run stops unless you say where the file came from (`origin.name` and `origin.url`); the
origin and the file's SHA-256 go to `provenance.json` and the run report, and the credit
goes on the poster.

```yaml
locator:
  show: true                # inset on the poster
  corner: top-left          # top-left | top-right | bottom-left | bottom-right
  size: 0.24                # inset width, share of the map width
  standalone: true          # also write locator_<area>.png/.pdf/.svg
  viewer:                   # in the interactive viewer; empty = same as show
  highlight: auto           # auto | overlap | none | "Intibucá" | ["Comayagua", "Intibucá"]
  places: [{name: Tegucigalpa, lon: -87.2068, lat: 14.0723}]
  boundaries:
    path: data/local/hnd_adm1.gpkg
    layer:                  # if the file has several layers
    name_field: ADM1_ES     # empty: guessed (ADM1_ES, shapeName, NAME_1, ...)
    origin:
      name: OCHA COD-AB Honduras, administrative level 1
      url: <the HDX page you downloaded it from>
      obtained: 2026-12-05
      license: <as stated on HDX>
      credit: "Boundaries: OCHA COD-AB"
```

- `highlight: auto` fills the department that holds the centre of the map. Names are matched
  exactly as written in the file, accents and Ñ included (only upper/lower case is ignored).
- `highlight` takes names from the boundary file, so with an admin-1 file use departments
  ("Ocotepeque"), not municipalities.
- `label_short` writes short labels instead of full names, and `highlight` accepts them
  too. For Honduras, the ISO 3166-2 codes:
  ```yaml
  label_short: {"Atlántida": AT, "Choluteca": CH, "Colón": CL, "Comayagua": CM,
                "Copán": CP, "Cortés": CR, "El Paraíso": EP, "Francisco Morazán": FM,
                "Gracias a Dios": GD, "Islas de la Bahía": IB, "Intibucá": IN,
                "Lempira": LE, "La Paz": LP, "Ocotepeque": OC, "Olancho": OL,
                "Santa Bárbara": SB, "Valle": VA, "Yoro": YO}
  ```
  Keys must match the names in the boundary file (accents included).
- `label_max_chars` (default 24) and `label_max_lines` (default 2): long captions wrap onto
  a second line; only if they still don't fit are they left out (the fill stays).
- `viewer: true` puts the locator in the viewer even with `show: false` (no poster inset);
  `viewer: false` keeps it out of the viewer. `viewer_px` (default 560) sets its sharpness.
- Very small map frames get a ring around them so they are easy to find.
- The view covers the main land and nearby islands; far, tiny islands (e.g. Islas del Cisne)
  are drawn but do not widen the view. Set `extent: [west, south, east, north]` to choose it.
- Delete the `locator` block to switch it off (templates for other countries have none).

## Palettes

`render.fill_colormap` takes a hex list as before, or a palette name:

```yaml
render:
  fill_colormap: crameri:bamako
  # fill_colormap: {spec: crameri:oleron, ramp_range: [0.55, 0.95], n: 9, reverse: false}
  # fill_colormap: custom:pinar_amanecer
tanaka:
  lines_from_palette: true      # a custom kind: tanaka palette also sets the line colours
```

| source | example | notes |
|---|---|---|
| `crameri` | `crameri:bamako` | Scientific Colour Maps. `oleron`, `bukavu`, `fes` split land and water |
| `cmocean` | `cmocean:topo` | oceanography |
| `colorcet` | `colorcet:CET_L2` | Kovesi CET maps |
| `matplotlib` | `matplotlib:cividis` | viridis family |
| `colorbrewer` | `colorbrewer:YlGnBu_9` | name + number of classes |
| `carto` | `carto:Teal_7` | CARTOColors |
| `tol` | `tol:iridescent` | Paul Tol (hex transcribed from his technical note) |
| `custom` | `custom:pinar_amanecer` | your library, `catalogs/palettes_custom.yaml` |

For Tanaka, trim the ends of a ramp (`ramp_range`, e.g. `[0.15, 0.80]`) so the light and
dark lines still stand out on the highest and lowest ground.

### Invert a palette

Use the long form with `reverse: true`. It works for scientific and custom palettes
(custom colours are flipped exactly, no resampling); with `ramp_range`, the trim is applied
first, then the flip.

```yaml
render:
  fill_colormap: {spec: custom:atardecer_tegus, reverse: true}
  # fill_colormap: {spec: crameri:bamako, ramp_range: [0.15, 1.0], reverse: true}
```

`reverse` flips only the fill. The light and dark line colours stay as they are, so after
inverting check that the light lines still show on the lightest ground; if they fade, trim
the light end with `ramp_range`. Use `reverse: true`, not `_r` names (they are not listed).
Preview first: `python scripts/palettes_cli.py show custom:atardecer_tegus --reverse --tanaka`.

`lines_from_palette: true` only works with custom `kind: tanaka` palettes (they carry line
colours); with a scientific palette set it to `false`, or the run stops.

A wrong name stops the run before anything is downloaded. A scientific palette is credited
on the map ("Colours: …"), and `provenance.json` records the spec, the package version, the
citation and an accessibility check: lightness order and span, colour-vision deficiency
(Machado et al. 2009, via colorspacious), and the contrast of the light and dark lines
against the ground. The check warns; it never stops a run.

`render.poster_check: true` adds `checks/` to the run: the map as designed, with
deuteranopia, protanopia and tritanopia, in greyscale and at phone width, plus the
phone-size image to open at 100 %.

### Browse, check and save palettes

```bash
python scripts/palettes_cli.py list                       # all palettes + output/palettes/palette_catalog.csv
python scripts/palettes_cli.py show crameri:bamako --tanaka   # proof sheet with Tanaka defaults
python scripts/palettes_cli.py check custom:arrecife
python scripts/palettes_cli.py create --name "Cañada" --kind tanaka \
    --colors "#304b3b" "#7d9471" "#cfc6a4" --light "#fff6e0" --shadow "#15221b"
python scripts/palettes_cli.py create --name oleron_tierra --from crameri:oleron --range 0.55 0.95 --n 7 --kind tanaka
python scripts/palettes_cli.py poster output/<run_id>/tanaka_TGU.png   # any PNG/JPG, e.g. finished in Affinity
```

Saved names keep accents and Ñ (`cañada` and `canada` are different palettes); an existing
name is replaced only with `--force`. Settings and thresholds: `config/palettes.yaml`.

## Layout

```
README.md
CHANGELOG.md              what changed in each version
CITATION.cff              how to cite this software
environment.yml           conda environment (conda-forge)
requirements.txt          pip alternative
catalogs/areas.csv        area_id, title, subtitle, bbox (WGS84), UTM EPSG, optional interval_m (utf-8-sig)
catalogs/palettes_custom.yaml  your saved palettes (utf-8, keeps Ñ)
config/config.yaml        all parameters (no place names)
config/palettes.yaml      palette tool settings and check thresholds
data/raw/                 DEM cache (not versioned)
output/<run_id>/          map + provenance.json; output/run_log.csv (not versioned)
scripts/run.py            orchestrates the steps
scripts/tanaka_pipeline/
  config.py               config + catalog loading
  fetch_dem.py            Copernicus GLO-30 window or local GeoTIFF
  preprocess.py           reproject to UTM, fill gaps, Gaussian smoothing
  contours.py             contour lines with contourpy
  tanaka.py               aspect vs light -> colour and width per segment
  render.py               hypsometric fill + Tanaka lines + title/credits
  interval.py             contour interval: catalog > config > auto (from typical slope)
  shadows.py              cast shadows: under the lines, or stepped terraces
  graph.py                optional elevation graph: profile A-A' or histogram, + CSV
  export.py               GIS layers: contours, bands, Tanaka segments, profile, extent (GPKG/GeoJSON)
  locator.py              locator map: country + departments + map frame (inset and standalone)
  web.py                  builds the interactive viewer
  viewer_template.html    the viewer page (filled in by web.py)
  roads.py                OpenStreetMap roads for the viewer (Overpass or local)
  report.py               the human-readable PDF run report
  provenance.py           provenance.json per run + output/run_log.csv (utf-8-sig)
  colors.py               palette names in the config -> colours, citation, check
  palettes/               palette sources, custom library, accessibility + poster checks
scripts/palettes_cli.py   list / show / check / create palettes, check a finished poster
tests/make_synthetic_dem.py
tests/make_synthetic_boundaries.py   invented departments for the offline locator test
tests/config_synthetic.yaml
```

## Add a city

Every place lives in `catalogs/areas.csv`, one row per area. The code and the config don't change.

**1. Add a row** (keep the file saved as UTF-8):

```csv
area_id,title,subtitle,west,south,east,north,utm_epsg,interval_m
CMY,COMAYAGUA,Honduras · illuminated contours,-87.76,14.36,-87.54,14.56,32616,
```

| Column | What to put |
|---|---|
| `area_id` | Short code used in file names: letters, digits, `-` and `_` only (e.g. `CMY`). |
| `title`, `subtitle` | Text printed at the top of the map. |
| `west, south, east, north` | Bounding box in decimal degrees (WGS84). West of Greenwich and south of the equator are negative. West must be smaller than east, south smaller than north. |
| `utm_epsg` | UTM zone of the area (see below). |
| `interval_m` | Optional contour interval in metres for this area. Leave empty to use the config value or `auto`. |

**2. Find the UTM zone.** Zone = `floor((longitude + 180) / 6) + 1`, using the centre longitude.
EPSG = `32600 + zone` in the northern hemisphere, `32700 + zone` in the southern.
For example, Honduras (≈ −87°) is zone 16 → `32616`, and Guatemala City (≈ −90.5°) is zone 15 → `32615`.

**3. Check the box** before running. In QGIS: *Vector → Research Tools → Create Layer from Extent* and enter `west,east,south,north [EPSG:4326]`. Make sure it covers the terrain you want, not only the city limits; for Tanaka, the surrounding hills are what make the map.

**4. Run it:**

```bash
python scripts/run.py --area CMY
```

With `dem.source: copernicus`, the pipeline works out which 1° Copernicus tiles the box needs, downloads only the window inside the box, and caches it under a name that includes the box. A box crossing a whole degree of latitude or longitude needs more than one tile, which is handled automatically. With `dem.source: local`, your DEM file must cover the whole box, and the config must say
where it was obtained, so every map is transparent about its data:

```yaml
dem:
  source: local
  local_path: data/raw/dem.tif
  local_origin:
    name: SRTM GL1                         # the dataset
    url: https://...                       # where you downloaded it (or a reference / DOI)
    obtained: 2026-12-01                   # recommended
    license: ...                           # recommended
    credit: ...                            # the credit its licence asks for (recommended)
```

Without `name` and `url` the run stops before processing anything. The origin is written to
`provenance.json` and the run report (for Copernicus it is filled in automatically); put
the credit line in `render.credits` too, so it appears on the poster.

**5. Tune if needed.** Flat terrain (valleys, plateaus) needs a smaller interval and steep terrain a bigger one. Set `interval_m` in the catalog row for that city, or use `interval_m: auto` in the config.

## Provenance

Every run writes `output/<run_id>/provenance.json`. It records the script version, git commit, Python and package versions, the full config and its SHA-256, the area row, the DEM source URLs, the DEM file hash and the outputs. Each run also appends one row to `output/run_log.csv`.

## Tuning

| Parameter | Effect |
|---|---|
| `contours.interval_m` | Line density in metres, or `auto`. Flat terrain needs a smaller interval, steep terrain a bigger one. A value in the catalog's `interval_m` column overrides it for that city. |
| `contours.auto.target_spacing_mm` | With `auto`: desired gap between lines on the printed map. Raise it for an airier map. |
| `preprocess.smooth_sigma_px` | More smoothing gives calmer, cleaner lines. |
| `tanaka.light_azimuth_deg` | 315 (NW) is the classic choice. Try 225 or 270 to change how the ridges read. |
| `tanaka.width_min/max` | Contrast of the effect. |
| `render.fill_colormap` | Hypsometric tint, low to high: hex list or palette name (see Palettes). |
| `shadow.mode` | `none`, `lines` (drop shadow under every contour) or `terrace` (stepped paper layers; slower). |
| `shadow.layers` | Stack several shadows, like QGIS draw effects: `color`, `alpha`, `distance_pt`, `softness_steps`, `width_scale`. Shadows fall away from the light. |

### Shadow strength

| Key (per layer) | Stronger shadow |
|---|---|
| `alpha` | Raise it (total darkness of the layer, split across its softness steps; keep it ≤ 1). |
| `distance_pt` | Raise it: the shadow falls further. In points, so it scales with `render.figure_width_in`. |
| `softness_steps` | Fewer steps give a crisper, more visible edge; more give a softer glow. |
| `width_scale` | Raise it for thicker line shadows (`lines` mode only). |
| `color` | Darker, or a deep tone from your palette. |
| extra layer | Add one; the first layer sits closest to the lines. |

A stronger starting point:

```yaml
shadow:
  mode: terrace          # or lines
  layers:
    - { color: "#1a0f2e", alpha: 0.55, distance_pt: 1.2, softness_steps: 2, width_scale: 1.5 }  # tight contact
    - { color: "#1a0f2e", alpha: 0.30, distance_pt: 3.5, softness_steps: 5, width_scale: 2.5 }  # main drop
    - { color: "#1a0f2e", alpha: 0.12, distance_pt: 7.0, softness_steps: 8, width_scale: 3.5 }  # wide glow
```

The offset is the same for every contour. On steep ground the next contour covers most of
it; on flat ground the whole band shows, and in `terrace` mode shadows add up through every
level below. If flat areas start to look like pits, push the close layer and keep the wide
one faint. Change one value at a time.

Two different "shadows": `shadow.layers[].color` is the drop shadow; the `shadow` colour of a
custom tanaka palette (with `lines_from_palette: true`) replaces `tanaka.dark_color`, the
colour of contour lines facing away from the light.

## Cite

See `CITATION.cff` (GitHub shows a "Cite this repository" button). Archived on Zenodo:
[doi:10.5281/zenodo.24597149](https://doi.org/10.5281/zenodo.24597149).

## Data credit

Copernicus DEM GLO-30 © DLR e.V. 2010-2014 and © Airbus Defence and Space GmbH 2014-2018, provided under COPERNICUS by the European Union and ESA.

Roads in the interactive viewer: © OpenStreetMap contributors, available under the Open
Database License (ODbL).

Locator map boundaries: credit and licence of the boundary file you use (set in
`locator.boundaries.origin`; printed on the poster and in the run report).
