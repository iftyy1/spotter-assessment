import type { Checkpoint, EvaluatedRoute } from "../types/routing";
import { formatEtaFull, RISK_COLORS } from "../utils/formatters";

interface CheckpointTimelineProps {
  route: EvaluatedRoute;
  focusedCheckpointIndex: number | null;
  onFocusCheckpoint: (cp: Checkpoint) => void;
}

export function CheckpointTimeline({
  route,
  focusedCheckpointIndex,
  onFocusCheckpoint,
}: CheckpointTimelineProps) {
  return (
    <div className="divide-y divide-zinc-800/70">
      <div className="flex items-center justify-between bg-zinc-900/40 px-4 py-2 text-[11px] text-zinc-400">
        <span>
          {route.name} · {route.checkpoints.length} checkpoints
        </span>
        <span className="text-zinc-500">Click row to inspect</span>
      </div>

      {route.checkpoints.map((cp) => {
        const isFocused = focusedCheckpointIndex === cp.index;
        const dotColor = RISK_COLORS[cp.risk.level];

        return (
          <button
            key={cp.index}
            type="button"
            onClick={() => onFocusCheckpoint(cp)}
            className={`relative flex w-full items-start gap-3 px-4 py-2.5 text-left transition ${
              isFocused ? "bg-zinc-900" : "hover:bg-zinc-900/50"
            }`}
          >
            <span
              className={`absolute bottom-0 left-0 top-0 w-[3px] ${
                isFocused ? "bg-zinc-100" : "bg-transparent"
              }`}
            />

            <span
              className="mt-1.5 h-2 w-2 shrink-0 rounded-full"
              style={{ backgroundColor: dotColor }}
            />

            <div className="min-w-0 flex-1">
              <div className="flex items-baseline justify-between gap-2">
                <div className="flex items-baseline gap-2">
                  <span className="font-mono-num text-xs font-semibold text-zinc-100">
                    Mi {cp.distance_miles.toFixed(0)}
                  </span>
                  <span className="text-[11px] text-zinc-500">
                    {formatEtaFull(cp.eta_iso)}
                  </span>
                </div>
                <span
                  className="text-[11px] font-medium"
                  style={{ color: dotColor }}
                >
                  {cp.risk.label}
                </span>
              </div>

              <div className="font-mono-num mt-0.5 flex flex-wrap items-center gap-x-3 text-[11px] text-zinc-400">
                <span>{cp.weather.wind_mph.toFixed(0)} mph wind</span>
                <span>{cp.weather.rain_in_hr.toFixed(2)}&quot; rain</span>
                <span>{cp.weather.snow_in_hr.toFixed(1)}&quot; snow</span>
                <span className="ml-auto font-sans text-zinc-500">
                  {cp.weather.temperature_f.toFixed(0)}°F
                </span>
              </div>

              {cp.risk.load_escalated && cp.risk.escalation_reason && (
                <p className="mt-1 text-[10px] text-amber-400/90">
                  {cp.risk.escalation_reason}
                </p>
              )}
            </div>
          </button>
        );
      })}
    </div>
  );
}
