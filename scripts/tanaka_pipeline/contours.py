"""Generate contour lines (in pixel coordinates) with contourpy."""

import numpy as np
import contourpy


def contour_levels(dem, interval):
    lo = np.ceil(np.nanmin(dem) / interval) * interval
    hi = np.floor(np.nanmax(dem) / interval) * interval
    return np.arange(lo, hi + interval / 2, interval)


def contour_lines(dem, interval, min_vertices=6):
    """Return a list of (level, Nx2 array of (col, row)) lines."""
    gen = contourpy.contour_generator(z=dem, line_type="Separate")
    lines = []
    for level in contour_levels(dem, interval):
        for line in gen.lines(level):
            if len(line) >= min_vertices:
                lines.append((float(level), line))
    return lines


def extra_lines(dem, levels, regular, min_vertices=6):
    """Lines at extra levels (config contours.extra_levels_m), e.g. 25 and 50 m on a flat
    valley floor that the regular interval leaves blank. Levels already in `regular`, or
    outside the DEM's range, are skipped."""
    lo, hi = float(np.nanmin(dem)), float(np.nanmax(dem))
    have = {round(float(v), 6) for v in regular}
    gen = contourpy.contour_generator(z=dem, line_type="Separate")
    lines = []
    for level in sorted({float(v) for v in levels}):
        if round(level, 6) in have or not lo < level < hi:
            continue
        for line in gen.lines(level):
            if len(line) >= min_vertices:
                lines.append((level, line))
    return lines


def coast_lines(water, level, min_vertices=6, sigma_px=1.0):
    """The edge of the water mask as contour lines (level = the water height), so the
    coast keeps its Tanaka edge when render.water drops the lines at sea. The mask is
    softened a little first so the line follows the coast, not the pixel steps."""
    from scipy import ndimage
    soft = ndimage.gaussian_filter((~water).astype("float32"), sigma_px)
    gen = contourpy.contour_generator(z=soft, line_type="Separate")
    return [(float(level), ln) for ln in gen.lines(0.5) if len(ln) >= min_vertices]
