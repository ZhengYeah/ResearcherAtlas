"""Parameterized PostgreSQL queries; no implicit fallback to demo data."""
from psycopg.rows import dict_row
from psycopg_pool import ConnectionPool
from .domain import Filters

# Institution search deliberately uses a literal case-insensitive substring, just
# like the static demo and Martin SQL. FTS is offered separately by /api/search.
CTES = """
WITH eligible_institutions AS (
 SELECT i.* FROM institutions i
 WHERE (%(country)s = '' OR i.country_code = %(country)s)
   AND (%(type)s = '' OR i.type = %(type)s)
   AND (%(q)s = '' OR concat_ws(' ', i.name, i.short_name, i.city, i.country) ILIKE %(pattern)s ESCAPE E'\\\\')
), matching AS (
 SELECT DISTINCT a.institution_id, a.scholar_id
 FROM affiliations a JOIN eligible_institutions i ON i.id = a.institution_id
 WHERE a.end_year IS NULL
   AND (cardinality(%(topics)s::text[]) = 0 OR EXISTS (
     SELECT 1 FROM scholar_topics st WHERE st.scholar_id = a.scholar_id AND st.topic_id = ANY(%(topics)s::text[])))
), paper_matches AS (
 SELECT DISTINCT pi.institution_id, pi.paper_id
 FROM paper_institutions pi JOIN eligible_institutions i ON i.id = pi.institution_id
 WHERE EXISTS (SELECT 1 FROM authorships au JOIN matching m ON m.scholar_id = au.scholar_id
               WHERE au.paper_id = pi.paper_id AND m.institution_id = pi.institution_id)
   AND (cardinality(%(topics)s::text[]) = 0 OR EXISTS (
     SELECT 1 FROM paper_topics pt WHERE pt.paper_id = pi.paper_id AND pt.topic_id = ANY(%(topics)s::text[])))
), member_stats AS (
 SELECT institution_id, count(DISTINCT scholar_id)::int AS scholar_count FROM matching GROUP BY institution_id
), paper_stats AS (
 SELECT institution_id, count(DISTINCT paper_id)::int AS paper_count FROM paper_matches GROUP BY institution_id
), topic_stats AS (
 SELECT m.institution_id, st.topic_id, count(DISTINCT m.scholar_id)::int AS total
 FROM matching m JOIN scholar_topics st ON st.scholar_id = m.scholar_id GROUP BY m.institution_id,st.topic_id
), topic_objects AS (
 SELECT institution_id, jsonb_object_agg(topic_id,total) AS topic_counts FROM topic_stats GROUP BY institution_id
)
"""
INSTITUTION_FIELDS = """i.id, i.name, i.short_name AS "shortName", i.city, i.country,
 i.country_code AS "countryCode", i.region, i.type, i.website, i.description, i.ror,
 i.location_precision AS "locationPrecision", ST_Y(i.geom) AS lat, ST_X(i.geom) AS lng,
 COALESCE(ms.scholar_count,0) AS "scholarCount", COALESCE(ps.paper_count,0) AS "paperCount",
 COALESCE(tob.topic_counts,'{}'::jsonb) AS "topicCounts"""
INSTITUTION_JOINS = """FROM eligible_institutions i JOIN member_stats ms ON ms.institution_id=i.id
 LEFT JOIN paper_stats ps ON ps.institution_id=i.id LEFT JOIN topic_objects tob ON tob.institution_id=i.id"""


def params(filters: Filters):
    escaped = filters.q.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
    return {"topics": list(filters.topics), "q": filters.q, "pattern": f"%{escaped}%", "country": filters.country, "type": filters.type}


class PostgresRepository:
    mode = "postgres"

    def __init__(self, pool: ConnectionPool):
        self.pool = pool

    def _all(self, query, args=None):
        with self.pool.connection(timeout=5) as conn:
            with conn.cursor(row_factory=dict_row) as cur:
                cur.execute(query, args)
                return cur.fetchall()

    def health(self):
        try:
            label = self.data_label()
            return {"status": "ok", "database": "ready", "backing_store": "postgres", "data_mode": label}
        except Exception:
            return {"status": "degraded", "database": "unavailable", "backing_store": "postgres", "data_mode": "unknown"}

    def data_label(self):
        flags = self._all("""SELECT bool_or(is_demo) AS has_demo, bool_or(NOT is_demo) AS has_live
          FROM (SELECT is_demo FROM scholars UNION ALL SELECT is_demo FROM papers) records""")[0]
        if flags["has_demo"] and flags["has_live"]:
            return "mixed"
        if flags["has_demo"]:
            return "demo"
        return "live" if flags["has_live"] else "empty"

    def topics(self):
        return self._all("SELECT id,label,name,color,description FROM research_topics ORDER BY id")

    def facets(self):
        countries = self._all("""SELECT country_code AS code,coalesce(min(nullif(country,'')),country_code) AS name
          FROM institutions WHERE country_code<>'' GROUP BY country_code ORDER BY name,code""")
        types = self._all("SELECT DISTINCT type FROM institutions WHERE type<>'' ORDER BY type")
        return {"countries": countries, "types": [row["type"] for row in types]}

    def summary(self, filters: Filters):
        return self._all(CTES + """SELECT
          (SELECT count(DISTINCT scholar_id)::int FROM matching) AS scholars,
          (SELECT count(*)::int FROM member_stats) AS institutions,
          (SELECT count(DISTINCT paper_id)::int FROM paper_matches) AS papers,
          (SELECT count(DISTINCT i.country_code)::int FROM eligible_institutions i JOIN member_stats m ON i.id=m.institution_id) AS countries
        """, params(filters))[0]

    def institutions(self, filters: Filters, limit: int, offset: int):
        args = {**params(filters), "limit": limit, "offset": offset}
        rows = self._all(CTES + "SELECT " + INSTITUTION_FIELDS + " " + INSTITUTION_JOINS +
                         " ORDER BY ms.scholar_count DESC,i.name,i.id LIMIT %(limit)s OFFSET %(offset)s", args)
        total = self._all(CTES + "SELECT count(*)::int AS total FROM member_stats", args)[0]["total"]
        return {"items": rows, "total": total}

    def detail(self, institution_id: str, topics: tuple[str, ...]):
        args = {**params(Filters(topics=topics)), "id": institution_id}
        # A real institution remains inspectable even if this topic has no members.
        rows = self._all(CTES + "SELECT " + INSTITUTION_FIELDS + " " +
                         INSTITUTION_JOINS.replace("JOIN member_stats", "LEFT JOIN member_stats") + " WHERE i.id=%(id)s", args)
        if not rows:
            return None
        scholars = self._all(CTES + """SELECT s.id,s.name,s.bio,s.orcid,s.openalex_id AS openalex,s.is_demo AS "isDemo",
          (SELECT a.institution_id FROM affiliations a WHERE a.scholar_id=s.id AND a.end_year IS NULL
             ORDER BY a.is_primary DESC,a.institution_id LIMIT 1) AS "primaryInstitutionId",
          ARRAY(SELECT DISTINCT a.institution_id FROM affiliations a WHERE a.scholar_id=s.id AND a.end_year IS NULL ORDER BY a.institution_id) AS "institutionIds",
          ARRAY(SELECT st.topic_id FROM scholar_topics st WHERE st.scholar_id=s.id ORDER BY st.topic_id) AS topics,
          ARRAY(SELECT au.paper_id FROM authorships au WHERE au.scholar_id=s.id ORDER BY au.paper_id) AS "paperIds"
          FROM scholars s WHERE s.id IN (SELECT m.scholar_id FROM matching m WHERE m.institution_id=%(id)s) ORDER BY s.name,s.id
        """, args)
        papers = self._all(CTES + """SELECT p.id,p.title,p.year,p.venue,p.url,p.is_demo AS "isDemo",
          ARRAY(SELECT pt.topic_id FROM paper_topics pt WHERE pt.paper_id=p.id ORDER BY pt.topic_id) AS topics,
          ARRAY(SELECT au.scholar_id FROM authorships au WHERE au.paper_id=p.id ORDER BY au.scholar_id) AS "scholarIds",
          ARRAY(SELECT pi.institution_id FROM paper_institutions pi WHERE pi.paper_id=p.id ORDER BY pi.institution_id) AS "institutionIds"
          FROM papers p WHERE p.id IN (SELECT paper_id FROM paper_matches WHERE institution_id=%(id)s) ORDER BY p.year DESC,p.title
        """, args)
        return {"institution": rows[0], "scholars": scholars, "papers": papers,
                "collaborations": self.collaborations(topics, institution_id, 100)}

    def collaborations(self, topics: tuple[str, ...], institution_id: str | None, limit: int, filters: Filters | None = None):
        return self._all(CTES + """, matching_papers AS (
          SELECT p.id FROM papers p WHERE cardinality(%(topics)s::text[])=0 OR EXISTS (
            SELECT 1 FROM paper_topics pt WHERE pt.paper_id=p.id AND pt.topic_id=ANY(%(topics)s::text[]))
        ), pairs AS (
          SELECT DISTINCT a.institution_id AS source,b.institution_id AS target,a.paper_id
          FROM paper_institutions a JOIN paper_institutions b ON a.paper_id=b.paper_id AND a.institution_id<b.institution_id
          JOIN matching_papers p ON p.id=a.paper_id
          WHERE (%(id)s::text IS NULL OR a.institution_id=%(id)s OR b.institution_id=%(id)s)
            AND (NOT %(apply_filters)s OR (
              a.institution_id IN (SELECT institution_id FROM member_stats) AND
              b.institution_id IN (SELECT institution_id FROM member_stats)))
        ) SELECT p.source,p.target,count(DISTINCT p.paper_id)::int AS "paperCount",
          src.name AS "sourceName",dst.name AS "targetName",
          ARRAY[ST_X(src.geom),ST_Y(src.geom)] AS "sourcePosition",
          ARRAY[ST_X(dst.geom),ST_Y(dst.geom)] AS "targetPosition",
          COALESCE(array_agg(DISTINCT pt.topic_id ORDER BY pt.topic_id) FILTER(WHERE pt.topic_id IS NOT NULL),ARRAY[]::text[]) AS topics
          FROM pairs p LEFT JOIN paper_topics pt ON pt.paper_id=p.paper_id
          JOIN institutions src ON src.id=p.source JOIN institutions dst ON dst.id=p.target
          GROUP BY p.source,p.target,src.id,dst.id ORDER BY "paperCount" DESC,p.source,p.target LIMIT %(limit)s
        """, {**params(filters or Filters(topics=topics)), "id": institution_id, "limit": limit, "apply_filters": filters is not None})

    def export_rows(self, filters: Filters):
        # Server-side cursor bounds memory during a large export. The transaction
        # and pool lease last until StreamingResponse closes this generator.
        with self.pool.connection(timeout=5) as conn:
            with conn.cursor(name="atlas_export", row_factory=dict_row) as cur:
                cur.itersize = 500
                cur.execute(CTES + "SELECT " + INSTITUTION_FIELDS + " " + INSTITUTION_JOINS +
                            " ORDER BY ms.scholar_count DESC,i.name,i.id", params(filters))
                yield from cur

    def search(self, query: str, limit: int):
        # Use a generated, indexed ts_vector; no regular-expression or SQL parsing
        # of user input. A short literal prefix remains useful for names.
        return self._all("""SELECT i.id,i.name,i.city,i.country,i.short_name AS "shortName",
          ts_rank_cd(i.search_vector,websearch_to_tsquery('simple',%(q)s)) AS rank
          FROM institutions i WHERE i.search_vector @@ websearch_to_tsquery('simple',%(q)s)
          ORDER BY rank DESC,i.name LIMIT %(limit)s""", {"q": query, "limit": limit})

    def similar_papers(self, paper_id: str, model: str, limit: int):
        # The identifier is selected from a fixed whitelist, never user SQL.
        table = {"bge-m3": "paper_embeddings", "specter2": "paper_embeddings_specter2"}[model]
        found = self._all(f"SELECT paper_id FROM {table} WHERE paper_id=%(id)s", {"id": paper_id})
        if not found:
            return None
        return self._all(f"""SELECT p.id,p.title,p.year,p.venue,p.url,p.is_demo AS "isDemo",
          1-(e.embedding <=> s.embedding) AS similarity
          FROM {table} e CROSS JOIN (SELECT embedding FROM {table} WHERE paper_id=%(id)s) s
          JOIN papers p ON p.id=e.paper_id WHERE e.paper_id<>%(id)s
          ORDER BY e.embedding <=> s.embedding LIMIT %(limit)s""", {"id":paper_id,"limit":limit})
