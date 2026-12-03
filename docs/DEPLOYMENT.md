# Deployment

## Local demo and static preview

`npm ci && npm run dev` runs the standalone demonstration. `npm run build` exports `out/`, including a local Natural Earth basemap, canonical fixture, and actual PMTiles archive. Serve this output with an HTTP server supporting byte ranges. Nginx in the project is configured for this. Do not gzip or recompress the PMTiles file as an HTTP representation.

The default frontend needs WebGL2 to display MapLibre/deck.gl layers. If the browser cannot create a GPU context, the application shows an explanatory message and leaves the institution directory, filters, details, and export available. The development preview browser used during delivery had its WebGL renderer disabled; see VALIDATION.md. No map-rendering performance result is claimed.

## Full Docker deployment

Run `docker compose up --build -d` and open port 8080. Only the Nginx frontend is exposed to the host by default. PostgreSQL, the API, and Martin communicate on the Compose network. The API runs as an unprivileged container user. PostgreSQL persists in the named `atlas-db` volume.

The initializer imports `SEED_FILE` (default `./data/demo.json`) only if the atlas database is empty. A lock serializes initialization. It skips a populated database, so restarting the stack cannot add demo records to a live atlas. Refreshing live data is an explicit import operation.

The database image installs PostGIS into a pgvector PostgreSQL image. The first build therefore needs access to its package repositories as well as Docker image registries. Dependency lockfiles are included for the Node application and API. The Compose stack was provided and reviewed but could not run in the delivery environment because Docker was unavailable.

### Data loading

Before first initialization, prepare canonical JSON and validate it:

```bash
PYTHONPATH=backend python -m app.import_data data/imported.json --validate-only
SEED_FILE=./data/imported.json docker compose up --build -d
```

A new database volume is the cleanest way to evaluate a real corpus separately from the demo. For an existing database, follow `pipeline/README.md` for explicit imports. Back up data before using any replacement operation.

### API and tiles

- `/api/docs`: API explorer.
- `/api/health`: readiness, backing-store mode, and dataset status.
- `/api/institutions`: filtered, paginated directory.
- `/api/summary`: globally distinct counts.
- `/tiles/atlas/{z}/{x}/{y}`: dynamic Martin MVT.
- `/tiles/institutions.pmtiles`: bundled static demonstration archive.

The dynamic tile source is the default in Docker/API mode. A static PMTiles override is optional and must be generated from the same real-data version; never point a live deployment at the bundled demo archive.

## Cloudflare R2 and CDN

The supplied Worker in `infra/cloudflare/worker.mjs` has two bounded functions: serve PMTiles archives from R2 with byte ranges, and cache public Martin atlas tiles. The application/profile API remains on your server. `wrangler.example.toml` contains example bindings; it has no real account, token, or provisioned bucket.

1. Deploy PostgreSQL, FastAPI, Martin, and the frontend on your chosen container host.
2. Give Martin an HTTPS origin reachable by your Worker.
3. Create an R2 bucket and upload a versioned PMTiles archive generated from the reviewed corpus.
4. Configure `ATLAS_ARCHIVES`, `MARTIN_ORIGIN`, and `DATASET_VERSION` in your own Worker deployment.
5. Build the frontend with your API and tile URLs. Set a PMTiles URL only when its unfiltered snapshot matches that dataset version.

No cloud account has been connected or provisioned as part of this source delivery. The separate private interactive preview hosts the static demo only.

### Correct cache behavior

Cache keys retain `topics`, `q`, `country`, and `type`. Topic order is normalized, so `mpc,psi` and `psi,mpc` share an entry while `mpc` and `psi` do not. A dataset-version salt invalidates dynamic tiles after a data refresh. R2 range responses include `Content-Range`, `Content-Length`, and ETag headers. The source includes tests for valid, suffix, open-ended, and invalid ranges.

Use versioned archive names for durable caches. Replacing one archive in place while clients are reading ranges can mix bytes from different versions. Do not cache scholar/profile endpoints through the public-tile Worker.

## Performance boundaries

The UI uses native GPU circle layers instead of one DOM element per institution, limits device pixel ratio, defers profile retrieval, and uses a bounded collaboration overlay. The database route restricts high-zoom features by the viewport, serves common H3 summaries from precomputed tables, and computes compound topic unions with distinct IDs.

The JSON demo has 214 scholars and is intended for interaction review. It is not a large-scale benchmark. For production, measure first-map time, transferred bytes, p95 filter/API/tile latency, browser memory, frame time, and real low-end mobile behavior against your actual dataset. Benchmark at institution/edge counts relevant to the viewport rather than assuming paper-record count equals rendered-point count.

## Upstream references

- MapLibre large-data guidance: https://maplibre.org/maplibre-gl-js/docs/guides/large-data/
- PMTiles MapLibre integration: https://docs.protomaps.com/pmtiles/maplibre
- Martin function sources: https://maplibre.org/martin/sources-pg-functions/
- deck.gl MapLibre integration: https://deck.gl/docs/developer-guide/base-maps/using-with-maplibre
- Cloudflare R2 API: https://developers.cloudflare.com/r2/api/workers/workers-api-reference/
