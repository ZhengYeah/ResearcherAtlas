"""Bounded, retrying academic metadata clients. No name-only identity merging."""
from __future__ import annotations
from datetime import datetime, timezone
import html
import os
import re
import time
import xml.etree.ElementTree as ET
import httpx
from .classify import keyword_topics


def canonical_orcid(value: str | None) -> str | None:
    if not value:
        return None
    value = value.rstrip('/').rsplit('/', 1)[-1].upper()
    if not re.fullmatch(r'\d{4}-\d{4}-\d{4}-\d{3}[\dX]', value):
        return None
    compact = value.replace('-', '')
    total = 0
    for digit in compact[:-1]:
        total = (total + int(digit)) * 2
    check = (12 - total % 11) % 11
    if compact[-1] != ('X' if check == 10 else str(check)):
        return None
    return 'https://orcid.org/' + value


def abstract_from_index(index: dict | None) -> str:
    if not index:
        return ''
    terms = [(position, word) for word, positions in index.items() for position in positions]
    return ' '.join(word for _, word in sorted(terms))


class Sources:
    def __init__(self):
        self.client = httpx.Client(timeout=30, follow_redirects=True,
            headers={'User-Agent': os.environ.get('INGEST_USER_AGENT', 'PrivacyAtlas-MVP/0.1')})

    def close(self):
        self.client.close()

    def request(self, url: str, params: dict | None = None) -> httpx.Response:
        for attempt in range(4):
            headers = {}
            if url.startswith('https://api.openalex.org/') and os.environ.get('OPENALEX_API_KEY'):
                headers['Authorization'] = 'Bearer ' + os.environ['OPENALEX_API_KEY']
            try:
                response = self.client.get(url, params=params, headers=headers)
            except httpx.TransportError:
                if attempt == 3:
                    raise
                time.sleep(min(2 ** attempt, 8))
                continue
            if response.status_code not in (429, 500, 502, 503, 504):
                response.raise_for_status()
                return response
            if attempt == 3:
                response.raise_for_status()
            retry = response.headers.get('Retry-After', '')
            delay = min(float(retry), 30) if retry.replace('.', '', 1).isdigit() else min(2 ** attempt, 8)
            time.sleep(delay)
        raise RuntimeError('Retry budget exhausted')

    def openalex_params(self) -> dict:
        params = {}
        if os.environ.get('OPENALEX_EMAIL'):
            params['mailto'] = os.environ['OPENALEX_EMAIL']
        return params

    def openalex(self, query: str, max_pages: int = 2, per_page: int = 50, min_year: int = 2020) -> list[dict]:
        if max_pages > 1 and not os.environ.get('OPENALEX_API_KEY'):
            raise ValueError('OPENALEX_API_KEY is needed for cursor pagination beyond one page; set it or use --max-pages 1')
        cursor, result = '*', []
        for _ in range(max_pages):
            params = {**self.openalex_params(), 'search': query, 'filter': f'from_publication_date:{min_year}-01-01',
                      'per_page': min(100, per_page), 'cursor': cursor}
            payload = self.request('https://api.openalex.org/works', params).json()
            for work in payload.get('results', []):
                title = work.get('title') or work.get('display_name') or ''
                abstract = abstract_from_index(work.get('abstract_inverted_index'))
                result.append({'id': work['id'], 'source': 'openalex', 'title': title, 'abstract': abstract,
                    'year': work.get('publication_year'), 'doi': work.get('doi'),
                    'url': work.get('doi') or work.get('id'),
                    'venue': ((work.get('primary_location') or {}).get('source') or {}).get('display_name', ''),
                    'topics': keyword_topics(title, abstract), 'raw': work})
            cursor = payload.get('meta', {}).get('next_cursor')
            if not cursor or not payload.get('results'):
                break
            time.sleep(0.15)
        return result

    def institution(self, openalex_id: str) -> dict:
        # Restrict identifiers; metadata cannot direct the client to an arbitrary host.
        identifier = openalex_id.rstrip('/').rsplit('/', 1)[-1]
        if not re.fullmatch(r'I\d+', identifier):
            raise ValueError('Invalid OpenAlex institution identifier')
        return self.request(f'https://api.openalex.org/institutions/{identifier}', self.openalex_params()).json()

    def ror(self, ror_id: str) -> dict:
        identifier = ror_id.rstrip('/').rsplit('/', 1)[-1]
        if not re.fullmatch(r'0[a-hj-km-np-tv-z0-9]{6}\d{2}', identifier):
            raise ValueError('Invalid ROR identifier')
        return self.request(f'https://api.ror.org/v2/organizations/{identifier}').json()

    def dblp(self, query: str, limit: int = 100) -> list[dict]:
        payload = self.request('https://dblp.org/search/publ/api', {'q': query, 'format': 'json', 'h': min(limit, 1000)}).json()
        hits = payload.get('result', {}).get('hits', {}).get('hit', [])
        if isinstance(hits, dict):
            hits = [hits]
        records = []
        for hit in hits:
            item = hit['info']
            title = html.unescape(re.sub('<[^>]+>', '', item.get('title', '')))
            links = item.get('ee', [])
            if isinstance(links, str):
                links = [links]
            doi = next((v for v in links if 'doi.org/' in v), None)
            records.append({'id': item.get('key') or item['url'], 'source': 'dblp', 'title': title,
                'abstract': '', 'year': int(item.get('year', 0)), 'doi': doi,
                'url': item.get('url'), 'venue': item.get('venue', ''),
                'topics': keyword_topics(title), 'raw': item})
        return records

    def eprint(self, query: str = '', limit: int = 100) -> list[dict]:
        # ePrint provides a rolling feed, not a historical full-text query API.
        xml = self.request('https://eprint.iacr.org/rss/rss.xml').content
        root = ET.fromstring(xml)
        records = []
        for item in root.iter():
            if item.tag.rsplit('}', 1)[-1] != 'item':
                continue
            data = {c.tag.rsplit('}', 1)[-1]: ''.join(c.itertext()) for c in item}
            title = html.unescape(data.get('title', ''))
            abstract = html.unescape(re.sub('<[^>]+>', ' ', data.get('description', '')))
            if query and query.casefold() not in f'{title} {abstract}'.casefold():
                continue
            url = data.get('link', '')
            year = re.search(r'/(20\d{2})/', url)
            records.append({'id': url, 'source': 'iacr-eprint', 'title': title, 'abstract': abstract,
                'year': int(year.group(1)) if year else datetime.now(timezone.utc).year,
                'doi': None, 'url': url, 'venue': 'IACR ePrint',
                'topics': keyword_topics(title, abstract), 'raw': data})
            if len(records) >= limit:
                break
        return records
