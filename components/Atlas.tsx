"use client";
import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import {
  ArrowUpRight,
  BookOpen,
  Building2,
  Check,
  ChevronDown,
  ChevronRight,
  CircleHelp,
  Download,
  ExternalLink,
  Filter,
  Globe2,
  GraduationCap,
  Hexagon,
  Info,
  Layers3,
  LoaderCircle,
  MapPin,
  Network,
  RotateCcw,
  Search,
  SlidersHorizontal,
  Sparkles,
  Users,
  X,
} from "lucide-react";
import ResearchMap from "./ResearchMap";
import { API_BASE, API_MODE, api, fetchJSON } from "../lib/api";
import {
  detailFor,
  emptyFilters,
  filterAtlas,
  filterParams,
  institutionsCsv,
} from "../lib/domain";
import type {
  AtlasData,
  Collaboration,
  Filters,
  Institution,
  InstitutionDetail,
  MapStyle,
  Summary,
  Topic,
} from "../lib/types";
const ZERO: Summary = { scholars: 0, institutions: 0, papers: 0, countries: 0 };
const count = (n: number) => n.toLocaleString("en-US");
const safeHref = (url: string | null | undefined): string | undefined => {
  if (!url) return undefined;
  try {
    const u = new URL(url);
    return ["https:", "http:"].includes(u.protocol) ? u.href : undefined;
  } catch {
    return undefined;
  }
};

export default function Atlas() {
  const [data, setData] = useState<AtlasData | null>(null);
  const [datasetMode, setDatasetMode] = useState("unknown");
  const isSynthetic = !API_MODE || datasetMode === "demo";
  const badgeLabel = isSynthetic
    ? "Demo dataset"
    : datasetMode === "mixed"
      ? "Mixed dataset"
      : datasetMode === "live"
        ? "Research dataset"
        : "Unverified dataset";
  const [topics, setTopics] = useState<Topic[]>([]);
  const [facets, setFacets] = useState<{
    countries: { code: string; name: string }[];
    types: string[];
  }>({ countries: [], types: [] });
  const [filters, setFilters] = useState<Filters>(emptyFilters);
  const [search, setSearch] = useState("");
  const [institutions, setInstitutions] = useState<Institution[]>([]);
  const [institutionCache, setInstitutionCache] = useState<Institution[]>([]);
  const [total, setTotal] = useState(0);
  const [summary, setSummary] = useState<Summary>(ZERO);
  const [collaborations, setCollaborations] = useState<Collaboration[]>([]);
  const [loading, setLoading] = useState(true);
  const [loadingMore, setLoadingMore] = useState(false);
  const [error, setError] = useState("");
  const [retry, setRetry] = useState(0);
  const [selectedId, setSelectedId] = useState<string | null>(null);
  const [detail, setDetail] = useState<InstitutionDetail | null>(null);
  const [detailError, setDetailError] = useState("");
  const [detailLoading, setDetailLoading] = useState(false);
  const [detailTab, setDetailTab] = useState<
    "scholars" | "papers" | "connections"
  >("scholars");
  const [focus, setFocus] = useState<Institution | null>(null);
  const [mapStyle, setMapStyle] = useState<MapStyle>("institutions");
  const [showConnections, setShowConnections] = useState(false);
  const [about, setAbout] = useState(false);
  const [filtersExpanded, setFiltersExpanded] = useState(false);
  const [mobileExplorer, setMobileExplorer] = useState(false);
  const [resetToken, setResetToken] = useState(0);
  const [exporting, setExporting] = useState(false);
  const [toast, setToast] = useState("");
  const flyRequested = useRef(false);
  const topicMap = useMemo(
    () => new Map(topics.map((t) => [t.id, t])),
    [topics],
  );
  const filtered = useMemo(
    () => (data ? filterAtlas(data, filters) : null),
    [data, filters],
  );
  const activeCount =
    filters.topics.length +
    Number(Boolean(filters.country)) +
    Number(Boolean(filters.type)) +
    Number(Boolean(filters.q));
  const displayColor =
    filters.topics.length === 1
      ? topicMap.get(filters.topics[0])?.color || "#77e7c6"
      : "#77e7c6";

  useEffect(() => {
    const t = setTimeout(() => setFilters((f) => ({ ...f, q: search })), 220);
    return () => clearTimeout(t);
  }, [search]);
  useEffect(() => {
    if (API_MODE) return;
    const controller = new AbortController();
    setLoading(true);
    setError("");
    fetchJSON<AtlasData>("/data/atlas.json", controller.signal)
      .then((d) => {
        setData(d);
        setTopics(d.topics);
        setInstitutionCache(d.institutions);
        setLoading(false);
      })
      .catch((e) => {
        if (e.name !== "AbortError") {
          setError("The atlas dataset could not be loaded. Please try again.");
          setLoading(false);
        }
      });
    return () => controller.abort();
  }, [retry]);
  useEffect(() => {
    if (filtered) {
      setInstitutions(filtered.institutions);
      setTotal(filtered.institutions.length);
      setSummary(filtered.summary);
      setCollaborations(filtered.collaborations);
    }
  }, [filtered]);
  useEffect(() => {
    if (!API_MODE) return;
    const c = new AbortController();
    setLoading(true);
    setError("");
    Promise.all([
      api.topics(c.signal),
      api.institutions(filters, 0, c.signal),
      api.summary(filters, c.signal),
      api.collaborations(filters, undefined, c.signal),
      api.health(c.signal),
      api.facets(c.signal),
    ])
      .then(([t, i, s, n, h, f]) => {
        setFacets(f);
        setDatasetMode(h.data_mode);
        setTopics(t.topics);
        setInstitutions(i.items);
        setTotal(i.total);
        setSummary(s);
        setCollaborations(n.items);
        setLoading(false);
        setInstitutionCache((previous) =>
          Array.from(
            new Map([...previous, ...i.items].map((x) => [x.id, x])).values(),
          ),
        );
      })
      .catch((e) => {
        if (e.name !== "AbortError") {
          setError(
            "The data service is unavailable. Please check that the API is running, then retry.",
          );
          setLoading(false);
          setInstitutions([]);
          setSummary(ZERO);
          setTotal(0);
          setCollaborations([]);
        }
      });
    return () => c.abort();
  }, [filters, retry]);
  useEffect(() => {
    if (!selectedId) {
      setDetail(null);
      setDetailError("");
      return;
    }
    setDetailError("");
    setDetailTab("scholars");
    if (!API_MODE && data) {
      const institution =
        filtered?.institutions.find((i) => i.id === selectedId) ||
        data.institutions.find((i) => i.id === selectedId);
      if (institution) {
        setDetail(detailFor(data, institution, filters.topics));
        if (flyRequested.current) {
          setFocus(institution);
          flyRequested.current = false;
        }
      }
      return;
    }
    const c = new AbortController();
    setDetailLoading(true);
    setDetail(null);
    api
      .detail(selectedId, filters, c.signal)
      .then((d) => {
        setDetail(d);
        setDetailLoading(false);
        setInstitutionCache((previous) =>
          Array.from(
            new Map(
              [...previous, d.institution].map((x) => [x.id, x]),
            ).values(),
          ),
        );
        if (flyRequested.current) {
          setFocus(d.institution);
          flyRequested.current = false;
        }
      })
      .catch((e) => {
        if (e.name !== "AbortError") {
          setDetailError(
            "This institution could not be loaded. Please close and try again.",
          );
          setDetailLoading(false);
        }
      });
    return () => c.abort();
  }, [selectedId, data, filtered, filters]);
  useEffect(() => {
    if (!toast) return;
    const t = setTimeout(() => setToast(""), 3200);
    return () => clearTimeout(t);
  }, [toast]);
  useEffect(() => {
    const escape = (e: KeyboardEvent) => {
      if (e.key === "Escape") {
        setAbout(false);
        setSelectedId(null);
        setMobileExplorer(false);
      }
    };
    window.addEventListener("keydown", escape);
    return () => window.removeEventListener("keydown", escape);
  }, []);
  const countries = useMemo(
    () =>
      data
        ? Array.from(
            new Map(
              data.institutions.map((i) => [i.countryCode, i.country]),
            ).entries(),
          ).sort((a, b) => a[1].localeCompare(b[1]))
        : facets.countries
            .map((c) => [c.code, c.name])
            .sort((a, b) => a[1].localeCompare(b[1])),
    [data, facets],
  );
  const institutionTypes = useMemo(
    () =>
      data
        ? [...new Set(data.institutions.map((i) => i.type))].sort()
        : facets.types,
    [data, facets],
  );
  const toggleTopic = (id: string) => {
    setFilters((f) => ({
      ...f,
      topics: f.topics.includes(id)
        ? f.topics.filter((t) => t !== id)
        : [...f.topics, id],
    }));
    setSelectedId(null);
  };
  const selectInstitution = useCallback((id: string, fly = false) => {
    flyRequested.current = fly;
    setSelectedId(id);
    setMobileExplorer(false);
  }, []);
  const reset = () => {
    setSearch("");
    setFilters(emptyFilters);
    setSelectedId(null);
    setResetToken((t) => t + 1);
  };
  const loadMore = async () => {
    setLoadingMore(true);
    try {
      const result = await api.institutions(filters, institutions.length);
      setInstitutions((old) => [...old, ...result.items]);
      setInstitutionCache((old) =>
        Array.from(
          new Map([...old, ...result.items].map((i) => [i.id, i])).values(),
        ),
      );
    } catch {
      setToast("Could not load more institutions. Please try again.");
    } finally {
      setLoadingMore(false);
    }
  };
  const exportData = async () => {
    setExporting(true);
    try {
      let blob: Blob;
      if (API_MODE) {
        const res = await fetch(
          `${API_BASE}/export.csv?${filterParams(filters)}`,
        );
        if (!res.ok) throw Error();
        blob = await res.blob();
      } else
        blob = new Blob([institutionsCsv(institutions, true)], {
          type: "text/csv;charset=utf-8",
        });
      const url = URL.createObjectURL(blob);
      const a = document.createElement("a");
      a.href = url;
      a.download = `privacy-atlas-${API_MODE ? "live" : "demo"}-institutions.csv`;
      a.click();
      setTimeout(() => URL.revokeObjectURL(url), 1000);
      setToast("Your filtered institution data is ready.");
    } catch {
      setToast("The export could not be downloaded. Please try again.");
    } finally {
      setExporting(false);
    }
  };
  const partnerName = (id: string) =>
    institutionCache.find((i) => i.id === id)?.shortName || id;
  return (
    <main className="atlas-app">
      <header className="topbar">
        <button
          className="brand"
          onClick={reset}
          aria-label="PrivacyAtlas home"
        >
          <span className="brand-mark">
            <Globe2 size={26} />
            <i />
          </span>
          <span>
            Privacy<span className="brand-light">Atlas</span>
            <small>A GLOBAL RESEARCH EXPLORER</small>
          </span>
        </button>
        <nav className="top-nav" aria-label="Main navigation">
          <button
            className="nav-active"
            onClick={() => {
              setSelectedId(null);
              setAbout(false);
            }}
          >
            <MapPin size={16} />
            Explore map
          </button>
          <button onClick={() => setAbout(true)}>About the atlas</button>
        </nav>
        <div className="header-actions">
          <button
            className={`data-badge ${!isSynthetic ? "live" : ""}`}
            onClick={() => setAbout(true)}
          >
            <span />
            {badgeLabel}
            <Info size={13} />
          </button>
          <button
            className="export-button"
            onClick={exportData}
            disabled={exporting || loading}
          >
            {exporting ? (
              <LoaderCircle size={16} className="spin" />
            ) : (
              <Download size={16} />
            )}
            <span>Export data</span>
          </button>
        </div>
      </header>
      <div className="workspace">
        <aside
          className={`explorer ${mobileExplorer ? "mobile-open" : ""}`}
          aria-label="Institution explorer"
        >
          <div className="explorer-intro">
            <div className="eyebrow">
              <span />
              THE PRIVACY LANDSCAPE
              <button
                className="mobile-close"
                onClick={() => setMobileExplorer(false)}
                aria-label="Close explorer"
              >
                <X size={18} />
              </button>
            </div>
            <h1>
              Ideas without borders.
              <br />
              <span>Research, connected.</span>
            </h1>
            <p>Discover the people and places advancing privacy computing.</p>
          </div>
          <div className="search-field">
            <Search size={17} />
            <input
              type="search"
              value={search}
              onChange={(e) => {
                setSearch(e.target.value);
                setSelectedId(null);
              }}
              placeholder="Search institutions, cities…"
              aria-label="Search institutions, cities, or countries"
            />
            {search && (
              <button onClick={() => setSearch("")} aria-label="Clear search">
                <X size={15} />
              </button>
            )}
          </div>
          <div className="filter-section">
            <div className="section-heading">
              <span>RESEARCH FOCUS</span>
              {filters.topics.length > 0 ? (
                <button
                  onClick={() => setFilters((f) => ({ ...f, topics: [] }))}
                >
                  Clear
                </button>
              ) : (
                <span className="micro-note">Select any</span>
              )}
            </div>
            <div className="topic-grid">
              {topics.map((t) => (
                <button
                  key={t.id}
                  aria-pressed={filters.topics.includes(t.id)}
                  title={t.description}
                  className={`topic-chip ${filters.topics.includes(t.id) ? "selected" : ""}`}
                  style={{ "--topic-color": t.color } as React.CSSProperties}
                  onClick={() => toggleTopic(t.id)}
                >
                  <span />
                  {t.label}
                  {filters.topics.includes(t.id) && <Check size={12} />}
                </button>
              ))}
            </div>
          </div>
          <button
            className="filter-expand"
            aria-expanded={filtersExpanded}
            onClick={() => setFiltersExpanded((v) => !v)}
          >
            <SlidersHorizontal size={15} />
            <span>Location & institution type</span>
            {(filters.country || filters.type) && <i />}
            <ChevronDown
              size={15}
              className={filtersExpanded ? "rotated" : ""}
            />
          </button>
          {filtersExpanded && (
            <div className="extra-filters">
              <label>
                Country
                <select
                  value={filters.country}
                  onChange={(e) => {
                    setFilters((f) => ({ ...f, country: e.target.value }));
                    setSelectedId(null);
                  }}
                >
                  <option value="">All countries</option>
                  {countries.map(([id, name]) => (
                    <option value={id} key={id}>
                      {name}
                    </option>
                  ))}
                </select>
              </label>
              <label>
                Institution type
                <select
                  value={filters.type}
                  onChange={(e) => {
                    setFilters((f) => ({ ...f, type: e.target.value }));
                    setSelectedId(null);
                  }}
                >
                  <option value="">All institution types</option>
                  {institutionTypes.map((type) => (
                    <option key={type}>{type}</option>
                  ))}
                </select>
              </label>
            </div>
          )}
          <div className="directory-heading">
            <h2>
              Institutions <span>{count(total)}</span>
            </h2>
            <button
              onClick={reset}
              title="Reset all filters and map"
              aria-label="Reset all filters and map"
            >
              <RotateCcw size={14} />
              {activeCount > 0 && <span>Reset</span>}
            </button>
          </div>
          <div className="institution-list" aria-live="polite">
            {loading ? (
              <div className="list-loading">
                <LoaderCircle className="spin" size={22} />
                <p>Loading the atlas…</p>
              </div>
            ) : error ? (
              <div className="empty-state">
                <Globe2 size={28} />
                <h3>Unable to connect</h3>
                <p>{error}</p>
                <button onClick={() => setRetry((v) => v + 1)}>
                  Try again
                </button>
              </div>
            ) : institutions.length === 0 ? (
              <div className="empty-state">
                <Search size={28} />
                <h3>No institutions found</h3>
                <p>
                  Try a broader search or choose a different research focus.
                </p>
                <button onClick={reset}>Clear filters</button>
              </div>
            ) : (
              institutions.map((i, index) => (
                <button
                  key={i.id}
                  className={`institution-row ${selectedId === i.id ? "active" : ""}`}
                  onClick={() => selectInstitution(i.id, true)}
                >
                  <span
                    className="institution-avatar"
                    style={
                      {
                        "--avatar-hue": `${(index * 37 + 158) % 360}`,
                      } as React.CSSProperties
                    }
                  >
                    {i.shortName.length <= 5
                      ? i.shortName
                      : i.shortName
                          .split(/\s+/)
                          .filter(
                            (w) =>
                              !["of", "the", "and"].includes(w.toLowerCase()),
                          )
                          .map((w) => w[0])
                          .join("")
                          .slice(0, 3)}
                  </span>
                  <span className="institution-main">
                    <strong>{i.shortName}</strong>
                    <span>
                      {i.city}, {i.countryCode}
                    </span>
                    <span className="institution-topics">
                      {Object.entries(i.topicCounts)
                        .filter(([, n]) => n > 0)
                        .sort((a, b) => b[1] - a[1])
                        .slice(0, 3)
                        .map(([id]) => (
                          <i
                            key={id}
                            style={{
                              backgroundColor:
                                topicMap.get(id)?.color || "#77e7c6",
                            }}
                            title={topicMap.get(id)?.name}
                          />
                        ))}
                      <em>{i.paperCount} papers</em>
                    </span>
                  </span>
                  <span className="institution-quantity">
                    <strong>{i.scholarCount}</strong>
                    <small>scholars</small>
                  </span>
                  <ChevronRight size={14} />
                </button>
              ))
            )}
            {API_MODE && institutions.length < total && !loading && (
              <button
                className="load-more"
                onClick={loadMore}
                disabled={loadingMore}
              >
                {loadingMore
                  ? "Loading…"
                  : `Load more (${total - institutions.length} remaining)`}
              </button>
            )}
          </div>
          <div className="explorer-footer">
            <span className="footer-symbol">
              <Info size={14} />
            </span>
            <p>
              {isSynthetic
                ? "Fictional profiles. Real places."
                : "Research data. Affiliations require verification."}
              <button onClick={() => setAbout(true)}>
                {isSynthetic ? "Learn about this demo" : "Data methodology"}
              </button>
            </p>
            <button
              onClick={() => setAbout(true)}
              aria-label="Learn about this dataset"
            >
              <ChevronRight size={16} />
            </button>
          </div>
        </aside>
        <section
          className={`map-section ${selectedId ? "has-detail" : ""}`}
          aria-label="Global research map"
        >
          <ResearchMap
            institutions={institutions}
            allInstitutions={institutionCache}
            scholars={filtered?.scholars || []}
            collaborations={
              selectedId && detail ? detail.collaborations : collaborations
            }
            selectedId={selectedId}
            onSelect={selectInstitution}
            filters={filters}
            mapStyle={mapStyle}
            showConnections={showConnections}
            color={displayColor}
            focus={focus}
            resetToken={resetToken}
            isSynthetic={isSynthetic}
          />
          <div className="map-heading">
            <div className="map-eyebrow">
              <Globe2 size={13} />
              WORLDWIDE DISCOVERY
            </div>
            <h2>
              {filters.topics.length === 1
                ? `${topicMap.get(filters.topics[0])?.label || ""} research, everywhere.`
                : "A connected world of research."}
            </h2>
            <p>
              {filters.country
                ? countries.find(([id]) => id === filters.country)?.[1]
                : "Explore institutions across the globe"}
              {filters.topics.length > 0
                ? ` · ${filters.topics.map((t) => topicMap.get(t)?.label).join(" + ")}`
                : ""}
            </p>
          </div>
          <div className="map-toolbar">
            <div className="map-view-toggle" aria-label="Map visualization">
              <button
                className={mapStyle === "institutions" ? "active" : ""}
                onClick={() => setMapStyle("institutions")}
              >
                <MapPin size={15} />
                Institutions
              </button>
              <button
                className={mapStyle === "density" ? "active" : ""}
                onClick={() => setMapStyle("density")}
                title={
                  API_MODE
                    ? "Explore aggregated research intensity"
                    : "Explore H3 research density"
                }
              >
                <Hexagon size={15} />
                Density
              </button>
            </div>
            <button
              className={`connection-toggle ${showConnections ? "active" : ""}`}
              aria-pressed={showConnections}
              onClick={() => setShowConnections((v) => !v)}
            >
              <Network size={16} />
              <span>Connections</span>
              <i />
            </button>
          </div>
          <button
            className="mobile-explore-toggle"
            onClick={() => setMobileExplorer(true)}
          >
            <SlidersHorizontal size={17} />
            Explore & filter{activeCount > 0 && <span>{activeCount}</span>}
          </button>
          <div className="stat-strip" aria-label="Filtered atlas statistics">
            <div>
              <span>
                <Users size={15} />
                Scholars
              </span>
              <strong>{loading ? "—" : count(summary.scholars)}</strong>
            </div>
            <div>
              <span>
                <Building2 size={15} />
                Institutions
              </span>
              <strong>{loading ? "—" : count(summary.institutions)}</strong>
            </div>
            <div>
              <span>
                <BookOpen size={15} />
                Papers
              </span>
              <strong>{loading ? "—" : count(summary.papers)}</strong>
            </div>
            <div>
              <span>
                <Globe2 size={15} />
                Countries
              </span>
              <strong>{loading ? "—" : count(summary.countries)}</strong>
            </div>
            <span className="stat-note">
              {isSynthetic ? "DEMO COLLECTION" : "MATCHING RESEARCH"}
            </span>
          </div>
          {!selectedId && (
            <div className="map-hint">
              <span className="hint-dot" />
              Select an institution to discover its research
            </div>
          )}
          {showConnections && (
            <div className="connections-note">
              <span />
              Coauthored papers{selectedId ? " · selected institution" : ""}
              {isSynthetic ? " · synthetic" : ""}
            </div>
          )}
        </section>
        {selectedId && (
          <aside className="detail-panel" aria-label="Institution details">
            <button
              className="detail-close"
              onClick={() => setSelectedId(null)}
              aria-label="Close institution details"
            >
              <X size={19} />
            </button>
            {detailLoading ? (
              <div className="list-loading">
                <LoaderCircle size={24} className="spin" />
                Loading institution…
              </div>
            ) : detailError ? (
              <div className="empty-state">
                <Info size={28} />
                <p>{detailError}</p>
              </div>
            ) : (
              detail && (
                <>
                  <div className="detail-cover">
                    <span className="detail-cover-grid" />
                    <div className="detail-building">
                      <Building2 size={28} />
                    </div>
                    <span className="institution-kind">
                      {detail.institution.type}
                    </span>
                  </div>
                  <div className="detail-intro">
                    <h2>{detail.institution.name}</h2>
                    <p>
                      <MapPin size={14} />
                      {detail.institution.city}, {detail.institution.country}
                    </p>
                    <div className="detail-badges">
                      <span>
                        {detail.institution.locationPrecision === "city"
                          ? "City-level location"
                          : "Institution location"}
                      </span>
                      {isSynthetic && (
                        <span className="synthetic-label">Demo profiles</span>
                      )}
                    </div>
                    <p className="detail-description">
                      {detail.institution.description}
                    </p>
                    {safeHref(detail.institution.website) && (
                      <a
                        href={safeHref(detail.institution.website)}
                        target="_blank"
                        rel="noreferrer"
                      >
                        Institution website
                        <ExternalLink size={13} />
                      </a>
                    )}
                  </div>
                  <div className="detail-stats">
                    <div>
                      <strong>{detail.scholars.length}</strong>
                      <span>Scholars</span>
                    </div>
                    <div>
                      <strong>{detail.papers.length}</strong>
                      <span>Papers</span>
                    </div>
                    <div>
                      <strong>{detail.collaborations.length}</strong>
                      <span>Connections</span>
                    </div>
                  </div>
                  <div
                    className="detail-tabs"
                    role="tablist"
                    aria-label="Institution information"
                  >
                    {(["scholars", "papers", "connections"] as const).map(
                      (tab) => (
                        <button
                          key={tab}
                          role="tab"
                          aria-selected={detailTab === tab}
                          className={detailTab === tab ? "active" : ""}
                          onClick={() => setDetailTab(tab)}
                        >
                          {tab[0].toUpperCase() + tab.slice(1)}
                        </button>
                      ),
                    )}
                  </div>
                  <div className="detail-content" role="tabpanel">
                    {detailTab === "scholars" &&
                      (detail.scholars.length ? (
                        detail.scholars.map((s) => (
                          <article className="scholar-card" key={s.id}>
                            <div className="scholar-avatar">
                              {s.name
                                .split(" ")
                                .map((w) => w[0])
                                .slice(0, 2)
                                .join("")}
                            </div>
                            <div>
                              <h3>{s.name}</h3>
                              <p>{s.bio}</p>
                              <div className="tiny-topic-list">
                                {s.topics.map((id) => (
                                  <span
                                    key={id}
                                    style={{ color: topicMap.get(id)?.color }}
                                  >
                                    {topicMap.get(id)?.label || id}
                                  </span>
                                ))}
                              </div>
                              <span className="scholar-meta">
                                {s.paperIds.length} papers
                                {s.isDemo ? " · Fictional demo profile" : ""}
                              </span>
                              {safeHref(s.orcid) && (
                                <a
                                  href={safeHref(s.orcid)}
                                  target="_blank"
                                  rel="noreferrer"
                                >
                                  ORCID
                                  <ExternalLink size={11} />
                                </a>
                              )}
                            </div>
                          </article>
                        ))
                      ) : (
                        <div className="empty-state">
                          <Users size={24} />
                          <p>No scholars match the selected research focus.</p>
                        </div>
                      ))}
                    {detailTab === "papers" &&
                      (detail.papers.length ? (
                        detail.papers.map((p) => (
                          <article className="paper-card" key={p.id}>
                            <span className="paper-year">
                              {p.year}
                              <span>{p.venue}</span>
                            </span>
                            <h3>{p.title}</h3>
                            <div className="tiny-topic-list">
                              {p.topics.map((id) => (
                                <span
                                  key={id}
                                  style={{ color: topicMap.get(id)?.color }}
                                >
                                  {topicMap.get(id)?.label || id}
                                </span>
                              ))}
                            </div>
                            <span className="scholar-meta">
                              {p.isDemo
                                ? "Synthetic example publication"
                                : `${p.scholarIds.length} authors`}
                            </span>
                            {safeHref(p.url) && (
                              <a
                                href={safeHref(p.url)}
                                target="_blank"
                                rel="noreferrer"
                              >
                                Read publication
                                <ExternalLink size={11} />
                              </a>
                            )}
                          </article>
                        ))
                      ) : (
                        <div className="empty-state">
                          <BookOpen size={24} />
                          <p>No matching publications.</p>
                        </div>
                      ))}
                    {detailTab === "connections" && (
                      <>
                        <div className="connections-intro">
                          <p>
                            Institutions connected through coauthored papers.
                          </p>
                          <button onClick={() => setShowConnections((v) => !v)}>
                            <Network size={14} />
                            {showConnections ? "Hide on map" : "Show on map"}
                          </button>
                        </div>
                        {detail.collaborations.length ? (
                          detail.collaborations
                            .sort((a, b) => b.paperCount - a.paperCount)
                            .map((c) => {
                              const partner =
                                c.source === detail.institution.id
                                  ? c.target
                                  : c.source;
                              return (
                                <button
                                  key={partner}
                                  className="partner-row"
                                  onClick={() =>
                                    selectInstitution(partner, true)
                                  }
                                >
                                  <span>
                                    <Network size={17} />
                                  </span>
                                  <strong>
                                    {c.source === detail.institution.id
                                      ? c.targetName || partnerName(partner)
                                      : c.sourceName || partnerName(partner)}
                                    <small>
                                      {c.paperCount} shared papers
                                      {isSynthetic ? " · demo" : ""}
                                    </small>
                                  </strong>
                                  <ChevronRight size={14} />
                                </button>
                              );
                            })
                        ) : (
                          <div className="empty-state">
                            <Network size={24} />
                            <p>No matching collaboration links.</p>
                          </div>
                        )}
                      </>
                    )}
                  </div>
                </>
              )
            )}
          </aside>
        )}
      </div>
      {about && (
        <AboutDialog
          data={data}
          isSynthetic={isSynthetic}
          datasetMode={datasetMode}
          close={() => setAbout(false)}
          topics={topics}
        />
      )}
      {toast && (
        <div className="toast" role="status">
          <Check size={16} />
          {toast}
          <button
            onClick={() => setToast("")}
            aria-label="Dismiss notification"
          >
            <X size={14} />
          </button>
        </div>
      )}
    </main>
  );
}

function AboutDialog({
  data,
  close,
  topics,
  isSynthetic,
  datasetMode,
}: {
  data: AtlasData | null;
  close: () => void;
  topics: Topic[];
  isSynthetic: boolean;
  datasetMode: string;
}) {
  const dialogRef = useRef<HTMLDivElement>(null);
  useEffect(() => {
    const prior = document.activeElement as HTMLElement;
    dialogRef.current?.focus();
    return () => prior?.focus();
  }, []);
  const trap = (event: React.KeyboardEvent) => {
    if (event.key !== "Tab") return;
    const items = dialogRef.current?.querySelectorAll<HTMLElement>(
      'button, a[href], [tabindex="0"]',
    );
    if (!items?.length) return;
    const first = items[0],
      last = items[items.length - 1];
    if (event.shiftKey && document.activeElement === first) {
      event.preventDefault();
      last.focus();
    } else if (!event.shiftKey && document.activeElement === last) {
      event.preventDefault();
      first.focus();
    }
  };
  return (
    <div
      className="modal-backdrop"
      onMouseDown={(e) => {
        if (e.target === e.currentTarget) close();
      }}
    >
      <div
        ref={dialogRef}
        className="about-dialog"
        role="dialog"
        aria-modal="true"
        aria-labelledby="about-title"
        tabIndex={-1}
        onKeyDown={trap}
      >
        <button
          className="detail-close"
          onClick={close}
          aria-label="Close about dialog"
        >
          <X size={20} />
        </button>
        <div className="about-icon">
          <Globe2 size={29} />
        </div>
        <span className="eyebrow">DISCOVERY STARTS WITH CONTEXT</span>
        <h2 id="about-title">
          A map of the privacy
          <br />
          research community.
        </h2>
        <p>
          PrivacyAtlas connects research topics, institutions, scholars, and
          publications in one explorable world.
        </p>
        <div className="data-disclosure">
          <Info size={21} />
          <div>
            <h3>
              {isSynthetic
                ? "This is a demonstration dataset"
                : datasetMode === "mixed"
                  ? "This dataset includes synthetic examples"
                  : "About connected data"}
            </h3>
            <p>
              {!isSynthetic
                ? "The app reads your configured research database. Institution affiliations reflect the evidence recorded by your ingestion pipeline; they are not guaranteed current employment."
                : data?.meta.disclaimer ||
                  "Institution names and approximate city locations are real. Scholar profiles, publications, counts, and collaboration links are synthetic examples, not claims about real research activity."}
            </p>
          </div>
        </div>
        <div className="about-columns">
          <section>
            <h3>How to explore</h3>
            <ul>
              <li>
                Select one or more research areas. A scholar matching any
                selected area is included.
              </li>
              <li>
                Search an institution, city, or country, then select a map point
                or list entry.
              </li>
              <li>Compare research density or reveal collaboration links.</li>
            </ul>
          </section>
          <section>
            <h3>How we count</h3>
            <ul>
              <li>Overall totals count unique scholars and publications.</li>
              <li>
                A scholar with two affiliations appears at both institutions.
              </li>
              <li>
                Points show city-level locations, not exact offices or private
                locations.
              </li>
            </ul>
          </section>
        </div>
        <div className="about-topics">
          {topics.map((t) => (
            <span key={t.id}>
              <i style={{ backgroundColor: t.color }} />
              <strong>{t.label}</strong>
              {t.name}
            </span>
          ))}
        </div>
        <footer>
          <span>Natural Earth geography · MapLibre GL · deck.gl · H3</span>
          <button onClick={close}>Start exploring</button>
        </footer>
      </div>
    </div>
  );
}
