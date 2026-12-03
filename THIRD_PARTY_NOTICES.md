# Third-party notices

## Map data

The bundled simplified land geometry is generated from `world-atlas@2.0.2`, which distributes prebuilt TopoJSON derived from Natural Earth.

- Natural Earth: https://www.naturalearthdata.com/
- Natural Earth terms: https://www.naturalearthdata.com/about/terms-of-use/
- world-atlas source and license: https://github.com/topojson/world-atlas
- Conversion: `scripts/prepare_land.mjs`; no live basemap API calls are required.

Natural Earth data is public domain. world-atlas and topojson-client use ISC licensing. The user-facing map includes Natural Earth attribution.

## Software

The repository pins resolved JavaScript dependencies in `package-lock.json`. Each dependency retains its own license. Major components include Next.js/React, MapLibre GL JS, deck.gl, H3, PMTiles, FastAPI, PostgreSQL, PostGIS, pgvector, Martin, Polars, DuckDB, and Nginx. Consult the package metadata and upstream repositories before redistribution of built containers or binaries; their terms are not replaced by this file.

## Demonstration content

All bundled researcher profiles, publications, research assignments, affiliations, numerical statistics, and collaborations are synthetic demonstration records. Real institution names and public website URLs provide illustrative map context. No institutional sponsorship, endorsement, or actual research activity is represented by the demonstration numbers.

Academic connectors fetch metadata from third-party services. The operators' current terms, API budgets, rate limits, and any redistribution obligations apply to data imported with those connectors. Do not assume that access to a public API grants every downstream right.
