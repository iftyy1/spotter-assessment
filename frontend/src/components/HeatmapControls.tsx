import { Eye, EyeOff, Pause, Play } from "lucide-react";
import type { CorridorHeatmap, HeatmapMetric } from "../types/routing";
import { formatEtaFull } from "../utils/formatters";

interface HeatmapControlsProps {
  heatmap: CorridorHeatmap;
  forecastHour: number;
  isPlaying: boolean;
  metric: HeatmapMetric;
  visible: boolean;
  onChangeHour: (hour: number) => void;
  onTogglePlay: () => void;
  onReset: () => void;
  onChangeMetric: (metric: HeatmapMetric) => void;
  onToggleVisible: () => void;
}

const METRICS: {
  id: HeatmapMetric;
  label: string;
  gradient: string;
  scaleText: string;
}[] = [
  {
    id: "risk",
    label: "Risk",
    gradient: "linear-gradient(90deg, #10b981, #eab308, #f97316, #ef4444, #d946ef)",
    scaleText: "Low → No Travel",
  },
  {
    id: "wind",
    label: "Wind",
    gradient: "linear-gradient(90deg, #0ea5e9, #38bdf8, #f59e0b, #ef4444, #d946ef)",
    scaleText: "0 → 55+ mph",
  },
  {
    id: "rain",
    label: "Rain",
    gradient: "linear-gradient(90deg, #1d4ed8, #38bdf8, #facc15, #ef4444)",
    scaleText: "0 → 1.0+ in/h",
  },
  {
    id: "snow",
    label: "Snow",
    gradient: "linear-gradient(90deg, #6366f1, #a5b4fc, #e879f9, #ffffff)",
    scaleText: "0 → 3.0+ in/h",
  },
];

const TICKS = [0, 12, 24, 36, 48];

export function HeatmapControls({
  heatmap,
  forecastHour,
  isPlaying,
  metric,
  visible,
  onChangeHour,
  onTogglePlay,
  onReset,
  onChangeMetric,
  onToggleVisible,
}: HeatmapControlsProps) {
  const maxHour = Math.max(1, heatmap.hours.length - 1);
  const currentIso = heatmap.hours[forecastHour] ?? heatmap.hours[0];
  const activeMeta = METRICS.find((m) => m.id === metric) ?? METRICS[0];
  const pct = (forecastHour / maxHour) * 100;

  return (
    <div className="pointer-events-auto w-full max-w-[680px] overflow-hidden rounded-xl border border-zinc-800/90 bg-zinc-950/88 shadow-2xl backdrop-blur-xl">
      <div className="flex flex-wrap items-center gap-3 px-3.5 py-2.5">
        {/* Play / Pause */}
        <button
          type="button"
          onClick={onTogglePlay}
          className="flex h-8 w-8 shrink-0 items-center justify-center rounded-full bg-zinc-100 text-zinc-950 transition hover:bg-white"
          title={isPlaying ? "Pause forecast" : "Play 48h forecast"}
        >
          {isPlaying ? (
            <Pause className="h-3.5 w-3.5 fill-current" />
          ) : (
            <Play className="h-3.5 w-3.5 translate-x-[1px] fill-current" />
          )}
        </button>

        {/* Timestamp & Scrubber */}
        <div className="min-w-[200px] flex-1">
          <div className="mb-1.5 flex items-baseline justify-between gap-2">
            <div className="flex items-baseline gap-2">
              <span className="text-xs font-medium text-zinc-100">
                {currentIso ? formatEtaFull(currentIso) : "Departure"}
              </span>
              <button
                type="button"
                onClick={onReset}
                title="Reset to departure (T+0h)"
                className="font-mono-num text-[11px] text-zinc-400 transition hover:text-zinc-100"
              >
                T+{forecastHour}h
              </button>
            </div>
            <span className="hidden text-[10px] text-zinc-500 sm:inline">
              {activeMeta.scaleText}
            </span>
          </div>

          {/* Precision track + progress fill + range input */}
          <div className="relative flex h-4 items-center">
            <div className="pointer-events-none h-[3px] w-full overflow-hidden rounded-full bg-zinc-800">
              <div
                className="h-full bg-zinc-200"
                style={{ width: `${pct}%` }}
              />
            </div>
            <input
              type="range"
              min={0}
              max={maxHour}
              step={1}
              value={forecastHour}
              onChange={(e) => onChangeHour(Number(e.target.value))}
              aria-label="Forecast hour offset"
              className="radar-scrubber absolute inset-0 w-full"
            />
          </div>

          {/* Subtle hour ticks */}
          <div className="font-mono-num mt-0.5 flex justify-between text-[9px] text-zinc-500">
            {TICKS.map((t) => (
              <span key={t}>+{t}h</span>
            ))}
          </div>
        </div>

        {/* Layer Segmented Switcher + Visibility */}
        <div className="flex shrink-0 items-center gap-1.5 border-l border-zinc-800/80 pl-3">
          <div className="inline-flex rounded-lg border border-zinc-800 bg-zinc-900/90 p-0.5">
            {METRICS.map((m) => (
              <button
                key={m.id}
                type="button"
                onClick={() => onChangeMetric(m.id)}
                className={`rounded-md px-2 py-1 text-[11px] font-medium transition ${
                  m.id === metric
                    ? "bg-zinc-100 text-zinc-950"
                    : "text-zinc-400 hover:text-zinc-200"
                }`}
              >
                {m.label}
              </button>
            ))}
          </div>

          <button
            type="button"
            onClick={onToggleVisible}
            className={`flex h-7 w-7 items-center justify-center rounded-lg border transition ${
              visible
                ? "border-zinc-700 bg-zinc-900 text-zinc-200"
                : "border-zinc-800 bg-zinc-950 text-zinc-500 hover:text-zinc-300"
            }`}
            title={visible ? "Hide heatmap layer" : "Show heatmap layer"}
          >
            {visible ? <Eye className="h-3.5 w-3.5" /> : <EyeOff className="h-3.5 w-3.5" />}
          </button>
        </div>
      </div>

      {/* Integrated 2px color ramp strip along the bottom edge */}
      <div
        className="h-[2px] w-full opacity-85"
        style={{ background: visible ? activeMeta.gradient : "transparent" }}
      />
    </div>
  );
}
