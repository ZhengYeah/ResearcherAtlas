"""Fetch bounded academic metadata and optionally create a located OpenAlex atlas."""
import argparse
from datetime import datetime, timezone
import json
from pathlib import Path
from .sources import Sources
from .staging import stage
from .normalize import openalex_to_atlas


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--source', choices=['openalex', 'dblp', 'eprint'], required=True)
    parser.add_argument('--query', default='private set intersection')
    parser.add_argument('--max-pages', type=int, default=2)
    parser.add_argument('--per-page', type=int, default=50)
    parser.add_argument('--min-year', type=int, default=2020)
    parser.add_argument('--output', type=Path, default=Path('data/staging'))
    parser.add_argument('--atlas-output', type=Path)
    parser.add_argument('--taxonomy', type=Path, default=Path('data/demo.json'))
    parser.add_argument('--max-institutions', type=int, default=100)
    args = parser.parse_args()
    if not 1 <= args.max_pages <= 50 or not 1 <= args.per_page <= 100:
        parser.error('Use max-pages 1..50 and per-page 1..100 for a bounded import')
    if args.atlas_output and args.source != 'openalex':
        parser.error('Only OpenAlex supplies enough affiliation evidence for atlas-output; DBLP/ePrint remain bibliographic staging sources')
    client = Sources()
    try:
        if args.source == 'openalex':
            records = client.openalex(args.query, args.max_pages, args.per_page, args.min_year)
        elif args.source == 'dblp':
            records = client.dblp(args.query, args.per_page * args.max_pages)
        else:
            records = client.eprint(args.query, args.per_page * args.max_pages)
        args.output.mkdir(parents=True, exist_ok=True)
        raw_path = args.output / f'{args.source}.jsonl'
        raw_path.write_text('\n'.join(json.dumps(r, ensure_ascii=False) for r in records) + ('\n' if records else ''))
        report = stage(records, args.output)
        if args.atlas_output:
            topics = json.loads(args.taxonomy.read_text())['topics']
            atlas = openalex_to_atlas(records, client, topics, args.max_institutions)
            args.atlas_output.parent.mkdir(parents=True, exist_ok=True)
            args.atlas_output.write_text(json.dumps(atlas, ensure_ascii=False, indent=2))
            report['atlas'] = str(args.atlas_output)
            report['institutions'] = len(atlas['institutions'])
            report['scholars'] = len(atlas['scholars'])
        print(json.dumps(report, indent=2))
    finally:
        client.close()


if __name__ == '__main__':
    main()
