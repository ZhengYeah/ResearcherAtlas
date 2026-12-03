#!/usr/bin/env python3
"""Build a real PMTiles v3/MVT atlas from canonical JSON, without tippecanoe.

Sparse point tiles are emitted at z0..14. z<6 uses distinct H3 aggregate
counts; z>=6 contains institution points. This static snapshot deliberately
represents one filter selection; arbitrary live filters use Martin.
"""
from __future__ import annotations
import argparse
from collections import defaultdict
import gzip
import json
import math
from pathlib import Path
import h3
import mapbox_vector_tile
import mercantile
from pmtiles.writer import Writer
from pmtiles.reader import Reader
from pmtiles.tile import Compression, TileType, zxy_to_tileid


def features_for_zoom(atlas: dict, zoom: int, topic_ids: set[str] | None = None) -> list[dict]:
    chosen = topic_ids or set()
    scholars = {s['id']: s for s in atlas['scholars'] if not chosen or chosen.intersection(s['topics'])}
    papers = {p['id']: p for p in atlas['papers'] if not chosen or chosen.intersection(p['topics'])}
    by_institution: dict[str, set] = defaultdict(set)
    for sid, scholar in scholars.items():
        for iid in scholar['institutionIds']:
            by_institution[iid].add(sid)
    groups: dict[str, dict] = {}
    resolution = 0 if zoom < 2 else 1 if zoom < 4 else 2
    for institution in atlas['institutions']:
        iid = institution['id']
        members = by_institution[iid]
        if not members:
            continue
        lat, lng = institution['lat'], institution['lng']
        if zoom < 6:
            key = h3.latlng_to_cell(lat, lng, resolution)
            lat, lng = h3.cell_to_latlng(key)
        else:
            key = iid
        group = groups.setdefault(key, {
            'id': key, 'kind': 'cluster' if zoom < 6 else 'institution',
            'name': 'Research cluster' if zoom < 6 else institution['name'],
            'lng': lng, 'lat': lat, 'scholars': set(), 'papers': set(), 'institutions': set(),
        })
        group['scholars'].update(members)
        group['institutions'].add(iid)
        for pid, paper in papers.items():
            if iid in paper['institutionIds'] and members.intersection(paper['scholarIds']):
                group['papers'].add(pid)
    features = []
    for key, group in sorted(groups.items()):
        properties = {k: v for k, v in group.items() if k not in ('scholars', 'papers', 'institutions')}
        properties.update(scholar_count=len(group['scholars']), paper_count=len(group['papers']), institution_count=len(group['institutions']))
        features.append({'geometry': {'type': 'Point', 'coordinates': [group['lng'], group['lat']]}, 'properties': properties})
    return features


def build(input_path: Path, output_path: Path, max_zoom: int = 14, topics: set[str] | None = None) -> dict:
    atlas = json.loads(input_path.read_text())
    valid_topics = {t['id'] for t in atlas['topics']}
    if topics and not topics <= valid_topics:
        raise ValueError(f'Unknown topics: {topics - valid_topics}')
    if not 0 <= max_zoom <= 14:
        raise ValueError('max_zoom must be between 0 and 14')
    encoded = []
    lod = {}
    for zoom in range(max_zoom + 1):
        features = features_for_zoom(atlas, zoom, topics)
        if zoom in (0, 2, 4, 6):
            lod[str(zoom)] = {'type': 'FeatureCollection', 'features': [{'type': 'Feature', **f} for f in features]}
        tiles = defaultdict(list)
        for feature in features:
            lng, lat = feature['geometry']['coordinates']
            tile = mercantile.tile(lng, min(85.05112878, max(-85.05112878, lat)), zoom)
            x_m, y_m = mercantile.xy(lng, lat)
            projected = {'geometry': {'type': 'Point', 'coordinates': [x_m, y_m]}, 'properties': feature['properties']}
            tiles[tile].append(projected)
        for tile, tile_features in tiles.items():
            bounds = mercantile.xy_bounds(tile)
            payload = mapbox_vector_tile.encode(
                {'name': 'atlas', 'features': tile_features},
                default_options={'quantize_bounds': tuple(bounds), 'extents': 4096},
            )
            encoded.append((zxy_to_tileid(tile.z, tile.x, tile.y), gzip.compress(payload, mtime=0)))
    if not encoded:
        raise ValueError('No matching institution points; no archive was written')
    output_path.parent.mkdir(parents=True, exist_ok=True)
    metadata = {
        'name': 'PrivacyAtlas', 'description': atlas.get('meta', {}).get('disclaimer', 'Atlas snapshot'),
        'format': 'pbf', 'type': 'overlay', 'version': atlas.get('meta', {}).get('version', '1'),
        'attribution': 'PrivacyAtlas. Demonstration data where indicated.',
        'data_mode': atlas.get('meta', {}).get('mode', 'unknown'),
        'topics': sorted(topics) if topics else ['all'],
        'vector_layers': [{'id': 'atlas', 'minzoom': 0, 'maxzoom': max_zoom, 'fields': {
            'id': 'String', 'kind': 'String', 'name': 'String', 'scholar_count': 'Number',
            'paper_count': 'Number', 'institution_count': 'Number', 'lng': 'Number', 'lat': 'Number',
        }}],
    }
    with output_path.open('wb') as handle:
        writer = Writer(handle)
        for tile_id, payload in sorted(encoded):
            writer.write_tile(tile_id, payload)
        writer.finalize({'tile_compression': Compression.GZIP, 'tile_type': TileType.MVT,
                         'min_lat_e7': -850000000, 'max_lat_e7': 850000000,
                         'min_lon_e7': -1800000000, 'max_lon_e7': 1800000000,
                         'center_zoom': 1, 'center_lon_e7': 100000000, 'center_lat_e7': 200000000}, metadata)
    # Read and decode a tile through PMTiles' actual directory lookup, not just its header.
    content = output_path.read_bytes()
    reader = Reader(lambda offset, length: content[offset:offset + length])
    tile = reader.get(0, 0, 0)
    assert tile, 'World tile missing'
    decoded = mapbox_vector_tile.decode(gzip.decompress(tile))
    assert decoded['atlas']['features'], 'World tile empty'
    assert reader.metadata()['vector_layers'][0]['id'] == 'atlas'
    lod_path = output_path.with_suffix('.lod.json')
    lod_path.write_text(json.dumps({'meta': atlas['meta'], 'levels': lod}, separators=(',', ':')))
    return {'path': str(output_path.resolve()), 'size_bytes': len(content),
            'tiles': len(encoded), 'world_features': len(decoded['atlas']['features']),
            'lod': str(lod_path.resolve()), 'verified': True}


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--input', type=Path, default=Path('data/demo.json'))
    parser.add_argument('--output', type=Path, default=Path('public/tiles/institutions.pmtiles'))
    parser.add_argument('--max-zoom', type=int, default=14)
    parser.add_argument('--topics', default='', help='Comma-separated OR topic selection for this snapshot')
    args = parser.parse_args()
    print(json.dumps(build(args.input, args.output, args.max_zoom, set(filter(None, args.topics.split(',')))), indent=2))
