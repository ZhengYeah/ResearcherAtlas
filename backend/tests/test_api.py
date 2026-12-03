import csv
import io
from copy import deepcopy
import pytest
from app.demo_repository import DemoRepository
from app.domain import Filters, derive_collaborations
from app.import_data import validate_data
from app.main import safe_csv
from app.postgres_repository import params


def test_distinct_counts_with_multi_affiliation_and_or_topics(client):
    assert client.get("/api/summary").json() == {"scholars":3,"institutions":2,"papers":3,"countries":2}
    # s1 belongs to two institutions and two selected topics, but is counted once.
    assert client.get("/api/summary?topics=mpc,psi").json() == {"scholars":2,"institutions":2,"papers":2,"countries":2}
    rows = client.get("/api/institutions?topics=mpc,psi").json()["items"]
    assert [r["scholarCount"] for r in rows] == [2,1]
    assert sum(r["scholarCount"] for r in rows) == 3


def test_pagination_and_empty_search(client):
    first = client.get("/api/institutions?limit=1").json()
    second = client.get("/api/institutions?limit=1&offset=1").json()
    assert first["total"] == second["total"] == 2
    assert first["items"][0]["id"] != second["items"][0]["id"]
    assert client.get("/api/institutions?q=zzzz").json() == {"items":[],"total":0}
    assert client.get("/api/institutions?offset=999").json()["items"] == []


def test_filters_and_topic_paper_consistency(client):
    response = client.get("/api/institutions?topics=psi&country=sg&q=alpha&type=University")
    assert response.status_code == 200
    assert response.json()["items"][0]["paperCount"] == 2
    detail = client.get("/api/institutions/a?topics=mpc").json()
    assert len(detail["scholars"]) == 2
    assert [p["id"] for p in detail["papers"]] == ["p1"]
    assert detail["institution"]["paperCount"] == 1
    edge = detail["collaborations"][0]
    assert {k:edge[k] for k in ("source","target","paperCount","topics")} == {"source":"a","target":"b","paperCount":1,"topics":["mpc","psi"]}
    assert edge["sourcePosition"] == [103.8,1.3]
    assert edge["targetName"] == "Beta Lab"


def test_missing_and_zero_topic_institution(client):
    assert client.get("/api/institutions/missing").status_code == 404
    empty = client.get("/api/institutions/a?topics=dp").json()
    assert empty["institution"]["scholarCount"] == 0
    assert empty["scholars"] == empty["papers"] == []


@pytest.mark.parametrize("query", ["limit=0","limit=201","offset=-1","topics=not-a-topic","country=USA","country=1x","type=school"])
def test_validation(client, query):
    assert client.get("/api/institutions?"+query).status_code == 422


def test_export_recomputes_counts_and_labels_mode(client):
    result = client.get("/api/export.csv?topics=psi&country=SG")
    assert result.status_code == 200
    rows = list(csv.DictReader(io.StringIO(result.text)))
    assert len(rows) == 1
    assert rows[0]["scholarCount"] == "1"
    assert rows[0]["dataMode"] == "demo"


def test_formula_escaping_and_like_literals():
    assert safe_csv("=HYPERLINK('x')").startswith("'")
    assert safe_csv(" @SUM(A1)").startswith("'")
    assert safe_csv("Normal University") == "Normal University"
    assert safe_csv(-73.2) == "-73.2"
    assert params(Filters(q="100%_"))["pattern"] == "%100\\%\\_%"


def test_collaboration_distinct_papers_and_pairs(atlas):
    repeated = deepcopy(atlas["papers"])
    repeated.append(repeated[0])
    repeated[0]["institutionIds"] += ["a","b"]
    result = derive_collaborations(repeated)
    assert result == [{"source":"a","target":"b","paperCount":1,"topics":["mpc","psi"]}]


def test_import_validation_before_database_writes(atlas):
    validate_data(atlas)
    invalid = deepcopy(atlas)
    invalid["institutions"][0]["lat"] = 91
    with pytest.raises(ValueError, match="Invalid location"):
        validate_data(invalid)
    invalid = deepcopy(atlas)
    invalid["papers"][0]["scholarIds"].append("missing")
    with pytest.raises(ValueError, match="Invalid paper relation"):
        validate_data(invalid)
    invalid = deepcopy(atlas)
    invalid["scholars"][0]["paperIds"] = []
    with pytest.raises(ValueError, match="disagree"):
        validate_data(invalid)


def test_health_and_bootstrap_are_explicitly_demo(client):
    assert client.get("/api/health").json()["data_mode"] == "demo"
    assert client.get("/api/atlas").json()["meta"]["mode"] == "demo"


def test_postgres_bootstrap_disabled(atlas):
    from fastapi.testclient import TestClient
    from app.main import create_app
    from app.config import Settings
    repo = DemoRepository(data=atlas)
    repo.mode = "postgres"
    with TestClient(create_app(Settings(),repo)) as client:
        assert client.get("/api/atlas").status_code == 404


def test_semantic_search_does_not_invent_embeddings(client):
    assert client.get("/api/papers/p1/similar").status_code == 501
    assert client.get("/api/papers/p1/similar?model=untrusted-table").status_code == 422


def test_database_content_label_is_independent_of_backing_store():
    from app.postgres_repository import PostgresRepository
    repo = PostgresRepository(None)
    for flags, expected in [
        ({"has_demo": True,"has_live": False},"demo"),
        ({"has_demo": False,"has_live": True},"live"),
        ({"has_demo": True,"has_live": True},"mixed"),
        ({"has_demo": None,"has_live": None},"empty"),
    ]:
        repo._all = lambda *_: [flags]
        assert repo.health() == {"status":"ok","database":"ready","backing_store":"postgres","data_mode":expected}


def test_collaboration_filters_applied_before_limit(client):
    assert len(client.get("/api/collaborations?topics=mpc").json()["items"]) == 1
    # Only one SG institution, so there is no in-country edge. Its detail still
    # has the international collaborator, intentionally.
    assert client.get("/api/collaborations?country=SG").json()["items"] == []
    assert len(client.get("/api/institutions/a").json()["collaborations"]) == 1


def test_edges_and_country_facets_do_not_depend_on_institution_page(atlas):
    from fastapi.testclient import TestClient
    from app.main import create_app
    from app.config import Settings
    data = deepcopy(atlas)
    for n in range(51):
        iid, sid = f"extra-{n:03}", f"extra-scholar-{n:03}"
        inst = {**data["institutions"][0],"id":iid,"name":f"University {n:03}","shortName":f"U{n}"}
        if n == 50:
            inst.update({"countryCode":"BR","country":"Brazil","lng":-46.633,"lat":-23.55,"type":"Research institute"})
        data["institutions"].append(inst)
        data["scholars"].append({**data["scholars"][0],"id":sid,"name":sid,
                                 "primaryInstitutionId":iid,"institutionIds":[iid],"topics":["mpc"],"paperIds":[]})
    data["papers"].append({"id":"remote-paper","title":"Remote collaboration","year":2025,"venue":"Demo",
                           "topics":["mpc"],"scholarIds":["s1","extra-scholar-050"],
                           "institutionIds":["a","extra-050"],"url":None,"isDemo":True})
    with TestClient(create_app(Settings(), DemoRepository(data=data))) as client:
        first_page = client.get("/api/institutions?limit=50").json()["items"]
        assert "extra-050" not in {i["id"] for i in first_page}
        edges = client.get("/api/collaborations").json()["items"]
        remote = next(e for e in edges if e["target"] == "extra-050")
        assert remote["targetPosition"] == [-46.633,-23.55]
        assert remote["targetName"] == "University 050"
        facets = client.get("/api/facets").json()
        assert {"code":"BR","name":"Brazil"} in facets["countries"]
        assert "Research institute" in facets["types"]
        assert len(facets["countries"]) == len({c["code"] for c in facets["countries"]})
