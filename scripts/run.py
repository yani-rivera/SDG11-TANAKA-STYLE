"""Run the Tanaka pipeline:  python scripts/run.py --config config/config.yaml"""

import argparse
import sys
from datetime import datetime, timezone
from pathlib import Path

SCRIPTS = Path(__file__).resolve().parent
PROJECT_ROOT = SCRIPTS.parent
sys.path.insert(0, str(SCRIPTS))

from tanaka_pipeline.config import load_config, load_area, resolve          # noqa: E402
from tanaka_pipeline.fetch_dem import get_dem, dem_origin                    # noqa: E402
from tanaka_pipeline.preprocess import prepare                               # noqa: E402
from tanaka_pipeline.contours import contour_lines, contour_levels           # noqa: E402
from tanaka_pipeline.tanaka import segment_facing, pixel_to_map, style_segments  # noqa: E402
from tanaka_pipeline.render import render_map, render_map_image              # noqa: E402
from tanaka_pipeline.web import build_viewer, viewer_config                   # noqa: E402
from tanaka_pipeline.roads import get_roads, CREDIT as ROADS_CREDIT            # noqa: E402
from tanaka_pipeline.report import build_report                               # noqa: E402
from tanaka_pipeline.graph import graph_config, build as build_graph, write_csv, summary  # noqa: E402
from tanaka_pipeline import export as vec                                     # noqa: E402
from tanaka_pipeline.interval import resolve_interval                         # noqa: E402
from tanaka_pipeline.provenance import write_provenance, append_run_log      # noqa: E402
from tanaka_pipeline.colors import resolve_colors, PaletteError               # noqa: E402
from tanaka_pipeline.theme import apply_theme                                 # noqa: E402
from tanaka_pipeline.palettes.sources import SHORT_CITATIONS                  # noqa: E402
from tanaka_pipeline import locator as loc                                    # noqa: E402


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--config", default=str(PROJECT_ROOT / "config" / "config.yaml"))
    ap.add_argument("--area", help="area_id from the catalog (overrides area_id in the config)")
    ap.add_argument("--refresh-dem", action="store_true",
                    help="download the DEM again even if it is cached")
    args = ap.parse_args()

    cfg = load_config(args.config)
    if args.area:
        cfg["area_id"] = args.area
    area = load_area(cfg)
    try:
        gcfg = graph_config(cfg["render"])          # checked before any download
        ecfg = vec.export_config(cfg)
        origin = dem_origin(cfg)                     # where the elevation data comes from
        lcfg = loc.locator_config(cfg)               # boundary file + its origin
        from tanaka_pipeline import signature        # signature on posters and viewer
        signature.configure(cfg)
    except ValueError as e:
        sys.exit(str(e))
    try:
        resolve_colors(cfg)          # palette names -> hex lists (+ citation, check)
        theme = apply_theme(cfg)     # 'auto' background / title colour from the palette
    except (PaletteError, ValueError) as e:
        sys.exit(str(e))
    if theme:
        print(f"      theme: background {cfg['render']['background']}, "
              f"text {cfg['render']['title_color']}"
              + (f" (contrast {theme['title_color']['contrast']}:1)" if 'title_color' in theme else ""))
    fill = cfg["_palette_info"].get("render.fill_colormap", {})
    if fill.get("source") in SHORT_CITATIONS:      # credit the palette on the map itself
        base = " ".join(cfg["render"]["credits"].split()).rstrip()
        sep = " " if base.endswith((".", "!", "?")) else ". "
        cfg["render"]["credits"] = (f"{base}{sep}Colours: {fill['name']}, "
                                    f"{SHORT_CITATIONS[fill['source']]}.")
    if lcfg["_on"]:                                # credit the boundaries on the map
        base = " ".join(cfg["render"]["credits"].split()).rstrip()
        sep = " " if base.endswith((".", "!", "?")) else ". "
        cfg["render"]["credits"] = f"{base}{sep}{loc.credit_line(lcfg)}"
    for where, rec in cfg["_palette_info"].items():
        for w in (rec.get("check") or {}).get("warnings", []):
            print(f"      palette check ({where}): {w}")
    run_id = f"{cfg['area_id']}_{datetime.now(timezone.utc):%Y%m%dT%H%M%SZ}"
    run_dir = resolve(cfg, cfg["output"]["dir"]) / run_id
    run_dir.mkdir(parents=True, exist_ok=True)

    print(f"[1/5] DEM ({cfg['dem']['source']})")
    dem_path, dem_sources, dem_cache = get_dem(cfg, area, args.refresh_dem)

    print("[2/5] Reproject, fill, smooth")
    dem, transform, crs = prepare(dem_path, area, cfg)

    print("[3/5] Contours")
    interval, interval_source, interval_details = resolve_interval(cfg, area, dem)
    print(f"      interval {interval:g} m ({interval_source})")
    lines = contour_lines(dem, interval, cfg["contours"]["min_vertices"])
    extra = cfg["contours"].get("extra_levels_m") or []
    if extra:                           # extra lines on flat ground, e.g. a valley floor
        from tanaka_pipeline.contours import extra_lines
        more = extra_lines(dem, extra, contour_levels(dem, interval),
                           cfg["contours"]["min_vertices"])
        lines = lines + more
        print(f"      extra contour levels {', '.join(f'{float(v):g}' for v in extra)} m: "
              f"{len(more)} lines")
    from tanaka_pipeline.render import water_config, water_mask
    wcfg = water_config(cfg["render"])
    if wcfg["show"]:                    # no contours on the water (incl. the 0 m line at sea)
        n0 = len(lines)
        lines = [ln for ln in lines if ln[0] > float(wcfg["max_m"])]
        print(f"      water at or below {float(wcfg['max_m']):g} m: {n0 - len(lines)} contour lines dropped")
        wmask = water_mask(dem, cfg["render"])
        if wcfg.get("coastline", True) and wmask is not None:
            from tanaka_pipeline.contours import coast_lines
            coast = coast_lines(wmask, float(wcfg["max_m"]), cfg["contours"]["min_vertices"])
            lines = lines + coast
            print(f"      coastline: {len(coast)} lines with Tanaka shading")

    print("[4/5] Tanaka shading")
    segs_px, facing = segment_facing(dem, lines, cfg["tanaka"]["light_azimuth_deg"])
    segs_map = pixel_to_map(segs_px, transform)
    colors, widths = style_segments(facing, cfg["tanaka"])

    levels = contour_levels(dem, interval)
    locator = None
    if lcfg["_on"]:
        try:
            locator = {"bnd": loc.load_boundaries(lcfg, crs), "lc": lcfg}
        except (ValueError, OSError) as e:
            sys.exit(f"locator: {e}")
    graph, graph_csv = None, None
    if gcfg["show"]:
        try:
            graph = build_graph(dem, transform, crs, levels, gcfg)
        except ValueError as e:
            sys.exit(str(e))
        graph_csv = write_csv(graph, run_dir / f"{gcfg['kind']}_{cfg['area_id']}.csv")
        print(f"      elevation graph: {gcfg['kind']}")

    from tanaka_pipeline.labels import get_labels, CREDIT as LABELS_CREDIT
    labels, labels_src = get_labels(cfg, area, args.refresh_dem)
    if labels:                          # credit OSM on the poster (and in the viewer below)
        base = " ".join(cfg["render"]["credits"].split()).rstrip()
        sep = " " if base.endswith((".", "!", "?")) else ". "
        cfg["render"]["credits"] = base + sep + LABELS_CREDIT

    print("[5/5] Render")
    outputs = render_map(dem, transform, segs_map, colors, widths, facing,
                         levels, area, cfg["render"],
                         cfg.get("shadow"), cfg["tanaka"]["light_azimuth_deg"],
                         run_dir / f"tanaka_{cfg['area_id']}",
                         graph=graph, graph_h=float(gcfg["height_in"]), locator=locator,
                         labels=labels, crs=crs)
    if graph_csv:
        outputs = list(outputs) + [graph_csv]
    if locator is not None:
        h, w = dem.shape
        frame = (transform.c, transform.c + w * transform.a, transform.f + h * transform.e,
                 transform.f)
        if lcfg["standalone"]:
            paths, locator["info"] = loc.standalone(locator["bnd"], lcfg, frame, area,
                                                    cfg["render"],
                                                    run_dir / f"locator_{cfg['area_id']}")
            outputs = list(outputs) + paths
        hl = locator.get("info", {}).get("highlight")
        hl = ", ".join(hl) if hl else ("no unit highlighted" if "info" in locator else "viewer only")
        print(f"      locator: {hl}"
              f" ({'inset' if lcfg['show'] else 'no inset'}"
              f"{', standalone figure' if lcfg['standalone'] else ''})")

    vector_counts = {}
    if ecfg["formats"]:
        print(f"      vector layers: {', '.join(ecfg['formats'])}")
        layers = {}
        if "contours" in ecfg["layers"]:
            layers["contours"] = vec.contours_layer(lines, transform, interval, ecfg["index_every"])
        if "bands" in ecfg["layers"]:
            layers["bands"] = vec.bands_layer(dem, transform, levels,
                                              cfg["render"]["fill_colormap"],
                                              cfg["render"].get("sea_colors"))
        if "tanaka" in ecfg["layers"]:
            layers["tanaka"] = vec.tanaka_layer(segs_map, facing, colors, widths,
                                                vec.segment_levels(lines))
        if "profile" in ecfg["layers"] and graph is not None and graph["kind"] == "profile":
            layers["profile"] = vec.profile_layer(graph)
        if "extent" in ecfg["layers"]:
            layers["extent"] = vec.extent_layer(dem, transform, area)
        try:
            vpaths, vector_counts = vec.write_layers(layers, crs, run_dir, cfg["area_id"], ecfg)
            outputs = list(outputs) + vpaths
        except vec.ExportError as e:
            print(f"      vector layers skipped: {e}")

    vcfg = viewer_config(cfg)
    viewer_info = {}
    if vcfg["make"]:
        from matplotlib.colors import BoundaryNorm
        print("      interactive viewer")
        roads_fc, roads_src = get_roads(cfg, area, args.refresh_dem)
        map_rgb = render_map_image(dem, transform, segs_map, colors, widths, facing, levels,
                                   cfg["render"], cfg.get("shadow"),
                                   cfg["tanaka"]["light_azimuth_deg"], int(vcfg["max_px"]))
        from tanaka_pipeline.colors import fill_cmap
        cmap = fill_cmap(cfg["render"]["fill_colormap"], levels, cfg["render"].get("sea_colors"))
        vnorm = BoundaryNorm(levels, cmap.N, extend="both")
        base = " ".join(cfg["render"]["credits"].split()).rstrip()
        sep = " " if base.endswith((".", "!", "?")) else ". "
        credits = base + (f"{sep}{ROADS_CREDIT}" if roads_fc else "")
        vloc = None
        if locator is not None and loc.viewer_on(lcfg):
            h, w = dem.shape
            vframe = (transform.c, transform.c + w * transform.a, transform.f + h * transform.e,
                      transform.f)
            vloc, vinfo = loc.viewer_image(locator["bnd"], lcfg, vframe, area, cfg["render"])
            locator.setdefault("info", vinfo)
            print(f"      locator in the viewer: {', '.join(vinfo['highlight']) or 'no unit highlighted'}")
        viewer = build_viewer(cfg, area, dem, transform, map_rgb, lines, interval, levels, cmap,
                              vnorm, graph, run_dir, outputs, credits, crs=crs, roads_fc=roads_fc,
                              locator=vloc)
        if viewer:
            outputs = list(outputs) + [viewer]
            viewer_info = {"file": Path(viewer).name,
                           "roads_source": roads_src,
                           "roads": len(roads_fc["features"]) if roads_fc else 0}

    if cfg["render"].get("poster_check"):   # colour blindness, greyscale, phone size
        from tanaka_pipeline.palettes.poster_check import poster_sheet
        for png in [str(p) for p in outputs if str(p).endswith(".png")
                    and not Path(p).name.startswith("locator_")]:
            files = poster_sheet(png, run_dir / "checks")
            outputs = list(outputs) + [files["sheet"], files["phone"]]

    stats = {
        "dem_cache": dem_cache,
        "crs": crs,
        "dem_shape": list(dem.shape),
        "elev_min_m": float(dem.min()),
        "elev_max_m": float(dem.max()),
        "interval_m": interval,
        "interval_source": interval_source,
        **interval_details,
        "n_contour_lines": len(lines),
        "n_segments": int(len(facing)),
        "palette_sources": cfg["_palette_info"],
        "dem_origin": origin,
        "theme": theme,
    }
    if graph is not None:
        stats["elevation_graph"] = summary(graph)
    if vector_counts:
        stats["vector_features"] = vector_counts
    if viewer_info:
        stats["viewer"] = viewer_info
    if labels:
        stats["labels"] = {"source": labels_src, "credit": LABELS_CREDIT,
                           "places": [{"name": f["properties"]["name"],
                                       "osm_id": f["properties"]["osm_id"],
                                       "place": f["properties"]["place"],
                                       "population": f["properties"]["population"]}
                                      for f in labels]}
    if locator is not None:
        from tanaka_pipeline.provenance import file_sha256
        stats["locator"] = {
            "inset": bool(lcfg["show"]), "corner": lcfg["corner"] if lcfg["show"] else None,
            "standalone": bool(lcfg["standalone"]),
            "viewer": bool(vcfg["make"] and loc.viewer_on(lcfg)),
            "highlight": locator.get("info", {}).get("highlight", []),
            "boundaries_file": Path(lcfg["_path"]).name,
            "boundaries_sha256": file_sha256(lcfg["_path"]),
            "boundaries_layer": lcfg["boundaries"].get("layer"),
            "name_field": locator["bnd"]["name_field"],
            "boundaries_origin": {k: str(v) for k, v in lcfg["boundaries"]["origin"].items()
                                  if v is not None},
        }
    record = write_provenance(cfg, area, run_id, run_dir, dem_path, dem_sources,
                              [str(p) for p in outputs], stats)
    poster = next((str(p) for p in outputs if str(p).endswith(".png") and "checks" not in str(p)
                   and not Path(p).name.startswith("locator_")), None)
    report = build_report(record, cfg, run_dir, poster)
    if report:                          # list the report in provenance.json too
        import json
        prov = run_dir / "provenance.json"
        rec = json.loads(prov.read_text(encoding="utf-8"))
        rec["outputs"].append(Path(report).relative_to(Path(cfg["_project_root"])).as_posix())
        prov.write_text(json.dumps(rec, indent=2, ensure_ascii=False), encoding="utf-8")
        record["outputs"] = rec["outputs"]
        outputs = list(outputs) + [report]
    append_run_log(resolve(cfg, cfg["output"]["run_log"]), record)
    print("Done:", *outputs, sep="\n  ")


if __name__ == "__main__":
    main()
