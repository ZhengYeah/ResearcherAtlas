# Data, H3, PMTiles and ingestion

This is an MVP data pipeline, with an immediately runnable synthetic dataset and explicit adapters for real academic metadata. The included scholars, papers and collaboration counts are fictional. Institution names and approximate city positions are demonstration landmarks.

## Setup and tests

Run from the project root with Python 3.12+:

```sh
python -m pip install -r pipeline/requirements.txt
python -m unittest discover -s pipeline/tests -v
node --test infra/cloudflare/worker.test.mjs
```

The pipeline tests exercise distinct counts across multiple affiliations/topics, PMTiles write/read/decode, identifier checks, source staging, and latest-publication affiliation selection. Worker tests cover byte ranges, ETags and cache-key separation. Docker/PostGIS/Martin require a separate runtime smoke test; mocked Worker tests do not constitute deployment verification.

## Real PMTiles snapshot

```sh
python scripts/build_tiles.py
python scripts/build_tiles.py --input data/demo.json --output public/tiles/psi.pmtiles --topics psi
python scripts/build_tiles.py --input data/demo.json --output public/tiles/mpc-psi.pmtiles --topics mpc,psi
```

The first command writes `public/tiles/institutions.pmtiles` and `institutions.lod.json`. The archive is PMTiles v3 with gzip-compressed MVT payloads, source layer `atlas`, and sparse tiles at zooms 0–14. Generation validates the archive by traversing its directory and decoding its world tile. The small bundled snapshot is suitable for local, nginx, object storage or a range-capable CDN.

| Zoom | Data |
| --- | --- |
| 0–1 | H3 resolution 0 distinct aggregates |
| 2–3 | H3 resolution 1 distinct aggregates |
| 4–5 | H3 resolution 2 distinct aggregates |
| 6–14 | Institution points |

A static archive represents **exactly its build-time topic selection**. An all-topic archive cannot give correct counts after arbitrary topic filtering. In API mode, use Martin for filters; only select the static archive for an unfiltered snapshot from the **same data version**. The checked-in archive is demo data. Regenerate it before using imported live data. Do not configure `NEXT_PUBLIC_PMTILES_URL` to that demo file on a live deployment.

Count semantics:

- Topic choices are OR predicates over scholars' topic memberships.
- A scholar with both MPC and PSI counts once in a cell under MPC+PSI.
- A scholar affiliated with two institutions in the same H3 cell counts once in that cell.
- Paper counts require a matching author and a publication-time institution link; with a topic filter, the paper must also match at least one chosen topic.
- A scholar can be counted in two **different** institutions/cells, so a sum of map nodes is not the globally distinct scholar total. The API computes the global total separately.

## PostgreSQL, H3 and Martin

`infra/db` creates PostGIS, pgvector, FTS/trigram indexes, identity/affiliation/publication relationships, H3 membership, aggregate tables, and the Martin `atlas` function.

```sh
docker compose up --build
```

Open `http://localhost:8080`. On a new volume, the `seed` job imports the canonical JSON pointed to by `SEED_FILE` (default `./data/demo.json`). **The seed job skips every populated atlas database**, so subsequent `docker compose up` calls do not mix synthetic data into your live dataset. A PostgreSQL advisory lock serializes simultaneous initialization attempts. Database readiness uses TCP to avoid PostgreSQL's temporary initialization-server race.

To initialize a new volume with imported data, set `SEED_FILE=./data/imported.json` before the first `docker compose up`. To update an existing database, use an explicit import; the automatic seed job is not an updater.

```sh
# Validate the canonical format without a database.
PYTHONPATH=backend python -m app.import_data data/imported.json --validate-only

# Import into an explicitly configured PostgreSQL database.
PYTHONPATH=backend python -m app.import_data data/imported.json

# If using Compose, copy your chosen file to the running API container first.
docker compose cp data/imported.json api:/tmp/imported.json
docker compose exec api python -m app.import_data /tmp/imported.json
```

Set `DATABASE_URL` in the process environment for standalone commands. Imports upsert entities, update relationships for imported records and refresh H3 aggregates in the same transaction. They preserve unrelated records. When deliberately replacing a demo database with a real dataset, the importer's **explicit** `--replace` flag deletes the prior atlas; inspect your target database first. Repeating `docker compose up` afterwards still skips seeding.

The importer stores institution H3 cells at resolutions 0–3. To rebuild separately:

```sh
python -m pipeline.aggregate
python -m pipeline.aggregate --counts-only
```

Martin publishes only `public.atlas`, not every geospatial table. Example tile:

```text
http://localhost:8080/tiles/atlas/2/3/1?topics=mpc,psi&country=SG
```

At low zoom the function uses precomputed all-topic/single-topic cells when no other filters apply. Combined topics and search/country/type filters use distinct relational queries, not summed per-topic counts. High zoom is spatially restricted to current-view institution points. `STABLE` reflects that tile output depends on database contents. The SQL source layer and properties match the PMTiles exporter.

## OpenAlex: bounded import into the map

No credentials are needed for the checked-in demo. Real imports contact external services. OpenAlex currently allows a first-page public query; cursor pagination beyond that requires an API key. Set `OPENALEX_API_KEY` in your shell for multi-page imports; it is sent in an authorization header and never written to output. `OPENALEX_EMAIL` and `INGEST_USER_AGENT` optionally identify your client.

```sh
# First page only, no API key. At most 25 works and 30 institution enrichments.
python -m pipeline.ingest --source openalex --query 'private set intersection' \
  --max-pages 1 --per-page 25 --max-institutions 30 \
  --output data/staging/openalex-psi --atlas-output data/imported.json

# With OPENALEX_API_KEY already configured; at most 200 works.
python -m pipeline.ingest --source openalex --query 'secure multiparty computation' \
  --max-pages 2 --per-page 100 --min-year 2020 \
  --output data/staging/openalex-mpc --atlas-output data/imported-mpc.json
```

The pipeline saves raw JSONL, a Polars-deduplicated Parquet file, and a DuckDB staging database. It labels papers with an explicit phrase-based baseline, resolves institution records, uses ROR v2 geolocation as a fallback, preserves OpenAlex IDs, and validates ORCID checksums. It then writes canonical JSON accepted by the backend importer. Identity matching uses external identifiers; it does not merge people because their names happen to match.

**Coverage and affiliation limitations:** This is a bounded query, not a complete census. Keyword labels are uncalibrated. Institution enrichment has an explicit request cap. Unlocated scholars remain in raw staging and are excluded from the located canonical map; counts of unresolved/enrichment-limited records are recorded in metadata. A scholar's affiliations come from their most recent year of observed papers in this import, so they are evidence of a publication affiliation, not verified current employment. Multiple institutions in that year are retained; the first sorted identifier is only a deterministic display primary. A separate trusted employment curation step is needed for stronger claims.

## DBLP and IACR ePrint: bibliographic staging

```sh
python -m pipeline.ingest --source dblp --query 'private set intersection' \
  --per-page 50 --max-pages 2 --output data/staging/dblp-psi
python -m pipeline.ingest --source eprint --query 'private set' \
  --per-page 50 --max-pages 1 --output data/staging/eprint
```

DBLP supplies bibliographic identifiers, author metadata and DOI links. ePrint is a rolling RSS feed, so its query filters only currently returned feed entries. Neither adapter fabricates institution affiliations or offers `--atlas-output`. Their outputs are usable for later DOI/verified-identifier reconciliation and manual coverage review; automatic cross-source author merging is intentionally absent from this MVP. The clients retry bounded rate-limit/server/transient transport failures and stop on other HTTP errors. Sources must be reachable from your own runtime.

ORCID identifiers are read from source records and checksum-validated; no ORCID account connection or employment API crawler is included. ROR IDs are retained without guessing an identity from a similar institution name. Consult source licenses and API terms when scaling collection.

## Optional BGE-M3 / SPECTER2 and pgvector

```sh
python -m pip install -r pipeline/requirements-embeddings.txt
python -m pipeline.embed --input data/imported.json --model bge-m3 \
  --output data/exports/bge-embeddings.json
python -m pipeline.embed --input data/imported.json --model specter2 \
  --output data/exports/specter2-embeddings.json --write-db
```

These commands download and run the actual selected model; no random or fabricated embeddings are used. `--write-db` requires `DATABASE_URL` and paper IDs already imported into that database. BGE-M3 (1024 dimensions) and SPECTER2 (768 dimensions) use separate tables and cosine HNSW indexes. Input includes title and abstract when available; the backend currently persists titles, while raw staging and canonical imported JSON retain abstracts.

The production-ready semantic classifier is **not trained in this MVP**. The current labeler is the transparent keyword baseline; the optional real embeddings are features for subsequent labeled classification or retrieval. Model dependencies/weights were not downloaded or benchmarked as part of the demo. No semantic-accuracy claim is made.

## Cloudflare deployment source

`infra/cloudflare/worker.mjs` handles public `/archives/*.pmtiles` requests against an R2 binding and proxies `/tiles/atlas/{z}/{x}/{y}` to your HTTPS Martin origin. The Worker supports byte ranges, HEAD, ETags, CORS, and a cache keyed by normalized topic selection, all other filters, and a dataset-version salt. It rejects unrelated routes and does not proxy scholar detail endpoints.

Copy `wrangler.example.toml` to your own deployment configuration, create an R2 bucket, upload the matching PMTiles archive, and replace the example origin. This configuration is supplied, not deployed into a Cloudflare account by this project. The frontend preview and the full backend/container stack are separate deployment targets.

## Primary references

- OpenAlex HTTP API and authentication: https://help.openalex.org/api/ and https://help.openalex.org/api/authentication/
- DBLP API: https://dblp.org/faq/13501473.html
- ePrint feed: https://eprint.iacr.org/rss/rss.xml
- ROR single-record API: https://ror.readme.io/docs/api-single
- Martin configuration and Docker image: https://maplibre.org/martin/config-file/ and https://maplibre.org/martin/installation/
- PMTiles specification and clients: https://docs.protomaps.com/pmtiles/
- SPECTER2 model card: https://huggingface.co/allenai/specter2
- BGE-M3 model card: https://huggingface.co/BAAI/bge-m3
