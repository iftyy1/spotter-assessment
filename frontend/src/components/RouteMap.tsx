import { useEffect, useMemo, useRef, useState } from "react";
import maplibregl from "maplibre-gl";
import { Crosshair, Layers, Moon, Sun } from "lucide-react";
import type {
  Checkpoint,
  CorridorHeatmap,
  EvaluatedRoute,
  HeatmapMetric,
  LocationPoint,
  RiskLevel,
} from "../types/routing";
import {
  formatDuration,
  formatEtaFull,
  RISK_COLORS,
  RISK_LABELS,
} from "../utils/formatters";

interface RouteMapProps {
  origin: LocationPoint | null;
  destination: LocationPoint | null;
  routes: EvaluatedRoute[];
  selectedRouteId: string | null;
  heatmap: CorridorHeatmap | null;
  forecastHour: number;
  heatmapMetric: HeatmapMetric;
  heatmapVisible: boolean;
  focusedCheckpoint: Checkpoint | null;
  onSelectRoute: (routeId: string) => void;
  onSelectCheckpoint: (cp: Checkpoint | null) => void;
}

const BASEMAP_STYLES: Record<"dark" | "light", string> = {
  dark: "https://tiles.openfreemap.org/styles/dark",
  light: "https://tiles.openfreemap.org/styles/liberty",
};

function getHeatmapPaintColor(metric: HeatmapMetric): maplibregl.ExpressionSpecification {
  switch (metric) {
    case "wind":
      return [
        "interpolate",
        ["linear"],
        ["heatmap-density"],
        0, "rgba(14,165,233,0)",
        0.15, "rgba(14,165,233,0.32)",
        0.4, "rgba(56,189,248,0.52)",
        0.65, "rgba(245,158,11,0.72)",
        0.85, "rgba(239,68,68,0.85)",
        1, "rgba(217,70,239,0.92)",
      ];
    case "rain":
      return [
        "interpolate",
        ["linear"],
        ["heatmap-density"],
        0, "rgba(29,78,216,0)",
        0.15, "rgba(37,99,235,0.34)",
        0.45, "rgba(56,189,248,0.58)",
        0.75, "rgba(250,204,21,0.78)",
        1, "rgba(239,68,68,0.92)",
      ];
    case "snow":
      return [
        "interpolate",
        ["linear"],
        ["heatmap-density"],
        0, "rgba(99,102,241,0)",
        0.15, "rgba(99,102,241,0.34)",
        0.45, "rgba(165,180,252,0.58)",
        0.75, "rgba(232,121,249,0.78)",
        1, "rgba(255,255,255,0.92)",
      ];
    case "risk":
    default:
      return [
        "interpolate",
        ["linear"],
        ["heatmap-density"],
        0, "rgba(16,185,129,0)",
        0.18, "rgba(16,185,129,0.32)",
        0.42, "rgba(234,179,8,0.55)",
        0.66, "rgba(249,115,22,0.74)",
        0.84, "rgba(239,68,68,0.86)",
        1, "rgba(217,70,239,0.94)",
      ];
  }
}

function buildHeatmapGeoJSON(
  heatmap: CorridorHeatmap | null,
  hour: number,
  metric: HeatmapMetric
): GeoJSON.FeatureCollection {
  if (!heatmap || !heatmap.points.length) {
    return { type: "FeatureCollection", features: [] };
  }
  const h = Math.max(0, Math.min(hour, heatmap.hours.length - 1));
  const features: GeoJSON.Feature[] = [];

  for (const pt of heatmap.points) {
    let weight = 0;
    if (metric === "risk") {
      weight = pt.risk[h] ?? 0;
    } else if (metric === "wind") {
      weight = Math.min(1, (pt.wind[h] ?? 0) / 55);
    } else if (metric === "rain") {
      weight = Math.min(1, (pt.rain[h] ?? 0) / 0.8);
    } else if (metric === "snow") {
      weight = Math.min(1, (pt.snow[h] ?? 0) / 2.5);
    }

    // Keep subtle floor for risk/wind so corridor coverage stays visible
    const normalized = metric === "rain" || metric === "snow" ? weight : Math.max(0.06, weight);
    if (normalized <= 0.005) continue;

    features.push({
      type: "Feature",
      geometry: { type: "Point", coordinates: [pt.lon, pt.lat] },
      properties: { weight: normalized },
    });
  }

  return { type: "FeatureCollection", features };
}

function buildCheckpointPopupHTML(cp: Checkpoint, routeName: string): string {
  const color = RISK_COLORS[cp.risk.level];
  const escalatedBlock =
    cp.risk.load_escalated && cp.risk.escalation_reason
      ? `<div style="margin-top:8px;padding:6px 8px;border-radius:8px;background:rgba(245,158,11,0.14);border:1px solid rgba(245,158,11,0.35);color:#fcd34d;font-size:11px;line-height:1.35;">
           <strong>Load Rule Escalation:</strong> ${cp.risk.escalation_reason}
         </div>`
      : "";

  return `
    <div style="min-width:225px;font-family:Inter,sans-serif;">
      <div style="display:flex;align-items:center;justify-content:space-between;gap:8px;margin-bottom:6px;">
        <span style="font-size:12px;font-weight:700;color:#ffffff;">${routeName} · Mile ${cp.distance_miles.toFixed(1)}</span>
        <span style="padding:2px 8px;border-radius:9999px;font-size:10px;font-weight:700;background:${color}28;color:${color};border:1px solid ${color}77;">
          ${cp.risk.label}
        </span>
      </div>
      <div style="font-size:11px;color:#94a3b8;margin-bottom:8px;">
        ETA: <strong style="color:#e2e8f0;">${formatEtaFull(cp.eta_iso)}</strong> (+${formatDuration(cp.eta_offset_seconds)})
      </div>
      <div style="display:grid;grid-template-columns:repeat(3,1fr);gap:6px;background:rgba(2,6,23,0.65);padding:8px;border-radius:8px;font-size:11px;text-align:center;">
        <div>
          <div style="color:#64748b;font-size:10px;">Wind</div>
          <div style="color:#f8fafc;font-weight:600;">${cp.weather.wind_mph.toFixed(1)} mph</div>
          <div style="color:#94a3b8;font-size:9px;">Gust ${cp.weather.wind_gust_mph.toFixed(0)}</div>
        </div>
        <div>
          <div style="color:#64748b;font-size:10px;">Rain</div>
          <div style="color:#f8fafc;font-weight:600;">${cp.weather.rain_in_hr.toFixed(2)}"/h</div>
          <div style="color:#94a3b8;font-size:9px;">${RISK_LABELS[cp.risk.rain_level]}</div>
        </div>
        <div>
          <div style="color:#64748b;font-size:10px;">Snow</div>
          <div style="color:#f8fafc;font-weight:600;">${cp.weather.snow_in_hr.toFixed(2)}"/h</div>
          <div style="color:#94a3b8;font-size:9px;">${RISK_LABELS[cp.risk.snow_level]}</div>
        </div>
      </div>
      <div style="display:flex;justify-content:space-between;margin-top:7px;font-size:11px;color:#cbd5e1;">
        <span>${cp.weather.condition}</span>
        <span>${cp.weather.temperature_f.toFixed(0)}°F</span>
      </div>
      ${escalatedBlock}
    </div>
  `;
}

function interpolateTruckPosition(
  route: EvaluatedRoute | undefined,
  heatmap: CorridorHeatmap | null,
  forecastHour: number
): [number, number] | null {
  if (!route || !route.checkpoints.length || !heatmap || !heatmap.hours.length) {
    return null;
  }
  const targetIso = heatmap.hours[Math.min(forecastHour, heatmap.hours.length - 1)];
  if (!targetIso) return null;
  const targetMs = new Date(targetIso).getTime();
  const cps = route.checkpoints;
  const startMs = new Date(cps[0].eta_iso).getTime();
  const endMs = new Date(cps[cps.length - 1].eta_iso).getTime();

  if (targetMs < startMs || targetMs > endMs + 1800_000) return null;
  if (targetMs >= endMs) return [cps[cps.length - 1].lon, cps[cps.length - 1].lat];

  for (let i = 0; i < cps.length - 1; i++) {
    const t0 = new Date(cps[i].eta_iso).getTime();
    const t1 = new Date(cps[i + 1].eta_iso).getTime();
    if (targetMs >= t0 && targetMs <= t1) {
      const frac = t1 > t0 ? (targetMs - t0) / (t1 - t0) : 0;
      const lon = cps[i].lon + frac * (cps[i + 1].lon - cps[i].lon);
      const lat = cps[i].lat + frac * (cps[i + 1].lat - cps[i].lat);
      return [lon, lat];
    }
  }
  return [cps[0].lon, cps[0].lat];
}

export function RouteMap({
  origin,
  destination,
  routes,
  selectedRouteId,
  heatmap,
  forecastHour,
  heatmapMetric,
  heatmapVisible,
  focusedCheckpoint,
  onSelectRoute,
  onSelectCheckpoint,
}: RouteMapProps) {
  const containerRef = useRef<HTMLDivElement>(null);
  const mapRef = useRef<maplibregl.Map | null>(null);
  const popupRef = useRef<maplibregl.Popup | null>(null);
  const originMarkerRef = useRef<maplibregl.Marker | null>(null);
  const destMarkerRef = useRef<maplibregl.Marker | null>(null);
  const truckMarkerRef = useRef<maplibregl.Marker | null>(null);

  const [styleVersion, setStyleVersion] = useState(0);
  const mapReady = styleVersion > 0;
  const [mapTheme, setMapTheme] = useState<"dark" | "light">("dark");
  const initialThemeRef = useRef<"dark" | "light">("dark");
  const [showCheckpoints, setShowCheckpoints] = useState(true);

  const selectedRoute = useMemo(
    () => routes.find((r) => r.id === selectedRouteId) ?? routes[0],
    [routes, selectedRouteId]
  );

  // Refs to latest callbacks/data for MapLibre click listeners
  const routesRef = useRef(routes);
  routesRef.current = routes;
  const selectedRouteRef = useRef(selectedRoute);
  selectedRouteRef.current = selectedRoute;
  const onSelectRouteRef = useRef(onSelectRoute);
  onSelectRouteRef.current = onSelectRoute;
  const onSelectCheckpointRef = useRef(onSelectCheckpoint);
  onSelectCheckpointRef.current = onSelectCheckpoint;

  const ensureLayers = (map: maplibregl.Map) => {
    const emptyFC: GeoJSON.FeatureCollection = { type: "FeatureCollection", features: [] };

    if (!map.getSource("heatmap-src")) {
      map.addSource("heatmap-src", { type: "geojson", data: emptyFC });
      map.addLayer({
        id: "weather-heatmap-layer",
        type: "heatmap",
        source: "heatmap-src",
        paint: {
          "heatmap-weight": ["get", "weight"],
          "heatmap-intensity": ["interpolate", ["linear"], ["zoom"], 3, 1.15, 7, 1.5, 11, 2.0],
          "heatmap-radius": ["interpolate", ["linear"], ["zoom"], 3, 28, 6, 48, 9, 76, 12, 105],
          "heatmap-opacity": 0.72,
          "heatmap-color": getHeatmapPaintColor("risk"),
        },
      });
    }

    if (!map.getSource("alt-routes-src")) {
      map.addSource("alt-routes-src", { type: "geojson", data: emptyFC });
      map.addLayer({
        id: "alt-routes-hit",
        type: "line",
        source: "alt-routes-src",
        layout: { "line-join": "round", "line-cap": "round" },
        paint: { "line-color": "transparent", "line-width": 16 },
      });
      map.addLayer({
        id: "alt-routes-line",
        type: "line",
        source: "alt-routes-src",
        layout: { "line-join": "round", "line-cap": "round" },
        paint: {
          "line-color": "#94a3b8",
          "line-width": 3.5,
          "line-opacity": 0.58,
          "line-dasharray": [2.2, 1.8],
        },
      });
    }

    if (!map.getSource("active-route-src")) {
      map.addSource("active-route-src", { type: "geojson", data: emptyFC });
      map.addLayer({
        id: "active-route-casing",
        type: "line",
        source: "active-route-src",
        layout: { "line-join": "round", "line-cap": "round" },
        paint: {
          "line-color": "#020617",
          "line-width": 9,
          "line-opacity": 0.8,
        },
      });
      map.addLayer({
        id: "active-route-line",
        type: "line",
        source: "active-route-src",
        layout: { "line-join": "round", "line-cap": "round" },
        paint: {
          "line-color": [
            "match",
            ["get", "risk_level"],
            "low", RISK_COLORS.low,
            "moderate", RISK_COLORS.moderate,
            "high", RISK_COLORS.high,
            "severe", RISK_COLORS.severe,
            "no_travel", RISK_COLORS.no_travel,
            "#14b8a6",
          ],
          "line-width": 5.5,
          "line-opacity": 0.96,
        },
      });
    }

    if (!map.getSource("checkpoints-src")) {
      map.addSource("checkpoints-src", { type: "geojson", data: emptyFC });
      // Escalated halo ring
      map.addLayer({
        id: "checkpoints-escalated-halo",
        type: "circle",
        source: "checkpoints-src",
        filter: ["==", ["get", "load_escalated"], true],
        paint: {
          "circle-radius": ["interpolate", ["linear"], ["zoom"], 4, 8, 9, 12],
          "circle-color": "rgba(245, 158, 11, 0.25)",
          "circle-stroke-color": "#fbbf24",
          "circle-stroke-width": 1.8,
        },
      });
      // Main checkpoint circles
      map.addLayer({
        id: "checkpoints-circle",
        type: "circle",
        source: "checkpoints-src",
        paint: {
          "circle-radius": ["interpolate", ["linear"], ["zoom"], 4, 4.5, 8, 6.5, 12, 8.5],
          "circle-color": [
            "match",
            ["get", "risk_level"],
            "low", RISK_COLORS.low,
            "moderate", RISK_COLORS.moderate,
            "high", RISK_COLORS.high,
            "severe", RISK_COLORS.severe,
            "no_travel", RISK_COLORS.no_travel,
            "#14b8a6",
          ],
          "circle-stroke-color": "#020617",
          "circle-stroke-width": 2,
        },
      });
    }
  };

  // Initialize MapLibre instance with free, zero-key OpenFreeMap vector tiles
  useEffect(() => {
    if (!containerRef.current) return;

    const map = new maplibregl.Map({
      container: containerRef.current,
      style: BASEMAP_STYLES[initialThemeRef.current],
      center: [-98.5795, 39.8283], // Geographic center of continental US
      zoom: 4,
      attributionControl: false,
    });

    map.addControl(new maplibregl.NavigationControl({ showCompass: false }), "bottom-right");
    map.addControl(new maplibregl.AttributionControl({ compact: true }), "bottom-left");

    map.on("style.load", () => {
      ensureLayers(map);
      setStyleVersion((v) => v + 1);
    });

    map.on("load", () => {
      // Click alternative route to select it
      map.on("click", "alt-routes-hit", (e) => {
        const routeId = e.features?.[0]?.properties?.route_id;
        if (routeId) onSelectRouteRef.current(routeId);
      });
      map.on("mouseenter", "alt-routes-hit", () => {
        map.getCanvas().style.cursor = "pointer";
      });
      map.on("mouseleave", "alt-routes-hit", () => {
        map.getCanvas().style.cursor = "";
      });

      // Click checkpoint to inspect weather & risk popup
      map.on("click", "checkpoints-circle", (e) => {
        const cpIdx = e.features?.[0]?.properties?.cp_index;
        const active = selectedRouteRef.current;
        if (active == null || cpIdx == null) return;
        const cp = active.checkpoints.find((c) => c.index === Number(cpIdx));
        if (!cp) return;
        onSelectCheckpointRef.current(cp);

        popupRef.current?.remove();
        popupRef.current = new maplibregl.Popup({ offset: 14, maxWidth: "280px" })
          .setLngLat([cp.lon, cp.lat])
          .setHTML(buildCheckpointPopupHTML(cp, active.name))
          .addTo(map);
      });

      map.on("mouseenter", "checkpoints-circle", () => {
        map.getCanvas().style.cursor = "pointer";
      });
      map.on("mouseleave", "checkpoints-circle", () => {
        map.getCanvas().style.cursor = "";
      });
    });

    mapRef.current = map;
    return () => {
      popupRef.current?.remove();
      originMarkerRef.current?.remove();
      destMarkerRef.current?.remove();
      truckMarkerRef.current?.remove();
      map.remove();
      mapRef.current = null;
      setStyleVersion(0);
    };
  }, []);

  // Switch between OpenFreeMap Dark and Liberty Light vector styles
  const isFirstThemeRender = useRef(true);
  useEffect(() => {
    if (isFirstThemeRender.current) {
      isFirstThemeRender.current = false;
      return;
    }
    const map = mapRef.current;
    if (!map) return;
    map.setStyle(BASEMAP_STYLES[mapTheme]);
  }, [mapTheme]);

  // Update routes & checkpoint GeoJSON sources whenever routes or selectedRoute changes
  useEffect(() => {
    const map = mapRef.current;
    if (!map || !mapReady) return;

    const altFeatures: GeoJSON.Feature[] = [];
    const activeFeatures: GeoJSON.Feature[] = [];
    const cpFeatures: GeoJSON.Feature[] = [];

    for (const r of routes) {
      if (selectedRoute && r.id === selectedRoute.id) {
        for (const seg of r.risk_segments) {
          activeFeatures.push({
            type: "Feature",
            geometry: { type: "LineString", coordinates: seg.coordinates },
            properties: { route_id: r.id, risk_level: seg.risk_level },
          });
        }
        for (const cp of r.checkpoints) {
          cpFeatures.push({
            type: "Feature",
            geometry: { type: "Point", coordinates: [cp.lon, cp.lat] },
            properties: {
              cp_index: cp.index,
              risk_level: cp.risk.level,
              load_escalated: cp.risk.load_escalated,
            },
          });
        }
      } else {
        altFeatures.push({
          type: "Feature",
          geometry: r.geometry,
          properties: { route_id: r.id, rank: r.rank },
        });
      }
    }

    (map.getSource("alt-routes-src") as maplibregl.GeoJSONSource | undefined)?.setData({
      type: "FeatureCollection",
      features: altFeatures,
    });
    (map.getSource("active-route-src") as maplibregl.GeoJSONSource | undefined)?.setData({
      type: "FeatureCollection",
      features: activeFeatures,
    });
    (map.getSource("checkpoints-src") as maplibregl.GeoJSONSource | undefined)?.setData({
      type: "FeatureCollection",
      features: cpFeatures,
    });
  }, [routes, selectedRoute, mapReady, styleVersion]);

  // Toggle checkpoint dots visibility
  useEffect(() => {
    const map = mapRef.current;
    if (!map || !mapReady) return;
    const vis = showCheckpoints ? "visible" : "none";
    if (map.getLayer("checkpoints-circle")) {
      map.setLayoutProperty("checkpoints-circle", "visibility", vis);
    }
    if (map.getLayer("checkpoints-escalated-halo")) {
      map.setLayoutProperty("checkpoints-escalated-halo", "visibility", vis);
    }
  }, [showCheckpoints, mapReady, styleVersion]);

  // Fit bounds when a new set of routes arrives
  const fitAllRoutes = () => {
    const map = mapRef.current;
    if (!map || !routes.length) return;
    const bounds = new maplibregl.LngLatBounds();
    for (const r of routes) {
      const coords = r.geometry.coordinates;
      const step = Math.max(1, Math.floor(coords.length / 80));
      for (let i = 0; i < coords.length; i += step) {
        bounds.extend(coords[i] as [number, number]);
      }
      if (coords.length) bounds.extend(coords[coords.length - 1] as [number, number]);
    }
    if (!bounds.isEmpty()) {
      map.fitBounds(bounds, { padding: { top: 60, right: 60, bottom: 165, left: 60 }, duration: 750 });
    }
  };

  useEffect(() => {
    if (!mapReady || !routes.length) return;
    fitAllRoutes();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [routes, mapReady]);

  // Origin & Destination pin markers
  useEffect(() => {
    const map = mapRef.current;
    if (!map || !mapReady) return;

    originMarkerRef.current?.remove();
    destMarkerRef.current?.remove();

    if (origin) {
      const el = document.createElement("div");
      el.innerHTML = `<div style="width:16px;height:16px;border-radius:9999px;background:#09090b;border:3px solid #fafafa;box-shadow:0 2px 10px rgba(0,0,0,0.75);"></div>`;
      el.title = `Origin: ${origin.label}`;
      originMarkerRef.current = new maplibregl.Marker({ element: el })
        .setLngLat([origin.lon, origin.lat])
        .addTo(map);
    }

    if (destination) {
      const el = document.createElement("div");
      el.innerHTML = `<div style="width:16px;height:16px;border-radius:4px;background:#e5484d;border:2.5px solid #fafafa;box-shadow:0 2px 10px rgba(0,0,0,0.75);"></div>`;
      el.title = `Destination: ${destination.label}`;
      destMarkerRef.current = new maplibregl.Marker({ element: el })
        .setLngLat([destination.lon, destination.lat])
        .addTo(map);
    }
  }, [origin, destination, mapReady]);

  // 60fps Heatmap Data + Paint Updates on 0-48h slider scrub
  useEffect(() => {
    const map = mapRef.current;
    if (!map || !mapReady) return;

    const src = map.getSource("heatmap-src") as maplibregl.GeoJSONSource | undefined;
    if (src) {
      src.setData(buildHeatmapGeoJSON(heatmap, forecastHour, heatmapMetric));
    }
    if (map.getLayer("weather-heatmap-layer")) {
      map.setLayoutProperty(
        "weather-heatmap-layer",
        "visibility",
        heatmapVisible ? "visible" : "none"
      );
      map.setPaintProperty(
        "weather-heatmap-layer",
        "heatmap-color",
        getHeatmapPaintColor(heatmapMetric)
      );
    }
  }, [heatmap, forecastHour, heatmapMetric, heatmapVisible, mapReady, styleVersion]);

  // Animated Truck Position synced with the 0-48h forecast slider
  useEffect(() => {
    const map = mapRef.current;
    if (!map || !mapReady) return;

    const pos = interpolateTruckPosition(selectedRoute, heatmap, forecastHour);
    if (!pos) {
      truckMarkerRef.current?.remove();
      truckMarkerRef.current = null;
      return;
    }

    if (!truckMarkerRef.current) {
      const el = document.createElement("div");
      el.innerHTML = `<div style="display:flex;align-items:center;justify-content:center;width:26px;height:26px;border-radius:9999px;background:#09090b;border:2px solid #fafafa;box-shadow:0 0 0 4px rgba(250,250,250,0.16),0 4px 14px rgba(0,0,0,0.75);" title="Estimated truck position at forecast hour"><svg width="13" height="13" viewBox="0 0 24 24" fill="none" stroke="#fafafa" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round"><path d="M14 18V6a2 2 0 0 0-2-2H4a2 2 0 0 0-2 2v11a1 1 0 0 0 1 1h2"/><path d="M15 18H9"/><path d="M19 18h2a1 1 0 0 0 1-1v-3.65a1 1 0 0 0-.22-.624l-3.48-4.35A1 1 0 0 0 17.52 8H14"/><circle cx="17" cy="18" r="2"/><circle cx="7" cy="18" r="2"/></svg></div>`;
      truckMarkerRef.current = new maplibregl.Marker({ element: el })
        .setLngLat(pos)
        .addTo(map);
    } else {
      truckMarkerRef.current.setLngLat(pos);
    }
  }, [selectedRoute, heatmap, forecastHour, mapReady]);

  // Fly to & open popup when a checkpoint is clicked from the sidebar timeline
  useEffect(() => {
    const map = mapRef.current;
    if (!map || !mapReady || !focusedCheckpoint || !selectedRoute) return;

    map.flyTo({
      center: [focusedCheckpoint.lon, focusedCheckpoint.lat],
      zoom: Math.max(map.getZoom(), 7.5),
      duration: 600,
    });

    popupRef.current?.remove();
    popupRef.current = new maplibregl.Popup({ offset: 14, maxWidth: "280px" })
      .setLngLat([focusedCheckpoint.lon, focusedCheckpoint.lat])
      .setHTML(buildCheckpointPopupHTML(focusedCheckpoint, selectedRoute.name))
      .addTo(map);
  }, [focusedCheckpoint, selectedRoute, mapReady]);

  return (
    <div className="relative h-full w-full">
      <div ref={containerRef} className="h-full w-full" />

      {/* Top-Right Unified Segmented Map Toolbar */}
      <div className="pointer-events-auto absolute right-3 top-3 z-10 inline-flex items-center divide-x divide-zinc-800/90 overflow-hidden rounded-lg border border-zinc-800/90 bg-zinc-950/88 shadow-xl backdrop-blur-xl">
        <button
          type="button"
          onClick={() => setShowCheckpoints((v) => !v)}
          className={`flex items-center gap-1.5 px-2.5 py-1.5 text-[11px] font-medium transition ${
            showCheckpoints
              ? "text-zinc-100 hover:bg-zinc-900"
              : "text-zinc-500 hover:bg-zinc-900 hover:text-zinc-300"
          }`}
          title="Toggle checkpoint dots"
        >
          <Layers className="h-3.5 w-3.5" />
          <span className="hidden sm:inline">Points</span>
        </button>

        {routes.length > 0 && (
          <button
            type="button"
            onClick={fitAllRoutes}
            className="flex items-center gap-1.5 px-2.5 py-1.5 text-[11px] font-medium text-zinc-300 transition hover:bg-zinc-900 hover:text-white"
            title="Fit all 3 routes in view"
          >
            <Crosshair className="h-3.5 w-3.5" />
            <span className="hidden sm:inline">Fit</span>
          </button>
        )}

        <button
          type="button"
          onClick={() => setMapTheme((t) => (t === "dark" ? "light" : "dark"))}
          className="flex items-center justify-center px-2.5 py-1.5 text-zinc-300 transition hover:bg-zinc-900 hover:text-white"
          title="Switch Dark / Light map"
        >
          {mapTheme === "dark" ? <Sun className="h-3.5 w-3.5" /> : <Moon className="h-3.5 w-3.5" />}
        </button>
      </div>

      {/* Top-Left Minimal Risk Scale Strip */}
      {routes.length > 0 && (
        <div className="pointer-events-none absolute left-3 top-3 z-10 hidden items-center gap-3 rounded-lg border border-zinc-800/90 bg-zinc-950/85 px-3 py-1.5 text-[10px] font-medium text-zinc-300 shadow-xl backdrop-blur-xl md:flex">
          {(["low", "moderate", "high", "severe", "no_travel"] as RiskLevel[]).map((lvl) => (
            <span key={lvl} className="inline-flex items-center gap-1.5">
              <span
                className="h-2 w-2 rounded-full"
                style={{ backgroundColor: RISK_COLORS[lvl] }}
              />
              {RISK_LABELS[lvl]}
            </span>
          ))}
        </div>
      )}
    </div>
  );
}
