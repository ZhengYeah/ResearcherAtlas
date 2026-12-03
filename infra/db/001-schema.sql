-- Canonical, provenance-aware atlas schema. Applied on a new PostgreSQL volume.
CREATE EXTENSION IF NOT EXISTS postgis;
CREATE EXTENSION IF NOT EXISTS vector;
CREATE EXTENSION IF NOT EXISTS pg_trgm;

CREATE TABLE IF NOT EXISTS research_topics (
  id text PRIMARY KEY, label text NOT NULL, name text NOT NULL,
  color text NOT NULL, description text NOT NULL DEFAULT ''
);
CREATE TABLE IF NOT EXISTS institutions (
  id text PRIMARY KEY, name text NOT NULL, short_name text NOT NULL DEFAULT '',
  city text NOT NULL DEFAULT '', country text NOT NULL DEFAULT '',
  country_code text NOT NULL DEFAULT '', region text NOT NULL DEFAULT '',
  type text NOT NULL DEFAULT 'University', website text NOT NULL DEFAULT '',
  description text NOT NULL DEFAULT '', ror text,
  location_precision text NOT NULL DEFAULT 'city',
  geom geometry(Point,4326) NOT NULL,
  search_vector tsvector GENERATED ALWAYS AS
    (to_tsvector('simple', coalesce(name,'') || ' ' || coalesce(short_name,'') || ' ' || coalesce(city,'') || ' ' || coalesce(country,''))) STORED,
  CHECK (ST_Y(geom) BETWEEN -85.05112878 AND 85.05112878),
  CHECK (ST_X(geom) BETWEEN -180 AND 180)
);
CREATE INDEX IF NOT EXISTS institutions_geom_gist ON institutions USING gist(geom);
CREATE INDEX IF NOT EXISTS institutions_fts_gin ON institutions USING gin(search_vector);
CREATE INDEX IF NOT EXISTS institutions_name_trgm ON institutions USING gin(name gin_trgm_ops);
CREATE INDEX IF NOT EXISTS institutions_country_type ON institutions(country_code,type);
CREATE TABLE IF NOT EXISTS scholars (
  id text PRIMARY KEY, name text NOT NULL, bio text NOT NULL DEFAULT '',
  orcid text, openalex_id text, is_demo boolean NOT NULL DEFAULT false,
  search_vector tsvector GENERATED ALWAYS AS
    (to_tsvector('simple', coalesce(name,'') || ' ' || coalesce(bio,''))) STORED
);
CREATE UNIQUE INDEX IF NOT EXISTS scholars_orcid_unique ON scholars(orcid) WHERE orcid IS NOT NULL;
CREATE UNIQUE INDEX IF NOT EXISTS scholars_openalex_unique ON scholars(openalex_id) WHERE openalex_id IS NOT NULL;
CREATE INDEX IF NOT EXISTS scholars_fts_gin ON scholars USING gin(search_vector);
CREATE TABLE IF NOT EXISTS affiliations (
  scholar_id text NOT NULL REFERENCES scholars ON DELETE CASCADE,
  institution_id text NOT NULL REFERENCES institutions ON DELETE CASCADE,
  is_primary boolean NOT NULL DEFAULT false,
  start_year integer NOT NULL DEFAULT 0, end_year integer,
  source text NOT NULL DEFAULT 'unknown', observed_at timestamptz NOT NULL DEFAULT now(),
  confidence real NOT NULL DEFAULT 0.5 CHECK(confidence BETWEEN 0 AND 1),
  PRIMARY KEY(scholar_id,institution_id,start_year),
  CHECK(end_year IS NULL OR end_year >= start_year)
);
CREATE INDEX IF NOT EXISTS affiliations_current_institution ON affiliations(institution_id,scholar_id) WHERE end_year IS NULL;
CREATE TABLE IF NOT EXISTS papers (
  id text PRIMARY KEY, title text NOT NULL, year integer NOT NULL,
  venue text NOT NULL DEFAULT '', url text, is_demo boolean NOT NULL DEFAULT false,
  search_vector tsvector GENERATED ALWAYS AS (to_tsvector('english',coalesce(title,''))) STORED
);
CREATE INDEX IF NOT EXISTS papers_fts_gin ON papers USING gin(search_vector);
CREATE INDEX IF NOT EXISTS papers_year_idx ON papers(year);
CREATE TABLE IF NOT EXISTS authorships (
  paper_id text REFERENCES papers ON DELETE CASCADE,
  scholar_id text REFERENCES scholars ON DELETE CASCADE,
  PRIMARY KEY(paper_id,scholar_id)
);
CREATE INDEX IF NOT EXISTS authorships_scholar_idx ON authorships(scholar_id,paper_id);
CREATE TABLE IF NOT EXISTS paper_institutions (
  paper_id text REFERENCES papers ON DELETE CASCADE,
  institution_id text REFERENCES institutions ON DELETE CASCADE,
  PRIMARY KEY(paper_id,institution_id)
);
CREATE INDEX IF NOT EXISTS paper_institutions_institution_idx ON paper_institutions(institution_id,paper_id);
CREATE TABLE IF NOT EXISTS scholar_topics (
  scholar_id text REFERENCES scholars ON DELETE CASCADE,
  topic_id text REFERENCES research_topics ON DELETE CASCADE,
  PRIMARY KEY(scholar_id,topic_id)
);
CREATE INDEX IF NOT EXISTS scholar_topics_topic_idx ON scholar_topics(topic_id,scholar_id);
CREATE TABLE IF NOT EXISTS paper_topics (
  paper_id text REFERENCES papers ON DELETE CASCADE,
  topic_id text REFERENCES research_topics ON DELETE CASCADE,
  PRIMARY KEY(paper_id,topic_id)
);
CREATE INDEX IF NOT EXISTS paper_topics_topic_idx ON paper_topics(topic_id,paper_id);
CREATE TABLE IF NOT EXISTS h3_cells (
  institution_id text REFERENCES institutions ON DELETE CASCADE,
  resolution smallint NOT NULL CHECK(resolution BETWEEN 0 AND 15),
  cell_id text NOT NULL, geom geometry(Point,4326) NOT NULL,
  PRIMARY KEY(institution_id,resolution)
);
CREATE INDEX IF NOT EXISTS h3_cells_lookup ON h3_cells(resolution,cell_id);
CREATE INDEX IF NOT EXISTS h3_cells_geom ON h3_cells USING gist(geom);
CREATE TABLE IF NOT EXISTS h3_aggregates (
  resolution smallint NOT NULL, cell_id text NOT NULL,
  topic_id text NOT NULL, geom geometry(Point,4326) NOT NULL,
  scholar_count integer NOT NULL, paper_count integer NOT NULL,
  institution_count integer NOT NULL, updated_at timestamptz NOT NULL DEFAULT now(),
  PRIMARY KEY(resolution,cell_id,topic_id)
);
CREATE INDEX IF NOT EXISTS h3_aggregates_geom ON h3_aggregates USING gist(geom);

-- Different embedding dimensions are deliberately kept separate.
CREATE TABLE IF NOT EXISTS paper_embeddings (
  paper_id text PRIMARY KEY REFERENCES papers ON DELETE CASCADE,
  model text NOT NULL DEFAULT 'BAAI/bge-m3', embedding vector(1024) NOT NULL,
  updated_at timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX IF NOT EXISTS paper_embeddings_hnsw ON paper_embeddings USING hnsw(embedding vector_cosine_ops);
CREATE TABLE IF NOT EXISTS paper_embeddings_specter2 (
  paper_id text PRIMARY KEY REFERENCES papers ON DELETE CASCADE,
  model text NOT NULL DEFAULT 'allenai/specter2', embedding vector(768) NOT NULL,
  updated_at timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX IF NOT EXISTS paper_embeddings_specter2_hnsw ON paper_embeddings_specter2 USING hnsw(embedding vector_cosine_ops);

CREATE TABLE IF NOT EXISTS ingestion_runs (
  id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
  source text NOT NULL, started_at timestamptz NOT NULL DEFAULT now(),
  completed_at timestamptz, records_read integer NOT NULL DEFAULT 0,
  status text NOT NULL DEFAULT 'running', detail jsonb NOT NULL DEFAULT '{}'
);
