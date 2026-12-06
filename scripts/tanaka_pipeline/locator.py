"""Locator (context) map: where the mapped area sits in the country.

Draws the country and its departments from a local boundary file (e.g. OCHA COD-AB,
admin level 1), fills the department(s) the map falls in, and marks the map frame.
Used three times from the same function, so all always match:
  - an inset on the poster (config `locator.corner`),
  - a standalone figure locator_<area>.png/.svg/.pdf (config `locator.standalone`), and
  - a small embedded image in the interactive viewer (config `locator.viewer`).

The boundary file is local and its origin is required (name + url), like a local DEM:
it goes to provenance.json and the run report, and its credit goes on the poster.
"""

from pathlib import Path

import numpy as np
import shapely
from matplotlib.patches import PathPatch, Rectangle, Circle
from matplotlib.path import Path as MplPath
from rasterio.warp import transform as warp_transform

from .config import resolve

CORNERS = ("top-left", "top-right", "bottom-left", "bottom-right")
REQUIRED_ORIGIN = ("name", "url")
DEFAULTS = {
    "show": False,
    "corner": "top-left",
    "size": 0.24,                  # inset width, share of the map width
    "standalone": True,            # also write locator_<area>.<formats>
    "standalone_width_in": 5.0,
    "viewer": None,                # in the interactive viewer; None = same as `show`
    "viewer_px": 560,              # width of the embedded viewer image, pixels
    "highlight": "auto",           # auto | overlap | none | a name in name_field (or a list)
    "overlap_min_share": 0.10,     # overlap: units holding at least this share of the land
                                   #   inside the map frame
    "label_highlight": True,       # write the highlighted department's name
    "label_max_chars": 24,         # caption line length; longer captions wrap onto a
    "label_max_lines": 2,          #   second line, and past that are left out
    "label_short": {},             # short labels, e.g. {"Colón": "CL", "Yoro": "YO"}
                                   #   (also accepted in `highlight`)
    "simplify_frac": 0.0015,       # simplify outlines to this share of the country width
    "extent_min_part_share": 0.0001,   # islands smaller than this share of the land area
                                       # are drawn but don't widen the view (e.g. far cays)
    "extent": None,                # or [west, south, east, north] in lon/lat
    "places": [],                  # reference dots: [{name, lon, lat}]
}
BOUNDARY_DEFAULTS = {"path": None, "layer": None, "name_field": None, "origin": {}}


# ---------- config ----------

def locator_config(cfg):
    """Merge config `locator` over the defaults and check it (before any download)."""
    lc = {**DEFAULTS, **(cfg.get("locator") or {})}
    lc["boundaries"] = {**BOUNDARY_DEFAULTS, **(lc.get("boundaries") or {})}
    # on only when the config has a locator block that asks for the inset, the file or the
    # viewer image
    lc["_on"] = bool(cfg.get("locator")) and bool(lc["show"] or lc["standalone"]
                                                   or lc["viewer"])
    if not lc["_on"]:
        return lc
    if lc["corner"] not in CORNERS:
        raise ValueError(f"locator.corner {lc['corner']!r}: choose from {list(CORNERS)}")
    if not 0.05 <= float(lc["size"]) <= 0.5:
        raise ValueError("locator.size: use a share of the map width between 0.05 and 0.5")
    b = lc["boundaries"]
    if not str(b.get("path") or "").strip():
        raise ValueError("locator is on, so give the boundary file:\n"
                         "  locator:\n    boundaries:\n      path: data/local/hnd_adm1.gpkg")
    path = resolve(cfg, b["path"])
    if not Path(path).exists():
        raise ValueError(f"locator.boundaries.path: file not found: {path}")
    origin = b.get("origin") or {}
    missing = [k for k in REQUIRED_ORIGIN if not str(origin.get(k) or "").strip()]
    if missing:
        raise ValueError(
            "locator.boundaries: say where the boundary file was obtained - add to the config:\n"
            "  locator:\n    boundaries:\n      origin:\n"
            "        name: <dataset, e.g. OCHA COD-AB Honduras, admin level 1>\n"
            "        url: <where you downloaded it>\n"
            "        obtained: <date>     # recommended\n"
            "        license: <licence>   # recommended\n"
            "        credit: <credit line the licence asks for>   # recommended\n"
            f"Missing: {', '.join('origin.' + k for k in missing)}")
    if lc["viewer"] not in (None, True, False):
        raise ValueError("locator.viewer: true, false, or leave it out (follows `show`)")
    if not 200 <= int(lc["viewer_px"]) <= 1200:
        raise ValueError("locator.viewer_px: use a width between 200 and 1200 pixels")
    ext = lc.get("extent")
    if ext is not None and not (len(ext) == 4 and ext[0] < ext[2] and ext[1] < ext[3]):
        raise ValueError("locator.extent: [west, south, east, north] in lon/lat, west<east, south<north")
    if not isinstance(lc.get("label_short") or {}, dict):
        raise ValueError('locator.label_short: a mapping, e.g. {"Colón": "CL", "Yoro": "YO"}')
    for p in lc["places"] or []:
        if not {"name", "lon", "lat"} <= set(p):
            raise ValueError("locator.places: each place needs name, lon and lat")
    lc["_path"] = str(path)
    return lc


def viewer_on(lc):
    """Whether the locator goes in the interactive viewer (`viewer`, or `show` if unset)."""
    if not lc.get("_on"):
        return False
    return bool(lc["show"] if lc.get("viewer") is None else lc["viewer"])


def credit_line(lc):
    """Short credit for the poster footer."""
    og = lc["boundaries"]["origin"]
    return str(og.get("credit") or f"Boundaries: {og['name']}").strip().rstrip(".") + "."


# ---------- data ----------

def _guess_name_field(names):
    for cand in ("ADM1_ES", "adm1_es", "ADM1_NAME", "shapeName", "NAME_1", "name", "NAME"):
        if cand in names:
            return cand
    return None


def _transform_geoms(geoms, src_crs, dst_crs):
    coords = shapely.get_coordinates(geoms)
    if not len(coords) or str(src_crs).upper() == str(dst_crs).upper():
        return geoms
    x, y = warp_transform(src_crs, dst_crs, coords[:, 0].tolist(), coords[:, 1].tolist())
    return shapely.set_coordinates(np.array(geoms, dtype=object).copy(), np.column_stack([x, y]))


def load_boundaries(lc, crs):
    """Read the boundary file into the map CRS. Returns dict with geoms, names, country."""
    import pyogrio
    b = lc["boundaries"]
    kw = {"layer": b["layer"]} if b.get("layer") else {}
    meta, _, wkb, fields = pyogrio.raw.read(lc["_path"], **kw)
    names_avail = list(meta["fields"])
    nf = b.get("name_field") or _guess_name_field(names_avail)
    if b.get("name_field") and nf not in names_avail:
        raise ValueError(f"locator.boundaries.name_field {nf!r} not in the file; "
                         f"fields are {names_avail}")
    geoms = shapely.make_valid(shapely.from_wkb(wkb))
    src_crs = meta.get("crs") or "EPSG:4326"
    names = [str(v) for v in fields[names_avail.index(nf)]] if nf else [""] * len(geoms)
    if lc.get("extent"):
        # a world file: keep only what is near the view before reprojecting, since a UTM
        # zone cannot hold coordinates on the other side of the globe (PROJ error 2050)
        w, s, e, n = [float(v) for v in lc["extent"]]
        pw, ph = (e - w) * 0.25, (n - s) * 0.25
        box_ll = shapely.box(w - pw, s - ph, e + pw, n + ph)
        if str(src_crs).upper() not in ("EPSG:4326", "OGC:CRS84"):
            bx, by = warp_transform("EPSG:4326", src_crs,
                                    [box_ll.bounds[0], box_ll.bounds[2]] * 2,
                                    [box_ll.bounds[1]] * 2 + [box_ll.bounds[3]] * 2)
            box_ll = shapely.box(min(bx), min(by), max(bx), max(by))
        geoms = shapely.intersection(geoms, box_ll)
        keep = ~shapely.is_empty(geoms)
        geoms = geoms[keep]
        names = [nm for nm, k in zip(names, keep) if k]
        if not len(geoms):
            raise ValueError("locator.extent: no boundaries inside it - check west/south/east/north")
    geoms = _transform_geoms(geoms, src_crs, crs)
    country = shapely.union_all(geoms)
    x0, _, x1, _ = country.bounds
    tol = (x1 - x0) * float(lc["simplify_frac"])
    return {"geoms": shapely.simplify(geoms, tol, preserve_topology=True),
            "country": shapely.simplify(country, tol, preserve_topology=True),
            "names": names, "name_field": nf, "crs": crs}


def view_extent(bnd, lc, crs):
    """Bounds to show: the main land (small far islands left out), or locator.extent."""
    if lc.get("extent"):
        w, s, e, n = lc["extent"]
        xs, ys = warp_transform("EPSG:4326", crs, [w, e, w, e], [s, s, n, n])
        return min(xs), min(ys), max(xs), max(ys)
    parts = shapely.get_parts(bnd["country"])
    areas = shapely.area(parts)
    keep = parts[areas >= areas.sum() * float(lc["extent_min_part_share"])]
    return shapely.total_bounds(keep)


def _key(name):
    """Compare names the same way however the accents were typed (precomposed or not);
    case is ignored, accents and Ñ are kept (Colón is not Colon)."""
    import unicodedata
    return unicodedata.normalize("NFC", str(name)).casefold()


def pick_highlight(bnd, lc, frame):
    """Indices of the units to fill: auto = the one(s) holding the map centre (or most area);
    overlap = every unit holding at least overlap_min_share of the land in the frame."""
    hl = lc.get("highlight", "auto")
    if hl in (None, "none", False):
        return []
    if hl == "overlap":
        part = shapely.area(shapely.intersection(bnd["geoms"], frame))
        land = part.sum()
        if land <= 0:
            return []
        share = float(lc.get("overlap_min_share", 0.10))
        return [int(i) for i in np.flatnonzero(part / land >= share)]
    if hl != "auto":
        short = {_key(v): str(k) for k, v in (lc.get("label_short") or {}).items()}
        wanted = {_key(short.get(_key(h), h)) for h in ([hl] if isinstance(hl, str) else hl)}
        idx = [i for i, n in enumerate(bnd["names"]) if _key(n) in wanted]
        missing = wanted - {_key(bnd["names"][i]) for i in idx}
        if missing:
            raise ValueError(f"locator.highlight: {sorted(missing)} not found in "
                             f"{bnd['name_field']}; names are {sorted(set(bnd['names']))}")
        return idx
    centre = frame.centroid
    idx = [i for i, g in enumerate(bnd["geoms"]) if g.contains(centre)]
    if idx:
        return idx
    overlap = shapely.area(shapely.intersection(bnd["geoms"], frame))
    return [int(np.argmax(overlap))] if overlap.max() > 0 else []


# ---------- drawing ----------

def _patch(geom, **kw):
    """Shapely (Multi)Polygon -> one matplotlib PathPatch (holes kept)."""
    verts, codes = [], []
    for poly in shapely.get_parts(geom):
        if poly.is_empty or poly.geom_type != "Polygon":
            continue
        for ring in [poly.exterior, *poly.interiors]:
            xy = np.asarray(ring.coords)
            verts.append(xy)
            codes.append([MplPath.MOVETO] + [MplPath.LINETO] * (len(xy) - 2) + [MplPath.CLOSEPOLY])
    if not verts:
        return None
    return PathPatch(MplPath(np.concatenate(verts), np.concatenate(codes)), **kw)


def caption_lines(bnd, lc, frame_bounds):
    """The caption under the locator as lines: names (or label_short codes) joined by ' · ',
    wrapped at label_max_chars, at most label_max_lines; [] when off or too long."""
    if not (lc.get("label_highlight", True) and bnd["name_field"]):
        return []
    left, right, bottom, top = frame_bounds
    hl = pick_highlight(bnd, lc, shapely.box(left, bottom, right, top))
    if not hl:
        return []
    short = {_key(k): str(v) for k, v in (lc.get("label_short") or {}).items()}
    parts = [short.get(_key(bnd["names"][i]), bnd["names"][i]) for i in hl]
    width = int(lc.get("label_max_chars") or 10**6)
    lines, cur = [], ""
    for p in parts:
        nxt = f"{cur} · {p}" if cur else p
        if cur and len(nxt) > width:
            lines.append(cur)
            cur = p
        else:
            cur = nxt
    lines.append(cur)
    if len(lines) > int(lc.get("label_max_lines") or 2) or any(len(x) > width for x in lines):
        return []
    return lines


def _caption_pad(n_lines):
    """Extra room under the country for the caption, in units of the view padding."""
    return 0.0 if not n_lines else 0.15 + 0.75 * n_lines


def view_ratio(bnd, lc, n_lines=0):
    """Height / width of the locator view, padding and caption room included."""
    x0, y0, x1, y1 = view_extent(bnd, lc, bnd["crs"])
    pad = 0.06 * max(x1 - x0, y1 - y0)
    return (y1 - y0 + pad * (2 + _caption_pad(n_lines))) / (x1 - x0 + 2 * pad)


def draw_locator(ax, bnd, lc, frame_bounds, area, ink, paper, fontsize=6.0, box=True):
    """Draw the locator into an axes (inset or standalone). frame_bounds: map (l, r, b, t)."""
    left, right, bottom, top = frame_bounds
    frame = shapely.box(left, bottom, right, top)
    x0, y0, x1, y1 = view_extent(bnd, lc, bnd["crs"])
    pad = 0.06 * max(x1 - x0, y1 - y0)
    ax.set_xlim(x0 - pad, x1 + pad)
    lines = caption_lines(bnd, lc, frame_bounds)
    ax.set_ylim(y0 - pad * (1 + _caption_pad(len(lines))), y1 + pad)   # room for the caption
    ax.set_aspect("equal")
    ax.set_xticks([])
    ax.set_yticks([])
    for s in ax.spines.values():
        s.set_visible(False)
    ax.set_facecolor(paper if box else "none")
    ax.patch.set_alpha(0.78 if box else 0)

    hl = pick_highlight(bnd, lc, frame)
    for i, g in enumerate(bnd["geoms"]):
        p = _patch(g, facecolor=ink, alpha=0.42 if i in hl else 0.08, edgecolor="none", zorder=1)
        if p:
            ax.add_patch(p)
        p = _patch(g, facecolor="none", edgecolor=ink, linewidth=0.3, alpha=0.45, zorder=2)
        if p:
            ax.add_patch(p)
    p = _patch(bnd["country"], facecolor="none", edgecolor=ink, linewidth=0.7, zorder=3)
    if p:
        ax.add_patch(p)

    ax.add_patch(Rectangle((left, bottom), right - left, top - bottom, facecolor="none",
                           edgecolor=ink, linewidth=1.1, zorder=5))
    view_w = x1 - x0 + 2 * pad
    if (right - left) < 0.04 * view_w:            # tiny frame: add a ring so it is seen
        r = 0.045 * view_w
        ax.add_patch(Circle(((left + right) / 2, (bottom + top) / 2), r, facecolor="none",
                            edgecolor=ink, linewidth=0.6, zorder=5))

    if lines:
        # a caption inside the locator's own box (bottom edge), so it can never run off
        # the inset or sit on top of the country
        # just under the country's southern edge, not at the bottom of the box
        ax.text((x0 + x1) / 2, y0 - 0.25 * pad, "\n".join(lines), ha="center", va="top",
                color=ink, fontsize=fontsize, linespacing=1.15, zorder=6, clip_on=True)

    places = lc.get("places") or []
    if places:
        xs, ys = warp_transform("EPSG:4326", bnd["crs"], [float(p["lon"]) for p in places],
                                [float(p["lat"]) for p in places])
        for p, x, y in zip(places, xs, ys):
            ax.plot(x, y, "o", ms=fontsize * 0.4, color=ink, zorder=6)
            ax.text(x, y - 0.025 * view_w, str(p["name"]), ha="center", va="top",
                    color=ink, fontsize=fontsize * 0.85, zorder=6)
    return {"highlight": [bnd["names"][i] for i in hl]}


def add_inset(map_ax, bnd, lc, frame_bounds, area, ink, paper):
    """Inset in a corner of the map axes; returns (axes, info)."""
    size = float(lc["size"])
    x0, y0, x1, y1 = view_extent(bnd, lc, bnd["crs"])
    l, r, b, t = frame_bounds
    n = len(caption_lines(bnd, lc, frame_bounds))
    h = size * view_ratio(bnd, lc, n) * ((r - l) / (t - b))   # keep the country's shape
    m = 0.025
    x = m if "left" in lc["corner"] else 1 - m - size
    y = 1 - m - h if "top" in lc["corner"] else m + 0.08      # leave room for the scale bar
    ax = map_ax.inset_axes([x, y, size, h])
    info = draw_locator(ax, bnd, lc, frame_bounds, area, ink, paper, fontsize=5.5)
    ax.set_gid("locator")
    return ax, info


def standalone(bnd, lc, frame_bounds, area, rcfg, out_base):
    """Write locator_<area>.<formats> with the poster's colours; returns the paths."""
    import matplotlib.pyplot as plt
    ink, paper = rcfg["title_color"], rcfg["background"]
    x0, y0, x1, y1 = view_extent(bnd, lc, bnd["crs"])
    w = float(lc["standalone_width_in"])
    head, foot = 0.55, 0.35
    h = w * view_ratio(bnd, lc, len(caption_lines(bnd, lc, frame_bounds))) / 0.94 + head + foot
    fig = plt.figure(figsize=(w, h), facecolor=paper)
    ax = fig.add_axes([0.03, foot / h, 0.94, 1 - (head + foot) / h])
    info = draw_locator(ax, bnd, lc, frame_bounds, area, ink, paper, fontsize=8, box=False)
    fig.text(0.5, 1 - 0.3 / h, area["title"], ha="center", va="center", color=ink,
             fontsize=13, fontweight="bold")
    fig.text(0.03, 0.17 / h, credit_line(lc), ha="left", va="center", color=ink,
             fontsize=6, alpha=0.75)
    paths = []
    for fmt in rcfg["formats"]:
        p = f"{out_base}.{fmt}"
        fig.savefig(p, dpi=rcfg["dpi"], facecolor=paper)
        paths.append(p)
    plt.close(fig)
    return paths, info


def viewer_image(bnd, lc, frame_bounds, area, rcfg):
    """Locator for the interactive viewer: a PNG data URI with the poster's colours, plus
    its alt text and the highlighted names. Same drawing as the inset and the figure."""
    import base64
    import io
    import matplotlib.pyplot as plt
    ink, paper = rcfg["title_color"], rcfg["background"]
    x0, y0, x1, y1 = view_extent(bnd, lc, bnd["crs"])
    dpi = 200
    w = int(lc["viewer_px"]) / dpi
    h = w * view_ratio(bnd, lc, len(caption_lines(bnd, lc, frame_bounds)))
    fig = plt.figure(figsize=(w, h), facecolor=paper)
    ax = fig.add_axes([0.0, 0.0, 1.0, 1.0])
    info = draw_locator(ax, bnd, lc, frame_bounds, area, ink, paper, fontsize=7, box=False)
    buf = io.BytesIO()
    fig.savefig(buf, format="png", dpi=dpi, facecolor=paper)
    plt.close(fig)
    uri = "data:image/png;base64," + base64.b64encode(buf.getvalue()).decode("ascii")
    names = " and ".join(info["highlight"])
    alt = (f"Locator map: where {area['title']} is"
           + (f", in {names}" if names else "") + ". The box marks the map area.")
    return {"img": uri, "alt": alt, "corner": lc["corner"]}, info
