"""Import a canonical atlas JSON in one transaction.

DATABASE_URL=postgresql://... python -m app.import_data data/demo.json
python -m app.import_data data/demo.json --validate-only

By default upsert supplied entities; remove/rebuild their topic/authorship edges,
while preserving unrelated entities and historical affiliations. --replace is an
explicit, destructive database-wide reset intended only for a fresh demo database.
"""
import argparse
from datetime import datetime, timezone
import json
import math
import os
from pathlib import Path
import h3
import psycopg
from .domain import TOPIC_IDS


def validate_data(data: dict):
    """Reject dangling relations, invalid coordinates and duplicate identifiers."""
    for key in ("topics", "institutions", "scholars", "papers"):
        rows = data.get(key)
        if not isinstance(rows, list):
            raise ValueError(f"{key} must be an array")
        ids = [row.get("id") for row in rows]
        if any(not isinstance(v, str) or not v for v in ids) or len(ids) != len(set(ids)):
            raise ValueError(f"{key} must have unique nonempty string ids")
    topic_ids = {t["id"] for t in data["topics"]}
    if not topic_ids.issubset(TOPIC_IDS):
        raise ValueError("Unknown topic id in taxonomy")
    inst_ids = {i["id"] for i in data["institutions"]}
    scholar_ids = {s["id"] for s in data["scholars"]}
    paper_ids = {p["id"] for p in data["papers"]}
    for i in data["institutions"]:
        lat, lng = i.get("lat"), i.get("lng")
        if not isinstance(lat, (int, float)) or not isinstance(lng, (int, float)) or not math.isfinite(lat) or not math.isfinite(lng) or not (-85.05112878 <= lat <= 85.05112878 and -180 <= lng <= 180):
            raise ValueError(f"Invalid location for {i['id']}")
    for s in data["scholars"]:
        if not set(s["institutionIds"]).issubset(inst_ids) or s["primaryInstitutionId"] not in s["institutionIds"]:
            raise ValueError(f"Invalid affiliation for {s['id']}")
        if not set(s["topics"]).issubset(topic_ids) or not set(s["paperIds"]).issubset(paper_ids):
            raise ValueError(f"Invalid topic/paper reference for {s['id']}")
    for p in data["papers"]:
        if not set(p["institutionIds"]).issubset(inst_ids) or not set(p["scholarIds"]).issubset(scholar_ids) or not set(p["topics"]).issubset(topic_ids):
            raise ValueError(f"Invalid paper relation for {p['id']}")
        if not isinstance(p["year"], int) or not 1900 <= p["year"] <= 2200:
            raise ValueError(f"Invalid publication year for {p['id']}")
    # Paper authorship is authoritative. Reject conflicting reverse references
    # rather than silently accepting a different dataset on each API path.
    reverse = {sid: set() for sid in scholar_ids}
    for p in data["papers"]:
        for sid in p["scholarIds"]:
            reverse[sid].add(p["id"])
    for s in data["scholars"]:
        if set(s["paperIds"]) != reverse[s["id"]]:
            raise ValueError(f"paperIds disagree with authorship for {s['id']}")
    return data


def import_data(connection, data: dict, replace: bool = False):
    validate_data(data)
    source = str(data.get("meta", {}).get("source") or data.get("meta", {}).get("mode") or "canonical-import")
    observed_at = datetime.now(timezone.utc)
    with connection.transaction():
        with connection.cursor() as cur:
            if replace:
                # Destructive only behind an explicit command-line flag.
                cur.execute("TRUNCATE institutions, scholars, papers, research_topics, h3_aggregates CASCADE")
            cur.executemany("""INSERT INTO research_topics(id,label,name,color,description)
              VALUES (%s,%s,%s,%s,%s) ON CONFLICT(id) DO UPDATE SET
              label=excluded.label,name=excluded.name,color=excluded.color,description=excluded.description""",
              [(t["id"], t["label"], t["name"], t["color"], t["description"]) for t in data["topics"]])
            cur.executemany("""INSERT INTO institutions
              (id,name,short_name,city,country,country_code,region,type,website,description,ror,location_precision,geom)
              VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,ST_SetSRID(ST_MakePoint(%s,%s),4326))
              ON CONFLICT(id) DO UPDATE SET name=excluded.name,short_name=excluded.short_name,city=excluded.city,
              country=excluded.country,country_code=excluded.country_code,region=excluded.region,type=excluded.type,
              website=excluded.website,description=excluded.description,ror=excluded.ror,
              location_precision=excluded.location_precision,geom=excluded.geom""",
              [(i["id"],i["name"],i["shortName"],i["city"],i["country"],i["countryCode"],i["region"],i["type"],
                i.get("website", ""),i.get("description", ""),i.get("ror"),i.get("locationPrecision", "city"),i["lng"],i["lat"]) for i in data["institutions"]])
            cur.executemany("""INSERT INTO scholars(id,name,bio,orcid,openalex_id,is_demo)
              VALUES (%s,%s,%s,%s,%s,%s) ON CONFLICT(id) DO UPDATE SET name=excluded.name,bio=excluded.bio,
              orcid=excluded.orcid,openalex_id=excluded.openalex_id,is_demo=excluded.is_demo""",
              [(s["id"],s["name"],s.get("bio", ""),s.get("orcid"),s.get("openalex"),s.get("isDemo", False)) for s in data["scholars"]])
            cur.executemany("""INSERT INTO papers(id,title,year,venue,url,is_demo)
              VALUES (%s,%s,%s,%s,%s,%s) ON CONFLICT(id) DO UPDATE SET title=excluded.title,year=excluded.year,
              venue=excluded.venue,url=excluded.url,is_demo=excluded.is_demo""",
              [(p["id"],p["title"],p["year"],p.get("venue", ""),p.get("url"),p.get("isDemo", False)) for p in data["papers"]])
            for s in data["scholars"]:
                # Close affiliations removed by this source. Preserve history and
                # independent evidence from other sources.
                cur.execute("""UPDATE affiliations SET end_year=%s WHERE scholar_id=%s AND source=%s
                  AND end_year IS NULL AND NOT(institution_id=ANY(%s::text[]))""",
                  (observed_at.year,s["id"],source,list(set(s["institutionIds"]))))
                cur.executemany("""INSERT INTO affiliations
                  (scholar_id,institution_id,is_primary,start_year,end_year,source,observed_at,confidence)
                  VALUES (%s,%s,%s,0,NULL,%s,%s,%s)
                  ON CONFLICT(scholar_id,institution_id,start_year) DO UPDATE SET
                  is_primary=excluded.is_primary,end_year=NULL,source=excluded.source,
                  observed_at=excluded.observed_at,confidence=excluded.confidence""",
                  [(s["id"],iid,iid==s["primaryInstitutionId"],source,observed_at,0.5 if s.get("isDemo") else 0.7)
                   for iid in sorted(set(s["institutionIds"]))])
                cur.execute("DELETE FROM scholar_topics WHERE scholar_id=%s", (s["id"],))
                cur.executemany("INSERT INTO scholar_topics(scholar_id,topic_id) VALUES (%s,%s)",
                                [(s["id"],topic) for topic in sorted(set(s["topics"]))])
            for p in data["papers"]:
                cur.execute("DELETE FROM authorships WHERE paper_id=%s", (p["id"],))
                cur.execute("DELETE FROM paper_topics WHERE paper_id=%s", (p["id"],))
                cur.execute("DELETE FROM paper_institutions WHERE paper_id=%s", (p["id"],))
                cur.executemany("INSERT INTO authorships(paper_id,scholar_id) VALUES (%s,%s)",
                                [(p["id"],sid) for sid in sorted(set(p["scholarIds"]))])
                cur.executemany("INSERT INTO paper_topics(paper_id,topic_id) VALUES (%s,%s)",
                                [(p["id"],topic) for topic in sorted(set(p["topics"]))])
                cur.executemany("INSERT INTO paper_institutions(paper_id,institution_id) VALUES (%s,%s)",
                                [(p["id"],iid) for iid in sorted(set(p["institutionIds"]))])
            for i in data["institutions"]:
                cells = []
                for resolution in (0,1,2,3):
                    cell = h3.latlng_to_cell(i["lat"],i["lng"],resolution)
                    lat,lng = h3.cell_to_latlng(cell)
                    cells.append((i["id"],resolution,cell,lng,lat))
                cur.executemany("""INSERT INTO h3_cells(institution_id,resolution,cell_id,geom)
                  VALUES (%s,%s,%s,ST_SetSRID(ST_MakePoint(%s,%s),4326))
                  ON CONFLICT(institution_id,resolution) DO UPDATE SET cell_id=excluded.cell_id,geom=excluded.geom""", cells)
            cur.execute("SELECT refresh_h3_aggregates()")
    return {key: len(data[key]) for key in ("topics","institutions","scholars","papers")}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("path", type=Path)
    parser.add_argument("--validate-only", action="store_true", help="Check canonical input without connecting to a database")
    parser.add_argument("--replace", action="store_true", help="Delete ALL existing atlas entities before importing; demo reset only")
    args = parser.parse_args()
    data = validate_data(json.loads(args.path.read_text(encoding="utf-8")))
    if args.validate_only:
        print(json.dumps({"status":"valid", **{key:len(data[key]) for key in ("institutions","scholars","papers")}}))
        return
    url = os.getenv("DATABASE_URL")
    if not url:
        parser.error("DATABASE_URL is required (or use --validate-only)")
    with psycopg.connect(url) as conn:
        counts = import_data(conn, data, replace=args.replace)
    print(json.dumps({"status":"imported", **counts}))


if __name__ == "__main__":
    main()
