"""Reproducible fixtures. People, papers, counts, and links are synthetic."""
from __future__ import annotations

import json
import random
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
RNG = random.Random(20261203)
TOPICS = [
    ("mpc", "MPC", "Secure multiparty computation", "#37d5be", "Compute jointly without revealing each party's private inputs."),
    ("fhe", "FHE", "Fully homomorphic encryption", "#a997ff", "Compute directly on encrypted data."),
    ("psi", "PSI", "Private set operations", "#61a9ff", "Find overlaps and statistics while keeping datasets private."),
    ("dp", "DP", "Differential privacy", "#efb55c", "Bound what an analysis reveals about an individual."),
    ("zkp", "ZKP", "Zero-knowledge proofs", "#ed86b3", "Prove a statement without revealing its private witness."),
    ("ppml", "PPML", "Privacy-preserving machine learning", "#87cc7a", "Train and evaluate models with protected data."),
    ("tee", "TEE", "Trusted execution environments", "#7bd1ec", "Isolate sensitive computation within protected execution environments."),
    ("pir", "PIR", "Private information retrieval", "#b5b2d5", "Retrieve information without revealing which item was requested."),
]

# Coordinates deliberately describe cities, not precise campuses or offices.
INSTITUTIONS = [
    ("ntu", "Nanyang Technological University", "NTU", "Singapore", "Singapore", "SG", "Asia Pacific", 1.3521, 103.8198, "University", "https://www.ntu.edu.sg", ["mpc", "psi", "ppml"]),
    ("nus", "National University of Singapore", "NUS", "Singapore", "Singapore", "SG", "Asia Pacific", 1.3000, 103.7800, "University", "https://www.nus.edu.sg", ["mpc", "zkp", "dp"]),
    ("sutd", "Singapore University of Technology and Design", "SUTD", "Singapore", "Singapore", "SG", "Asia Pacific", 1.3400, 103.9600, "University", "https://www.sutd.edu.sg", ["tee", "mpc", "psi"]),
    ("eth", "ETH Zurich", "ETH Zürich", "Zurich", "Switzerland", "CH", "Europe", 47.3769, 8.5417, "University", "https://ethz.ch", ["mpc", "zkp", "fhe"]),
    ("epfl", "École polytechnique fédérale de Lausanne", "EPFL", "Lausanne", "Switzerland", "CH", "Europe", 46.5197, 6.6323, "University", "https://www.epfl.ch", ["dp", "ppml", "tee"]),
    ("oxford", "University of Oxford", "Oxford", "Oxford", "United Kingdom", "GB", "Europe", 51.7520, -1.2577, "University", "https://www.ox.ac.uk", ["mpc", "fhe", "psi"]),
    ("cambridge", "University of Cambridge", "Cambridge", "Cambridge", "United Kingdom", "GB", "Europe", 52.2053, 0.1218, "University", "https://www.cam.ac.uk", ["tee", "zkp", "dp"]),
    ("ucl", "University College London", "UCL", "London", "United Kingdom", "GB", "Europe", 51.5074, -0.1278, "University", "https://www.ucl.ac.uk", ["dp", "ppml", "pir"]),
    ("bristol", "University of Bristol", "Bristol", "Bristol", "United Kingdom", "GB", "Europe", 51.4545, -2.5879, "University", "https://www.bristol.ac.uk", ["mpc", "fhe", "psi"]),
    ("aarhus", "Aarhus University", "Aarhus", "Aarhus", "Denmark", "DK", "Europe", 56.1629, 10.2039, "University", "https://www.au.dk", ["mpc", "zkp", "psi"]),
    ("cwi", "Centrum Wiskunde & Informatica", "CWI", "Amsterdam", "Netherlands", "NL", "Europe", 52.3676, 4.9041, "Research institute", "https://www.cwi.nl", ["mpc", "fhe", "zkp"]),
    ("kuleuven", "KU Leuven", "KU Leuven", "Leuven", "Belgium", "BE", "Europe", 50.8798, 4.7005, "University", "https://www.kuleuven.be", ["mpc", "fhe", "psi"]),
    ("inria", "Inria Paris", "Inria", "Paris", "France", "FR", "Europe", 48.8566, 2.3522, "Research institute", "https://www.inria.fr", ["dp", "ppml", "fhe"]),
    ("cispa", "CISPA Helmholtz Center for Information Security", "CISPA", "Saarbrücken", "Germany", "DE", "Europe", 49.2402, 6.9969, "Research institute", "https://cispa.de", ["tee", "psi", "mpc"]),
    ("ibm", "IBM Research Zurich", "IBM Research", "Zurich", "Switzerland", "CH", "Europe", 47.3600, 8.5500, "Industry", "https://research.ibm.com", ["fhe", "zkp", "mpc"]),
    ("mit", "Massachusetts Institute of Technology", "MIT", "Cambridge, MA", "United States", "US", "North America", 42.3736, -71.1097, "University", "https://www.mit.edu", ["fhe", "dp", "zkp"]),
    ("harvard", "Harvard University", "Harvard", "Cambridge, MA", "United States", "US", "North America", 42.3900, -71.1300, "University", "https://www.harvard.edu", ["dp", "ppml", "mpc"]),
    ("stanford", "Stanford University", "Stanford", "Palo Alto", "United States", "US", "North America", 37.4419, -122.1430, "University", "https://www.stanford.edu", ["zkp", "mpc", "pir"]),
    ("berkeley", "University of California, Berkeley", "UC Berkeley", "Berkeley", "United States", "US", "North America", 37.8715, -122.2730, "University", "https://www.berkeley.edu", ["dp", "ppml", "tee"]),
    ("cmu", "Carnegie Mellon University", "Carnegie Mellon", "Pittsburgh", "United States", "US", "North America", 40.4406, -79.9959, "University", "https://www.cmu.edu", ["mpc", "psi", "tee"]),
    ("cornell", "Cornell University", "Cornell", "Ithaca", "United States", "US", "North America", 42.4440, -76.5019, "University", "https://www.cornell.edu", ["pir", "mpc", "zkp"]),
    ("microsoft", "Microsoft Research", "Microsoft Research", "Redmond", "United States", "US", "North America", 47.6740, -122.1215, "Industry", "https://www.microsoft.com/research", ["fhe", "mpc", "dp"]),
    ("waterloo", "University of Waterloo", "Waterloo", "Waterloo", "Canada", "CA", "North America", 43.4643, -80.5204, "University", "https://uwaterloo.ca", ["pir", "mpc", "psi"]),
    ("toronto", "University of Toronto", "Toronto", "Toronto", "Canada", "CA", "North America", 43.6532, -79.3832, "University", "https://www.utoronto.ca", ["ppml", "dp", "tee"]),
    ("tsinghua", "Tsinghua University", "Tsinghua", "Beijing", "China", "CN", "Asia Pacific", 39.9042, 116.4074, "University", "https://www.tsinghua.edu.cn", ["mpc", "psi", "ppml"]),
    ("sjtu", "Shanghai Jiao Tong University", "Shanghai Jiao Tong", "Shanghai", "China", "CN", "Asia Pacific", 31.2304, 121.4737, "University", "https://www.sjtu.edu.cn", ["fhe", "ppml", "dp"]),
    ("jnu", "Jinan University", "Jinan University", "Guangzhou", "China", "CN", "Asia Pacific", 23.1291, 113.2644, "University", "https://www.jnu.edu.cn", ["psi", "mpc", "zkp"]),
    ("hkust", "Hong Kong University of Science and Technology", "HKUST", "Hong Kong", "Hong Kong", "HK", "Asia Pacific", 22.3193, 114.1694, "University", "https://hkust.edu.hk", ["ppml", "dp", "mpc"]),
    ("tokyo", "The University of Tokyo", "University of Tokyo", "Tokyo", "Japan", "JP", "Asia Pacific", 35.6762, 139.6503, "University", "https://www.u-tokyo.ac.jp", ["fhe", "mpc", "pir"]),
    ("kaist", "KAIST", "KAIST", "Daejeon", "South Korea", "KR", "Asia Pacific", 36.3504, 127.3845, "University", "https://www.kaist.ac.kr", ["tee", "ppml", "psi"]),
    ("iisc", "Indian Institute of Science", "IISc", "Bengaluru", "India", "IN", "Asia Pacific", 12.9716, 77.5946, "University", "https://iisc.ac.in", ["mpc", "zkp", "pir"]),
    ("unsw", "UNSW Sydney", "UNSW", "Sydney", "Australia", "AU", "Asia Pacific", -33.8688, 151.2093, "University", "https://www.unsw.edu.au", ["ppml", "dp", "psi"]),
    ("melbourne", "University of Melbourne", "Melbourne", "Melbourne", "Australia", "AU", "Asia Pacific", -37.8136, 144.9631, "University", "https://www.unimelb.edu.au", ["dp", "ppml", "tee"]),
    ("technion", "Technion – Israel Institute of Technology", "Technion", "Haifa", "Israel", "IL", "Middle East", 32.7940, 34.9896, "University", "https://www.technion.ac.il", ["mpc", "zkp", "psi"]),
    ("usp", "University of São Paulo", "São Paulo", "São Paulo", "Brazil", "BR", "Latin America", -23.5505, -46.6333, "University", "https://www.usp.br", ["mpc", "ppml", "fhe"]),
    ("uct", "University of Cape Town", "Cape Town", "Cape Town", "South Africa", "ZA", "Africa", -33.9249, 18.4241, "University", "https://www.uct.ac.za", ["dp", "ppml", "psi"]),
]

GIVEN = ["Maya", "Theo", "Lin", "Amara", "Noah", "Sofia", "Arjun", "Elena", "Kai", "Leila", "Felix", "Mei", "Oscar", "Zara", "Leo", "Nina", "Ari", "Iris", "Luca", "Sara", "Sam", "Eva", "Ravi", "Ada"]
FAMILY = ["Chen", "Morgan", "Patel", "Kim", "Weber", "Silva", "Rossi", "Tan", "Bennett", "Okafor", "Dubois", "Park", "Andersson", "Singh", "Martin", "Sato", "Costa", "Hassan", "Wong", "Meyer", "Reed", "Lin", "Shah", "Nguyen"]
TITLES = {
    "mpc": ["Secure multiparty analytics for distributed datasets", "Communication-efficient private aggregation", "Maliciously secure computation with reusable preprocessing"],
    "fhe": ["Practical encrypted computation for data analytics", "Efficient bootstrapping for private inference", "Homomorphic evaluation of structured queries"],
    "psi": ["Private set intersection across unbalanced databases", "Secure set operations with hidden membership", "Fast private matching for collaborative analytics"],
    "dp": ["Differentially private statistics for evolving datasets", "Adaptive privacy accounting for data analysis", "Private learning with structured noise"],
    "zkp": ["Compact zero-knowledge proofs for private computation", "Verifiable analytics over confidential records", "Efficient proof systems for encrypted workflows"],
    "ppml": ["Privacy-preserving training across institutions", "Secure inference for collaborative machine learning", "Private gradient boosting with efficient histograms"],
    "tee": ["Confidential data processing in trusted environments", "Auditable execution for sensitive analytics", "Secure enclaves for collaborative computation"],
    "pir": ["Scalable private retrieval from distributed databases", "Communication-efficient oblivious queries", "Private search with compact client state"],
}

def generate() -> dict:
    institutions, scholars, papers = [], [], []
    for index, row in enumerate(INSTITUTIONS):
        ident, name, short, city, country, cc, region, lat, lng, kind, website, themes = row
        inst_id = f"inst-{ident}"
        institutions.append(dict(id=inst_id, name=name, shortName=short, city=city,
            country=country, countryCode=cc, region=region, lat=lat, lng=lng, type=kind,
            website=website, description="Illustrative institution location. All associated researcher profiles, publications, and research counts in this demo are synthetic.",
            ror=None, locationPrecision="city", scholarCount=0, paperCount=0, topicCounts={}))
        for local in range(4 + index % 5):
            num = len(scholars)
            name = f"{GIVEN[num % len(GIVEN)]} {FAMILY[(num // len(GIVEN) + num * 7) % len(FAMILY)]}"
            topics = RNG.sample(themes, 2)
            if local == 0:
                topics = list(themes)
            scholars.append(dict(id=f"demo-scholar-{num+1:03}", name=name,
                primaryInstitutionId=inst_id, institutionIds=[inst_id], topics=topics, paperIds=[],
                bio="Fictional researcher profile for exploring the atlas. This is not a verified person or institutional affiliation.",
                orcid=None, openalex=None, isDemo=True))
    # Exercise multi-affiliation and distinct counting, including one cross-border affiliation.
    for index, secondary in [(0,"inst-eth"),(9,"inst-sutd"),(24,"inst-epfl"),(63,"inst-kuleuven"),(100,"inst-berkeley"),(150,"inst-nus")]:
        if secondary not in scholars[index]["institutionIds"]:
            scholars[index]["institutionIds"].append(secondary)
    # Every scholar appears in at least one illustrative publication.
    for num in range(324):
        lead = scholars[num % len(scholars)]
        topic = lead["topics"][num % len(lead["topics"]) ]
        candidates = [s for s in scholars if topic in s["topics"] and s["id"] != lead["id"]]
        local = [s for s in candidates if s["primaryInstitutionId"] == lead["primaryInstitutionId"]]
        other = [s for s in candidates if s["primaryInstitutionId"] != lead["primaryInstitutionId"]]
        authors = [lead]
        if local:
            authors.append(RNG.choice(local))
        if num % 3 != 0 and other:
            authors.append(RNG.choice(other))
        topics = [topic]
        if num % 4 == 0:
            topics = sorted(set(topics + [lead["topics"][-1]]))
        paper = dict(id=f"demo-paper-{num+1:03}", title=f"{TITLES[topic][num % 3]} — study {num+1:03}",
            year=2022 + num % 5, venue="Illustrative publication", topics=topics,
            scholarIds=[s["id"] for s in authors],
            institutionIds=sorted({i for s in authors for i in s["institutionIds"]}),
            url=None, isDemo=True)
        papers.append(paper)
        for author in authors:
            author["paperIds"].append(paper["id"])
    for inst in institutions:
        matched = [s for s in scholars if inst["id"] in s["institutionIds"]]
        inst["scholarCount"] = len(matched)
        inst["paperCount"] = sum(inst["id"] in p["institutionIds"] for p in papers)
        inst["topicCounts"] = dict(Counter(t for s in matched for t in s["topics"]))
    pairs: dict[tuple, dict] = {}
    for paper in papers:
        for i, left in enumerate(paper["institutionIds"]):
            for right in paper["institutionIds"][i+1:]:
                pair = pairs.setdefault((left, right), dict(source=left, target=right, paperCount=0, topics=set()))
                pair["paperCount"] += 1
                pair["topics"].update(paper["topics"])
    collaborations = [{**pair, "topics": sorted(pair["topics"])} for pair in pairs.values()]
    collaborations.sort(key=lambda x: (-x["paperCount"], x["source"], x["target"]))
    return dict(meta=dict(mode="demo", version="demo-2026-12-03-v1", updatedAt="2026-12-03T00:00:00Z",
        disclaimer="Demo dataset: all scholars, publications, counts, topic assignments, and collaborations are synthetic. Institution names provide illustrative geography; coordinates are approximate city locations. This is not a verified worldwide directory."),
        topics=[dict(id=t[0], label=t[1], name=t[2], color=t[3], description=t[4]) for t in TOPICS],
        institutions=institutions, scholars=scholars, papers=papers, collaborations=collaborations)

if __name__ == "__main__":
    atlas = generate()
    for relative in ["data/demo.json", "public/data/atlas.json"]:
        path = ROOT / relative
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(atlas, ensure_ascii=False, separators=(",", ":")) + "\n")
    print(json.dumps({k: len(atlas[k]) for k in ["institutions", "scholars", "papers", "collaborations"]}))
