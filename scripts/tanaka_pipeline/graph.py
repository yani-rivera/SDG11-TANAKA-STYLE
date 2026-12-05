"""Optional elevation graph under the map (config `render.elevation_graph`).

Two kinds:
  profile    - elevation along a line A-A' (a cross-section), filled with the map colours;
               the line is drawn on the map too
  histogram  - how much of the area lies in each elevation band (bars or lollipops),
               one band per contour interval, coloured like the map

Both are sampled from the same prepared DEM as the map (reprojected and smoothed), so the
graph matches what the poster shows. The numbers are also written as CSV (utf-8-sig).
"""

import csv

import numpy as np
from matplotlib import patheffects
from matplotlib.patches import Polygon
from rasterio.warp import transform as warp_transform
from scipy.ndimage import map_coordinates

DEFAULTS = {
    "show": False,
    "kind": "profile",            # profile | histogram
    "height_in": 1.8,             # height of the graph band on the poster (inches)
    "profile": {
        "line": "auto",           # auto, or {from: [lon, lat], to: [lon, lat]} (WGS84)
        "azimuth_deg": 90,        # auto line direction through the centre (0 N-S, 90 W-E)
        "samples": 600,
        "show_on_map": True,
    },
    "histogram": {
        "style": "bars",          # bars | lollipop
        "unit": "percent",        # percent | km2
    },
}


def graph_config(rcfg):
    """Merge render.elevation_graph over the defaults (missing block = off)."""
    user = rcfg.get("elevation_graph") or {}
    out = {**DEFAULTS, **{k: v for k, v in user.items() if k not in ("profile", "histogram")}}
    for sub in ("profile", "histogram"):
        out[sub] = {**DEFAULTS[sub], **(user.get(sub) or {})}
    if out["kind"] not in ("profile", "histogram"):
        raise ValueError(f"render.elevation_graph.kind must be profile or histogram, "
                         f"not {out['kind']!r}")
    if out["histogram"]["style"] not in ("bars", "lollipop"):
        raise ValueError("render.elevation_graph.histogram.style must be bars or lollipop")
    if out["histogram"]["unit"] not in ("percent", "km2"):
        raise ValueError("render.elevation_graph.histogram.unit must be percent or km2")
    return out


# ---------- data ----------

def _extent(dem, transform):
    h, w = dem.shape
    return transform.c, transform.c + w * transform.a, transform.f + h * transform.e, transform.f


def _auto_line(extent, azimuth_deg, inset=0.06):
    """Longest line through the centre at an azimuth, kept inside the map."""
    left, right, bottom, top = extent
    cx, cy = (left + right) / 2, (bottom + top) / 2
    hx, hy = (right - left) / 2 * (1 - inset), (top - bottom) / 2 * (1 - inset)
    a = np.deg2rad(azimuth_deg)
    dx, dy = np.sin(a), np.cos(a)
    t = min(hx / abs(dx) if abs(dx) > 1e-9 else np.inf,
            hy / abs(dy) if abs(dy) > 1e-9 else np.inf)
    # A on the west/north side, so the profile reads left to right like the map
    p0, p1 = (cx - dx * t, cy - dy * t), (cx + dx * t, cy + dy * t)
    return p0, p1


def _given_line(pcfg, crs, extent):
    (lon0, lat0), (lon1, lat1) = pcfg["line"]["from"], pcfg["line"]["to"]
    xs, ys = warp_transform("EPSG:4326", crs, [lon0, lon1], [lat0, lat1])
    left, right, bottom, top = extent
    for x, y, name in zip(xs, ys, ("from", "to")):
        if not (left <= x <= right and bottom <= y <= top):
            raise ValueError(f"render.elevation_graph.profile.line.{name} is outside the map "
                             f"area; pick a point inside the bounding box")
    return (xs[0], ys[0]), (xs[1], ys[1])


def profile_data(dem, transform, crs, gcfg):
    pcfg = gcfg["profile"]
    extent = _extent(dem, transform)
    if pcfg["line"] == "auto":
        p0, p1 = _auto_line(extent, float(pcfg["azimuth_deg"]))
    else:
        p0, p1 = _given_line(pcfg, crs, extent)
    n = max(50, int(pcfg["samples"]))
    xs, ys = np.linspace(p0[0], p1[0], n), np.linspace(p0[1], p1[1], n)
    cols = (xs - transform.c) / transform.a - 0.5
    rows = (ys - transform.f) / transform.e - 0.5
    elev = map_coordinates(dem, [rows, cols], order=1, mode="nearest")
    dist = np.hypot(xs - xs[0], ys - ys[0])
    lons, lats = warp_transform(crs, "EPSG:4326", xs.tolist(), ys.tolist())
    return {"kind": "profile", "p0": p0, "p1": p1, "dist_m": dist, "elev_m": elev,
            "lon": np.asarray(lons), "lat": np.asarray(lats),
            "show_on_map": bool(pcfg["show_on_map"])}


def histogram_data(dem, transform, levels, gcfg):
    cell_km2 = abs(transform.a * transform.e) / 1e6
    edges = np.concatenate([[min(float(dem.min()), levels[0])], levels,
                            [max(float(dem.max()), levels[-1]) + 1e-6]])
    counts, _ = np.histogram(dem, bins=edges)
    keep = counts > 0
    lo, hi, counts = edges[:-1][keep], edges[1:][keep], counts[keep]
    return {"kind": "histogram", "band_min_m": lo, "band_max_m": hi,
            "area_km2": counts * cell_km2, "share_pct": counts / counts.sum() * 100,
            "style": gcfg["histogram"]["style"], "unit": gcfg["histogram"]["unit"]}


def build(dem, transform, crs, levels, gcfg):
    """Graph data; optional wording from elevation_graph.labels travels with it."""
    if gcfg["kind"] == "profile":
        data = profile_data(dem, transform, crs, gcfg)
    else:
        data = histogram_data(dem, transform, levels, gcfg)
    data["labels"] = gcfg.get("labels") or {}
    return data


def write_csv(data, path):
    with open(path, "w", newline="", encoding="utf-8-sig") as f:
        w = csv.writer(f)
        if data["kind"] == "profile":
            w.writerow(["distance_m", "elevation_m", "lon", "lat"])
            for row in zip(data["dist_m"], data["elev_m"], data["lon"], data["lat"]):
                w.writerow([f"{row[0]:.1f}", f"{row[1]:.1f}", f"{row[2]:.6f}", f"{row[3]:.6f}"])
        else:
            w.writerow(["band_min_m", "band_max_m", "area_km2", "share_pct"])
            for row in zip(data["band_min_m"], data["band_max_m"], data["area_km2"],
                           data["share_pct"]):
                w.writerow([f"{row[0]:.0f}", f"{row[1]:.0f}", f"{row[2]:.3f}", f"{row[3]:.2f}"])
    return path


def summary(data):
    """Short record for provenance.json."""
    if data["kind"] == "profile":
        return {"kind": "profile",
                "from_lonlat": [round(float(data["lon"][0]), 6), round(float(data["lat"][0]), 6)],
                "to_lonlat": [round(float(data["lon"][-1]), 6), round(float(data["lat"][-1]), 6)],
                "length_m": round(float(data["dist_m"][-1]), 1),
                "elev_min_m": round(float(data["elev_m"].min()), 1),
                "elev_max_m": round(float(data["elev_m"].max()), 1)}
    return {"kind": "histogram", "style": data["style"], "unit": data["unit"],
            "n_bands": int(len(data["share_pct"]))}


# ---------- drawing ----------

def _style_axes(ax, color):
    ax.set_facecolor("none")
    for side in ("top", "right"):
        ax.spines[side].set_visible(False)
    for side in ("bottom", "left"):
        ax.spines[side].set_color(color)
        ax.spines[side].set_alpha(0.5)
        ax.spines[side].set_linewidth(0.6)
    ax.tick_params(colors=color, labelsize=7, length=2, width=0.5)
    ax.yaxis.set_major_formatter(lambda v, _: f"{0.0 if abs(v) < 0.5 else v:,.0f}")  # no "-0"


def _draw_profile(ax, data, cmap, norm, color, background):
    d_km, z = data["dist_m"] / 1000, data["elev_m"]
    zmin, zmax = float(z.min()), float(z.max())
    pad = max((zmax - zmin) * 0.08, 5)
    floor = zmin - pad
    ax.set_xlim(0, d_km[-1])
    ax.set_ylim(floor, zmax + pad)
    # fill coloured by elevation: a vertical colour ramp clipped to the profile shape
    ramp = np.linspace(floor, zmax + pad, 256)[:, None]
    img = ax.imshow(ramp, extent=(0, d_km[-1], floor, zmax + pad), origin="lower",
                    aspect="auto", cmap=cmap, norm=norm, interpolation="bilinear", zorder=1)
    shape = Polygon(np.column_stack([np.r_[d_km[0], d_km, d_km[-1]],
                                     np.r_[floor, z, floor]]),
                    closed=True, facecolor="none", edgecolor="none")
    ax.add_patch(shape)
    img.set_clip_path(shape)
    ax.plot(d_km, z, color=color, linewidth=1.0, zorder=3,
            path_effects=[patheffects.withStroke(linewidth=2.2, foreground=background)])
    _style_axes(ax, color)
    labels = data.get("labels", {})
    ax.set_xlabel(labels.get("distance_axis", "Distance (km)"), color=color, fontsize=7, labelpad=1)
    ax.set_ylabel(labels.get("value_axis", "Elevation (m)"), color=color, fontsize=7, labelpad=2)
    for x, label, ha in ((0.0, "A", "left"), (1.0, "A′", "right")):
        ax.text(x, 1.02, label, transform=ax.transAxes, color=color, fontsize=8,
                fontweight="bold", ha=ha, va="bottom")
    # vertical exaggeration, so nobody mistakes the shape for true slopes
    bbox = ax.get_window_extent().transformed(ax.figure.dpi_scale_trans.inverted())
    x_m_per_in = data["dist_m"][-1] / bbox.width
    y_m_per_in = (zmax + pad - floor) / bbox.height
    ve = x_m_per_in / y_m_per_in
    ax.text(1.0, -0.32, f"Vertical exaggeration ×{ve:,.0f}", transform=ax.transAxes,
            color=color, fontsize=6.5, alpha=0.75, ha="right", va="top")
    return labels.get("profile_title", "Elevation profile A–A′")


def _draw_histogram(ax, data, cmap, norm, color):
    lo, hi = data["band_min_m"], data["band_max_m"]
    mid = (lo + hi) / 2
    vals = data["share_pct"] if data["unit"] == "percent" else data["area_km2"]
    colors = cmap(norm(mid))
    # an ink outline/underlay keeps pale palette colours visible on light (cream) paper
    if data["style"] == "bars":
        ax.bar(lo, vals, width=hi - lo, align="edge", color=colors, edgecolor=color,
               linewidth=0.5, zorder=2)
    else:
        ax.vlines(mid, 0, vals, colors=color, linewidth=2.4, alpha=0.55, zorder=2)
        ax.vlines(mid, 0, vals, colors=colors, linewidth=1.4, zorder=3)
        ax.scatter(mid, vals, s=22, c=colors, edgecolors=color, linewidths=0.9, zorder=4)
    ax.set_xlim(lo[0], hi[-1])
    ax.set_ylim(0, float(vals.max()) * 1.12)
    _style_axes(ax, color)
    ax.xaxis.set_major_formatter(lambda v, _: f"{0.0 if abs(v) < 0.5 else v:,.0f}")
    ax.set_xlabel(data.get("labels", {}).get("value_axis", "Elevation (m)"), color=color, fontsize=7, labelpad=1)
    ax.set_ylabel("Share of area (%)" if data["unit"] == "percent" else "Area (km²)",
                  color=color, fontsize=7, labelpad=2)
    return data.get("labels", {}).get("histogram_title", "Land by elevation")


def draw_graph(fig, rect, data, cmap, norm, color, background):
    """Draw the graph in `rect` (figure fraction) and its small heading."""
    ax = fig.add_axes(rect)
    if data["kind"] == "profile":
        title = _draw_profile(ax, data, cmap, norm, color, background)
    else:
        title = _draw_histogram(ax, data, cmap, norm, color)
    ax.text(0.5, 1.02, title, transform=ax.transAxes, color=color, fontsize=8,
            alpha=0.9, ha="center", va="bottom")
    return ax


def mark_line_on_map(ax, data, color, background):
    """Dashed A-A' line on the map, with a halo so it reads on any colour."""
    (x0, y0), (x1, y1) = data["p0"], data["p1"]
    halo = [patheffects.withStroke(linewidth=2.6, foreground=background)]
    ax.plot([x0, x1], [y0, y1], color=color, linewidth=1.0, linestyle=(0, (4, 3)),
            zorder=4, path_effects=halo)
    # labels just outside each end of the line, nudged inward if that leaves the map
    left, right = ax.get_xlim()
    bottom, top = ax.get_ylim()
    length = np.hypot(x1 - x0, y1 - y0) or 1.0
    ux, uy = (x1 - x0) / length, (y1 - y0) / length
    gap = 0.025 * max(right - left, top - bottom)
    margin = 0.02 * max(right - left, top - bottom)
    for (x, y), sign, label in (((x0, y0), -1, "A"), ((x1, y1), 1, "A′")):
        lx = min(max(x + sign * ux * gap, left + margin), right - margin)
        ly = min(max(y + sign * uy * gap, bottom + margin), top - margin)
        ax.text(lx, ly, label, color=color, fontsize=9, fontweight="bold", ha="center",
                va="center", zorder=5, path_effects=halo)
