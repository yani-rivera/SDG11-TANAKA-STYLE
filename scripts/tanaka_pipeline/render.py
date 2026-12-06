"""Draw the hypsometric fill, the Tanaka contours, title and credits."""

import textwrap

import matplotlib
matplotlib.use("Agg")  # headless, works on any OS
import matplotlib.pyplot as plt

# Vector output that stays editable in Affinity, Illustrator, Inkscape...:
# SVG keeps text as <text> (not letter outlines); PDF embeds TrueType fonts (editable text).
matplotlib.rcParams["svg.fonttype"] = "none"
matplotlib.rcParams["pdf.fonttype"] = 42
matplotlib.rcParams["ps.fonttype"] = 42
# One font everywhere: DejaVu Sans ships with matplotlib as TrueType, so posters look the
# same on every OS and embed cleanly in PDF (config render.font_family to change it).
matplotlib.rcParams["font.family"] = "DejaVu Sans"


def set_font(rcfg):
    matplotlib.rcParams["font.family"] = rcfg.get("font_family", "DejaVu Sans")
import numpy as np
from matplotlib.collections import LineCollection
from matplotlib.colors import BoundaryNorm, to_rgba

from .shadows import add_line_shadow, draw_terraces
from .legend import add_color_scale, add_north_star, add_north_star_header, add_scale_bar
from .graph import draw_graph, mark_line_on_map


def _plain(text):
    """Show catalog text literally (matplotlib treats $...$ as math markup)."""
    return str(text).replace("$", r"\$")


def _extent(dem, transform):
    h, w = dem.shape
    left, top = transform.c, transform.f
    return left, left + w * transform.a, top + h * transform.e, top


def _image_names(rcfg, scfg, water=False):
    """Names of the <image> elements inside the map group, in drawing order."""
    mode = (scfg or {}).get("mode", "none")
    flatten = bool((rcfg.get("editable") or {}).get("rasterize_shadows", True))
    if mode == "terrace":
        return ["terraces_and_shadows"] if flatten else []
    base = ["hypsometric_fill"]
    return base + ["shadows"] if (mode == "lines" and flatten) else base


def name_svg_images(path, names):
    """Wrap the first images of the map group in named groups (matplotlib gives images no id),
    so they show up as named layers in an SVG editor."""
    with open(path, encoding="utf-8") as f:
        svg = f.read()
    start = svg.find('<g id="map">')
    if start < 0 or not names:
        return
    end = svg.find('<g id="contours_', start)
    end = end if end > 0 else len(svg)
    out, pos = [svg[:start]], start
    for name in names:
        i = svg.find("<image", pos, end)
        if i < 0:
            break
        j = svg.find("/>", i) + 2
        out.append(svg[pos:i] + f'<g id="{name}">' + svg[i:j] + "</g>")
        pos = j
    out.append(svg[pos:])
    with open(path, "w", encoding="utf-8") as f:
        f.write("".join(out))


def _tag_new(ax, before, name, rasterize=False):
    """Name the artists added to ax since `before`, so they arrive as named layers in
    SVG/PDF editors; optionally flatten them to an image inside the vector file."""
    new = [a for a in ax.get_children() if a not in before]
    for i, a in enumerate(new, start=1):
        a.set_gid(name if len(new) == 1 else f"{name}_{i:02d}")
        if rasterize:
            a.set_rasterized(True)
    return new


WATER_DEFAULTS = {"show": False, "color": None, "max_m": 0.0, "coastline": True}


def water_config(rcfg):
    """render.water: {show, color (default: the poster background), max_m, coastline}."""
    w = rcfg.get("water")
    if w is True:
        w = {"show": True}
    return {**WATER_DEFAULTS, **(w or {})}


def water_color(rcfg):
    return water_config(rcfg)["color"] or rcfg["background"]


def water_mask(dem, rcfg):
    """Cells drawn as water (at or below max_m; the sea is 0 m in Copernicus GLO-30), or None."""
    wc = water_config(rcfg)
    if not wc["show"]:
        return None
    mask = dem <= float(wc["max_m"])
    return mask if mask.any() else None


def draw_map_layers(ax, dem, transform, segs_map, colors, widths, facing, levels, rcfg, scfg,
                    azimuth_deg):
    """Hypsometric fill, shadows and Tanaka lines on an axes. Returns (cmap, norm).
    Shared by the poster and the interactive viewer's map image, so both look the same."""
    left, right, bottom, top = _extent(dem, transform)
    from .colors import fill_cmap
    cmap = fill_cmap(rcfg["fill_colormap"], levels, rcfg.get("sea_colors"))
    norm = BoundaryNorm(levels, cmap.N, extend="both")
    mode = (scfg or {}).get("mode", "none")

    flatten = bool((rcfg.get("editable") or {}).get("rasterize_shadows", True))
    before = set(ax.get_children())
    if mode == "terrace":
        # base colour under the lowest level, then the stepped layers on top
        ax.add_patch(plt.Rectangle((left, bottom), right - left, top - bottom,
                                   facecolor=cmap(0.0), edgecolor="none", zorder=0.5))
        draw_terraces(ax, dem, transform, levels, cmap, norm, azimuth_deg, scfg)
        _tag_new(ax, before, "terraces_and_shadows", rasterize=flatten)
    else:
        ax.imshow(dem, extent=(left, right, bottom, top), cmap=cmap, norm=norm,
                  alpha=rcfg["fill_alpha"], interpolation="nearest", origin="upper",
                  zorder=1)
        _tag_new(ax, before, "hypsometric_fill")

    water = water_mask(dem, rcfg)
    if water is not None:
        # flat colour over the sea (cells at or below render.water.max_m), under the
        # shadows and lines, so the coast still gets its contour and shadow
        # drawn as a filled outline of the softened mask (same as the coastline contour),
        # so the water edge is smooth and sits exactly under the coast line
        from scipy import ndimage
        before = set(ax.get_children())
        soft = ndimage.gaussian_filter((~water).astype("float32"), 1.0)
        ax.contourf(soft, levels=[-1.0, 0.5], colors=[to_rgba(water_color(rcfg))],
                    extent=(left, right, bottom, top), origin="upper", antialiased=True,
                    zorder=1.5)
        _tag_new(ax, before, "water")

    if mode == "lines":
        before = set(ax.get_children())
        add_line_shadow(ax, segs_map, widths, azimuth_deg, scfg)
        _tag_new(ax, before, "shadows", rasterize=flatten)

    # two collections, so dark and light lines are separate layers in an editor;
    # dark first, light on top (as before)
    lit = facing > 0
    for name, sel in (("contours_dark", ~lit), ("contours_light", lit)):
        if sel.any():
            lc = LineCollection(segs_map[sel], colors=colors[sel], linewidths=widths[sel],
                                capstyle="round", joinstyle="round", zorder=3)
            lc.set_gid(name)
            ax.add_collection(lc)
    ax.set_xlim(left, right)
    ax.set_ylim(bottom, top)
    return cmap, norm


def render_map_image(dem, transform, segs_map, colors, widths, facing, levels, rcfg, scfg,
                     azimuth_deg, max_px):
    """The map alone (no frame, title or furniture) as an RGB array, longest side max_px.
    Same physical size as the poster's map, so line widths and shadows look the same."""
    left, right, bottom, top = _extent(dem, transform)
    aspect = (top - bottom) / (right - left)
    fig_w = rcfg["figure_width_in"]
    fig_h = fig_w * aspect
    dpi = max_px / max(fig_w, fig_h)
    fig = plt.figure(figsize=(fig_w, fig_h), dpi=dpi, facecolor=rcfg["background"])
    ax = fig.add_axes([0, 0, 1, 1])
    ax.set_axis_off()
    draw_map_layers(ax, dem, transform, segs_map, colors, widths, facing, levels, rcfg, scfg,
                    azimuth_deg)
    ax.set_aspect("auto")
    fig.canvas.draw()
    rgb = np.asarray(fig.canvas.buffer_rgba())[..., :3].copy()
    plt.close(fig)
    return rgb


def render_map(dem, transform, segs_map, colors, widths, facing, levels, area, rcfg,
               scfg, azimuth_deg, out_base, graph=None, graph_h=0.0, locator=None, labels=None,
               crs=None):
    """graph: data from graph.build() or None; graph_h: height of its band (inches).
    locator: {"bnd": ..., "lc": ...} from locator.py, or None; gets locator["info"]."""
    set_font(rcfg)
    left, right, bottom, top = _extent(dem, transform)
    aspect = (top - bottom) / (right - left)
    fig_w = rcfg["figure_width_in"]
    header, footer = 1.3, 0.9                         # inches for title and credits
    graph_h = graph_h if graph is not None else 0.0   # optional band between map and footer
    fig_h = fig_w * aspect + header + footer + graph_h
    fig = plt.figure(figsize=(fig_w, fig_h), facecolor=rcfg["background"])
    fig.patch.set_gid("background")

    map_h = fig_w * aspect / fig_h
    ax = fig.add_axes([0, (footer + graph_h) / fig_h, 1, map_h])
    ax.set_axis_off()

    cmap, norm = draw_map_layers(ax, dem, transform, segs_map, colors, widths, facing, levels,
                                 rcfg, scfg, azimuth_deg)
    ax.set_aspect("auto")   # figure already has the map's aspect; fill the frame edge to edge

    ax.set_gid("map")
    lcfg = rcfg.get("color_scale", {"show": True})
    if lcfg.get("show", True):
        cb = add_color_scale(fig, cmap, norm, levels, lcfg, rcfg["title_color"], fig_h, footer)
        cb.ax.set_gid("color_scale")
    bcfg = rcfg.get("scale_bar", {"show": True})
    if bcfg.get("show", True):
        before = set(ax.get_children())
        add_scale_bar(ax, (left, right, bottom, top), bcfg, rcfg["title_color"],
                      rcfg["background"])
        _tag_new(ax, before, "scale_bar")
    ncfg = rcfg.get("north_star", {"show": True})
    if ncfg.get("show", True) and ncfg.get("place", "map") == "header":
        add_north_star_header(fig, ncfg, rcfg["title_color"], rcfg["background"],
                              rcfg["background"], fig_h, header).set_gid("north_star")
    elif ncfg.get("show", True):
        add_north_star(ax, ncfg, rcfg["title_color"], rcfg["background"],
                       rcfg["background"]).set_gid("north_star")
    from . import signature
    signature.draw_corner(ax, rcfg["title_color"], rcfg["background"])
    if labels and crs is not None:
        from .labels import draw_labels
        draw_labels(ax, labels, crs, (left, right, bottom, top), rcfg["title_color"],
                    rcfg["background"], float(rcfg.get("label_fontsize", 8.5)))

    if locator is not None and locator["lc"]["show"]:
        from .locator import add_inset
        _, locator["info"] = add_inset(ax, locator["bnd"], locator["lc"],
                                       (left, right, bottom, top), area,
                                       rcfg["title_color"], rcfg["background"])

    if graph is not None:
        if graph["kind"] == "profile" and graph["show_on_map"]:
            before = set(ax.get_children())
            mark_line_on_map(ax, graph, rcfg["title_color"], rcfg["background"])
            _tag_new(ax, before, "profile_line")
        rect = [0.09, (footer + 0.42) / fig_h, 0.86, (graph_h - 0.72) / fig_h]
        draw_graph(fig, rect, graph, cmap, norm, rcfg["title_color"],
                   rcfg["background"]).set_gid("elevation_graph")

    tc = rcfg["title_color"]
    fig.text(0.5, 1 - 0.55 / fig_h, _plain(area["title"]), ha="center", va="center", gid="title",
             color=tc, fontsize=30, fontweight="bold")
    fig.text(0.5, 1 - 1.0 / fig_h, _plain(area["subtitle"]), ha="center", va="center", gid="subtitle",
             color=tc, fontsize=12, alpha=0.85)
    credits = "\n".join(textwrap.wrap(" ".join(rcfg["credits"].split()), 95))
    fig.text(0.02, 0.4 / fig_h, credits, ha="left", va="center", color=tc, gid="credits",
             fontsize=6.5, alpha=0.75)
    signature.draw_footer(fig, tc, fig_h)

    written = []
    for fmt in rcfg["formats"]:
        path = f"{out_base}.{fmt}"
        fig.savefig(path, dpi=rcfg["dpi"], facecolor=fig.get_facecolor())
        if fmt == "svg":
            name_svg_images(path, _image_names(rcfg, scfg, water_mask(dem, rcfg) is not None))
        written.append(path)
    plt.close(fig)
    return written
