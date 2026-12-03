from copy import deepcopy
import sys
from pathlib import Path
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))


@pytest.fixture
def atlas():
    topics = [{"id":t,"label":t.upper(),"name":t,"color":"#00ffcc","description":t} for t in ("mpc","psi","dp")]
    def institution(iid, country, name):
        return {"id":iid,"name":name,"shortName":name,"city":"Test City","country":country,"countryCode":country,
                "region":"Test","lat":1.3,"lng":103.8,"type":"University","website":"https://example.org",
                "description":"Test institution","ror":None,"locationPrecision":"city","scholarCount":999,"paperCount":999,"topicCounts":{}}
    def scholar(sid, iids, topics, papers):
        return {"id":sid,"name":sid,"primaryInstitutionId":iids[0],"institutionIds":iids,"topics":topics,"paperIds":papers,
                "bio":"Demo","orcid":None,"openalex":None,"isDemo":True}
    def paper(pid, scholars, inst, topics):
        return {"id":pid,"title":pid,"year":2025,"venue":"Demo","topics":topics,"scholarIds":scholars,
                "institutionIds":inst,"url":None,"isDemo":True}
    return {"meta":{"mode":"demo"},"topics":topics,
            "institutions":[institution("a","SG","Alpha University"),institution("b","US","Beta Lab"),institution("c","JP","Gamma")],
            "scholars":[scholar("s1",["a","b"],["mpc","psi"],["p1","p2"]),scholar("s2",["a"],["mpc"],["p1"]),scholar("s3",["b"],["dp"],["p3"])],
            "papers":[paper("p1",["s1","s2"],["a","b"],["mpc","psi"]),paper("p2",["s1"],["a"],["psi"]),paper("p3",["s3"],["b"],["dp"])],
            "collaborations":[]}


@pytest.fixture
def client(atlas):
    from fastapi.testclient import TestClient
    from app.main import create_app
    from app.config import Settings
    from app.demo_repository import DemoRepository
    with TestClient(create_app(Settings(), DemoRepository(data=atlas))) as client:
        yield client
