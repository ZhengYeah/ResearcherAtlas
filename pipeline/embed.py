"""Generate genuine optional BGE-M3/SPECTER2 vectors; save JSON or upsert pgvector."""
import argparse
import json
import os
from pathlib import Path
from .classify import ScientificEmbedder


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--input', type=Path, required=True, help='Canonical atlas JSON')
    parser.add_argument('--output', type=Path, default=Path('data/exports/embeddings.json'))
    parser.add_argument('--model', choices=['bge-m3', 'specter2'], default='bge-m3')
    parser.add_argument('--write-db', action='store_true')
    args = parser.parse_args()
    papers = json.loads(args.input.read_text())['papers']
    encoder = ScientificEmbedder(args.model)
    vectors = encoder.encode(papers)
    assert all(len(v) == encoder.dimension for v in vectors)
    rows = [{'paper_id': p['id'], 'model': args.model, 'embedding': v} for p, v in zip(papers, vectors)]
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(rows))
    if args.write_db:
        import psycopg
        table = 'paper_embeddings' if args.model == 'bge-m3' else 'paper_embeddings_specter2'
        with psycopg.connect(os.environ['DATABASE_URL']) as conn:
            with conn.cursor() as cur:
                # table is an internal fixed identifier, never user text.
                cur.executemany(f'INSERT INTO {table}(paper_id,model,embedding) VALUES(%s,%s,%s::vector) ON CONFLICT(paper_id) DO UPDATE SET model=EXCLUDED.model,embedding=EXCLUDED.embedding,updated_at=now()',
                    [(r['paper_id'], r['model'], json.dumps(r['embedding'])) for r in rows])
    print(f'Wrote {len(rows)} real {encoder.dimension}-dimensional vectors to {args.output}')


if __name__ == '__main__':
    main()
