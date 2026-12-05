"""Human-readable run report (config `report`): one PDF per run, next to the outputs.

What was made, for which area, from which data, with which settings, how to reproduce it,
the credits and licences, and how to cite it. Built from provenance.json's record, so the
report and the machine-readable provenance always agree. The author, licence and citation
are read from CITATION.cff (no names in the code); `report.author` and
`report.map_license` can override them.
"""

import textwrap
from datetime import datetime
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import yaml
from matplotlib.backends.backend_pdf import PdfPages

DEFAULTS = {"make": True, "map_license": "CC BY 4.0", "author": None}
A4 = (8.27, 11.69)
MARGIN, LINE = 0.75, 0.165          # inches; body line height
BODY, SMALL, HEAD = 9, 7.5, 12

DESCRIBE = {".png": "poster (image)", ".pdf": "poster, editable vector (print)",
            ".svg": "poster, editable vector with named layers",
            ".gpkg": "GIS layers (GeoPackage, UTM)", ".geojson": "GIS layer (GeoJSON, WGS84)",
            ".html": "interactive viewer (self-contained)", ".csv": "graph data (UTF-8)",
            ".json": "provenance (machine-readable)"}


def report_config(cfg):
    return {**DEFAULTS, **(cfg.get("report") or {})}


def _citation(root):
    path = Path(root) / "CITATION.cff"
    if not path.exists():
        return {}
    with path.open(encoding="utf-8") as f:
        return yaml.safe_load(f) or {}


def _author(cit, rcfg):
    if rcfg.get("author"):
        return rcfg["author"]
    names = [" ".join(p for p in (a.get("given-names"), a.get("family-names")) if p)
             for a in cit.get("authors", [])]
    return ", ".join(n for n in names if n) or "the author"


class _Doc:
    """Very small text layout engine on A4 pages."""

    def __init__(self, pdf, color="#1b2433"):
        self.pdf, self.color, self.fig, self.y = pdf, color, None, 0
        self._new_page()

    def _new_page(self):
        if self.fig is not None:
            self.pdf.savefig(self.fig)
            plt.close(self.fig)
        self.fig = plt.figure(figsize=A4)
        self.y = A4[1] - MARGIN

    def _need(self, h):
        if self.y - h < MARGIN:
            self._new_page()

    def _text(self, x, s, size, **kw):
        self.fig.text(x / A4[0], self.y / A4[1], s, fontsize=size, color=self.color,
                      va="top", ha="left", **kw)

    def heading(self, s):
        self._need(LINE * 3)
        self.y -= LINE * 0.8
        self._text(MARGIN, s, HEAD, fontweight="bold")
        self.y -= LINE * 1.6

    def para(self, s, size=BODY, width=100, indent=0.0):
        for line in textwrap.wrap(" ".join(str(s).split()), width) or [""]:
            self._need(LINE)
            self._text(MARGIN + indent, line, size)
            self.y -= LINE * (size / BODY)
        self.y -= LINE * 0.3

    def rows(self, pairs, key_w=2.2, width=70):
        for k, v in pairs:
            lines = textwrap.wrap(" ".join(str(v).split()), width) or [""]
            self._need(LINE * len(lines))
            self._text(MARGIN, k, BODY, fontweight="bold")
            for i, line in enumerate(lines):
                self._text(MARGIN + key_w, line, BODY)
                self.y -= LINE
        self.y -= LINE * 0.3

    def close(self):
        self.pdf.savefig(self.fig)
        plt.close(self.fig)


def _palette_rows(stats):
    rows = []
    for where, rec in (stats.get("palette_sources") or {}).items():
        name = rec.get("name") or rec.get("spec") or "custom hex list"
        spec = rec.get("spec") if isinstance(rec.get("spec"), dict) else {}
        extra = ", ".join(f"{k} {v}" for k, v in spec.items() if k in ("ramp_range", "reverse", "n"))
        rows.append((f"Palette ({where.split('.')[-1]})", f"{name}" + (f" ({extra})" if extra else "")))
        if rec.get("citation"):
            rows.append(("Palette citation", rec["citation"]))
        for w in (rec.get("check") or {}).get("warnings", []):
            rows.append(("Palette check", w))
    return rows


def build_report(record, cfg, run_dir, poster_png=None):
    rcfg = report_config(cfg)
    if not rcfg["make"]:
        return None
    root = cfg["_project_root"]
    cit = _citation(root)
    author = _author(cit, rcfg)
    year = record["timestamp_utc"][:4]
    area, stats, c = record["area"], record["stats"], record["config"]
    out = Path(run_dir) / f"report_{area['area_id']}.pdf"
    when = datetime.fromisoformat(record["timestamp_utc"]).strftime("%d %B %Y, %H:%M UTC")
    with PdfPages(out, metadata={"Title": f"{area['title']} - run report",
                                 "Author": author, "Subject": "Illuminated contour map run report",
                                 "Keywords": "Tanaka; illuminated contours; provenance"}) as pdf:
        doc = _Doc(pdf)
        if poster_png and Path(poster_png).exists():          # thumbnail, top right
            img = plt.imread(poster_png)
            h_in = 3.2
            w_in = h_in * img.shape[1] / img.shape[0]
            ax = doc.fig.add_axes([(A4[0] - MARGIN - w_in) / A4[0], (A4[1] - MARGIN - h_in) / A4[1],
                                   w_in / A4[0], h_in / A4[1]])
            ax.imshow(img)
            ax.set_axis_off()
        doc._text(MARGIN, area["title"], 20, fontweight="bold")
        doc.y -= 0.42
        doc._text(MARGIN, "Run report · illuminated contours", HEAD)
        doc.y -= 0.32
        doc.rows([("Run", record["run_id"]), ("Made", when), ("By", author),
                  ("Pipeline", f"{cit.get('title', record['pipeline'])} v{record['script_version']}")],
                 key_w=0.9, width=34)
        doc.y = min(doc.y, A4[1] - MARGIN - 3.4)

        doc.heading("What was made")
        for o in record["outputs"]:
            name = Path(o).name
            what = (f"locator map, {Path(o).suffix[1:]}" if name.startswith("locator_")
                    else DESCRIBE.get(Path(o).suffix, 'file'))
            doc.para(f"• {name} — {what}", indent=0.1)
        doc.para("• provenance.json — everything below, machine-readable", indent=0.1)
        doc.para(f"\u2022 {out.name} \u2014 this report", indent=0.1)

        doc.heading("Area")
        doc.rows([("Name", f"{area['title']} · {area['subtitle']}"),
                  ("Bounding box", f"W {area['west']}, S {area['south']}, E {area['east']}, "
                                   f"N {area['north']} (WGS84)"),
                  ("Map projection", f"{stats.get('crs')} (UTM, metres)"),
                  ("Grid", f"{stats['dem_shape'][1]} × {stats['dem_shape'][0]} cells of "
                           f"{c['dem']['resolution_m']} m")])

        doc.heading("Elevation data")
        src, og = c["dem"]["source"], stats.get("dem_origin") or {}
        rows = [("Dataset", og.get("name", "not stated")),
                ("Obtained from", og.get("url", "not stated")),
                ("How", og.get("obtained", "not stated") if src == "local"
                 else og.get("obtained", "")),
                ("Data licence", og.get("license", "not stated"))]
        if src == "local":
            rows.append(("Local file", record["dem_file"]))
        else:
            rows.append(("Files", f"{len(record['dem_sources'])} tile(s); cache {stats.get('dem_cache', '')}"))
        doc.rows(rows + [
                  ("DEM file SHA-256", record["dem_sha256"]),
                  ("Elevation range", f"{stats['elev_min_m']:,.0f} to {stats['elev_max_m']:,.0f} m "
                                      f"(after reprojection and smoothing)")])
        if src == "local" and og.get("credit"):
            doc.para(f"Data credit required by the source: {og['credit']}", size=SMALL)

        lo = stats.get("locator")
        if lo:
            bo = lo.get("boundaries_origin") or {}
            doc.heading("Boundaries (locator map)")
            doc.rows([("Dataset", bo.get("name", "not stated")),
                      ("Obtained from", bo.get("url", "not stated")),
                      ("When", bo.get("obtained", "not stated")),
                      ("Data licence", bo.get("license", "not stated")),
                      ("Local file", lo["boundaries_file"]
                       + (f", layer {lo['boundaries_layer']}" if lo.get("boundaries_layer") else "")),
                      ("File SHA-256", lo["boundaries_sha256"])])

        doc.heading("Settings")
        t, sh = c["tanaka"], c.get("shadow") or {}
        rows = [("Contour interval", f"{stats['interval_m']:g} m ({stats['interval_source']})"),
                ("Contours", f"{stats['n_contour_lines']:,} lines, {stats['n_segments']:,} Tanaka segments; "
                             f"fragments under {c['contours']['min_vertices']} vertices dropped"),
                ("Smoothing", f"Gaussian, sigma {c['preprocess']['smooth_sigma_px']} px"),
                ("Light", f"from {t['light_azimuth_deg']}° (azimuth); lines {t['width_min']}–"
                          f"{t['width_max']} pt; lit {t['light_color']}, shaded {t['dark_color']}"),
                ("Shadows", f"{sh.get('mode', 'none')}, {len(sh.get('layers', []))} layer(s)")]
        rows += _palette_rows(stats)
        th = stats.get("theme") or {}
        if th:
            parts = []
            if "background" in th:
                parts.append(f"background {th['background']['chosen']} ({th['background']['spec']})")
            if "title_color" in th:
                tc = th["title_color"]
                parts.append(f"text {tc.get('chosen', tc['spec'])}, contrast {tc['contrast']}:1")
            rows.append(("Colours from palette", "; ".join(parts)))
        g = stats.get("elevation_graph")
        if g and g.get("kind") == "profile":
            (lo0, la0), (lo1, la1) = g["from_lonlat"], g["to_lonlat"]
            rows.append(("Graph", f"elevation profile A\u2013A\u2032 from {la0:.4f}, {lo0:.4f} to "
                                  f"{la1:.4f}, {lo1:.4f} (lat, lon); {g['length_m'] / 1000:.1f} km; "
                                  f"{g['elev_min_m']:,.0f}\u2013{g['elev_max_m']:,.0f} m"))
        elif g:
            rows.append(("Graph", f"land by elevation, {g.get('n_bands')} bands, "
                                  f"{g.get('style')}, in {g.get('unit')}"))
        vf = stats.get("vector_features")
        if vf:
            rows.append(("GIS layers", ", ".join(f"{k} {v:,}" for k, v in vf.items())))
        v = stats.get("viewer")
        if v:
            rows.append(("Viewer", f"{v['file']}; roads: {v.get('roads', 0)} line(s)"
                                   + (f" from {v['roads_source']}" if v.get("roads_source") else "")))
        if lo:
            where = []
            if lo["inset"]:
                where.append(f"inset, {lo['corner']}")
            if lo["standalone"]:
                where.append("standalone figure")
            rows.append(("Locator map", f"{'; '.join(where)}; highlighted: "
                                        f"{', '.join(lo['highlight']) or 'none'}"
                                        f" (field {lo.get('name_field') or 'none'})"))
        rows.append(("Poster", f"{c['render']['figure_width_in']} in wide, {c['render']['dpi']} dpi, "
                               f"formats {', '.join(c['render']['formats'])}"))
        doc.rows(rows)

        doc.heading("Reproduce this run")
        doc.rows([("Command", f"python scripts/run.py --config {record['config_path']}"
                              f" --area {area['area_id']}"),
                  ("Config SHA-256", record["config_sha256"]),
                  ("Git commit", record.get("git_commit") or "not a git checkout"),
                  ("Python / OS", f"{record['python']} / {record['platform']}"),
                  ("Packages", ", ".join(f"{k} {v}" for k, v in record["packages"].items() if v))])
        doc.para("The full configuration, the source URLs and the file hashes are in "
                 "provenance.json in the same folder.", size=SMALL)

        doc.heading("Credits and licences")
        doc.para(f"Elevation: {' '.join(c['render']['credits'].split())}")
        if lo:
            bo = lo.get("boundaries_origin") or {}
            doc.para(f"Boundaries (locator map): {bo.get('credit') or bo.get('name', '')}"
                     + (f", {bo['license']}" if bo.get("license") else "") + ".")
        if v and v.get("roads"):
            doc.para("Roads (viewer): © OpenStreetMap contributors, available under the Open "
                     "Database License (ODbL).")
        doc.para(f"Maps and data from this run: © {year} {author}, licensed under "
                 f"{rcfg['map_license']}. Keep the data credits above when you reuse them.")
        doc.para(f"Software: {cit.get('title', 'this pipeline')}, © {year} {author}, "
                 f"{cit.get('license', 'see LICENSE')} licence.")

        doc.heading("How to cite")
        released = str(cit.get("date-released") or year)[:4]
        ref = (f"{author} ({released}). "
               f"{cit.get('title', 'Illuminated contour pipeline')} (version {cit.get('version', record['script_version'])}) "
               f"[Software].")
        if cit.get("doi"):
            ref += f" https://doi.org/{cit['doi']}"
        doc.para(ref)
        if cit.get("repository-code"):
            doc.para(f"Code: {cit['repository-code']}", size=SMALL)
        doc.close()
    return str(out)
