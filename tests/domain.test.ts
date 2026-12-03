import test from "node:test";
import assert from "node:assert/strict";
import {
  csvCell,
  filterAtlas,
  emptyFilters,
  validCoordinate,
  filterParams,
  deriveCollaborations,
  resolveCollaboration,
} from "../lib/domain";
import type { AtlasData } from "../lib/types";
const inst = (id: string, name: string, countryCode = "SG") => ({
  id,
  name,
  shortName: name,
  city: "Singapore",
  country: "Singapore",
  countryCode,
  region: "Asia",
  lat: 1.3,
  lng: 103.8,
  type: "University",
  website: "",
  description: "",
  ror: null,
  locationPrecision: "city",
  scholarCount: 1,
  paperCount: 1,
  topicCounts: {},
});
const data: AtlasData = {
  meta: { mode: "demo", version: "1", updatedAt: "", disclaimer: "" },
  topics: [],
  institutions: [inst("a", "Alpha"), inst("b", "Beta")],
  scholars: [
    {
      id: "s",
      name: "Demo",
      institutionIds: ["a", "b"],
      primaryInstitutionId: "a",
      topics: ["mpc", "psi"],
      paperIds: ["p"],
      bio: "",
      orcid: null,
      openalex: null,
      isDemo: true,
    },
  ],
  papers: [
    {
      id: "p",
      title: "Demo",
      year: 2025,
      venue: "Example",
      topics: ["mpc"],
      scholarIds: ["s"],
      institutionIds: ["a", "b"],
      url: null,
      isDemo: true,
    },
  ],
  collaborations: [
    { source: "a", target: "b", paperCount: 1, topics: ["mpc"] },
  ],
};
test("OR topic selection deduplicates scholars and papers across topics and affiliations", () => {
  const v = filterAtlas(data, { ...emptyFilters, topics: ["mpc", "psi"] });
  assert.deepEqual(v.summary, {
    scholars: 1,
    institutions: 2,
    papers: 1,
    countries: 1,
  });
  assert.equal(
    v.institutions.reduce((n, i) => n + i.scholarCount, 0),
    2,
  );
});
test("query and country filters apply to list, summary and collaboration endpoints", () => {
  const v = filterAtlas(data, { ...emptyFilters, q: "alpha" });
  assert.equal(v.institutions.length, 1);
  assert.equal(v.summary.scholars, 1);
  assert.equal(v.collaborations.length, 0);
  assert.equal(
    filterAtlas(data, { ...emptyFilters, country: "US" }).summary.institutions,
    0,
  );
});
test("unsupported topic leaves a proper empty state", () =>
  assert.equal(
    filterAtlas(data, { ...emptyFilters, topics: ["dp"] }).summary.scholars,
    0,
  ));
test("CSV escapes quotes and defuses spreadsheet formulas", () => {
  assert.equal(csvCell('a,"b"'), '"a,""b"""');
  assert.equal(csvCell("=SUM(A1)"), '"\'=SUM(A1)"');
});
test("Web Mercator coordinates reject invalid and polar points", () => {
  assert.equal(validCoordinate(103.8, 1.3), true);
  assert.equal(validCoordinate(181, 0), false);
  assert.equal(validCoordinate(0, 90), false);
  assert.equal(validCoordinate(NaN, 0), false);
});
test("filters use deterministic topic ordering in cache keys", () =>
  assert.equal(
    filterParams({ ...emptyFilters, topics: ["psi", "mpc"] }).get("topics"),
    "mpc,psi",
  ));

test("topic-filtered collaboration counts derive from papers, never all-topic totals", () => {
  const papers = [
    ...data.papers,
    { ...data.papers[0], id: "p2", topics: ["dp"] },
  ];
  assert.equal(deriveCollaborations(papers).at(0)?.paperCount, 2);
  assert.equal(deriveCollaborations(papers, ["mpc"]).at(0)?.paperCount, 1);
  assert.equal(
    deriveCollaborations([...papers, papers[0]], ["mpc"]).at(0)?.paperCount,
    1,
  );
});
test("negative numeric coordinates remain numeric CSV values", () =>
  assert.equal(csvCell(-73.9), '"-73.9"'));

test("global publication union requires a matching author at a represented institution", () => {
  const d: AtlasData = {
    ...data,
    institutions: [inst("a", "Alpha"), inst("b", "Beta")],
    scholars: [
      { ...data.scholars[0], institutionIds: ["a"], primaryInstitutionId: "a" },
      {
        ...data.scholars[0],
        id: "t",
        institutionIds: ["b"],
        primaryInstitutionId: "b",
      },
    ],
    papers: [{ ...data.papers[0], institutionIds: ["a"], scholarIds: ["t"] }],
  };
  assert.equal(filterAtlas(d, emptyFilters).summary.papers, 0);
});

test("API collaboration coordinates resolve partners outside the current directory page", () => {
  const edge = {
    ...data.collaborations[0],
    sourcePosition: [103.8, 1.3] as [number, number],
    targetPosition: [-71.1, 42.3] as [number, number],
  };
  assert.deepEqual(resolveCollaboration(edge, new Map()), {
    source: [103.8, 1.3],
    target: [-71.1, 42.3],
  });
  assert.equal(
    resolveCollaboration({ ...edge, targetPosition: [200, 95] }, new Map()),
    null,
  );
  assert.equal(resolveCollaboration(data.collaborations[0], new Map()), null);
});
