# Data model and counting rules

## Canonical JSON

`data/demo.json` and `public/data/atlas.json` share one canonical schema: metadata, topic definitions, institutions, scholars, papers, and institution-level collaboration links. `scripts/generate_demo.py` creates both deterministically. It also creates multi-affiliation cases to expose duplicate-counting errors.

Scholars have stable IDs, multiple institution IDs, a primary institution ID, research-topic IDs, publication IDs, external identifier slots, and an explicit `isDemo` flag. Institutions retain country codes, type, approximate coordinates, a ROR identifier slot, and location precision. Sample external identifiers are null, not invented identifiers.

## Normalized storage

`institutions`, `scholars`, and `papers` are independent entities. `authorships` joins people to publications. `affiliations` joins people to institutions and retains start/end years, source, observation timestamp, and confidence. `paper_institutions` preserves publication-level institutional relationships. `scholar_topics` and `paper_topics` support multiple research directions independently.

Use the source's author identifier as the starting identity key. ORCID provides an additional linking signal when actually present. A DBLP record without a matching identifier does not prove that a same-name OpenAlex author is the same person. Source ingestion should retain unmatched records for review, rather than manufacture location or identity matches.

## Research-topic selection

Selecting MPC and PSI means an **OR** query: include a scholar whose topic set contains either topic. Count each stable scholar ID once within the queried unit. Someone in both topics contributes one, not two.

Institution totals count matching scholars affiliated with that institution. A jointly affiliated scholar can appear at both institutions, but contributes once to the global total and once to any H3 cell containing both institutions. Consequently, summing institution or cell totals need not equal the global unique-person total. Compute the global summary from distinct identities.

Publication counts require a matching institution, a matching scholar author, and the selected publication topic when a topic filter is active. Collaboration weights count distinct matching publications, not coauthor pair combinations. An institution's unfiltered collaboration count cannot be reused as the weight of a filtered edge.

Institution search uses name, short name, city, and country. Scholar-profile search and institution search have separate semantics; the MVP map filters operate on institutions. PostgreSQL's dedicated `/api/search` endpoint demonstrates full-text search.

## H3 and geographic detail

The database stores H3 membership and cell-centroid coordinates calculated in Python. PostgreSQL does not require an H3 extension. Low-zoom MVT features represent H3 clusters; high-zoom features represent institutions. Precomputed all-topic and individual-topic aggregates serve common requests. Multi-topic combinations are computed from matching distinct scholar IDs.

The PMTiles file is an immutable snapshot of one filter selection. It cannot answer arbitrary new filters by summing per-topic counts. Live filters must use Martin or a newly generated, correctly filtered archive. Update snapshots and metadata together.

Location precision is explicit. The bundled coordinates are city-level demonstration positions. Institution selection does not reveal a scholar's personal or real-time location.

## Embeddings

`paper_embeddings` stores 1024-dimensional BGE-M3 vectors. `paper_embeddings_specter2` stores 768-dimensional SPECTER2 vectors separately. Never mix vectors from different models or dimensions in one similarity index. The demo provides no fabricated vectors; similarity queries require embeddings to have been produced and stored.

A keyword baseline is useful for bootstrapping, but is not an evaluated semantic classifier. Review a labeled validation set for MPC, PSI, FHE, DP, ZKP, TEE, PIR, and PPML before reporting coverage or accuracy. Not every federated learning or security paper is automatically privacy-computing research.

## Data status

API backing-store mode and dataset status are different. `postgres` means a PostgreSQL connection is used. `demo` means the content is synthetic. Importing demo JSON into PostgreSQL does not turn it into a live directory. Mixed datasets must remain labeled mixed. Replacing demo content with a real corpus should use a separately prepared database, reviewed source data, and a fresh versioned snapshot.
