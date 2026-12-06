"""GIS-ready vector output (config `export`): the map's lines and bands as data.

Layers:
  contours  one line per contour: elev_m, interval_m, index_contour (every Nth), length_m
  bands     elevation bands as polygons (holes kept): elev_min_m, elev_max_m, fill_hex, area_km2
  tanaka    the styled Tanaka segments: elev_m, facing (-1 away .. +1 towards the light),
            lit (1/0), color_hex, width_pt - enough to rebuild the look in QGIS with
            data-defined colour and width
  profile   the A-A' line of the elevation graph, when the profile graph is on
  extent    the map frame as a polygon (area_id, title, area_km2) - the footprint of the
            map, e.g. to show it on a larger map in QGIS (the poster's locator box)

Formats:
  gpkg      one GeoPackage with every layer, in the map's UTM CRS (metres)
  geojson   one file per layer, in WGS84 lon/lat (EPSG:4326), as RFC 7946 requires
"""

from pathlib import Path

import contourpy
import numpy as np
import shapely
from matplotlib.colors import BoundaryNorm, to_hex
from rasterio.warp import transform as warp_transform

LAYERS = ("contours", "bands", "tanaka", "profile", "extent")
FORMATS = ("gpkg", "geojson")
DEFAULTS = {"formats": ["gpkg"], "layers": ["contours", "bands", "tanaka", "extent"],
            "index_every": 5, "geojson_decimals": 6}


def export_config(cfg):
    """Merge config `export` over the defaults and check it (missing block = defaults)."""
    ecfg = {**DEFAULTS, **(cfg.get("export") or {})}
    if not ecfg.get("enabled", True):
        ecfg["formats"] = []
    bad = [f for f in ecfg["formats"] if f not in FORMATS]
    if bad:
        raise ValueError(f"export.formats: unknown {bad}; choose from {list(FORMATS)}")
    bad = [layer for layer in ecfg["layers"] if layer not in LAYERS]
    if bad:
        raise ValueError(f"export.layers: unknown {bad}; choose from {list(LAYERS)}")
    return ecfg


def _to_map(cols_rows, transform):
    """(col, row) pixel indices -> map coordinates of pixel centres (as in tanaka.py)."""
    c, r = cols_rows[..., 0] + 0.5, cols_rows[..., 1] + 0.5
    return np.stack([transform.c + c * transform.a + r * transform.b,
                     transform.f + c * transform.d + r * transform.e], axis=-1)


# ---------- layers: (geometries, {field: array}, geometry_type) ----------

def contours_layer(lines, transform, interval, index_every):
    geoms = np.array([shapely.LineString(_to_map(line, transform)) for _, line in lines],
                     dtype=object)
    elev = np.array([lvl for lvl, _ in lines], dtype="float64")
    steps = np.round(elev / interval).astype("int64")
    index = (steps % int(index_every) == 0).astype("int32") if index_every else np.zeros_like(steps)
    return geoms, {"elev_m": elev, "interval_m": np.full(len(elev), float(interval)),
                   "index_contour": index, "length_m": np.round(shapely.length(geoms), 1)}, "LineString"


def bands_layer(dem, transform, levels, fill_colormap, sea_colors=None):
    """Polygons between consecutive levels (and below the first / above the last)."""
    from .colors import fill_cmap
    cmap = fill_cmap(fill_colormap, levels, sea_colors)
    norm = BoundaryNorm(levels, cmap.N, extend="both")
    step = levels[1] - levels[0] if len(levels) > 1 else 1.0
    edges = np.concatenate([[float(np.nanmin(dem)) - 1.0], levels,
                            [float(np.nanmax(dem)) + 1.0]])
    gen = contourpy.contour_generator(z=dem, fill_type="OuterOffset")
    geoms, lo_v, hi_v, colors = [], [], [], []
    for lo, hi in zip(edges[:-1], edges[1:]):
        points, offsets = gen.filled(lo, hi)
        polys = []
        for pts, offs in zip(points, offsets):
            rings = [_to_map(pts[a:b], transform) for a, b in zip(offs[:-1], offs[1:])]
            if rings and len(rings[0]) >= 4:
                polys.append(shapely.Polygon(rings[0], [r for r in rings[1:] if len(r) >= 4]))
        if not polys:
            continue
        geom = shapely.make_valid(shapely.MultiPolygon(polys))
        geoms.append(geom)
        lo_v.append(max(lo, float(np.nanmin(dem))))
        hi_v.append(min(hi, float(np.nanmax(dem))))
        colors.append(to_hex(cmap(norm(min(lo + step / 2, levels[-1] + step / 2)))))
    geoms = np.array(geoms, dtype=object)
    return geoms, {"elev_min_m": np.round(np.array(lo_v), 1),
                   "elev_max_m": np.round(np.array(hi_v), 1),
                   "fill_hex": np.array(colors, dtype=object),
                   "area_km2": np.round(shapely.area(geoms) / 1e6, 4)}, "MultiPolygon"


def tanaka_layer(segs_map, facing, colors, widths, seg_levels):
    geoms = shapely.linestrings(segs_map)
    keep = shapely.length(geoms) > 0            # contourpy can repeat a vertex; drop those
    return geoms[keep], {"elev_m": seg_levels[keep], "facing": np.round(facing[keep], 3),
                         "lit": (facing[keep] > 0).astype("int32"),
                         "color_hex": np.asarray(colors, dtype=object)[keep],
                         "width_pt": np.round(widths[keep], 3)}, "LineString"


def profile_layer(graph):
    geom = shapely.linestrings([[graph["p0"], graph["p1"]]])
    return geom, {"name": np.array(["A-A'"], dtype=object),
                  "length_m": np.array([round(float(graph["dist_m"][-1]), 1)]),
                  "elev_min_m": np.array([float(graph["elev_m"].min())]),
                  "elev_max_m": np.array([float(graph["elev_m"].max())])}, "LineString"


def extent_layer(dem, transform, area):
    """The map frame (same rectangle as the poster and the locator box)."""
    h, w = dem.shape
    left, top = transform.c, transform.f
    geom = shapely.box(left, top + h * transform.e, left + w * transform.a, top)
    geoms = np.array([geom], dtype=object)
    return geoms, {"area_id": np.array([area["area_id"]], dtype=object),
                   "title": np.array([area["title"]], dtype=object),
                   "area_km2": np.round(shapely.area(geoms) / 1e6, 2)}, "Polygon"


def segment_levels(lines):
    """Elevation of every segment, in the same order as tanaka.segment_facing builds them."""
    return np.concatenate([np.full(len(line) - 1, lvl) for lvl, line in lines]) \
        if lines else np.empty(0)


# ---------- writing ----------

class ExportError(RuntimeError):
    """The vector export could not run; the poster is unaffected."""


def _pyogrio():
    """Load pyogrio only when exporting, with a clear message if it is missing or broken."""
    try:
        import pyogrio
        return pyogrio
    except (ImportError, ValueError, OSError) as e:
        raise ExportError(
            f"pyogrio could not load ({e}). Usually it was installed with pip next to a "
            "conda GDAL/PROJ. Fix: pip uninstall -y pyogrio shapely && "
            "conda install -c conda-forge pyogrio shapely") from e


def _write(path, layer, geoms, fields, geom_type, crs, driver, layer_options=None):
    names = list(fields)
    _pyogrio().raw.write(str(path), geometry=shapely.to_wkb(geoms),
                      field_data=[np.asarray(fields[n]) for n in names], fields=names,
                      layer=layer, driver=driver, crs=crs, geometry_type=geom_type,
                      layer_options=layer_options or {})


def _to_wgs84(geoms, crs):
    """Same geometries in lon/lat (a new array; the originals are not changed)."""
    out = np.array(geoms, dtype=object).copy()
    coords = shapely.get_coordinates(out)
    if not len(coords):
        return out
    lon, lat = warp_transform(crs, "EPSG:4326", coords[:, 0].tolist(), coords[:, 1].tolist())
    return shapely.set_coordinates(out, np.column_stack([lon, lat]))


def write_layers(layers, crs, run_dir, area_id, ecfg):
    """layers: {name: (geoms, fields, geom_type)}. Returns (paths, feature counts)."""
    run_dir = Path(run_dir)
    paths, counts = [], {}
    for name, (geoms, fields, gtype) in layers.items():
        counts[name] = int(len(geoms))
    if "gpkg" in ecfg["formats"]:
        gpkg = run_dir / f"tanaka_{area_id}.gpkg"
        for name, (geoms, fields, gtype) in layers.items():
            if len(geoms):
                _write(gpkg, name, geoms, fields, gtype, crs, "GPKG")
        paths.append(str(gpkg))
    if "geojson" in ecfg["formats"]:
        opts = {"COORDINATE_PRECISION": str(int(ecfg["geojson_decimals"])), "RFC7946": "YES"}
        for name, (geoms, fields, gtype) in layers.items():
            if not len(geoms):
                continue
            path = run_dir / f"tanaka_{area_id}_{name}.geojson"
            _write(path, name, _to_wgs84(geoms, crs), fields, gtype, "EPSG:4326", "GeoJSON", opts)
            paths.append(str(path))
    return paths, counts
