"""Roads for the interactive viewer: OpenStreetMap highways (Overpass API) or a local file.

Embedded in the viewer as lines, so they line up exactly with the map and the page stays
self-contained (no online map tiles). Cached as GeoJSON (WGS84) per area box.
Road data © OpenStreetMap contributors, ODbL.
"""

import json
import urllib.parse
import urllib.request
from pathlib import Path

from .config import resolve

DEFAULTS = {"show": True, "source": "osm",
            "classes": ["motorway", "trunk", "primary", "secondary", "tertiary"],
            "overpass_url": "https://overpass-api.de/api/interpreter",
            "cache_dir": "data/raw/roads", "local_path": "data/local/roads.geojson",
            "timeout_s": 90}
RANK = {"motorway": 1.0, "trunk": 0.9, "primary": 0.8, "secondary": 0.6, "tertiary": 0.45,
        "unclassified": 0.3, "residential": 0.25, "service": 0.15, "track": 0.1}
CREDIT = "Roads: © OpenStreetMap contributors (ODbL)."


def roads_config(cfg):
    return {**DEFAULTS, **(cfg.get("roads") or {})}


def _overpass(url, area, classes, timeout_s):
    s, w, n, e = area["south"], area["west"], area["north"], area["east"]
    sel = "|".join(classes)
    query = (f'[out:json][timeout:{int(timeout_s)}];'
             f'way["highway"~"^({sel})(_link)?$"]({s},{w},{n},{e});out geom;')
    req = urllib.request.Request(url, data=urllib.parse.urlencode({"data": query}).encode(),
                                 headers={"User-Agent": "tanaka_pipeline (open research pipeline)"})
    with urllib.request.urlopen(req, timeout=timeout_s + 30) as r:
        payload = json.loads(r.read().decode("utf-8"))
    feats = []
    for el in payload.get("elements", []):
        geom = el.get("geometry") or []
        if len(geom) < 2:
            continue
        tags = el.get("tags", {})
        feats.append({"type": "Feature",
                      "properties": {"osm_id": el.get("id"),
                                     "highway": tags.get("highway", "").replace("_link", ""),
                                     "name": tags.get("name", ""), "ref": tags.get("ref", "")},
                      "geometry": {"type": "LineString",
                                   "coordinates": [[p["lon"], p["lat"]] for p in geom]}})
    return {"type": "FeatureCollection", "features": feats}


def get_roads(cfg, area, refresh=False):
    """(FeatureCollection or None, source). Never stops the run: on failure, no roads."""
    rcfg = roads_config(cfg)
    if not rcfg["show"]:
        return None, None
    if rcfg["source"] == "local":
        path = resolve(cfg, rcfg["local_path"])
        if not path.exists():
            print(f"      roads: {path} not found; viewer made without roads")
            return None, None
        with open(path, encoding="utf-8") as f:
            fc = json.load(f)
        print(f"      roads: {len(fc.get('features', []))} line(s) from {path.name}")
        try:                                   # never record a local user path in provenance
            shown = path.resolve().relative_to(Path(cfg["_project_root"]).resolve()).as_posix()
        except ValueError:
            shown = path.name
        return fc, shown
    if not rcfg["overpass_url"].startswith("https://"):
        raise ValueError("roads.overpass_url must use https://")
    cache = resolve(cfg, rcfg["cache_dir"])
    cache.mkdir(parents=True, exist_ok=True)
    tag = f"{area['west']:.3f}_{area['south']:.3f}_{area['east']:.3f}_{area['north']:.3f}"
    out = cache / f"osm_roads_{area['area_id']}_{tag}_{'-'.join(rcfg['classes'])}.geojson"
    if out.exists() and not refresh:
        with open(out, encoding="utf-8") as f:
            fc = json.load(f)
        print(f"      roads: {len(fc['features'])} line(s) from cache ({out.name})")
        return fc, f"cache:{out.name}"
    print("      roads: OpenStreetMap via Overpass")
    try:
        fc = _overpass(rcfg["overpass_url"], area, rcfg["classes"], rcfg["timeout_s"])
    except (OSError, ValueError) as e:
        print(f"      roads: could not reach Overpass ({e}); viewer made without roads")
        return None, None
    print(f"      roads: {len(fc['features'])} line(s) "
          f"({', '.join(rcfg['classes'])})" + ("" if fc["features"] else
          " - none found in this box; add classes such as unclassified or residential"))
    with open(out, "w", encoding="utf-8") as f:
        json.dump(fc, f, ensure_ascii=False)
    return fc, rcfg["overpass_url"]
