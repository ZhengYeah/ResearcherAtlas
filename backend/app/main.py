from contextlib import asynccontextmanager
import csv
import io
import logging
from typing import Annotated, Literal
from fastapi import FastAPI, Depends, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse, StreamingResponse
from psycopg import Error as PsycopgError
from psycopg_pool import ConnectionPool, PoolTimeout
from .config import Settings
from .domain import Filters, TOPIC_IDS, INSTITUTION_TYPES
from .demo_repository import DemoRepository
from .postgres_repository import PostgresRepository

logger = logging.getLogger("privacyatlas")


def read_filters(
    topics: Annotated[str, Query(max_length=120)] = "",
    q: Annotated[str, Query(max_length=120)] = "",
    country: Annotated[str, Query(max_length=2)] = "",
    type: Annotated[str, Query(max_length=30)] = "",
):
    chosen = tuple(sorted({t.strip().lower() for t in topics.split(",") if t.strip()}))
    unknown = set(chosen).difference(TOPIC_IDS)
    if unknown:
        raise HTTPException(422, f"Unknown research topic: {', '.join(sorted(unknown))}")
    country = country.strip().upper()
    if country and (len(country) != 2 or not country.isascii() or not country.isalpha()):
        raise HTTPException(422, "country must be a two-letter ISO country code")
    if type and type not in INSTITUTION_TYPES:
        raise HTTPException(422, "Unknown institution type")
    return Filters(topics=chosen, q=q.strip(), country=country, type=type)


def safe_csv(value):
    """Prevent spreadsheet formulas in imported names and URLs."""
    if isinstance(value, (int, float)) and not isinstance(value, bool):
        return str(value)
    value = str(value) if value is not None else ""
    if value.lstrip().startswith(("=", "+", "-", "@")):
        return "'" + value
    return value


def create_app(settings: Settings | None = None, repository=None):
    settings = settings or Settings.from_env()
    pool = None
    if repository is None:
        if settings.data_mode == "demo":
            repository = DemoRepository(settings.demo_path)
        else:
            pool = ConnectionPool(settings.database_url, min_size=1, max_size=8, open=False,
                                  kwargs={"autocommit": False}, timeout=5)
            repository = PostgresRepository(pool)

    @asynccontextmanager
    async def lifespan(app):
        if pool:
            # Start pool reconnects in background; readiness stays 503 until the
            # database and schema become usable. Never serve demo on this path.
            pool.open(wait=False)
        yield
        if pool:
            pool.close()

    app = FastAPI(title="PrivacyAtlas API", version="0.1.0", lifespan=lifespan,
                  docs_url="/api/docs", openapi_url="/api/openapi.json", redoc_url="/api/redoc",
                  description="Privacy research institutions. Demo data is synthetic; live mode is explicit.")
    app.state.repository = repository
    app.add_middleware(CORSMiddleware, allow_origins=list(settings.allowed_origins),
                       allow_methods=["GET"], allow_headers=["Accept", "Content-Type"])

    @app.exception_handler(PsycopgError)
    @app.exception_handler(PoolTimeout)
    async def database_error(request, error):
        logger.error("Database operation failed (%s)", type(error).__name__)
        return JSONResponse(status_code=503, content={"detail": "Research database temporarily unavailable. Try again shortly."})

    @app.get("/api/health")
    def health():
        state = repository.health()
        return JSONResponse(state, status_code=200 if state["status"] == "ok" else 503)

    @app.get("/api/topics")
    def topics():
        return {"topics": repository.topics()}

    @app.get("/api/facets")
    def facets():
        return repository.facets()

    @app.get("/api/summary")
    def summary(filters: Annotated[Filters, Depends(read_filters)]):
        return repository.summary(filters)

    @app.get("/api/institutions")
    def institutions(filters: Annotated[Filters, Depends(read_filters)],
                     limit: Annotated[int, Query(ge=1, le=200)] = 50,
                     offset: Annotated[int, Query(ge=0, le=100000)] = 0):
        return repository.institutions(filters, limit, offset)

    @app.get("/api/institutions/{institution_id}")
    def detail(institution_id: str, filters: Annotated[Filters, Depends(read_filters)]):
        result = repository.detail(institution_id, filters.topics)
        if result is None:
            raise HTTPException(404, "Institution not found")
        return result

    @app.get("/api/collaborations")
    def collaborations(filters: Annotated[Filters, Depends(read_filters)], institution_id: str | None = None,
                       limit: Annotated[int, Query(ge=1, le=500)] = 100):
        return {"items": repository.collaborations(filters.topics, institution_id, limit, filters)}

    @app.get("/api/atlas")
    def atlas():
        if repository.mode != "demo":
            raise HTTPException(404, "Whole-dataset bootstrap is available only in demo mode; use paginated APIs and tiles.")
        return repository.data

    @app.get("/api/tiles/metadata")
    def tile_metadata():
        return {"sourceLayer": "atlas", "tiles": [settings.tile_base_url + "/atlas/{z}/{x}/{y}"],
                "minzoom": 0, "maxzoom": 14, "filters": ["topics", "q", "country", "type"],
                "dataMode": repository.data_label(),
                "note": "Martin serves vector tiles in the Docker stack. Demo-only API does not launch Martin."}

    @app.get("/api/export.csv")
    def export(filters: Annotated[Filters, Depends(read_filters)]):
        data_label = repository.data_label()
        def stream():
            buf = io.StringIO()
            writer = csv.writer(buf)
            fields = ["name", "shortName", "city", "country", "countryCode", "type", "scholarCount", "paperCount", "lat", "lng", "website"]
            writer.writerow(["dataMode", *fields])
            yield buf.getvalue()
            for item in repository.export_rows(filters):
                buf.seek(0)
                buf.truncate(0)
                writer.writerow([data_label, *(safe_csv(item.get(key, "")) for key in fields)])
                yield buf.getvalue()
        return StreamingResponse(stream(), media_type="text/csv; charset=utf-8",
                                 headers={"Content-Disposition": 'attachment; filename="privacy-atlas-institutions.csv"', "Cache-Control": "no-store"})

    @app.get("/api/search")
    def search(q: Annotated[str, Query(min_length=1, max_length=120)],
               limit: Annotated[int, Query(ge=1, le=50)] = 20):
        if repository.mode == "postgres":
            return {"items": repository.search(q.strip(), limit), "method": "postgres-fts"}
        return {**repository.institutions(Filters(q=q.strip()), limit, 0), "method": "demo-substring"}

    @app.get("/api/papers/{paper_id}/similar")
    def similar_papers(paper_id: str, model: Literal["bge-m3", "specter2"] = "bge-m3",
                       limit: Annotated[int, Query(ge=1, le=50)] = 10):
        if repository.mode != "postgres":
            raise HTTPException(501, "Semantic similarity requires PostgreSQL and computed embeddings. Demo mode does not invent vectors.")
        results = repository.similar_papers(paper_id, model, limit)
        if results is None:
            raise HTTPException(404, "No embedding found for this paper/model. Run the embedding pipeline first.")
        return {"items": results, "model": model, "metric": "cosine_similarity"}

    return app


# Use an app factory so importing this module does not require a demo file/DB.
# uvicorn app.main:create_app --factory
