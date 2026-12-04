"""Write a synthetic basin-and-hills DEM (EPSG:4326) to test the pipeline offline.

python tests/make_synthetic_dem.py data/raw/synthetic_dem.tif
"""

import sys
from pathlib import Path

import numpy as np
import rasterio
from rasterio.transform import from_bounds


def synthetic(west=-87.34, south=13.96, east=-87.08, north=14.20, n=900, seed=7):
    rng = np.random.default_rng(seed)
    x = np.linspace(0, 1, n)
    xx, yy = np.meshgrid(x, x)
    z = 950 + 500 * np.hypot(xx - 0.5, yy - 0.5) ** 1.5          # basin
    for _ in range(14):                                           # hills
        cx, cy = rng.uniform(0, 1, 2)
        r, h = rng.uniform(0.04, 0.14), rng.uniform(80, 420)
        z += h * np.exp(-((xx - cx) ** 2 + (yy - cy) ** 2) / (2 * r ** 2))
    z += 6 * rng.standard_normal(z.shape)                         # roughness
    return z.astype("float32"), from_bounds(west, south, east, north, n, n)


if __name__ == "__main__":
    out = Path(sys.argv[1] if len(sys.argv) > 1 else "data/raw/synthetic_dem.tif")
    out.parent.mkdir(parents=True, exist_ok=True)
    z, transform = synthetic()
    with rasterio.open(out, "w", driver="GTiff", width=z.shape[1], height=z.shape[0],
                       count=1, dtype="float32", crs="EPSG:4326", transform=transform,
                       nodata=-9999) as dst:
        dst.write(z, 1)
    print(out)
    # synthetic roads for the viewer test (tests/config_synthetic.yaml: roads.source local)
    import json
    w, so, e, n = transform.c, transform.f + z.shape[0] * transform.e, \
        transform.c + z.shape[1] * transform.a, transform.f
    xs, ys = np.linspace(w, e, 60), np.linspace(so, n, 60)
    mid_y, mid_x = (so + n) / 2, (w + e) / 2
    roads = {"type": "FeatureCollection", "features": [
        {"type": "Feature", "properties": {"highway": "primary", "name": "Synthetic avenue", "ref": "CA-0"},
         "geometry": {"type": "LineString", "coordinates": [[float(x), float(mid_y + 0.02 * np.sin(x * 40))] for x in xs]}},
        {"type": "Feature", "properties": {"highway": "tertiary", "name": "Synthetic street", "ref": ""},
         "geometry": {"type": "LineString", "coordinates": [[float(mid_x + 0.01 * np.cos(y * 50)), float(y)] for y in ys]}}]}
    roads_path = out.parent / "test_roads.geojson"
    roads_path.write_text(json.dumps(roads), encoding="utf-8")
    print(roads_path)
