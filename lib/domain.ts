import type {
  AtlasData,
  AtlasView,
  Filters,
  Institution,
  InstitutionDetail,
  Scholar,
  Paper,
  Collaboration,
} from "./types";

export const emptyFilters: Filters = {
  topics: [],
  q: "",
  country: "",
  type: "",
};
export const matchesTopics = (topics: string[], selected: string[]) =>
  !selected.length || selected.some((t) => topics.includes(t));
export const validCoordinate = (lng: number, lat: number) =>
  Number.isFinite(lng) &&
  Number.isFinite(lat) &&
  lng >= -180 &&
  lng <= 180 &&
  lat >= -85.051129 &&
  lat <= 85.051129;

export function filterAtlas(data: AtlasData, filters: Filters): AtlasView {
  const query = filters.q.trim().toLocaleLowerCase();
  const scholars = data.scholars.filter((s) =>
    matchesTopics(s.topics, filters.topics),
  );
  const allowed = data.institutions.filter(
    (i) =>
      (!filters.country || i.countryCode === filters.country) &&
      (!filters.type || i.type === filters.type) &&
      (!query ||
        [i.name, i.shortName, i.city, i.country]
          .join(" ")
          .toLocaleLowerCase()
          .includes(query)),
  );
  const matchingPaperIds = new Set<string>();
  const institutions = allowed
    .map((i) => {
      const members = scholars.filter((s) => s.institutionIds.includes(i.id));
      const memberIds = new Set(members.map((s) => s.id));
      const papers = data.papers.filter(
        (p) =>
          p.institutionIds.includes(i.id) &&
          matchesTopics(p.topics, filters.topics) &&
          p.scholarIds.some((s) => memberIds.has(s)),
      );
      papers.forEach((p) => matchingPaperIds.add(p.id));
      const topicCounts: Record<string, number> = {};
      for (const member of members)
        for (const topic of member.topics)
          topicCounts[topic] = (topicCounts[topic] || 0) + 1;
      return {
        ...i,
        scholarCount: members.length,
        paperCount: papers.length,
        topicCounts,
      };
    })
    .filter((i) => i.scholarCount > 0)
    .sort(
      (a, b) => b.scholarCount - a.scholarCount || a.name.localeCompare(b.name),
    );
  const ids = new Set(institutions.map((i) => i.id));
  const matchingScholars = scholars.filter((s) =>
    s.institutionIds.some((id) => ids.has(id)),
  );
  const scholarIds = new Set(matchingScholars.map((s) => s.id));
  const papers = data.papers.filter((p) => matchingPaperIds.has(p.id));
  const collaborations = deriveCollaborations(
    data.papers,
    filters.topics,
  ).filter((c) => ids.has(c.source) && ids.has(c.target));
  return {
    institutions,
    scholars: matchingScholars,
    papers,
    collaborations,
    summary: {
      scholars: new Set(matchingScholars.map((s) => s.id)).size,
      institutions: institutions.length,
      papers: new Set(papers.map((p) => p.id)).size,
      countries: new Set(institutions.map((i) => i.countryCode)).size,
    },
  };
}

export function detailFor(
  data: AtlasData,
  institution: Institution,
  topics: string[],
): InstitutionDetail {
  const scholars = data.scholars.filter(
    (s) =>
      s.institutionIds.includes(institution.id) &&
      matchesTopics(s.topics, topics),
  );
  const scholarIds = new Set(scholars.map((s) => s.id));
  return {
    institution,
    scholars,
    papers: data.papers
      .filter(
        (p) =>
          p.institutionIds.includes(institution.id) &&
          matchesTopics(p.topics, topics) &&
          p.scholarIds.some((id) => scholarIds.has(id)),
      )
      .sort((a, b) => b.year - a.year || a.title.localeCompare(b.title)),
    collaborations: deriveCollaborations(data.papers, topics, institution.id),
  };
}

export function scholarIdsByInstitution(
  scholars: Scholar[],
): Map<string, Set<string>> {
  const result = new Map<string, Set<string>>();
  for (const s of scholars)
    for (const id of s.institutionIds) {
      if (!result.has(id)) result.set(id, new Set());
      result.get(id)!.add(s.id);
    }
  return result;
}

/** Prevent formula execution when public metadata is opened in Excel. */
export function csvCell(value: string | number): string {
  let text = String(value);
  if (typeof value === "string" && /^[\s]*[=+\-@\t\r]/.test(text))
    text = `'${text}`;
  return `"${text.replaceAll('"', '""')}"`;
}
export function institutionsCsv(
  institutions: Institution[],
  isDemo: boolean,
): string {
  const rows: (string | number)[][] = [
    [
      "institution_id",
      "institution",
      "city",
      "country",
      "scholars",
      "papers",
      "longitude",
      "latitude",
      "location_precision",
      "data_mode",
    ],
  ];
  for (const i of institutions)
    rows.push([
      i.id,
      i.name,
      i.city,
      i.country,
      i.scholarCount,
      i.paperCount,
      i.lng,
      i.lat,
      i.locationPrecision,
      isDemo ? "synthetic_demo" : "live",
    ]);
  return "\uFEFF" + rows.map((row) => row.map(csvCell).join(",")).join("\r\n");
}
export function filterParams(filters: Filters): URLSearchParams {
  const p = new URLSearchParams();
  if (filters.topics.length)
    p.set("topics", [...filters.topics].sort().join(","));
  if (filters.q.trim()) p.set("q", filters.q.trim());
  if (filters.country) p.set("country", filters.country);
  if (filters.type) p.set("type", filters.type);
  return p;
}

export function deriveCollaborations(
  papers: Paper[],
  topics: string[] = [],
  institutionId?: string,
): Collaboration[] {
  const seen = new Set<string>();
  const edges = new Map<
    string,
    { source: string; target: string; papers: Set<string>; topics: Set<string> }
  >();
  for (const paper of papers) {
    if (seen.has(paper.id) || !matchesTopics(paper.topics, topics)) continue;
    seen.add(paper.id);
    const institutions = [...new Set(paper.institutionIds)].sort();
    for (let a = 0; a < institutions.length; a++)
      for (let b = a + 1; b < institutions.length; b++) {
        const source = institutions[a],
          target = institutions[b];
        if (
          institutionId &&
          source !== institutionId &&
          target !== institutionId
        )
          continue;
        const key = JSON.stringify([source, target]);
        if (!edges.has(key))
          edges.set(key, {
            source,
            target,
            papers: new Set(),
            topics: new Set(),
          });
        const edge = edges.get(key)!;
        edge.papers.add(paper.id);
        paper.topics.forEach((t) => edge.topics.add(t));
      }
  }
  return [...edges.values()]
    .map((e) => ({
      source: e.source,
      target: e.target,
      paperCount: e.papers.size,
      topics: [...e.topics].sort(),
    }))
    .sort(
      (a, b) =>
        b.paperCount - a.paperCount ||
        a.source.localeCompare(b.source) ||
        a.target.localeCompare(b.target),
    );
}

/** Endpoint coordinates keep arcs independent from the paginated institution directory. */
export function resolveCollaboration(
  edge: Collaboration,
  index: Map<string, Institution>,
): { source: [number, number]; target: [number, number] } | null {
  const a = index.get(edge.source),
    b = index.get(edge.target);
  const source =
    edge.sourcePosition ||
    (a ? ([a.lng, a.lat] as [number, number]) : undefined);
  const target =
    edge.targetPosition ||
    (b ? ([b.lng, b.lat] as [number, number]) : undefined);
  return source &&
    target &&
    validCoordinate(...source) &&
    validCoordinate(...target)
    ? { source, target }
    : null;
}
