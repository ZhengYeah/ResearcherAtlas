"""Convert OpenAlex evidence into the canonical atlas with explicit limitations."""
from collections import Counter, defaultdict
from datetime import datetime, timezone
from itertools import combinations
from .sources import canonical_orcid


def openalex_to_atlas(records: list[dict], sources, topics: list[dict], max_institutions: int = 100) -> dict:
    institutions, scholars, papers, latest = {}, {}, {}, {}
    eligible = list({r['id']: r for r in records if r['topics'] and 1900 <= (r.get('year') or 0) <= 2200}.values())
    institution_stubs = {}
    for record in eligible:
        for authorship in record['raw'].get('authorships', []):
            for item in authorship.get('institutions', []):
                if item.get('id'):
                    institution_stubs[item['id']] = item
    for identifier, stub in list(institution_stubs.items())[:max_institutions]:
        full = sources.institution(identifier)
        geo = full.get('geo') or {}
        ror = full.get('ror')
        lat, lng = geo.get('latitude'), geo.get('longitude')
        region = ''
        country = geo.get('country') or full.get('country_code') or ''
        city = geo.get('city') or ''
        if (lat is None or lng is None) and ror:
            record = sources.ror(ror)
            locations = record.get('locations', [])
            if locations:
                details = locations[0].get('geonames_details', {})
                lat, lng = details.get('lat'), details.get('lng')
                city, country = details.get('name', ''), details.get('country_name', country)
                region = details.get('continent_name', '')
        if lat is None or lng is None or not (-85.05112878 <= lat <= 85.05112878 and -180 <= lng <= 180):
            continue
        iid = identifier.rsplit('/', 1)[-1]
        names = full.get('display_name_acronyms') or []
        institutions[iid] = {'id': iid, 'name': full.get('display_name', stub.get('display_name', iid)),
            'shortName': names[0] if names else full.get('display_name', iid), 'city': city,
            'country': country, 'countryCode': full.get('country_code') or '', 'region': region,
            'lat': lat, 'lng': lng, 'type': {'education': 'University', 'company': 'Industry'}.get(full.get('type'), 'Research institute'),
            'website': full.get('homepage_url') or '', 'description': 'Institution metadata from OpenAlex; city-level geolocation.',
            'ror': ror, 'locationPrecision': 'city', 'scholarCount': 0, 'paperCount': 0, 'topicCounts': {}}
    for record in eligible:
        work = record['raw']
        pid = work['id'].rsplit('/', 1)[-1]
        author_ids, institution_ids = set(), set()
        for authorship in work.get('authorships', []):
            author = authorship.get('author') or {}
            if not author.get('id'):
                continue
            sid = author['id'].rsplit('/', 1)[-1]
            located = {i['id'].rsplit('/', 1)[-1] for i in authorship.get('institutions', []) if i.get('id') and i['id'].rsplit('/', 1)[-1] in institutions}
            scholar = scholars.setdefault(sid, {'id': sid, 'name': author.get('display_name', sid),
                'primaryInstitutionId': '', 'institutionIds': [], 'topics': [], 'paperIds': [],
                'bio': 'Research topics inferred from imported publications. Affiliation is latest observed publication evidence, not verified current employment.',
                'orcid': canonical_orcid(author.get('orcid')), 'openalex': author['id'], 'isDemo': False})
            scholar['topics'] = sorted(set(scholar['topics']) | set(record['topics']))
            scholar['paperIds'] = sorted(set(scholar['paperIds']) | {pid})
            year = record.get('year') or 0
            if located and year >= latest.get(sid, -1):
                scholar['institutionIds'] = sorted(located if year > latest.get(sid, -1) else located | set(scholar['institutionIds']))
                scholar['primaryInstitutionId'] = scholar['institutionIds'][0]
                latest[sid] = year
            author_ids.add(sid)
            institution_ids.update(located)
        papers[pid] = {'id': pid, 'title': record['title'], 'abstract': record['abstract'], 'year': record.get('year') or 0,
            'venue': record.get('venue') or '', 'topics': record['topics'], 'scholarIds': sorted(author_ids),
            'institutionIds': sorted(institution_ids), 'url': record.get('url'), 'doi': record.get('doi'), 'isDemo': False}
    # Preserve unresolved identities in raw staging; never invent an affiliation to put a pin on a map.
    unresolved = sum(not s['institutionIds'] for s in scholars.values())
    scholars = {sid: s for sid, s in scholars.items() if s['institutionIds']}
    for paper in papers.values():
        paper['scholarIds'] = [s for s in paper['scholarIds'] if s in scholars]
    for institution in institutions.values():
        selected = [s for s in scholars.values() if institution['id'] in s['institutionIds']]
        institution['scholarCount'] = len(selected)
        institution['paperCount'] = sum(institution['id'] in p['institutionIds'] and any(s['id'] in p['scholarIds'] for s in selected) for p in papers.values())
        institution['topicCounts'] = dict(Counter(t for s in selected for t in s['topics']))
    edges = {}
    for paper in papers.values():
        for source, target in combinations(paper['institutionIds'], 2):
            edge = edges.setdefault((source, target), {'source': source, 'target': target, 'paperCount': 0, 'topics': []})
            edge['paperCount'] += 1
            edge['topics'] = sorted(set(edge['topics']) | set(paper['topics']))
    now = datetime.now(timezone.utc).isoformat()
    return {'meta': {'mode': 'imported', 'version': now, 'updatedAt': now,
            'disclaimer': 'Bounded OpenAlex import, keyword baseline labels, city-level locations, and latest observed publication affiliations; not an exhaustive or verified current-employment atlas.',
            'source': 'OpenAlex with ROR fallback', 'unresolvedScholars': unresolved,
            'institutionsNotEnriched': max(0, len(institution_stubs) - max_institutions)},
        'topics': topics, 'institutions': list(institutions.values()), 'scholars': list(scholars.values()),
        'papers': list(papers.values()), 'collaborations': list(edges.values())}
