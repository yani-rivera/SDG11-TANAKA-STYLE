"""Place labels on the poster: the few most important towns from OpenStreetMap.

Config `labels`: off unless show: true. Picks the top `max` places (city/town by default)
inside the map box, by OSM population, then by place rank (city before town). Cached as
GeoJSON per area box, like the roads. Place data © OpenStreetMap contributors, ODbL.
"""

import json
from rasterio.warp import transform as warp_transform

from .config import resolve
from .roads import _fetch_with_fallback, roads_config   # same Overpass servers and retries

DEFAULTS = {"show": False, "source": "osm", "max": 3, "places": ["city", "town"],
            "cache_dir": "data/raw/labels", "fontsize": 8.5}
RANK = {"city": 3, "town": 2, "village": 1}
CREDIT = "Places: © OpenStreetMap contributors (ODbL)."


def labels_config(cfg):
    lc = {**DEFAULTS, **(cfg.get("labels") or {})}
    if lc["show"] and lc["source"] != "osm":
        raise ValueError("labels.source: only osm is supported")
    if not 1 <= int(lc["max"]) <= 20:
        raise ValueError("labels.max: between 1 and 20")
    return lc


def _query(area, places):
    s, w, n, e = area["south"], area["west"], area["north"], area["east"]
    sel = "|".join(places)
    return f'[out:json][timeout:60];node["place"~"^({sel})$"]["name"]({s},{w},{n},{e});out;'


def _to_features(payload):
    feats = []
    for el in payload.get("elements", []):
        t = el.get("tags", {})
        pop = str(t.get("population", "")).replace(",", "").replace(".", "").replace(" ", "")
        feats.append({"type": "Feature",
                      "properties": {"osm_id": el.get("id"), "name": t.get("name", ""),
                                     "place": t.get("place", ""),
                                     "population": int(pop) if pop.isdigit() else None},
                      "geometry": {"type": "Point", "coordinates": [el["lon"], el["lat"]]}})
    return {"type": "FeatureCollection", "features": feats}


def _fetch(cfg, area, lc):
    """Overpass through the roads module's server list (main + mirrors, retries)."""
    import urllib.parse
    import urllib.request

    def one(url):
        q = _query(area, lc["places"])
        req = urllib.request.Request(url, data=urllib.parse.urlencode({"data": q}).encode(),
                                     headers={"User-Agent": "tanaka_pipeline (open research pipeline)"})
        with urllib.request.urlopen(req, timeout=90) as r:
            return _to_features(json.loads(r.read().decode("utf-8")))

    return _fetch_with_fallback(roads_config(cfg), area, fetch=one)


def pick(fc, n):
    """The n most important places: population first, then city before town, then name."""
    feats = [f for f in fc.get("features", []) if f["properties"].get("name")]
    feats.sort(key=lambda f: (-(f["properties"].get("population") or 0),
                              -RANK.get(f["properties"].get("place"), 0),
                              f["properties"]["name"]))
    return feats[:int(n)]


def get_labels(cfg, area, refresh=False):
    """(list of features, source) or ([], None). Never stops the run."""
    lc = labels_config(cfg)
    if not lc["show"]:
        return [], None
    cache = resolve(cfg, lc["cache_dir"])
    cache.mkdir(parents=True, exist_ok=True)
    tag = f"{area['west']:.3f}_{area['south']:.3f}_{area['east']:.3f}_{area['north']:.3f}"
    out = cache / f"osm_places_{area['area_id']}_{tag}_{'-'.join(lc['places'])}.geojson"
    if out.exists() and not refresh:
        with open(out, encoding="utf-8") as f:
            fc = json.load(f)
        src = f"cache:{out.name}"
    else:
        try:
            fc, src = _fetch(cfg, area, lc)
        except (OSError, ValueError) as e:
            print(f"      labels: no Overpass server answered ({e}); poster made without labels")
            return [], None
        with open(out, "w", encoding="utf-8") as f:
            json.dump(fc, f, ensure_ascii=False)
    chosen = pick(fc, lc["max"])
    print(f"      labels: {', '.join(f['properties']['name'] for f in chosen) or 'none found'}")
    return chosen, src


def draw_labels(ax, feats, crs, frame_bounds, ink, paper, fontsize=8.5):
    """A dot and the name, with a paper-coloured halo; name on the side with more room."""
    import matplotlib.patheffects as pe
    if not feats:
        return
    left, right, bottom, top = frame_bounds
    lons = [f["geometry"]["coordinates"][0] for f in feats]
    lats = [f["geometry"]["coordinates"][1] for f in feats]
    xs, ys = warp_transform("EPSG:4326", crs, lons, lats)
    halo = [pe.withStroke(linewidth=2.6, foreground=paper)]
    for f, x, y in zip(feats, xs, ys):
        if not (left <= x <= right and bottom <= y <= top):
            continue
        ax.plot(x, y, "o", ms=3.6, mfc=ink, mec=paper, mew=0.9, zorder=7, gid="label_dot")
        right_side = (x - left) < 0.75 * (right - left)
        dx = 0.008 * (right - left) * (1 if right_side else -1)
        t = ax.text(x + dx, y, f["properties"]["name"], ha="left" if right_side else "right",
                    va="center", color=ink, fontsize=fontsize, fontweight="bold", zorder=7)
        t.set_path_effects(halo)
        t.set_gid("label")
