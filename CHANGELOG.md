# Changelog

## 1.4.3 (2026-12-05)

Fixed
- Map edges: thin slivers along the edges of the UTM frame had no elevation data (the
  frame is a little larger than the lon/lat box the DEM is cut to). Filled with the nearest
  value they became stripes, and their contours showed as a dark band along the right edge
  of real maps. Edge rows and columns with no data are now trimmed before filling (at most
  10% a side), so the map shows real data only. No new download is needed.

## 1.4.2 (2026-12-05)

Fixed
- Viewer: zoom buttons 44 px (touch size on phones); the signature sits on a small panel with
  a 30 px logo, as in the drought and flood viewers, so it reads on any terrain.

## 1.4.1 (2026-12-05)

Fixed
- Viewer: roads are clipped to the map frame, so lines and names no longer spill past the edge.
- Viewer: road names sit on a smoothed, fairly straight stretch of each road (no bend sharper
  than 35°), so letters no longer pile up on hairpins; a name shows only when it fits whole.

## 1.4.0 (2026-12-05)

Added
- `locator`: a locator (context) map — the country, its departments, the department(s) the
  map falls in, and the map frame — as an inset on the poster (`corner`, `size`; named layer
  `locator` in SVG/PDF) and as a standalone figure `locator_<area>.<render.formats>`, both
  from the same drawing function. Reads a local boundary file in any CRS (e.g. OCHA COD-AB
  admin level 1). `boundaries.origin` (at least `name` and `url`) is required, as for a local
  DEM; the origin, file name, layer and SHA-256 go to `provenance.json` (`stats.locator`)
  and to a new "Boundaries" section of the run report, and the credit is added to the
  poster. `highlight: auto` fills the unit holding the map centre; names match exactly
  (accents and Ñ kept, case ignored). Tiny frames get a ring; far, tiny islands do not widen
  the view (`extent` to set it by hand). Optional reference `places`.
- `export` layer `extent`: the map frame as a polygon (`area_id`, `title`, `area_km2`),
  on by default.
- `tests/make_synthetic_boundaries.py`: invented departments for the offline test.
- `render.signature`: a signature on the poster (a line in the footer and a mark inside the
  map corner, so it survives a cropped screenshot) and in the viewer's map corner. Text
  defaults to "Map: <author> · ORCID <id>" from CITATION.cff; optional PNG logo; corner,
  opacity and size set in the config. Same `signature.py` as the SDG13-HND series.
  `logo_tint: auto` gives a one-colour logo the poster's text colour (cream on dark
  posters, ink on light ones); `none` keeps a colour logo as it is.
- Viewer: **How to cite** in the side panel, written from `CITATION.cff` like the run
  report, with a link to the DOI (only a well-formed DOI becomes a link). File links accept
  plain file names only; credits at 12 px.

Fixed
- Viewer: the Content-Security-Policy hashes are taken from the page template before the
  data goes in, and every `<`, `>` and `&` in the embedded data is written as a `\u` escape.
  Before, a title or road name containing `<script>` made the policy block the page's own
  script (blank viewer; nothing injected ever ran). Found in a hostile-names test.

## 1.3.0 (2026-12-04)

Added
- `export`: the map as GIS data. Layers `contours` (elev_m, interval_m, index_contour,
  length_m), `bands` (elevation bands as polygons with their fill colour), `tanaka` (the
  styled segments: facing, lit, color_hex, width_pt) and `profile` (the A-A' line).
  As one GeoPackage in the map's UTM CRS (`gpkg`, default) and/or one GeoJSON per layer
  in WGS84 (`geojson`, RFC 7946). Feature counts go to `provenance.json`
  (`stats.vector_features`). A wrong export setting stops the run before any download.
- Dependencies: shapely and pyogrio (pip wheels and conda-forge for Windows, macOS, Linux).

- `viewer`: one self-contained interactive HTML per run (`tanaka_<area>.html`): the Tanaka
  map (drawn by the same code as the poster) with pan and zoom (mouse, touch, keyboard),
  tap to read the elevation, a switchable contour-line overlay (index contours stronger),
  roads, the profile line and chart (or the histogram), the legend, a live scale bar and
  links to the run's files. Loads nothing from the internet; strict Content-Security-Policy
  with hashes. Checked on small phone, phone (portrait and landscape), tablet (portrait and
  landscape) and desktop, with touch taps, keyboard control and an injection test.
- `roads`: OpenStreetMap roads (motorway to tertiary by default) for the viewer, fetched
  once through the Overpass API and cached, or read from a local GeoJSON. Embedded as lines
  (not online map tiles), so they align with the map and the page stays self-contained.
- Posters ready to edit in Affinity, Illustrator or Inkscape (`render.formats: [png, pdf, svg]`):
  text stays text (SVG) or is embedded as TrueType (PDF), every part is a named layer
  (background, hypsometric_fill, shadows, contours_dark, contours_light, profile_line,
  scale_bar, north_star, color_scale, elevation_graph, title, subtitle, credits), and
  `render.editable.rasterize_shadows` (default true) flattens only the soft shadows to an
  image so files stay light (SVG 33 MB to 5 MB on the test DEM); lines and text stay vector.
- `report`: a human-readable PDF per run (`report_<area>.pdf`): what was made, the area,
  the elevation data and its file hash, every setting (palette and its check, shadows,
  graph, GIS layers, viewer), how to reproduce the run, credits and licences (author and
  software licence from CITATION.cff; map/data licence from `report.map_license`, default
  CC BY 4.0) and how to cite. Built from the provenance record, so both always agree.
- Transparent elevation source: with `dem.source: local`, `dem.local_origin` (at least
  `name` and `url`; recommended `obtained`, `license`, `credit`) is required, and the run
  stops before any processing if it is missing. The origin (filled in automatically for
  Copernicus) goes to `provenance.json` (`stats.dem_origin`) and the run report.
- Cream paper template `config/config_cream.yaml`: warm cream background, ink-brown text
  and shadows, and a new library palette `custom:crema_salvia` (sage valleys, sand slopes,
  clay peaks; lightness rises steadily, passes the colour-vision and line-contrast checks).
  Two more library palettes that fade into cream: `custom:teal_crema` (teal water to cream)
  and `custom:morado_crema` (dusk purple to cream); both pass the same checks.
- The viewer's panel, buttons and scale box take their colours from the poster background,
  so light (cream) posters get a readable light viewer. Lollipop stems and dots, and bar
  edges, get an ink outline so pale palette colours stay visible on light paper.
- Colours from the palette: `render.background: auto | auto-light | auto-dark` tints the
  poster background from the palette (paper tinted by its lightest colour, or a deep shade
  of its darkest), and `render.title_color: auto` picks dark ink or light text by WCAG
  contrast, at least 7:1. The choice and its contrast go to provenance and the run report;
  the viewer, legend, credits and graph follow automatically.
- Viewer: street names along the roads (OpenStreetMap `ref` and `name`), following each
  road's curve, always left to right, with a halo; shown on the longest pieces of each named
  road only, at a constant on-screen size once there is room; "Road names" toggle.
- Roads: busy Overpass answers (429/502/503/504) and timeouts are retried with a growing
  wait, then public mirrors are tried in order (`roads.overpass_mirrors`); the server that
  answered is recorded. If none answers, the viewer is still made, without roads.
- `render.font_family` (default DejaVu Sans, shipped with matplotlib): the same font on
  every OS, embedded cleanly in PDF.
- Dependency: Pillow (already installed with matplotlib; now listed).

Changed
- pyogrio is loaded only when the vector export runs. If it is missing or broken (e.g. a
  pip-installed pyogrio clashing with conda's GDAL/PROJ), the poster is still made and the
  run prints the fix instead of stopping.

Fixed
- `CITATION.cff`: `cff-version` is the citation-format version (1.2.0); the software
  version is `version`.

## 1.2.0 (2026-12-04)

Added
- `render.elevation_graph`: optional graph in a band under the map.
  `kind: profile` draws a cross-section A-A' filled with the map colours, along an auto line
  through the centre (`azimuth_deg`) or a line given as `{from: [lon, lat], to: [lon, lat]}`;
  the line is marked on the map, and the vertical exaggeration is printed.
  `kind: histogram` shows the share of the area (or km²) in each contour band, as bars or
  lollipops, coloured like the map. Off by default.
- The graph's numbers are written as `profile_<area>.csv` or `histogram_<area>.csv`
  (utf-8-sig) in the run folder, and summarised in `provenance.json`
  (`stats.elevation_graph`). A wrong graph setting stops the run before any download.
- The A and A′ labels sit just past the line ends and stay inside the map (they were
  cut off at the edges); the auto line keeps a 6 % margin from the map edge.
- README: "Change the config" section (common changes and every option), inverting a
  palette, shadow strength, and the elevation graph.

## 1.1.0 (2026-12-03)

Added
- Palettes: `render.fill_colormap` accepts a palette name besides a hex list:
  `crameri:bamako`, `custom:pinar_amanecer`, or `{spec, ramp_range, n, reverse}`.
  Sources: Crameri Scientific Colour Maps, cmocean, colorcet, matplotlib, ColorBrewer,
  CARTOColors, Paul Tol, Okabe–Ito, and a custom library (`catalogs/palettes_custom.yaml`)
  with six starter Tanaka palettes.
- `tanaka.lines_from_palette`: a custom Tanaka palette also sets the line colours.
- A scientific palette is credited on the map ("Colours: …") and recorded in
  `provenance.json` (`stats.palette_sources`: spec, package version, citation, check).
- Accessibility check of the palette: lightness order and span, colour-vision
  deficiency (Machado et al. 2009), contrast of the light and dark lines against the
  ground. Warns, never stops a run.
- `render.poster_check`: colour-blind, greyscale and phone-width views of the map in `checks/`.
- `scripts/palettes_cli.py`: list, show (proof sheet), check, create and save palettes by
  name; check any finished poster image (also from Affinity, QGIS...).
- `CITATION.cff`.

Fixed
- The offline test named in the README was missing: `tests/make_synthetic_dem.py` and
  `tests/config_synthetic.yaml` are now included.
- `.gitignore` was saved as `gitignore-2`, so it was not applied (`.DS_Store` files had
  been committed). Renamed, and the `.DS_Store` files removed.
- `__version__` said 0.1.0 while the release was v1.0; now 1.1.0.

Changed
- `requirements.txt` and `environment.yml`: cmcrameri, cmocean, colorcet, palettable,
  colorspacious (all available on conda-forge; pure Python).

Unchanged
- Configs with a hex list behave exactly as in 1.0.

## 1.0 (first release)

Tanaka (illuminated contour) maps from Copernicus GLO-30 or a local DEM, in pure Python.
