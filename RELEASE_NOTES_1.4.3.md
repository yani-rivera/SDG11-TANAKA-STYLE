# SDG11-TANAKA-STYLE 1.4.3

This release includes 1.4.0, 1.4.1 and 1.4.2. Full details in CHANGELOG.md.

## New
- **Locator map:** where the map is in the country, as an inset on the poster and as a
  standalone figure, from a local boundary file (e.g. OCHA COD-AB admin level 1). The
  boundary file's origin is required and recorded in provenance.json and the run report.
- **Signature:** author line (from CITATION.cff, with ORCID) and an optional logo on the
  poster footer, the map corner and the interactive viewer.
- **How to cite** in the interactive viewer, written from CITATION.cff with a DOI link.
- **GIS layer `extent`:** the map frame as a polygon in the GeoPackage.

## Fixed
- Map edges: no more dark band along the right edge of real maps (edge slivers without
  elevation data are trimmed instead of smeared).
- Viewer: roads are clipped to the map frame; road names sit on a smoothed, fairly straight
  stretch of road, so they no longer bunch up on bends.
- Viewer: zoom buttons at touch size (44 px) on phones; the signature is readable on any
  terrain.
- Viewer security: a title or road name containing HTML no longer blanks the page (the
  content was never executed); checked again with hostile names on desktop and phone.

## Licences
Code: MIT. Maps and data made with it: CC BY 4.0 by default (set in the config).
Elevation: Copernicus DEM GLO-30 © DLR e.V. 2010-2014 and © Airbus Defence and Space GmbH
2014-2018, provided under COPERNICUS by the European Union and ESA.
