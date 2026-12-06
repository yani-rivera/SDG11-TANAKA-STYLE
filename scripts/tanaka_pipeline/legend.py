"""Map furniture: elevation colour scale and distance scale bar."""

import numpy as np
from matplotlib.colorbar import ColorbarBase
from matplotlib.patches import Circle, FancyBboxPatch, Polygon


def _nice_ticks(levels, n=5):
    lo, hi = float(levels[0]), float(levels[-1])
    raw = (hi - lo) / max(n - 1, 1)
    mag = 10 ** np.floor(np.log10(raw)) if raw > 0 else 1
    step = min((m * mag for m in (1, 2, 2.5, 5, 10) if m * mag >= raw), default=raw)
    start = np.ceil(lo / step) * step
    return np.arange(start, hi + step / 2, step)


def add_color_scale(fig, cmap, norm, levels, lcfg, text_color, fig_h, footer_in):
    """Horizontal elevation colour bar in the footer, right side."""
    w, h = lcfg.get("width_frac", 0.32), 0.12 / fig_h
    x = 0.98 - w
    y = (footer_in * 0.62) / fig_h
    cax = fig.add_axes([x, y, w, h])
    cb = ColorbarBase(cax, cmap=cmap, norm=norm, boundaries=levels,
                      orientation="horizontal", spacing="proportional")
    cb.outline.set_visible(False)
    cb.ax.minorticks_off()
    cb.set_ticks(_nice_ticks(levels))
    cb.ax.tick_params(labelsize=7, colors=text_color, length=2, width=0.5)
    cb.ax.xaxis.set_major_formatter(lambda v, _: f"{0.0 if abs(v) < 0.5 else v:,.0f}")  # no "-0"
    cb.set_label(lcfg.get("label", "Elevation (m)"), color=text_color, fontsize=7.5,
                 labelpad=2)
    cb.ax.xaxis.set_label_position("top")
    return cb


def _nice_length(target_m):
    mag = 10 ** np.floor(np.log10(target_m))
    for m in (5, 2, 1):
        if m * mag <= target_m:
            return m * mag
    return mag


def add_scale_bar(ax, extent, scfg, text_color, box_color):
    """Scale bar in the lower-left corner of the map (map units are metres)."""
    left, right, bottom, top = extent
    width = right - left
    length = _nice_length(width * scfg.get("fraction", 0.2))
    x0 = left + width * 0.04
    y0 = bottom + (top - bottom) * 0.04
    bar_h = (top - bottom) * 0.006
    pad = width * 0.012
    ax.add_patch(FancyBboxPatch((x0 - pad, y0 - pad), length + 2 * pad,
                                bar_h + (top - bottom) * 0.035 + pad,
                                boxstyle=f"round,pad=0,rounding_size={pad}",
                                facecolor=box_color, edgecolor="none", alpha=0.7, zorder=5))
    half = length / 2
    for i, (start, color) in enumerate([(0, text_color), (half, box_color)]):
        ax.add_patch(FancyBboxPatch((x0 + start, y0), half, bar_h, boxstyle="square,pad=0",
                                    facecolor=color, edgecolor=text_color, linewidth=0.5,
                                    zorder=6))
    label = f"{length / 1000:g} km" if length >= 1000 else f"{length:g} m"
    for xv, txt in ((x0, "0"), (x0 + length, label)):
        ax.text(xv, y0 + bar_h * 2, txt, color=text_color, fontsize=7, ha="center",
                va="bottom", zorder=6)


def _lum(c):
    from matplotlib.colors import to_rgb
    r, g, b = to_rgb(c)
    return 0.2126 * r + 0.7152 * g + 0.0722 * b


def _draw_star(star, light, dark, box_color, opacity, backing=True):
    """The compass star and its N into an axes (inside the map or in the header)."""
    import matplotlib.patheffects as pe
    star.set_xlim(-1.3, 1.3)
    star.set_ylim(-1.3, 2.2)
    star.set_aspect("equal")
    star.set_axis_off()
    if backing:
        star.add_patch(Circle((0, 0), 1.25, facecolor=box_color, edgecolor="none",
                              alpha=opacity))
    # lit half always the lighter colour, shaded half the darker, on any theme
    lit, shade = (light, dark) if _lum(light) >= _lum(dark) else (dark, light)
    long, short = 1.0, 0.22
    for angle in (0, 90, 180, 270):
        a = np.deg2rad(angle)
        tip = (np.sin(a) * long, np.cos(a) * long)
        left = (np.sin(a - np.pi / 4) * short, np.cos(a - np.pi / 4) * short)
        right = (np.sin(a + np.pi / 4) * short, np.cos(a + np.pi / 4) * short)
        star.add_patch(Polygon([(0, 0), left, tip], closed=True, facecolor=lit,
                               edgecolor=shade, linewidth=0.7))
        star.add_patch(Polygon([(0, 0), tip, right], closed=True, facecolor=shade,
                               edgecolor=shade, linewidth=0.7))
    t = star.text(0, 1.45, "N", ha="center", va="bottom", color=light, fontsize=9,
                  fontweight="bold")
    t.set_path_effects([pe.withStroke(linewidth=2.5, foreground=box_color)])
    return star


def add_north_star(ax, ncfg, light, dark, box_color):
    """Four-point compass star with N, inside the map (config render.north_star: show,
    size, corner, opacity). The map is in UTM, so grid north is used (within ~1 degree of
    true north here)."""
    size = ncfg.get("size", 0.09)                        # share of map width
    corner = ncfg.get("corner", "top-right")
    h = size * 1.35
    x = 0.03 if "left" in corner else 0.97 - size
    y = 0.97 - h if "top" in corner else 0.12            # bottom: above the scale bar row
    star = ax.inset_axes([x, y, size, h])
    return _draw_star(star, light, dark, box_color, float(ncfg.get("opacity", 0.85)))


def add_north_star_header(fig, ncfg, light, dark, box_color, fig_h, header_in):
    """The star outside the map, in the title band (render.north_star.place: header),
    on the right (corner ...-left puts it on the left). No backing: it sits on the paper."""
    fig_w = fig.get_size_inches()[0]
    h_in = header_in * 0.8
    w_in = h_in / 1.35
    left = "left" in ncfg.get("corner", "top-right")
    x = (0.35 if left else fig_w - 0.35 - w_in) / fig_w
    y = 1 - (header_in * 0.1 + h_in) / fig_h
    star = fig.add_axes([x, y, w_in / fig_w, h_in / fig_h])
    return _draw_star(star, light, dark, box_color, 1.0, backing=False)
