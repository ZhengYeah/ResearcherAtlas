"""Initialize a NEW atlas database once; never mix demo rows into existing data."""
import argparse
import json
import os
from pathlib import Path
import psycopg


def main():
    from app.import_data import import_data, validate_data
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('path', type=Path)
    args = parser.parse_args()
    with psycopg.connect(os.environ['DATABASE_URL']) as conn:
        with conn.transaction():
            with conn.cursor() as cur:
                # Concurrent compose invocations cannot both initialize an empty database.
                cur.execute('SELECT pg_advisory_xact_lock(732904821)')
                cur.execute('SELECT EXISTS(SELECT 1 FROM scholars) OR EXISTS(SELECT 1 FROM institutions) OR EXISTS(SELECT 1 FROM papers)')
                if cur.fetchone()[0]:
                    print(json.dumps({'status': 'skipped', 'reason': 'Atlas already contains data; explicit imports remain available'}))
                    return
            data = validate_data(json.loads(args.path.read_text()))
            counts = import_data(conn, data)
            print(json.dumps({'status': 'initialized', **counts}))


if __name__ == '__main__':
    main()
