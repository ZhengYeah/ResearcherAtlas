import gzip
import importlib.util
import json
from pathlib import Path
import tempfile
import unittest
import mapbox_vector_tile
from pmtiles.reader import Reader
from pipeline.classify import keyword_topics
from pipeline.sources import canonical_orcid, abstract_from_index, Sources
from pipeline.staging import stage
from pipeline.normalize import openalex_to_atlas

ROOT = Path(__file__).resolve().parents[2]
spec = importlib.util.spec_from_file_location('build_tiles', ROOT / 'scripts/build_tiles.py')
tiles = importlib.util.module_from_spec(spec)
spec.loader.exec_module(tiles)

class PipelineTests(unittest.TestCase):
    def test_topic_union_does_not_double_count_same_scholar_or_multiaffiliation(self):
        atlas = {
          'institutions': [{'id': 'a', 'name': 'A', 'lat': 1.30, 'lng': 103.8}, {'id': 'b', 'name': 'B', 'lat': 1.31, 'lng': 103.81}],
          'scholars': [{'id': 's', 'topics': ['mpc', 'psi'], 'institutionIds': ['a', 'b']}],
          'papers': [{'id': 'p', 'topics': ['psi'], 'institutionIds': ['a','b'], 'scholarIds': ['s']}],
        }
        features = tiles.features_for_zoom(atlas, 0, {'mpc', 'psi'})
        self.assertEqual(len(features), 1)
        self.assertEqual(features[0]['properties']['scholar_count'], 1)
        self.assertEqual(features[0]['properties']['paper_count'], 1)
        self.assertEqual(features[0]['properties']['institution_count'], 2)
        self.assertEqual(tiles.features_for_zoom(atlas, 0, {'dp'}), [])

    def test_archive_round_trip(self):
        with tempfile.TemporaryDirectory() as folder:
            output = Path(folder) / 'test.pmtiles'
            result = tiles.build(ROOT / 'data/demo.json', output, max_zoom=6)
            self.assertTrue(result['verified'])
            content = output.read_bytes()
            reader = Reader(lambda offset, length: content[offset:offset+length])
            layer = mapbox_vector_tile.decode(gzip.decompress(reader.get(0, 0, 0)))['atlas']
            self.assertGreater(len(layer['features']), 0)
            self.assertEqual(reader.header()['max_zoom'], 6)
            self.assertTrue(all(f['properties']['kind'] == 'cluster' for f in layer['features']))

    def test_keywords_require_relevant_phrases(self):
        self.assertEqual(keyword_topics('The history of computing'), [])
        self.assertEqual(keyword_topics('Malicious private set intersection with secret sharing'), ['mpc', 'psi'])
        self.assertNotIn('ppml', keyword_topics('Federated learning optimization'))

    def test_identifiers_and_abstract(self):
        self.assertEqual(canonical_orcid('0000-0002-1825-0097'), 'https://orcid.org/0000-0002-1825-0097')
        self.assertIsNone(canonical_orcid('0000-0002-1825-0098'))
        self.assertEqual(abstract_from_index({'private': [0,2], 'data': [1]}), 'private data private')

    def test_staging_deduplicates_by_source_and_id(self):
        record = {'id': 'w1', 'source': 'fixture', 'title': 'Test', 'year': 2026, 'topics': ['mpc'], 'raw': {}}
        with tempfile.TemporaryDirectory() as folder:
            result = stage([record, record], Path(folder))
            self.assertEqual(result['rows'], 1)
            self.assertEqual(result['sources'], {'fixture': 1})
            self.assertTrue((Path(folder) / 'staging.duckdb').exists())

    def test_latest_affiliation_does_not_union_old_employment(self):
        class Fixture:
            def institution(self, identifier):
                return {'display_name': identifier, 'country_code': 'SG', 'geo': {'latitude': 1.3, 'longitude':103.8}, 'type': 'education'}
        def record(year, iid):
            return {'id': f'https://openalex.org/W{year}', 'topics': ['psi'], 'title': 'Private set intersection', 'abstract': '', 'year': year,
                    'raw': {'id':f'https://openalex.org/W{year}', 'authorships':[{'author':{'id':'https://openalex.org/A1','display_name':'Fixture'},'institutions':[{'id':f'https://openalex.org/{iid}'}]}]}}
        atlas = openalex_to_atlas([record(2020, 'I1'), record(2026, 'I2')], Fixture(), [])
        self.assertEqual(atlas['scholars'][0]['institutionIds'], ['I2'])
        self.assertFalse(atlas['scholars'][0]['isDemo'])
        self.assertIn('latest observed', atlas['meta']['disclaimer'])

if __name__ == '__main__':
    unittest.main()
