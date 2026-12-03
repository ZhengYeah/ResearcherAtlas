# Validation record

Validated on 2026-12-03. This record distinguishes executed checks from configuration review.

## Executed successfully

| Check | Result |
| --- | --- |
| Frontend domain tests | 10 passed |
| Backend API/domain/import-validation tests | 21 passed |
| Data pipeline tests | 6 passed |
| Cloudflare Worker tests | 14 passed |
| Total automated tests | 51 passed |
| TypeScript type check | Passed |
| Next.js optimized static build | Passed |
| Canonical full demo validation | 36 institutions, 214 scholars, 324 publications |
| PMTiles export and real archive read/decode | Passed: 343 sparse tiles, zooms 0–14, 74,362 bytes |
| Repeat PMTiles generation | Byte-identical with the checked-in archive |
| SQL parsing, including Martin SQL function body | Passed with pglast; syntax validation only |
| Compose and CI YAML parsing | Passed |

The automated checks cover OR topic unions, repeated affiliations, globally distinct counts, filtered paper weights, literal search, invalid parameters, CSV escaping, off-page collaboration metadata, source normalization, identifier checks, real PMTiles serialization, R2 ranges and ETags, and cache-key separation.

## Full fixture API results

FastAPI TestClient exercised the actual canonical dataset:

| Selection | Unique scholars | Institutions | Unique papers | Countries |
| --- | ---: | ---: | ---: | ---: |
| All | 214 | 36 | 324 | 19 |
| MPC or PSI | 139 | 28 | 136 | 18 |
| Singapore | 16 | 3 | 54 | 1 |
| FHE or DP, United States | 18 | 4 | 24 | 1 |

The backend review checked 108 institution/topic combinations for detail-count agreement. Facets include all 19 countries, including countries outside the first page. API tests use demo repositories and do not substitute for a PostgreSQL execution test.

## Browser checks

The actual browser rendered the frontend. The following were exercised through UI controls:

- MPC selection and MPC+PSI union totals.
- Institution/city search for Singapore.
- Opening Nanyang Technological University from the result list.
- Scholar detail and publication tab contents, including synthetic-data disclosure.

The supplied test browser reports **WebGL disabled** (`GL_VENDOR=Disabled`, `GL_RENDERER=Disabled`). MapLibre therefore correctly reaches the unsupported-GPU state while the directory remains usable. GPU map appearance, map navigation, density polygons, and deck.gl arc rendering were **not visually verified**. The project keeps the requested MapLibre/deck.gl implementation and does not switch rendering technologies to mask this environment limit. No mobile-device, frame-rate, GPU-memory, or million-point benchmark was performed.

## Not executed here

- Docker Compose startup, PostGIS query execution, and the actual Martin server: Docker and PostgreSQL binaries were unavailable.
- The HTTP integration script `scripts/smoke_stack.py`: requires the running Docker stack. It is included in the container CI job.
- Cloudflare R2/Worker account provisioning or deployment: the Worker source and mocks are supplied.
- External academic API collection and large-scale synchronization.
- BGE-M3/SPECTER2 model downloads, embedding generation, or model-accuracy evaluation.

## Repeat locally

```bash
npm ci
python -m pip install -r backend/requirements-dev.txt -r pipeline/requirements.txt
npm test
PYTHONPATH=backend python -m pytest backend/tests -q
python -m unittest discover -s pipeline/tests -v
node --test infra/cloudflare/worker.test.mjs
npm run build
npm run typecheck
docker compose up --build -d
python scripts/smoke_stack.py
```

Run the type check after the build rather than while another process is regenerating Next.js route-type files. For a non-demo database, pass its matching canonical JSON to `scripts/smoke_stack.py --dataset ...`; the smoke test expects the selected fixture to match the database content.
