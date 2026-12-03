"""Rebuild H3 membership and distinct aggregate counts after a batch import."""
import argparse
import os


def rebuild(database_url: str, memberships: bool = True) -> None:
    import h3
    import psycopg
    with psycopg.connect(database_url) as conn:
        with conn.cursor() as cur:
            if memberships:
                cur.execute("SELECT id,ST_Y(geom),ST_X(geom) FROM institutions")
                rows = cur.fetchall()
                cur.execute("DELETE FROM h3_cells")
                cells = []
                for institution_id, lat, lng in rows:
                    for resolution in (0, 1, 2, 3):
                        cell = h3.latlng_to_cell(lat, lng, resolution)
                        clat, clng = h3.cell_to_latlng(cell)
                        cells.append((institution_id, resolution, cell, clng, clat))
                cur.executemany("INSERT INTO h3_cells(institution_id,resolution,cell_id,geom) VALUES(%s,%s,%s,ST_SetSRID(ST_MakePoint(%s,%s),4326))", cells)
            cur.execute("SELECT refresh_h3_aggregates()")
            cur.execute("SELECT count(*) FROM h3_aggregates")
            print(f"Refreshed {cur.fetchone()[0]} H3/topic aggregate rows")
        conn.commit()


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--counts-only', action='store_true')
    args = parser.parse_args()
    url = os.environ.get('DATABASE_URL')
    if not url:
        parser.error('DATABASE_URL is required')
    rebuild(url, not args.counts_only)
