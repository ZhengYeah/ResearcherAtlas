#!/usr/bin/env python3
"""HTTP integration checks for a running, freshly seeded Docker Compose stack.

Run with the same canonical --dataset that initialized the database. Requires
httpx, h3 and mapbox-vector-tile from pipeline/requirements.txt. No writes occur.
"""
from __future__ import annotations
import argparse
import gzip
import json
import sys
import time
from pathlib import Path
import httpx
import mapbox_vector_tile

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))
sys.path.insert(0, str(ROOT / "scripts"))
from app.demo_repository import DemoRepository
from app.domain import Filters
from build_tiles import features_for_zoom


def run(base: str, dataset: Path, wait_seconds: int) -> dict:
    expected = DemoRepository(dataset)
    atlas = json.loads(dataset.read_text())
    checks = []
    with httpx.Client(base_url=base.rstrip('/'), timeout=15) as client:
        deadline = time.monotonic() + wait_seconds
        while True:
            try:
                response = client.get('/api/health')
                if response.is_success and response.json().get('status') == 'ok':
                    break
            except httpx.HTTPError:
                pass
            if time.monotonic() >= deadline:
                raise RuntimeError('API did not become ready before the timeout; inspect docker compose logs.')
            time.sleep(1)
        state = response.json()
        assert state.get('backing_store') == 'postgres', f'Expected PostgreSQL, got {state}'
        checks.append('PostgreSQL API ready')

        for query, filters in [
            ({}, Filters()),
            ({'topics':'mpc,psi'}, Filters(topics=('mpc','psi'))),
            ({'country':'SG'}, Filters(country='SG')),
            ({'topics':'fhe,dp','country':'US'}, Filters(topics=('fhe','dp'), country='US')),
            ({'q':'no-such-institution-privacyatlas'}, Filters(q='no-such-institution-privacyatlas')),
        ]:
            summary = client.get('/api/summary', params=query)
            summary.raise_for_status()
            assert summary.json() == expected.summary(filters), (query, summary.json(), expected.summary(filters))
            listing = client.get('/api/institutions', params={**query, 'limit':200}).json()
            assert listing['total'] == expected.institutions(filters,200,0)['total']
            if listing['items']:
                first = listing['items'][0]
                detail = client.get('/api/institutions/'+first['id'], params=query).json()
                assert first['scholarCount'] == len(detail['scholars'])
                assert first['paperCount'] == len(detail['papers'])
            checks.append('Distinct summary/list/detail '+json.dumps(query,sort_keys=True))

        assert client.get('/api/summary',params={'topics':'invalid'}).status_code == 422
        assert client.get('/api/atlas').status_code == 404
        assert client.get('/api/openapi.json').status_code == 200
        export = client.get('/api/export.csv',params={'country':'SG'})
        export.raise_for_status()
        assert 'text/csv' in export.headers['content-type']
        checks.append('Validation, production bootstrap restriction, docs and CSV')

        for topics in [set(), {'mpc'}, {'mpc','psi'}]:
            response = client.get('/tiles/atlas/0/0/0',params={'topics':','.join(sorted(topics))})
            response.raise_for_status()
            content = response.content
            if content.startswith(b'\x1f\x8b'):
                content = gzip.decompress(content)
            decoded = mapbox_vector_tile.decode(content)
            actual = {f['properties']['id']: f['properties'] for f in decoded['atlas']['features']}
            reference = {f['properties']['id']: f['properties'] for f in features_for_zoom(atlas,0,topics)}
            assert set(actual) == set(reference), (topics,set(actual),set(reference))
            for ident in reference:
                for key in ['kind','scholar_count','paper_count','institution_count']:
                    assert actual[ident][key] == reference[ident][key], (topics,ident,key,actual[ident],reference[ident])
            checks.append('Decoded Martin H3 MVT '+','.join(sorted(topics) or ['all']))

        response = client.get('/tiles/institutions.pmtiles',headers={'Range':'bytes=0-126'})
        response.raise_for_status()
        assert response.status_code == 206 and len(response.content) == 127
        assert response.content[:7] == b'PMTiles'
        assert response.headers.get('content-range','').startswith('bytes 0-126/')
        checks.append('PMTiles HTTP byte ranges')
    return {'passed':len(checks),'checks':checks,'dataset':str(dataset)}


if __name__ == '__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--base',default='http://localhost:8080')
    parser.add_argument('--dataset',type=Path,default=ROOT/'data/demo.json')
    parser.add_argument('--wait-seconds',type=int,default=60)
    args=parser.parse_args()
    print(json.dumps(run(args.base,args.dataset,args.wait_seconds),indent=2))
