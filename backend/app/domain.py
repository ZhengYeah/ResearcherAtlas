"""Shared filtering rules. Topic selection is a union of scholars, never a sum."""
from dataclasses import dataclass
from typing import Any
from collections import Counter
from itertools import combinations

TOPIC_IDS = frozenset({"mpc", "fhe", "psi", "dp", "zkp", "ppml", "tee", "pir"})
INSTITUTION_TYPES = frozenset({"University", "Research institute", "Industry"})


@dataclass(frozen=True)
class Filters:
    topics: tuple[str, ...] = ()
    q: str = ""
    country: str = ""
    type: str = ""


def matches_institution(institution: dict, filters: Filters) -> bool:
    if filters.country and institution["countryCode"] != filters.country:
        return False
    if filters.type and institution["type"] != filters.type:
        return False
    if filters.q:
        text = " ".join(str(institution.get(k, "")) for k in ("name", "shortName", "city", "country"))
        if filters.q.casefold() not in text.casefold():
            return False
    return True


def matches_topics(topics: list[str], selected: tuple[str, ...]) -> bool:
    return not selected or bool(set(topics).intersection(selected))


def filtered_view(data: dict, filters: Filters) -> dict[str, Any]:
    institutions = [i for i in data["institutions"] if matches_institution(i, filters)]
    scholars = {s["id"]: s for s in data["scholars"] if matches_topics(s["topics"], filters.topics)}
    papers = [p for p in data["papers"] if matches_topics(p["topics"], filters.topics)]
    by_institution: dict[str, set[str]] = {i["id"]: set() for i in institutions}
    for scholar in scholars.values():
        for iid in scholar["institutionIds"]:
            if iid in by_institution:
                by_institution[iid].add(scholar["id"])
    result, paper_ids, scholar_ids = [], set(), set()
    for inst in institutions:
        members = by_institution[inst["id"]]
        if not members:
            continue
        relevant = {p["id"] for p in papers if inst["id"] in p["institutionIds"] and members.intersection(p["scholarIds"])}
        topics = Counter(topic for sid in members for topic in set(scholars[sid]["topics"]))
        result.append({**inst, "scholarCount": len(members), "paperCount": len(relevant), "topicCounts": dict(topics)})
        scholar_ids.update(members)
        paper_ids.update(relevant)
    result.sort(key=lambda i: (-i["scholarCount"], i["name"], i["id"]))
    return {
        "institutions": result,
        "scholar_ids": scholar_ids,
        "paper_ids": paper_ids,
        "members": by_institution,
    }


def derive_collaborations(papers: list[dict], topics: tuple[str, ...] = (), institution_id: str | None = None) -> list[dict]:
    """Count each publication once per institution pair, even with many coauthors."""
    pairs: dict[tuple[str, str], dict] = {}
    seen = set()
    for p in papers:
        if p["id"] in seen or not matches_topics(p["topics"], topics):
            continue
        seen.add(p["id"])
        for source, target in combinations(sorted(set(p["institutionIds"])), 2):
            if institution_id and institution_id not in (source, target):
                continue
            edge = pairs.setdefault((source, target), {"source": source, "target": target, "paperCount": 0, "topics": set()})
            edge["paperCount"] += 1
            edge["topics"].update(p["topics"])
    return sorted(({**e, "topics": sorted(e["topics"])} for e in pairs.values()), key=lambda e: (-e["paperCount"], e["source"], e["target"]))
