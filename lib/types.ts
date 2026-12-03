export type Topic = {
  id: string;
  label: string;
  name: string;
  color: string;
  description: string;
};
export type Institution = {
  id: string;
  name: string;
  shortName: string;
  city: string;
  country: string;
  countryCode: string;
  region: string;
  lat: number;
  lng: number;
  type: string;
  website: string;
  description: string;
  ror: string | null;
  locationPrecision: string;
  scholarCount: number;
  paperCount: number;
  topicCounts: Record<string, number>;
};
export type Scholar = {
  id: string;
  name: string;
  primaryInstitutionId: string;
  institutionIds: string[];
  topics: string[];
  paperIds: string[];
  bio: string;
  orcid: string | null;
  openalex: string | null;
  isDemo: boolean;
};
export type Paper = {
  id: string;
  title: string;
  year: number;
  venue: string;
  topics: string[];
  scholarIds: string[];
  institutionIds: string[];
  url: string | null;
  isDemo: boolean;
};
export type Collaboration = {
  source: string;
  target: string;
  paperCount: number;
  topics: string[];
  sourceName?: string;
  targetName?: string;
  sourcePosition?: [number, number];
  targetPosition?: [number, number];
};
export type AtlasData = {
  meta: {
    mode: string;
    version: string;
    updatedAt: string;
    disclaimer: string;
  };
  topics: Topic[];
  institutions: Institution[];
  scholars: Scholar[];
  papers: Paper[];
  collaborations: Collaboration[];
};
export type Filters = {
  topics: string[];
  q: string;
  country: string;
  type: string;
};
export type Summary = {
  scholars: number;
  institutions: number;
  papers: number;
  countries: number;
};
export type InstitutionDetail = {
  institution: Institution;
  scholars: Scholar[];
  papers: Paper[];
  collaborations: Collaboration[];
};
export type AtlasView = {
  institutions: Institution[];
  scholars: Scholar[];
  papers: Paper[];
  collaborations: Collaboration[];
  summary: Summary;
};
export type MapStyle = "institutions" | "density";
