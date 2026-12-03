"""Persist reproducible source records with Polars, query/deduplicate with DuckDB."""
from pathlib import Path
import json


def stage(records: list[dict], directory: Path) -> dict:
    import polars as pl
    import duckdb
    directory.mkdir(parents=True, exist_ok=True)
    schema = {'id': pl.String, 'source': pl.String, 'title': pl.String, 'abstract': pl.String,
              'year': pl.Int64, 'doi': pl.String, 'url': pl.String, 'venue': pl.String,
              'topics_json': pl.String, 'raw_json': pl.String}
    rows = [{**{k: record.get(k) for k in ('id', 'source', 'title', 'abstract', 'year', 'doi', 'url', 'venue')},
             'topics_json': json.dumps(record.get('topics', [])), 'raw_json': json.dumps(record.get('raw', {}))}
            for record in records]
    frame = pl.DataFrame(rows, schema=schema, strict=False).unique(subset=['source', 'id'], maintain_order=True)
    parquet = directory / 'publications.parquet'
    frame.write_parquet(parquet)
    with duckdb.connect(str(directory / 'staging.duckdb')) as connection:
        connection.execute('CREATE OR REPLACE TABLE publications AS SELECT * FROM read_parquet(?)', [str(parquet)])
        counts = connection.execute('SELECT source,count(*) FROM publications GROUP BY source ORDER BY source').fetchall()
    return {'rows': frame.height, 'sources': dict(counts), 'parquet': str(parquet)}
