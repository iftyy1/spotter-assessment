import { AlertTriangle } from "lucide-react";
import type {
  EvaluatedRoute,
  RiskLevel,
  TripRecommendation,
} from "../types/routing";
import {
  formatDuration,
  formatEtaShort,
  RISK_COLORS,
} from "../utils/formatters";

interface RouteSummaryListProps {
  routes: EvaluatedRoute[];
  recommendation: TripRecommendation;
  selectedRouteId: string;
  onSelectRoute: (routeId: string) => void;
}

const RISK_ORDER: RiskLevel[] = ["low", "moderate", "high", "severe", "no_travel"];

export function RouteSummaryList({
  routes,
  recommendation,
  selectedRouteId,
  onSelectRoute,
}: RouteSummaryListProps) {
  return (
    <div>
      {/* Concise Recommendation Header */}
      <div
        className={`border-b px-4 py-3 text-xs ${
          recommendation.all_routes_no_travel
            ? "border-fuchsia-500/30 bg-fuchsia-950/25 text-fuchsia-200"
            : "border-zinc-800/80 bg-zinc-900/40 text-zinc-300"
        }`}
      >
        {recommendation.all_routes_no_travel && (
          <div className="mb-1 flex items-center gap-1.5 font-semibold text-fuchsia-300">
            <AlertTriangle className="h-3.5 w-3.5" />
            All routes cross No Travel conditions
          </div>
        )}
        <p className="leading-relaxed text-zinc-300">{recommendation.reason}</p>
      </div>

      {/* Precision Route Rows */}
      <div className="divide-y divide-zinc-800/75">
        {routes.map((route) => {
          const isSelected = route.id === selectedRouteId;
          const s = route.summary;
          const totalMi = Math.max(0.1, s.total_distance_miles);

          return (
            <button
              key={route.id}
              type="button"
              onClick={() => onSelectRoute(route.id)}
              className={`relative w-full px-4 py-3.5 text-left transition ${
                isSelected ? "bg-zinc-900/90" : "hover:bg-zinc-900/45"
              }`}
            >
              {/* Crisp 3px left selection bar */}
              <span
                className={`absolute bottom-0 left-0 top-0 w-[3px] transition ${
                  isSelected ? "bg-zinc-100" : "bg-transparent"
                }`}
              />

              {/* Top row: Travel time + Distance + Status pill */}
              <div className="flex items-baseline justify-between gap-2">
                <div className="flex items-baseline gap-2">
                  <span className="font-mono-num text-[15px] font-semibold tracking-tight text-zinc-100">
                    {formatDuration(s.total_duration_seconds)}
                  </span>
                  <span className="font-mono-num text-xs text-zinc-400">
                    {s.total_distance_miles.toFixed(0)} mi
                  </span>
                </div>

                <div className="flex items-center gap-1.5">
                  {route.is_recommended && (
                    <span className="rounded bg-emerald-500/15 px-1.5 py-0.5 text-[10px] font-semibold text-emerald-400">
                      Recommended
                    </span>
                  )}
                  {s.has_no_travel && (
                    <span className="rounded bg-fuchsia-500/20 px-1.5 py-0.5 text-[10px] font-semibold text-fuchsia-300">
                      No Travel
                    </span>
                  )}
                  {!route.is_recommended && !s.has_no_travel && (
                    <span className="font-mono-num text-[11px] text-zinc-500">
                      #{route.rank}
                    </span>
                  )}
                </div>
              </div>

              {/* Corridor + Arrival ETA */}
              <div className="mt-0.5 flex items-center justify-between gap-2 text-xs text-zinc-400">
                <span className="truncate">
                  <span className="text-zinc-300">{route.name}</span> · {route.via_label}
                </span>
                <span className="shrink-0 text-[11px] text-zinc-500">
                  ETA {formatEtaShort(route.arrival_iso)}
                </span>
              </div>

              {/* Thin 3px proportional risk bar */}
              <div className="mt-2.5 flex h-[3px] w-full overflow-hidden rounded-full bg-zinc-800">
                {RISK_ORDER.map((lvl) => {
                  const mi = s.miles_by_risk[lvl] ?? 0;
                  if (mi <= 0) return null;
                  const pct = (mi / totalMi) * 100;
                  return (
                    <div
                      key={lvl}
                      style={{
                        width: `${Math.max(pct, 2)}%`,
                        backgroundColor: RISK_COLORS[lvl],
                      }}
                    />
                  );
                })}
              </div>

              {/* Single-line crisp telemetry strip */}
              <div className="font-mono-num mt-2 flex flex-wrap items-center gap-x-3 gap-y-1 text-[11px] text-zinc-400">
                <span>
                  <strong
                    className={
                      s.severe_miles > 0 ? "text-red-400" : "font-medium text-zinc-300"
                    }
                  >
                    {s.severe_miles.toFixed(0)}
                  </strong>{" "}
                  sev mi
                </span>
                <span>
                  <strong
                    className={
                      s.high_miles > 0 ? "text-orange-400" : "font-medium text-zinc-300"
                    }
                  >
                    {s.high_miles.toFixed(0)}
                  </strong>{" "}
                  high mi
                </span>
                <span>
                  avg{" "}
                  <strong className="font-medium text-zinc-200">
                    {s.average_risk.toFixed(2)}
                  </strong>
                </span>
                <span className="ml-auto text-zinc-500">
                  peak {s.peak_wind_mph.toFixed(0)} mph
                  {s.peak_snow_in_hr > 0 ? ` · ${s.peak_snow_in_hr.toFixed(1)}" snow` : ""}
                  {s.peak_rain_in_hr >= 0.05 ? ` · ${s.peak_rain_in_hr.toFixed(2)}" rain` : ""}
                </span>
              </div>

              {s.load_escalated_checkpoints > 0 && (
                <div className="mt-1.5 text-[11px] text-amber-400/90">
                  {s.load_escalated_checkpoints} checkpoint
                  {s.load_escalated_checkpoints > 1 ? "s" : ""} escalated by load weight
                </div>
              )}

              {!route.is_recommended && route.recommendation_note && (
                <p className="mt-1 text-[11px] text-zinc-500">
                  {route.recommendation_note}
                </p>
              )}
            </button>
          );
        })}
      </div>
    </div>
  );
}
