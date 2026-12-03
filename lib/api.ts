import { filterParams } from "./domain";
import type {
  Collaboration,
  Filters,
  Institution,
  InstitutionDetail,
  Summary,
  Topic,
} from "./types";
export const API_MODE = process.env.NEXT_PUBLIC_DATA_MODE === "api";
export const API_BASE = (
  process.env.NEXT_PUBLIC_API_BASE_URL || "/api"
).replace(/\/$/, "");
export const TILE_BASE = (
  process.env.NEXT_PUBLIC_TILE_BASE_URL || "/tiles"
).replace(/\/$/, "");
export const PMTILES_URL = process.env.NEXT_PUBLIC_PMTILES_URL || "";
export async function fetchJSON<T>(
  url: string,
  signal?: AbortSignal,
): Promise<T> {
  const res = await fetch(url, {
    signal,
    headers: { Accept: "application/json" },
  });
  if (!res.ok)
    throw new Error(
      `Request failed (${res.status}). Please check the data service.`,
    );
  return res.json() as Promise<T>;
}
export const api = {
  health: (signal?: AbortSignal) =>
    fetchJSON<{
      status: string;
      data_mode: "demo" | "live" | "mixed" | "empty" | "unknown";
    }>(`${API_BASE}/health`, signal),
  facets: (signal?: AbortSignal) =>
    fetchJSON<{ countries: { code: string; name: string }[]; types: string[] }>(
      `${API_BASE}/facets`,
      signal,
    ),
  topics: (signal?: AbortSignal) =>
    fetchJSON<{ topics: Topic[] }>(`${API_BASE}/topics`, signal),
  institutions: (filters: Filters, offset = 0, signal?: AbortSignal) =>
    fetchJSON<{ items: Institution[]; total: number }>(
      `${API_BASE}/institutions?${filterParams(filters)}&limit=50&offset=${offset}`,
      signal,
    ),
  summary: (filters: Filters, signal?: AbortSignal) =>
    fetchJSON<Summary>(`${API_BASE}/summary?${filterParams(filters)}`, signal),
  detail: (id: string, filters: Filters, signal?: AbortSignal) =>
    fetchJSON<InstitutionDetail>(
      `${API_BASE}/institutions/${encodeURIComponent(id)}?${filterParams(filters)}`,
      signal,
    ),
  collaborations: (
    filters: Filters,
    institutionId?: string,
    signal?: AbortSignal,
  ) =>
    fetchJSON<{ items: Collaboration[] }>(
      `${API_BASE}/collaborations?${filterParams(filters)}&limit=100${institutionId ? `&institution_id=${encodeURIComponent(institutionId)}` : ""}`,
      signal,
    ),
};
