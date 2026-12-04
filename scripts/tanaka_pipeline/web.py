"""Interactive viewer: one self-contained HTML file per run (config `viewer`).

Embedded: the Tanaka map image (drawn by the same code as the poster), the elevation grid
for tap-to-read, the contour lines as a switchable overlay (index contours stronger), the
profile line, the graph's data and the legend. No external scripts, styles, fonts or map
tiles; a Content-Security-Policy with hashes allows only the page's own script and style.
Works offline and on GitHub Pages, on desktop and phone. Coordinates are the map's UTM
grid in metres, so every layer lines up exactly.
"""

import base64
import hashlib
import io
import json
from pathlib import Path

import numpy as np
from matplotlib.colors import to_hex
from PIL import Image
from rasterio.warp import transform as warp_transform

from .roads import RANK

TEMPLATE = Path(__file__).with_name("viewer_template.html")
DEFAULTS = {"make": True, "max_px": 2000, "value_px": 600, "contours": True,
            "contour_tolerance_m": 15, "roads_opacity": 0.6}



def ui_colors(bg, text):
    """Panel and line colours that suit the poster background (dark or light)."""
    def rgb(h):
        return [int(h[i:i + 2], 16) / 255 for i in (1, 3, 5)]
    b, t = rgb(bg), rgb(text)
    lum = 0.2126 * b[0] + 0.7152 * b[1] + 0.0722 * b[2]
    target, k = ([0, 0, 0], 0.2) if lum < 0.5 else (t, 0.07)
    panel = [b[i] * (1 - k) + target[i] * k for i in range(3)]
    hexp = "#%02x%02x%02x" % tuple(int(round(v * 255)) for v in panel)
    line = "rgba(%d,%d,%d,.22)" % tuple(int(round(v * 255)) for v in t)
    return {"panel": hexp, "line": line}

def viewer_config(cfg):
    return {**DEFAULTS, **(cfg.get("viewer") or {})}


def _png_uri(rgb):
    buf = io.BytesIO()
    Image.fromarray(rgb.astype("uint8")).save(buf, "PNG", optimize=True)
    return "data:image/png;base64," + base64.b64encode(buf.getvalue()).decode("ascii")


def _elev_grid(dem, max_px):
    k = max(1, int(np.ceil(max(dem.shape) / max_px)))
    a = dem[::k, ::k]
    q = np.where(np.isfinite(a), np.clip(np.round(a), -32767, 32767), -32768).astype("<i2")
    return {"cols": int(a.shape[1]), "rows": int(a.shape[0]),
            "b64": base64.b64encode(q.tobytes()).decode("ascii")}


def _to_frame(cols_rows, transform, left, top):
    """(col, row) pixel indices -> frame metres (x right, y down from the top-left corner)."""
    c, r = cols_rows[..., 0] + 0.5, cols_rows[..., 1] + 0.5
    x = transform.c + c * transform.a + r * transform.b
    y = transform.f + c * transform.d + r * transform.e
    return np.column_stack([x - left, top - y])


def _thin(xy, tol):
    keep, last = [0], xy[0]
    for i in range(1, len(xy) - 1):
        if abs(xy[i, 0] - last[0]) + abs(xy[i, 1] - last[1]) >= tol:
            keep.append(i)
            last = xy[i]
    keep.append(len(xy) - 1)
    return xy[keep]


def _contours(lines, transform, left, top, interval, index_every, tol):
    out = []
    for lvl, line in lines:
        xy = _thin(_to_frame(line, transform, left, top), tol)
        if len(xy) < 2:
            continue
        d = "M" + " L".join(f"{x:.0f} {y:.0f}" for x, y in xy)
        idx = int(index_every and round(lvl / interval) % int(index_every) == 0)
        out.append({"d": d, "e": round(float(lvl), 1), "i": idx})
    return out


def _roads(fc, crs, left, top, tol, labels_per_name=3, min_label_m=600):
    """Road lines in frame metres, with a 0..1 rank (motorway 1), a name for hover, and
    `l` = 1 on the pieces chosen to carry a name label (the longest few of each name,
    drawn left to right so the text is never upside down)."""
    out = []
    if not fc:
        return out
    for feat in fc["features"]:
        coords = np.asarray(feat["geometry"]["coordinates"], dtype="float64")
        if coords.ndim != 2 or len(coords) < 2:
            continue
        xs, ys = warp_transform("EPSG:4326", crs, coords[:, 0].tolist(), coords[:, 1].tolist())
        xy = _thin(np.column_stack([np.asarray(xs) - left, top - np.asarray(ys)]), tol)
        if xy[-1, 0] < xy[0, 0]:                 # run left to right, for readable labels
            xy = xy[::-1]
        p = feat["properties"]
        label = " ".join(v for v in (p.get("ref", ""), p.get("name", "")) if v)
        length = float(np.hypot(*np.diff(xy, axis=0).T).sum())
        out.append({"d": "M" + " L".join(f"{x:.0f} {y:.0f}" for x, y in xy),
                    "w": RANK.get(p.get("highway", ""), 0.2), "n": label, "len": length, "l": 0})
    by_name = {}
    for r in out:
        if r["n"] and r["len"] >= min_label_m:
            by_name.setdefault(r["n"], []).append(r)
    for pieces in by_name.values():
        for r in sorted(pieces, key=lambda r: -r["len"])[:labels_per_name]:
            r["l"] = 1
    for r in out:
        r["len"] = round(r["len"])
    out.sort(key=lambda r: r["w"])
    return out


def build_viewer(cfg, area, dem, transform, map_rgb, lines, interval, levels, cmap, norm,
                 graph, run_dir, outputs, credits, crs=None, roads_fc=None):
    vcfg = viewer_config(cfg)
    if not vcfg["make"]:
        return None
    h, w = dem.shape
    left, top = transform.c, transform.f
    fw, fh = w * transform.a, h * abs(transform.e)
    ecfg = cfg.get("export") or {}
    contours = (_contours(lines, transform, left, top, interval, ecfg.get("index_every", 5),
                          float(vcfg["contour_tolerance_m"])) if vcfg["contours"] else [])
    step = levels[1] - levels[0] if len(levels) > 1 else 1.0
    legend = {"levels": [round(float(v), 1) for v in levels],
              "colors": [to_hex(cmap(norm(v + step / 2))) for v in levels[:-1]]}
    chart = None
    if graph is not None and graph["kind"] == "profile":
        p0 = (graph["p0"][0] - left, top - graph["p0"][1])
        p1 = (graph["p1"][0] - left, top - graph["p1"][1])
        k = max(1, len(graph["dist_m"]) // 300)
        chart = {"type": "profile", "title": "Elevation profile A–A′",
                 "line": [[round(p0[0], 1), round(p0[1], 1)], [round(p1[0], 1), round(p1[1], 1)]],
                 "dist_km": [round(float(v) / 1000, 3) for v in graph["dist_m"][::k]],
                 "elev": [round(float(v), 1) for v in graph["elev_m"][::k]]}
    elif graph is not None:
        chart = {"type": "histogram", "title": "Land by elevation",
                 "lo": [round(float(v), 1) for v in graph["band_min_m"]],
                 "hi": [round(float(v), 1) for v in graph["band_max_m"]],
                 "share": [round(float(v), 3) for v in graph["share_pct"]],
                 "colors": [to_hex(cmap(norm((a + b) / 2)))
                            for a, b in zip(graph["band_min_m"], graph["band_max_m"])]}
    rcfg = cfg["render"]
    data = {"title": area["title"], "subtitle": area["subtitle"],
            "frame": {"w": round(float(fw), 1), "h": round(float(fh), 1)},
            "map": _png_uri(map_rgb), "elev": _elev_grid(dem, int(vcfg["value_px"])),
            "contours": contours, "interval": float(interval), "legend": legend,
            "roads": _roads(roads_fc, crs, left, top, float(vcfg["contour_tolerance_m"])),
            "roads_opacity": max(0.0, min(1.0, float(vcfg["roads_opacity"]))),
            "chart": chart, "colors": {"bg": rcfg["background"], "text": rcfg["title_color"],
                       **ui_colors(rcfg["background"], rcfg["title_color"])},
            "files": [Path(o).name for o in outputs if not str(o).endswith(".html")],
            "credits": " ".join(credits.split())}
    html = TEMPLATE.read_text(encoding="utf-8")
    payload = json.dumps(data, ensure_ascii=False, separators=(",", ":")).replace("</", "<\\/")
    html = html.replace("__DATA__", payload)
    script = html.split("<script>", 1)[1].split("</script>", 1)[0]
    style = html.split("<style>", 1)[1].split("</style>", 1)[0]

    def sha(s):
        return "sha256-" + base64.b64encode(hashlib.sha256(s.encode("utf-8")).digest()).decode()

    csp = (f"default-src 'none'; img-src data:; style-src '{sha(style)}'; "
           f"script-src '{sha(script)}'; base-uri 'none'; form-action 'none'")
    out = Path(run_dir) / f"tanaka_{cfg['area_id']}.html"
    out.write_text(html.replace("__CSP__", csp), encoding="utf-8")
    return str(out)
