from copy import deepcopy
import json
from pathlib import Path
from .domain import Filters, filtered_view, derive_collaborations, matches_topics


class DemoRepository:
    mode = "demo"

    def __init__(self, path: Path | None = None, data: dict | None = None):
        self.data = deepcopy(data) if data is not None else json.loads(path.read_text(encoding="utf-8"))

    def health(self):
        return {"status": "ok", "database": "not_used", "backing_store": "memory", "data_mode": "demo"}

    def data_label(self):
        return "demo"

    def topics(self):
        return self.data["topics"]

    def facets(self):
        countries = {i["countryCode"]: i["country"] for i in self.data["institutions"] if i.get("countryCode")}
        return {"countries": sorted(({"code": code, "name": name} for code, name in countries.items()), key=lambda c: (c["name"], c["code"])),
                "types": sorted({i["type"] for i in self.data["institutions"] if i.get("type")})}

    def summary(self, filters: Filters):
        view = filtered_view(self.data, filters)
        return {"scholars": len(view["scholar_ids"]), "institutions": len(view["institutions"]),
                "papers": len(view["paper_ids"]), "countries": len({i["countryCode"] for i in view["institutions"]})}

    def institutions(self, filters: Filters, limit: int, offset: int):
        rows = filtered_view(self.data, filters)["institutions"]
        return {"items": rows[offset:offset + limit], "total": len(rows)}

    def detail(self, institution_id: str, topics: tuple[str, ...]):
        original = next((i for i in self.data["institutions"] if i["id"] == institution_id), None)
        if original is None:
            return None
        view = filtered_view(self.data, Filters(topics=topics))
        inst = next((i for i in view["institutions"] if i["id"] == institution_id),
                    {**original, "scholarCount": 0, "paperCount": 0, "topicCounts": {}})
        members = view["members"].get(institution_id, set())
        scholars = sorted((s for s in self.data["scholars"] if s["id"] in members), key=lambda s: s["name"])
        papers = sorted((p for p in self.data["papers"] if institution_id in p["institutionIds"]
                         and members.intersection(p["scholarIds"]) and matches_topics(p["topics"], topics)),
                        key=lambda p: (-p["year"], p["title"]))
        return {"institution": inst, "scholars": scholars, "papers": papers,
                "collaborations": self.collaborations(topics, institution_id, 100)}

    def collaborations(self, topics: tuple[str, ...], institution_id: str | None, limit: int, filters: Filters | None = None):
        edges = derive_collaborations(self.data["papers"], topics, institution_id)
        if filters is not None:
            eligible = {i["id"] for i in filtered_view(self.data, filters)["institutions"]}
            edges = [e for e in edges if e["source"] in eligible and e["target"] in eligible]
        institutions = {i["id"]: i for i in self.data["institutions"]}
        return [{**e,
                 "sourceName": institutions[e["source"]]["name"],
                 "targetName": institutions[e["target"]]["name"],
                 "sourcePosition": [institutions[e["source"]]["lng"], institutions[e["source"]]["lat"]],
                 "targetPosition": [institutions[e["target"]]["lng"], institutions[e["target"]]["lat"]]}
                for e in edges[:limit] if e["source"] in institutions and e["target"] in institutions]

    def export_rows(self, filters: Filters):
        yield from filtered_view(self.data, filters)["institutions"]
