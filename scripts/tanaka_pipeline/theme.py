"""Poster background and text colours derived from the palette (config `render`).

  render.background:  a hex colour, or
                      auto-light  paper tinted by the palette's lightest colour
                      auto-dark   a deep shade of the palette's darkest colour
                      auto        whichever of the two contrasts more with the map
  render.title_color: a hex colour, or
                      auto        dark ink or light text, whichever contrasts more with the
                                  background (WCAG contrast ratio), at least 7:1

Runs after the palette is resolved, so `render.fill_colormap` is already a hex list.
The viewer, legend, credits and graph all use these two colours, so they follow too.
"""


def _rgb(h):
    h = h.lstrip("#")
    return [int(h[i:i + 2], 16) / 255 for i in (0, 2, 4)]


def _hex(rgb):
    return "#%02x%02x%02x" % tuple(int(round(min(max(v, 0), 1) * 255)) for v in rgb)


def _mix(a, b, t):
    """t of the way from colour a to colour b."""
    return [a[i] * (1 - t) + b[i] * t for i in range(3)]


def luminance(rgb):
    """WCAG relative luminance."""
    lin = [c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4 for c in rgb]
    return 0.2126 * lin[0] + 0.7152 * lin[1] + 0.0722 * lin[2]


def contrast(a, b):
    la, lb = sorted((luminance(a), luminance(b)), reverse=True)
    return (la + 0.05) / (lb + 0.05)


PAPER = _rgb("#fbf7ee")      # warm white the light background is tinted from
INK = _rgb("#000000")


def _light_bg(colors):
    lightest = max(colors, key=luminance)
    return _mix(PAPER, lightest, 0.18)


def _dark_bg(colors):
    darkest = min(colors, key=luminance)
    return _mix(darkest, INK, 0.62)


def _text_for(bg, colors):
    """Ink tinted by the palette's darkest colour, or paper tinted by its lightest;
    whichever contrasts more with bg, pushed further if needed to reach 7:1."""
    darkest, lightest = min(colors, key=luminance), max(colors, key=luminance)
    ink = _mix(darkest, INK, 0.75)
    light = _mix(lightest, [1, 1, 1], 0.85)
    best = ink if contrast(ink, bg) >= contrast(light, bg) else light
    target = INK if best is ink else [1, 1, 1]
    t = 0.0
    while contrast(best, bg) < 7.0 and t < 1.0:
        t += 0.1
        best = _mix(best, target, t)
    return best


def apply_theme(cfg):
    """Replace 'auto' values in render.background / render.title_color. Returns a record
    of what was chosen (for provenance and the run report), or {} if nothing was auto."""
    r = cfg["render"]
    colors = [_rgb(c) for c in r["fill_colormap"]]
    bg_spec, tc_spec = str(r.get("background", "")), str(r.get("title_color", ""))
    rec = {}
    if bg_spec.startswith("auto"):
        light, dark = _light_bg(colors), _dark_bg(colors)
        if bg_spec == "auto-light":
            bg = light
        elif bg_spec == "auto-dark":
            bg = dark
        elif bg_spec == "auto":
            mid = colors[len(colors) // 2]          # the map's typical colour
            bg = light if contrast(light, mid) >= contrast(dark, mid) else dark
        else:
            raise ValueError("render.background: use a hex colour, auto, auto-light or auto-dark")
        r["background"] = _hex(bg)
        rec["background"] = {"spec": bg_spec, "chosen": r["background"]}
    if tc_spec == "auto":
        tc = _text_for(_rgb(r["background"]), colors)
        r["title_color"] = _hex(tc)
        rec["title_color"] = {"spec": "auto", "chosen": r["title_color"],
                              "contrast": round(contrast(tc, _rgb(r["background"])), 2)}
    elif rec:                                       # auto background with a fixed text colour
        c = contrast(_rgb(r["title_color"]), _rgb(r["background"]))
        rec["title_color"] = {"spec": tc_spec, "contrast": round(c, 2)}
        if c < 4.5:
            print(f"      theme: title_color {tc_spec} has low contrast ({c:.1f}:1) on the auto "
                  f"background {r['background']}; consider title_color: auto")
    return rec
