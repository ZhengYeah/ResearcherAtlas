"use client";
import { useEffect, useMemo, useRef, useState } from "react";
import maplibregl, {
  type GeoJSONSource,
  type Map as MapLibreMap,
  type VectorTileSource,
} from "maplibre-gl";
import "maplibre-gl/dist/maplibre-gl.css";
import { MapboxOverlay } from "@deck.gl/mapbox";
import { ArcLayer } from "@deck.gl/layers";
import { cellToBoundary, latLngToCell } from "h3-js";
import { Protocol } from "pmtiles";
import { Plus, Minus, LocateFixed, Maximize2, Compass } from "lucide-react";
import { API_MODE, PMTILES_URL, TILE_BASE } from "../lib/api";
import {
  filterParams,
  scholarIdsByInstitution,
  validCoordinate,
  resolveCollaboration,
} from "../lib/domain";
import type {
  Collaboration,
  Filters,
  Institution,
  MapStyle,
  Scholar,
} from "../lib/types";
import type { FeatureCollection, Feature, Polygon, LineString } from "geojson";

let protocolRegistered = false;
const EMPTY: FeatureCollection = { type: "FeatureCollection", features: [] };
function graticule(): FeatureCollection<LineString> {
  const features: Feature<LineString>[] = [];
  for (let lon = -180; lon <= 180; lon += 30)
    features.push({
      type: "Feature",
      properties: {},
      geometry: {
        type: "LineString",
        coordinates: [
          [lon, -80],
          [lon, 80],
        ],
      },
    });
  for (let lat = -60; lat <= 80; lat += 20)
    features.push({
      type: "Feature",
      properties: {},
      geometry: {
        type: "LineString",
        coordinates: Array.from({ length: 37 }, (_, i) => [-180 + i * 10, lat]),
      },
    });
  return { type: "FeatureCollection", features };
}
function institutionFeatures(institutions: Institution[]): FeatureCollection {
  return {
    type: "FeatureCollection",
    features: institutions
      .filter((i) => validCoordinate(i.lng, i.lat))
      .map((i) => ({
        type: "Feature",
        id: i.id,
        geometry: { type: "Point", coordinates: [i.lng, i.lat] },
        properties: {
          id: i.id,
          name: i.shortName || i.name,
          scholar_count: i.scholarCount,
          paper_count: i.paperCount,
          kind: "institution",
        },
      })),
  };
}
function densityFeatures(
  institutions: Institution[],
  scholars: Scholar[],
  zoom: number,
): FeatureCollection<Polygon> {
  const resolution = zoom < 2.5 ? 1 : zoom < 4.5 ? 2 : zoom < 6.5 ? 3 : 4;
  const people = scholarIdsByInstitution(scholars);
  const groups = new Map<
    string,
    { ids: Set<string>; institutions: Set<string>; fallback: number }
  >();
  for (const i of institutions) {
    if (!validCoordinate(i.lng, i.lat)) continue;
    const cell = latLngToCell(i.lat, i.lng, resolution);
    if (!groups.has(cell))
      groups.set(cell, {
        ids: new Set(),
        institutions: new Set(),
        fallback: 0,
      });
    const g = groups.get(cell)!;
    g.institutions.add(i.id);
    g.fallback += i.scholarCount;
    for (const id of people.get(i.id) || []) g.ids.add(id);
  }
  return {
    type: "FeatureCollection",
    features: Array.from(groups.entries()).map(([id, g]) => {
      const boundary = cellToBoundary(id, true);
      boundary.push(boundary[0]);
      return {
        type: "Feature",
        properties: {
          id,
          count: scholars.length ? g.ids.size : g.fallback,
          institution_count: g.institutions.size,
        },
        geometry: { type: "Polygon", coordinates: [boundary] },
      };
    }),
  };
}

type Props = {
  institutions: Institution[];
  allInstitutions: Institution[];
  scholars: Scholar[];
  collaborations: Collaboration[];
  selectedId: string | null;
  onSelect: (id: string) => void;
  filters: Filters;
  mapStyle: MapStyle;
  showConnections: boolean;
  color: string;
  focus: Institution | null;
  resetToken: number;
  isSynthetic: boolean;
};
export default function ResearchMap(props: Props) {
  const container = useRef<HTMLDivElement>(null);
  const map = useRef<MapLibreMap | null>(null);
  const overlay = useRef<MapboxOverlay | null>(null);
  const propsRef = useRef(props);
  propsRef.current = props;
  const [ready, setReady] = useState(false);
  const [zoom, setZoom] = useState(1.1);
  const overviewZoom = () =>
    Math.max(
      0,
      Math.min(1.25, Math.log2((container.current?.clientWidth || 1000) / 540)),
    );
  const [mapError, setMapError] = useState("");
  const [hover, setHover] = useState<{
    x: number;
    y: number;
    name: string;
    count: number;
    cluster: boolean;
  } | null>(null);
  const [viewMoved, setViewMoved] = useState(false);
  const [liveSourceKind, setLiveSourceKind] = useState("");
  const [archiveFailed, setArchiveFailed] = useState(false);
  const hasFilters = Boolean(
    props.filters.topics.length ||
      props.filters.q ||
      props.filters.country ||
      props.filters.type,
  );
  const demoArchive =
    !API_MODE &&
    !hasFilters &&
    !props.selectedId &&
    props.mapStyle === "institutions" &&
    !archiveFailed;
  const features = useMemo(
    () => institutionFeatures(props.institutions),
    [props.institutions],
  );
  const density = useMemo(
    () => densityFeatures(props.institutions, props.scholars, zoom),
    [props.institutions, props.scholars, zoom],
  );

  useEffect(() => {
    if (!container.current) return;
    if (!protocolRegistered) {
      maplibregl.addProtocol("pmtiles", new Protocol().tile);
      protocolRegistered = true;
    }
    let m: MapLibreMap;
    try {
      m = new maplibregl.Map({
        container: container.current,
        center: [8, 19],
        zoom: overviewZoom(),
        minZoom: 0,
        maxZoom: 13,
        attributionControl: false,
        renderWorldCopies: false,
        pixelRatio: Math.min(window.devicePixelRatio || 1, 1.75),
        style: {
          version: 8,
          sources: {
            land: { type: "geojson", data: "/data/land.geojson" },
            grid: { type: "geojson", data: graticule() },
          },
          layers: [
            {
              id: "ocean",
              type: "background",
              paint: { "background-color": "#0b1522" },
            },
            {
              id: "grid",
              type: "line",
              source: "grid",
              paint: {
                "line-color": "#27384a",
                "line-opacity": 0.22,
                "line-width": 0.65,
              },
            },
            {
              id: "land",
              type: "fill",
              source: "land",
              paint: { "fill-color": "#172838", "fill-opacity": 1 },
            },
            {
              id: "borders",
              type: "line",
              source: "land",
              paint: {
                "line-color": "#324453",
                "line-width": 0.75,
                "line-opacity": 0.65,
              },
            },
          ],
        },
      });
    } catch (error) {
      const message = error instanceof Error ? error.message : String(error);
      console.warn("PrivacyAtlas map initialization:", message.slice(0, 240));
      setMapError(
        /WebGL|GL_VENDOR|context/i.test(message)
          ? "The interactive map needs WebGL, which this browser has disabled. You can still search, filter, and explore every institution in the directory."
          : "The interactive map could not load. You can still search, filter, and explore every institution in the directory.",
      );
      container.current.replaceChildren();
      return;
    }
    map.current = m;
    m.on("load", () => {
      m.addSource("institutions", { type: "geojson", data: EMPTY });
      m.addSource("density", { type: "geojson", data: EMPTY });
      m.addLayer({
        id: "density-fill",
        type: "fill",
        source: "density",
        paint: {
          "fill-color": [
            "interpolate",
            ["linear"],
            ["get", "count"],
            0,
            "#224651",
            8,
            "#256b70",
            24,
            "#2d9c92",
            60,
            "#76f0cb",
          ],
          "fill-opacity": 0.58,
        },
      });
      m.addLayer({
        id: "density-edge",
        type: "line",
        source: "density",
        paint: {
          "line-color": "#74cdbb",
          "line-opacity": 0.46,
          "line-width": 0.8,
        },
      });
      m.addLayer({
        id: "institution-glow",
        type: "circle",
        source: "institutions",
        paint: {
          "circle-radius": [
            "interpolate",
            ["linear"],
            ["get", "scholar_count"],
            1,
            9,
            20,
            18,
            60,
            26,
          ],
          "circle-color": "#67debf",
          "circle-opacity": 0.1,
          "circle-blur": 0.7,
        },
      });
      m.addLayer({
        id: "institution-dots",
        type: "circle",
        source: "institutions",
        paint: {
          "circle-radius": [
            "interpolate",
            ["linear"],
            ["get", "scholar_count"],
            1,
            3.5,
            10,
            5.2,
            30,
            8.5,
            80,
            13,
          ],
          "circle-color": "#77e7c6",
          "circle-opacity": 0.93,
          "circle-stroke-color": "#b5f7e6",
          "circle-stroke-width": 0.75,
          "circle-stroke-opacity": 0.8,
        },
      });
      m.addLayer({
        id: "institution-selected",
        type: "circle",
        source: "institutions",
        filter: ["==", ["get", "id"], ""],
        paint: {
          "circle-radius": [
            "interpolate",
            ["linear"],
            ["get", "scholar_count"],
            1,
            8,
            30,
            14,
            80,
            18,
          ],
          "circle-color": "transparent",
          "circle-stroke-color": "#ffffff",
          "circle-stroke-width": 2,
        },
      });
      setZoom(m.getZoom());
      const deckOverlay = new MapboxOverlay({
        interleaved: false,
        layers: [],
        useDevicePixels: Math.min(window.devicePixelRatio || 1, 1.5),
      });
      m.addControl(deckOverlay as unknown as maplibregl.IControl);
      overlay.current = deckOverlay;
      setReady(true);
    });
    m.on("zoomend", () => setZoom(m.getZoom()));
    m.on("dragend", () => setViewMoved(true));
    m.on("mousemove", (event) => {
      const layers = [
        "institution-dots",
        "atlas-live-dots",
        "density-fill",
      ].filter((id) => m.getLayer(id));
      const feature = m.queryRenderedFeatures(event.point, { layers })[0];
      m.getCanvas().style.cursor = feature ? "pointer" : "";
      if (!feature) {
        setHover(null);
        return;
      }
      const p = feature.properties || {};
      const cluster = p.kind === "cluster" || !p.name;
      setHover({
        x: event.point.x,
        y: event.point.y,
        name: p.name || `${p.institution_count || 1} institutions`,
        count: Number(p.scholar_count ?? p.count ?? 0),
        cluster,
      });
    });
    m.on("mouseout", () => setHover(null));
    m.on("click", (event) => {
      const layers = [
        "institution-dots",
        "atlas-live-dots",
        "density-fill",
      ].filter((id) => m.getLayer(id));
      const f = m.queryRenderedFeatures(event.point, { layers })[0];
      if (!f) return;
      if (f.properties?.kind === "institution")
        propsRef.current.onSelect(String(f.properties.id));
      else
        m.easeTo({
          center: event.lngLat,
          zoom: Math.min(m.getZoom() + 2, 11),
          duration: 700,
        });
    });
    m.on("error", (event) => {
      if (
        (event as unknown as { sourceId?: string }).sourceId === "atlas-live" &&
        !API_MODE
      )
        setArchiveFailed(true);
      if (String(event.error?.message || "").includes("WebGL"))
        setMapError(
          "Your browser could not render the map. The institution directory remains available.",
        );
    });
    const resize = new ResizeObserver(() => m.resize());
    resize.observe(container.current);
    return () => {
      resize.disconnect();
      overlay.current = null;
      map.current = null;
      m.remove();
    };
  }, []);

  useEffect(() => {
    const m = map.current;
    if (!m || !ready) return;
    (m.getSource("institutions") as GeoJSONSource).setData(features);
    (m.getSource("density") as GeoJSONSource).setData(density);
    const showPoints =
      !API_MODE && props.mapStyle === "institutions" && !demoArchive;
    for (const id of [
      "institution-glow",
      "institution-dots",
      "institution-selected",
    ])
      m.setLayoutProperty(id, "visibility", showPoints ? "visible" : "none");
    for (const id of ["density-fill", "density-edge"])
      m.setLayoutProperty(
        id,
        "visibility",
        !API_MODE && props.mapStyle === "density" ? "visible" : "none",
      );
    m.setPaintProperty("institution-dots", "circle-color", props.color);
    m.setPaintProperty("institution-glow", "circle-color", props.color);
    m.setFilter("institution-selected", [
      "==",
      ["get", "id"],
      props.selectedId || "",
    ]);
  }, [
    ready,
    features,
    density,
    props.mapStyle,
    props.selectedId,
    props.color,
    demoArchive,
  ]);

  useEffect(() => {
    const m = map.current;
    if (!m || !ready) return;
    const useArchive =
      demoArchive ||
      (API_MODE && Boolean(PMTILES_URL) && !hasFilters && !archiveFailed);
    const key = useArchive ? "pmtiles" : "martin";
    const tileUrl = `${TILE_BASE}/atlas/{z}/{x}/{y}?${filterParams(props.filters)}`;
    const removeSource = () => {
      if (m.getSource("atlas-live")) {
        for (const id of [
          "atlas-live-glow",
          "atlas-live-dots",
          "atlas-live-selected",
          "atlas-live-density",
        ])
          if (m.getLayer(id)) m.removeLayer(id);
        m.removeSource("atlas-live");
      }
    };
    if (!API_MODE && !useArchive) {
      removeSource();
      if (liveSourceKind) setLiveSourceKind("");
      return;
    }
    if (m.getSource("atlas-live") && key === liveSourceKind) {
      if (!useArchive)
        (m.getSource("atlas-live") as VectorTileSource).setTiles([tileUrl]);
      return;
    }
    removeSource();
    const archiveUrl = new URL(
      PMTILES_URL || "/tiles/institutions.pmtiles",
      window.location.href,
    ).href;
    m.addSource(
      "atlas-live",
      useArchive
        ? { type: "vector", url: `pmtiles://${archiveUrl}` }
        : { type: "vector", tiles: [tileUrl], minzoom: 0, maxzoom: 14 },
    );
    m.addLayer({
      id: "atlas-live-density",
      type: "heatmap",
      source: "atlas-live",
      "source-layer": "atlas",
      layout: { visibility: "none" },
      paint: {
        "heatmap-weight": [
          "interpolate",
          ["linear"],
          ["get", "scholar_count"],
          0,
          0,
          60,
          1,
        ],
        "heatmap-intensity": 1.5,
        "heatmap-radius": ["interpolate", ["linear"], ["zoom"], 0, 20, 8, 45],
        "heatmap-color": [
          "interpolate",
          ["linear"],
          ["heatmap-density"],
          0,
          "rgba(40,110,116,0)",
          0.25,
          "#205c68",
          0.5,
          "#34978f",
          0.75,
          "#68d4ae",
          1,
          "#c7f4cb",
        ],
        "heatmap-opacity": 0.8,
      },
    });
    m.addLayer({
      id: "atlas-live-glow",
      type: "circle",
      source: "atlas-live",
      "source-layer": "atlas",
      paint: {
        "circle-radius": [
          "interpolate",
          ["linear"],
          ["get", "scholar_count"],
          1,
          10,
          30,
          22,
          200,
          34,
        ],
        "circle-color": "#64e6bf",
        "circle-opacity": 0.1,
        "circle-blur": 0.6,
      },
    });
    m.addLayer({
      id: "atlas-live-dots",
      type: "circle",
      source: "atlas-live",
      "source-layer": "atlas",
      paint: {
        "circle-radius": [
          "interpolate",
          ["linear"],
          ["get", "scholar_count"],
          1,
          4,
          30,
          8,
          200,
          17,
        ],
        "circle-color": props.color,
        "circle-stroke-color": "#bcf7e7",
        "circle-stroke-width": 0.8,
      },
    });
    m.addLayer({
      id: "atlas-live-selected",
      type: "circle",
      source: "atlas-live",
      "source-layer": "atlas",
      filter: ["==", ["get", "id"], props.selectedId || ""],
      paint: {
        "circle-radius": 14,
        "circle-color": "transparent",
        "circle-stroke-color": "#fff",
        "circle-stroke-width": 2,
      },
    });
    setLiveSourceKind(key);
  }, [
    ready,
    props.filters,
    liveSourceKind,
    demoArchive,
    hasFilters,
    archiveFailed,
  ]);
  useEffect(() => {
    const m = map.current;
    if (!m || !ready) return;
    if (m.getLayer("atlas-live-dots"))
      m.setPaintProperty("atlas-live-dots", "circle-color", props.color);
    if (m.getLayer("atlas-live-selected"))
      m.setFilter("atlas-live-selected", [
        "==",
        ["get", "id"],
        props.selectedId || "",
      ]);
    for (const id of [
      "atlas-live-dots",
      "atlas-live-glow",
      "atlas-live-selected",
    ])
      if (m.getLayer(id))
        m.setLayoutProperty(
          id,
          "visibility",
          props.mapStyle === "institutions" ? "visible" : "none",
        );
    if (m.getLayer("atlas-live-density"))
      m.setLayoutProperty(
        "atlas-live-density",
        "visibility",
        API_MODE && props.mapStyle === "density" ? "visible" : "none",
      );
  }, [ready, props.color, props.selectedId, props.mapStyle, liveSourceKind]);

  useEffect(() => {
    if (!overlay.current || !ready) return;
    const index = new Map(props.allInstitutions.map((i) => [i.id, i]));
    const edges = props.collaborations.filter(
      (e) =>
        (!props.selectedId ||
          e.source === props.selectedId ||
          e.target === props.selectedId) &&
        resolveCollaboration(e, index),
    );
    overlay.current.setProps({
      layers: props.showConnections
        ? [
            new ArcLayer<Collaboration>({
              id: "research-collaboration-arcs",
              data: edges,
              pickable: false,
              getSourcePosition: (d) => resolveCollaboration(d, index)!.source,
              getTargetPosition: (d) => resolveCollaboration(d, index)!.target,
              getSourceColor: [96, 223, 190, 145],
              getTargetColor: [151, 130, 239, 175],
              getWidth: (d) =>
                Math.min(3, 0.7 + Math.sqrt(d.paperCount) * 0.35),
              greatCircle: true,
              numSegments: 60,
              opacity: 0.65,
            }),
          ]
        : [],
    });
  }, [
    ready,
    props.collaborations,
    props.allInstitutions,
    props.showConnections,
    props.selectedId,
  ]);
  useEffect(() => {
    if (props.focus && map.current && ready) {
      map.current.flyTo({
        center: [props.focus.lng, props.focus.lat],
        zoom: 6.3,
        speed: 1.3,
        curve: 1.2,
        padding: { top: 60, right: 50, bottom: 40, left: 0 },
      });
      setViewMoved(true);
    }
  }, [props.focus, ready]);
  useEffect(() => {
    if (props.resetToken && map.current) {
      map.current.flyTo({
        center: [8, 19],
        zoom: overviewZoom(),
        padding: 0,
        duration: 900,
      });
      setViewMoved(false);
    }
  }, [props.resetToken]);
  const resetView = () => {
    map.current?.flyTo({
      center: [8, 19],
      zoom: overviewZoom(),
      padding: 0,
      duration: 900,
    });
    setViewMoved(false);
  };
  return (
    <div className="map-shell">
      <div
        ref={container}
        className="map-canvas"
        role="region"
        aria-label="Interactive world map of research institutions"
      />
      {archiveFailed && !API_MODE && (
        <div className="tile-fallback-note">
          Overview tiles unavailable; showing institution points.
        </div>
      )}
      {mapError && (
        <div className="map-error" role="alert">
          {mapError}
        </div>
      )}
      <div className="map-vignette" />
      {zoom < 2 && (
        <>
          <div className="map-ocean-label ocean-pacific">PACIFIC OCEAN</div>
          <div className="map-ocean-label ocean-atlantic">ATLANTIC OCEAN</div>
          <div className="map-ocean-label ocean-indian">INDIAN OCEAN</div>
        </>
      )}
      <div className="map-navigation" aria-label="Map controls">
        <button
          title="Zoom in"
          aria-label="Zoom in"
          disabled={!ready || Boolean(mapError)}
          onClick={() => map.current?.zoomIn()}
        >
          <Plus size={18} />
        </button>
        <button
          title="Zoom out"
          aria-label="Zoom out"
          disabled={!ready || Boolean(mapError)}
          onClick={() => map.current?.zoomOut()}
        >
          <Minus size={18} />
        </button>
        <span />
        <button
          title="Reset world view"
          aria-label="Reset world view"
          disabled={!ready || Boolean(mapError)}
          onClick={resetView}
        >
          <LocateFixed size={18} />
        </button>
        <button
          title="Reset north"
          aria-label="Reset map orientation"
          disabled={!ready || Boolean(mapError)}
          onClick={() => map.current?.resetNorth()}
        >
          <Compass size={18} />
        </button>
      </div>
      {hover && (
        <div
          className="map-tooltip"
          style={{
            left: Math.min(
              hover.x + 16,
              (container.current?.clientWidth || 1000) - 235,
            ),
            top: Math.max(hover.y - 63, 8),
          }}
        >
          <strong>{hover.name}</strong>
          <span>
            <i />
            {hover.count} {props.isSynthetic ? "demo scholars" : "scholars"}
            {hover.cluster ? " · click to zoom" : ""}
          </span>
        </div>
      )}
      <div className="map-bottom">
        <div className="map-legend">
          <span className="legend-circle small" />
          <span className="legend-circle medium" />
          <span className="legend-circle large" />
          <span>
            {props.mapStyle === "density"
              ? "Color shows scholar density"
              : "Size shows scholar count"}
          </span>
        </div>
        <span className="map-attribution">Natural Earth · MapLibre</span>
      </div>
      <div className="map-coordinate">
        <span>GLOBAL VIEW</span>
        <span>{zoom.toFixed(1)} Z</span>
      </div>
    </div>
  );
}
