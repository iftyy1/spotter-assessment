import { useEffect, useMemo, useState } from "react";
import { AlertCircle } from "lucide-react";
import { planTripRoutes } from "./api/client";
import { CheckpointTimeline } from "./components/CheckpointTimeline";
import { HeatmapControls } from "./components/HeatmapControls";
import { RiskRulesModal } from "./components/RiskRulesModal";
import { RouteMap } from "./components/RouteMap";
import { RouteSummaryList } from "./components/RouteSummaryList";
import { TripPlannerForm } from "./components/TripPlannerForm";
import type {
  Checkpoint,
  HeatmapMetric,
  PlanRoutePayload,
  PlanRouteResponse,
} from "./types/routing";

const SAMPLE_CORRIDORS = [
  {
    label: "Denver → Kansas City",
    origin: { text: "Denver, CO", lat: 39.7392, lon: -104.9903 },
    dest: { text: "Kansas City, MO", lat: 39.0997, lon: -94.5786 },
  },
  {
    label: "Chicago → Minneapolis",
    origin: { text: "Chicago, IL", lat: 41.8781, lon: -87.6298 },
    dest: { text: "Minneapolis, MN", lat: 44.9778, lon: -93.265 },
  },
  {
    label: "Seattle → Salt Lake City",
    origin: { text: "Seattle, WA", lat: 47.6062, lon: -122.3321 },
    dest: { text: "Salt Lake City, UT", lat: 40.7608, lon: -111.891 },
  },
];

export function App() {
  const [tripData, setTripData] = useState<PlanRouteResponse | null>(null);
  const [selectedRouteId, setSelectedRouteId] = useState<string | null>(null);
  const [focusedCheckpoint, setFocusedCheckpoint] = useState<Checkpoint | null>(null);
  const [sidebarTab, setSidebarTab] = useState<"routes" | "checkpoints">("routes");
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [rulesOpen, setRulesOpen] = useState(false);
  const [selectedPreset, setSelectedPreset] = useState<(typeof SAMPLE_CORRIDORS)[number] | null>(
    null
  );

  // 0-48h Weather Heatmap Playback State
  const [forecastHour, setForecastHour] = useState(0);
  const [isPlaying, setIsPlaying] = useState(false);
  const [heatmapMetric, setHeatmapMetric] = useState<HeatmapMetric>("risk");
  const [heatmapVisible, setHeatmapVisible] = useState(true);

  const selectedRoute = useMemo(() => {
    if (!tripData) return null;
    return (
      tripData.routes.find((r) => r.id === selectedRouteId) ??
      tripData.routes[0] ??
      null
    );
  }, [tripData, selectedRouteId]);

  useEffect(() => {
    if (!isPlaying || !tripData?.heatmap?.hours.length) return;
    const maxHour = tripData.heatmap.hours.length - 1;
    const id = window.setInterval(() => {
      setForecastHour((prev) => (prev >= maxHour ? 0 : prev + 1));
    }, 320);
    return () => window.clearInterval(id);
  }, [isPlaying, tripData]);

  const handlePlanSubmit = async (payload: PlanRoutePayload) => {
    setLoading(true);
    setError(null);
    setIsPlaying(false);
    setFocusedCheckpoint(null);

    try {
      const result = await planTripRoutes(payload);
      setTripData(result);
      setSelectedRouteId(result.recommendation.recommended_route_id);
      setForecastHour(0);
      setSidebarTab("routes");
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to plan trip routes.");
    } finally {
      setLoading(false);
    }
  };

  return (
    <div className="flex h-screen w-screen flex-col overflow-hidden bg-[#09090B] text-zinc-100 lg:flex-row">
      {/* Left Dispatch Panel */}
      <aside className="flex h-[50vh] w-full shrink-0 flex-col border-b border-zinc-800/90 bg-[#09090B] lg:h-full lg:w-[396px] lg:border-b-0 lg:border-r xl:w-[416px]">
        {/* Minimal Spotter Brand Bar */}
        <header className="flex shrink-0 items-center justify-between border-b border-zinc-800/80 px-4 py-3">
          <div className="flex items-center gap-2.5">
            {/* Spotter 3-dot mark from brand PDF */}
            <svg width="22" height="14" viewBox="0 0 22 14" fill="none" aria-hidden="true">
              <circle cx="4" cy="4" r="3.2" fill="#E5484D" />
              <circle cx="4" cy="10.8" r="2.2" fill="#2DD4BF" />
              <circle cx="11" cy="10.8" r="2.2" fill="#E4E4E7" />
              <circle cx="17.5" cy="10.8" r="2.2" fill="#E4E4E7" />
            </svg>
            <div className="flex items-baseline gap-2">
              <span className="text-[15px] font-semibold tracking-tight text-zinc-100">
                spotter
              </span>
              <span className="text-xs text-zinc-500">Weather Routing</span>
            </div>
          </div>

          <button
            type="button"
            onClick={() => setRulesOpen(true)}
            className="rounded-md border border-zinc-800 bg-zinc-900/80 px-2.5 py-1 text-[11px] font-medium text-zinc-300 transition hover:border-zinc-700 hover:text-white"
          >
            Risk rules
          </button>
        </header>

        {/* Scrollable Body */}
        <div className="flex-1 overflow-y-auto">
          <TripPlannerForm
            loading={loading}
            onSubmit={handlePlanSubmit}
            externalPreset={selectedPreset}
          />

          {error && (
            <div className="mx-4 mt-3 flex items-start gap-2 rounded-lg border border-red-500/35 bg-red-950/30 p-3 text-xs text-red-200">
              <AlertCircle className="mt-0.5 h-3.5 w-3.5 shrink-0 text-red-400" />
              <span>{error}</span>
            </div>
          )}

          {tripData && selectedRoute ? (
            <>
              <div className="sticky top-0 z-10 grid grid-cols-2 border-b border-zinc-800/80 bg-[#09090B]/95 px-4 pt-2.5 backdrop-blur">
                <button
                  type="button"
                  onClick={() => setSidebarTab("routes")}
                  className={`border-b-2 pb-2 text-xs font-medium transition ${
                    sidebarTab === "routes"
                      ? "border-zinc-100 text-zinc-100"
                      : "border-transparent text-zinc-500 hover:text-zinc-300"
                  }`}
                >
                  Routes ({tripData.routes.length})
                </button>
                <button
                  type="button"
                  onClick={() => setSidebarTab("checkpoints")}
                  className={`border-b-2 pb-2 text-xs font-medium transition ${
                    sidebarTab === "checkpoints"
                      ? "border-zinc-100 text-zinc-100"
                      : "border-transparent text-zinc-500 hover:text-zinc-300"
                  }`}
                >
                  Checkpoints ({selectedRoute.checkpoints.length})
                </button>
              </div>

              {sidebarTab === "routes" ? (
                <RouteSummaryList
                  routes={tripData.routes}
                  recommendation={tripData.recommendation}
                  selectedRouteId={selectedRoute.id}
                  onSelectRoute={(id) => {
                    setSelectedRouteId(id);
                    setFocusedCheckpoint(null);
                  }}
                />
              ) : (
                <CheckpointTimeline
                  route={selectedRoute}
                  focusedCheckpointIndex={focusedCheckpoint?.index ?? null}
                  onFocusCheckpoint={(cp) => setFocusedCheckpoint(cp)}
                />
              )}
            </>
          ) : (
            !loading && (
              <div className="px-4 py-6">
                <p className="text-xs leading-relaxed text-zinc-400">
                  Compare 3 highway options scored against ETA-synced hourly wind,
                  rain, snow, and load weight thresholds.
                </p>
                <div className="mt-4">
                  <div className="mb-2 text-[11px] font-medium text-zinc-500">
                    Sample corridors
                  </div>
                  <div className="space-y-1">
                    {SAMPLE_CORRIDORS.map((preset) => (
                      <button
                        key={preset.label}
                        type="button"
                        onClick={() => setSelectedPreset({ ...preset })}
                        className="flex w-full items-center justify-between rounded-md px-2.5 py-1.5 text-left text-xs text-zinc-300 transition hover:bg-zinc-900 hover:text-white"
                      >
                        <span>{preset.label}</span>
                        <span className="text-[11px] text-zinc-600">Load</span>
                      </button>
                    ))}
                  </div>
                </div>
              </div>
            )
          )}
        </div>
      </aside>

      {/* Full-Bleed Map + Refined HUDs */}
      <main className="relative flex-1 bg-zinc-950">
        <RouteMap
          origin={tripData?.trip.origin ?? null}
          destination={tripData?.trip.destination ?? null}
          routes={tripData?.routes ?? []}
          selectedRouteId={selectedRoute?.id ?? null}
          heatmap={tripData?.heatmap ?? null}
          forecastHour={forecastHour}
          heatmapMetric={heatmapMetric}
          heatmapVisible={heatmapVisible}
          focusedCheckpoint={focusedCheckpoint}
          onSelectRoute={(id) => {
            setSelectedRouteId(id);
            setFocusedCheckpoint(null);
          }}
          onSelectCheckpoint={(cp) => setFocusedCheckpoint(cp)}
        />

        {tripData?.heatmap && tripData.heatmap.hours.length > 0 && (
          <div className="pointer-events-none absolute bottom-4 left-3 right-3 z-10 flex justify-center">
            <HeatmapControls
              heatmap={tripData.heatmap}
              forecastHour={forecastHour}
              isPlaying={isPlaying}
              metric={heatmapMetric}
              visible={heatmapVisible}
              onChangeHour={(h) => {
                setIsPlaying(false);
                setForecastHour(h);
              }}
              onTogglePlay={() => setIsPlaying((p) => !p)}
              onReset={() => {
                setIsPlaying(false);
                setForecastHour(0);
              }}
              onChangeMetric={setHeatmapMetric}
              onToggleVisible={() => setHeatmapVisible((v) => !v)}
            />
          </div>
        )}
      </main>

      <RiskRulesModal open={rulesOpen} onClose={() => setRulesOpen(false)} />
    </div>
  );
}

export default App;
