# PrivacyAtlas

A runnable MVP for discovering privacy-computing researchers through their institutions. The application combines a global MapLibre map, deck.gl collaboration arcs, H3 aggregation, real PMTiles archives, and a FastAPI/PostGIS/Martin deployment.

**The included dataset is synthetic.** It contains 36 illustrative institution locations, 214 fictional researcher profiles, and 324 illustrative publications. Counts, affiliations, topics, and collaborations do not describe the named institutions' actual research activity. Locations are approximate city coordinates. This is a working product and ingestion foundation, not a completed worldwide scholar directory.

## Run the interactive demo

Requirements: Node.js 22+ and npm. No API key or database is needed for the default demo.

```bash
npm ci
npm run dev
```

Open **http://localhost:3000**. The demo uses local data, a bundled Natural Earth basemap, and the included PMTiles archive. It does not depend on a paid map provider. A static production build is available with `npm run build`; output is in `out/`.

The private hosted preview uses this demo mode. FastAPI, PostgreSQL, and Martin are provided in the source project; they are not hosted by the static preview.

## Run the full stack

Requirements: Docker Engine / Docker Desktop with Compose v2. The stack builds PostgreSQL 17 with PostGIS and pgvector, imports the included dataset, refreshes H3 aggregates, starts the API and Martin, and builds the frontend in API mode.

```bash
cp .env.example .env
docker compose up --build -d
docker compose logs -f seed api martin
```

Open **http://localhost:8080**. API documentation is at **http://localhost:8080/api/docs**. The web proxy routes the application API and its documentation under `/api/`.

```bash
curl http://localhost:8080/api/health
curl 'http://localhost:8080/api/summary?topics=mpc,psi'
curl 'http://localhost:8080/api/institutions?country=SG'
curl 'http://localhost:8080/tiles/atlas/0/0/0?topics=mpc'
```

The initial Docker dataset is still the **same synthetic demo**, now served by PostgreSQL. Health distinguishes the backing store from whether the underlying records are demo, live, mixed, or empty. API mode does not imply verified research data.

Stop services with `docker compose down`. The named database volume is retained.

## What works

- Interactive world map with institution selection, navigation, and zoom-dependent aggregation.
- Research-topic selection for MPC, FHE, PSI, DP, ZKP, PPML, TEE, and PIR.
- Institution, city, and country search, country/type filters, and empty-result states.
- Institution details, fictional researcher profiles, publication lists, and research-topic breakdowns.
- deck.gl collaboration arcs and a density view.
- CSV export of the active filtered result set.
- Explicit demo labeling, source notes, city-level location disclosure, and loading/error states.
- FastAPI repositories for demo JSON and PostgreSQL; paginated institution APIs, distinct totals, detail APIs, FTS, and embedding similarity against populated pgvector tables.
- Normalized authorship, topic, institution, publication, and time-aware affiliation tables.
- Server-side MVT generation through a whitelisted Martin function with the same filters as the directory.
- H3 aggregates for the common unfiltered/single-topic path; distinct counting for compound filters.
- A working PMTiles v3 exporter and a prebuilt archive.
- Academic source connectors, Polars/DuckDB staging, a transparent keyword classifier, and optional learned embedding adapters.
- Docker Compose, an Nginx proxy, Cloudflare R2/Worker examples, and automated checks.

## Architecture

```mermaid
flowchart TD
    A[Academic source connectors] --> B[Classification and normalization]
    B --> C[PostgreSQL · PostGIS · pgvector]
    C --> D[H3 aggregates]
    C --> E[FastAPI directory and profiles]
    D --> F[Martin dynamic MVT]
    B --> G[PMTiles snapshot exporter]
    F --> H[Cloudflare tile delivery]
    G --> H
    H --> I[MapLibre map and layers]
    E --> J[Next.js interface]
    J --> I
    J --> K[deck.gl collaboration arcs]
```

The hosted demo loads its small fixture locally so every interaction can be reviewed immediately. The API deployment uses paginated lists and viewport tile requests. It does not expose a whole-dataset bootstrap endpoint in PostgreSQL mode.

## Repository layout

| Path | Purpose |
| --- | --- |
| `app/`, `components/`, `lib/` | Next.js/React interface, map, API adapter, filter/counting rules |
| `backend/app/` | FastAPI, repositories, input validation, JSON import |
| `backend/tests/`, `tests/` | API and frontend domain tests |
| `pipeline/` | Academic ingestion, classification, staging, aggregation |
| `infra/db/` | PostGIS/pgvector image, schema, aggregate refresh, MVT function |
| `infra/martin/` | Restricted Martin source configuration |
| `infra/nginx/` | Frontend image and API/tile reverse proxy |
| `infra/cloudflare/` | R2 byte-range delivery and filter-aware tile cache |
| `scripts/` | Reproducible fixtures, map asset preparation, tile export, smoke checks |
| `data/demo.json` | Canonical synthetic fixture |
| `public/data/`, `public/tiles/` | Bundled demo data, Natural Earth geometry, real PMTiles archive |
| `docs/` | Architecture, data rules, deployment and validation notes |

## Configuration

Next.js `NEXT_PUBLIC_*` values are **build-time settings**. Rebuild after changing them. Server keys must never use that prefix.

| Variable | Meaning |
| --- | --- |
| `NEXT_PUBLIC_DATA_MODE` | `demo` by default; `api` for the API/tile deployment |
| `NEXT_PUBLIC_API_BASE_URL` | API prefix, normally `/api` behind Nginx |
| `NEXT_PUBLIC_TILE_BASE_URL` | Tile prefix, normally `/tiles` |
| `NEXT_PUBLIC_PMTILES_URL` | Optional archive URL for an unfiltered, synchronized snapshot |
| `DATA_MODE` | API backing store: `demo` or `postgres` |
| `DATABASE_URL` | Server-side PostgreSQL connection string |
| `DEMO_DATA_PATH` | Explicit JSON fixture path for demo mode |
| `OPENALEX_API_KEY` | Optional source credential; needed for larger paginated imports |

For local API-only development:

```bash
python -m venv .venv
source .venv/bin/activate
pip install -r backend/requirements-dev.txt -r pipeline/requirements.txt
PYTHONPATH=backend DATA_MODE=demo uvicorn app.main:create_app --factory --port 8000
```

Open **http://localhost:8000/api/docs** for the API explorer. Setting the frontend to API mode additionally requires a Martin tile endpoint; the API-only command does not start Martin. Use Docker for the complete integration.

## Reproduce assets and run checks

```bash
python scripts/generate_demo.py
node scripts/prepare_land.mjs
python scripts/build_tiles.py
npm test
npm run typecheck
PYTHONPATH=backend python -m pytest backend/tests
npm run build
```

After starting Docker, run the HTTP integration smoke test:

```bash
python scripts/smoke_stack.py --base http://localhost:8080
```

It checks API readiness, unique counts, topic unions, filter/list agreement, a real decoded Martin world tile, and PMTiles byte-range delivery. See [validation notes](docs/VALIDATION.md) for what was and was not executed in the delivery environment.

## Bring in real research data

Start with a bounded OpenAlex import and review the normalized result. Retain original IDs and provenance; do not merge people on name alone. A publication affiliation is evidence of affiliation at publication time, not confirmation of current employment. Missing coordinates must remain unresolved rather than being guessed from names.

The detailed CLI and optional model instructions are in [pipeline/README.md](pipeline/README.md). Data-model decisions are in [docs/DATA_MODEL.md](docs/DATA_MODEL.md). Production/cloud deployment guidance is in [docs/DEPLOYMENT.md](docs/DEPLOYMENT.md).

## MVP boundaries

The project does not claim global completeness, reliable automatic identity resolution, calibrated classification accuracy, current-employment verification, or measured million-point performance. Learned models are optional and are not downloaded into the demo. Cloudflare configuration is included; no personal Cloudflare account or infrastructure has been provisioned. The default atlas is a development dataset, not a research ranking.

See [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md) for map-data attribution and dependency notices.
