"""Reproject the DEM to UTM (metres), clip to the area, fill gaps and smooth."""

import numpy as np
import rasterio
from rasterio.warp import Resampling, reproject, transform_bounds
from rasterio.transform import from_origin
from scipy import ndimage


def to_utm(dem_path, area, resolution_m):
    """Return (array, affine) in the area's UTM CRS, clipped to its bbox."""
    dst_crs = f"EPSG:{area['utm_epsg']}"
    with rasterio.open(dem_path) as src:
        left, bottom, right, top = transform_bounds("EPSG:4326", dst_crs,
                                                    area["west"], area["south"],
                                                    area["east"], area["north"])
        width = int(np.ceil((right - left) / resolution_m))
        height = int(np.ceil((top - bottom) / resolution_m))
        transform = from_origin(left, top, resolution_m, resolution_m)
        out = np.full((height, width), np.nan, dtype="float32")
        reproject(
            source=rasterio.band(src, 1),
            destination=out,
            src_transform=src.transform,
            src_crs=src.crs,
            src_nodata=src.nodata,
            dst_transform=transform,
            dst_crs=dst_crs,
            dst_nodata=np.nan,
            resampling=Resampling.bilinear,
        )
    return out, transform, dst_crs


def trim_empty_edges(arr, transform, max_share=0.1):
    """Drop edge rows and columns that have no-data cells.

    The UTM box that holds the area is a little larger than the lon/lat box the DEM was
    cut to, so thin slivers along its edges have no data. Filling them with the nearest
    value smears the edge into stripes, and the contours drawn on the stripes show as a
    dark band along the map edge. Trimming them keeps the map on real data only; at most
    `max_share` of the rows or columns is removed from each side."""
    from rasterio.transform import Affine
    h, w = arr.shape
    nan = np.isnan(arr)
    top, bottom, left, right = 0, h, 0, w
    lim_r, lim_c = int(h * max_share), int(w * max_share)
    while bottom - top > 2 and right - left > 2:
        # peel the edge with the most no-data first (a sliver down one side must not
        # make every row look empty)
        edges = []
        if top < lim_r:
            edges.append((nan[top, left:right].mean(), "top"))
        if h - bottom < lim_r:
            edges.append((nan[bottom - 1, left:right].mean(), "bottom"))
        if left < lim_c:
            edges.append((nan[top:bottom, left].mean(), "left"))
        if w - right < lim_c:
            edges.append((nan[top:bottom, right - 1].mean(), "right"))
        edges = [e for e in edges if e[0] > 0]
        if not edges:
            break
        side = max(edges)[1]
        if side == "top":
            top += 1
        elif side == "bottom":
            bottom -= 1
        elif side == "left":
            left += 1
        else:
            right -= 1
    if (top, bottom, left, right) == (0, h, 0, w):
        return arr, transform
    return arr[top:bottom, left:right], transform * Affine.translation(left, top)


def fill_nodata(arr):
    """Fill NaNs with the nearest valid value (keeps contours from breaking)."""
    mask = np.isnan(arr)
    if not mask.any():
        return arr
    if mask.all():
        raise ValueError("DEM window has no valid data - check the bounding box")
    idx = ndimage.distance_transform_edt(mask, return_distances=False, return_indices=True)
    return arr[tuple(idx)]


def smooth(arr, sigma_px):
    return ndimage.gaussian_filter(arr, sigma_px) if sigma_px and sigma_px > 0 else arr


def prepare(dem_path, area, cfg):
    arr, transform, crs = to_utm(dem_path, area, cfg["dem"]["resolution_m"])
    arr, transform = trim_empty_edges(arr, transform)
    w = (cfg.get("render") or {}).get("water")
    sea = None
    if (w is True or (isinstance(w, dict) and w.get("show"))) and np.isnan(arr).any():
        # Copernicus GLO-30 has no tiles over open sea, so the sea arrives as no-data.
        # With render.water on, no-data becomes sea level (0 m) so it is drawn as water and
        # gets no contours. Set after smoothing, so the land keeps a clean coast instead of
        # a smeared ramp down to 0.
        sea = np.isnan(arr)
        print(f"      no-data set to sea level (0 m) for water: {sea.mean() * 100:.1f}% of the map")
    arr = fill_nodata(arr)
    arr = smooth(arr, cfg["preprocess"]["smooth_sigma_px"])
    if sea is not None:
        arr = np.where(sea, 0.0, arr).astype(arr.dtype)
    return arr, transform, crs
