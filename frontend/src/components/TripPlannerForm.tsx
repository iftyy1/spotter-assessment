import { useEffect, useRef, useState } from "react";
import { ArrowUpDown, Loader2 } from "lucide-react";
import { searchLocations } from "../api/client";
import type {
  GeocodeResult,
  PlanRoutePayload,
  SampleIntervalMiles,
} from "../types/routing";
import { toLocalDateTimeInputValue } from "../utils/formatters";

interface TripPlannerFormProps {
  loading: boolean;
  onSubmit: (payload: PlanRoutePayload) => void;
  externalPreset?: {
    origin: { text: string; lat: number; lon: number };
    dest: { text: string; lat: number; lon: number };
  } | null;
}

export interface LocationFieldState {
  text: string;
  lat: number | null;
  lon: number | null;
}

function InlineLocationInput({
  id,
  placeholder,
  value,
  onChange,
}: {
  id: string;
  placeholder: string;
  value: LocationFieldState;
  onChange: (next: LocationFieldState) => void;
}) {
  const [suggestions, setSuggestions] = useState<GeocodeResult[]>([]);
  const [open, setOpen] = useState(false);
  const [searching, setSearching] = useState(false);
  const wrapperRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    const handleOutside = (e: MouseEvent) => {
      if (wrapperRef.current && !wrapperRef.current.contains(e.target as Node)) {
        setOpen(false);
      }
    };
    document.addEventListener("mousedown", handleOutside);
    return () => document.removeEventListener("mousedown", handleOutside);
  }, []);

  useEffect(() => {
    if (!open || value.text.trim().length < 2 || value.lat !== null) return;
    const controller = new AbortController();
    const timer = window.setTimeout(async () => {
      setSearching(true);
      try {
        const res = await searchLocations(value.text, controller.signal);
        setSuggestions(res);
      } catch {
        // aborted
      } finally {
        setSearching(false);
      }
    }, 250);

    return () => {
      window.clearTimeout(timer);
      controller.abort();
    };
  }, [value.text, value.lat, open]);

  return (
    <div ref={wrapperRef} className="relative flex-1">
      <input
        id={id}
        type="text"
        value={value.text}
        onFocus={() => setOpen(true)}
        onChange={(e) => {
          onChange({ text: e.target.value, lat: null, lon: null });
          setOpen(true);
        }}
        placeholder={placeholder}
        required
        autoComplete="off"
        className="w-full bg-transparent py-2.5 pr-7 text-[13px] text-zinc-100 placeholder-zinc-500 outline-none"
      />
      {searching && (
        <Loader2 className="pointer-events-none absolute right-1 top-1/2 h-3.5 w-3.5 -translate-y-1/2 animate-spin text-zinc-400" />
      )}

      {open && suggestions.length > 0 && value.lat === null && (
        <ul className="absolute -left-8 right-0 z-40 mt-1 max-h-52 overflow-y-auto rounded-lg border border-zinc-800 bg-zinc-950/98 py-1 shadow-2xl backdrop-blur-xl">
          {suggestions.map((item, idx) => (
            <li key={`${item.lat}-${item.lon}-${idx}`}>
              <button
                type="button"
                onClick={() => {
                  onChange({ text: item.label, lat: item.lat, lon: item.lon });
                  setSuggestions([]);
                  setOpen(false);
                }}
                className="flex w-full items-center justify-between gap-2 px-3 py-2 text-left text-xs text-zinc-200 transition hover:bg-zinc-900"
              >
                <span className="truncate">{item.label}</span>
              </button>
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}

export function TripPlannerForm({
  loading,
  onSubmit,
  externalPreset,
}: TripPlannerFormProps) {
  const defaultDep = () => {
    const d = new Date(Date.now() + 60 * 60 * 1000);
    d.setMinutes(0, 0, 0);
    return toLocalDateTimeInputValue(d);
  };

  const [origin, setOrigin] = useState<LocationFieldState>({
    text: "Denver, CO",
    lat: 39.7392,
    lon: -104.9903,
  });
  const [destination, setDestination] = useState<LocationFieldState>({
    text: "Kansas City, MO",
    lat: 39.0997,
    lon: -94.5786,
  });
  const [departureLocal, setDepartureLocal] = useState<string>(defaultDep);
  const [loadWeight, setLoadWeight] = useState<number>(45000);
  const [intervalMiles, setIntervalMiles] = useState<SampleIntervalMiles>(25);

  useEffect(() => {
    if (!externalPreset) return;
    setOrigin(externalPreset.origin);
    setDestination(externalPreset.dest);
  }, [externalPreset]);

  const handleSwap = () => {
    setOrigin(destination);
    setDestination(origin);
  };

  const handleSubmit = (e: React.FormEvent) => {
    e.preventDefault();
    if (!origin.text.trim() || !destination.text.trim()) return;
    const depDate = new Date(departureLocal);
    const isoDep = Number.isNaN(depDate.getTime())
      ? new Date().toISOString()
      : depDate.toISOString();

    onSubmit({
      origin: origin.text.trim(),
      destination: destination.text.trim(),
      origin_lat: origin.lat,
      origin_lon: origin.lon,
      destination_lat: destination.lat,
      destination_lon: destination.lon,
      departure_time: isoDep,
      load_weight_lbs: Number.isFinite(loadWeight) ? Math.max(0, loadWeight) : 0,
      sample_interval_miles: intervalMiles,
    });
  };

  const loadRuleStatus =
    loadWeight > 40000
      ? { active: true, text: ">40k lb active · 35–44 mph → Severe · 45–54 mph → No Travel" }
      : loadWeight > 30000
      ? { active: true, text: ">30k lb active · 45–54 mph wind → No Travel" }
      : { active: false, text: "Standard wind limits · ≥55 mph → No Travel" };

  return (
    <form onSubmit={handleSubmit} className="space-y-3 border-b border-zinc-800/80 px-4 py-3.5">
      {/* Unified Route Box with Connector Rail */}
      <div className="flex items-stretch rounded-lg border border-zinc-800 bg-zinc-900/70 transition focus-within:border-zinc-600">
        {/* Vertical A->B connector */}
        <div className="flex w-8 shrink-0 flex-col items-center justify-center py-3">
          <span className="h-2 w-2 rounded-full border-[1.5px] border-zinc-300 bg-zinc-950" />
          <span className="my-1 h-5 w-px border-l border-dashed border-zinc-700" />
          <span className="h-2 w-2 rounded-[2px] bg-[#E5484D]" />
        </div>

        <div className="min-w-0 flex-1 divide-y divide-zinc-800/80">
          <InlineLocationInput
            id="origin-input"
            placeholder="Origin city or address"
            value={origin}
            onChange={setOrigin}
          />
          <InlineLocationInput
            id="dest-input"
            placeholder="Destination city or address"
            value={destination}
            onChange={setDestination}
          />
        </div>

        <div className="flex items-center border-l border-zinc-800/80 px-1.5">
          <button
            type="button"
            onClick={handleSwap}
            title="Swap origin and destination"
            className="flex h-7 w-7 items-center justify-center rounded-md text-zinc-500 transition hover:bg-zinc-800 hover:text-zinc-200"
          >
            <ArrowUpDown className="h-3.5 w-3.5" />
          </button>
        </div>
      </div>

      {/* Departure & Load Weight */}
      <div className="grid grid-cols-2 gap-2">
        <div>
          <label
            htmlFor="departure-input"
            className="mb-1 block text-[11px] font-medium text-zinc-400"
          >
            Departure
          </label>
          <input
            id="departure-input"
            type="datetime-local"
            value={departureLocal}
            onChange={(e) => setDepartureLocal(e.target.value)}
            required
            className="w-full rounded-lg border border-zinc-800 bg-zinc-900/70 px-2.5 py-2 text-xs text-zinc-100 outline-none transition focus:border-zinc-600 [color-scheme:dark]"
          />
        </div>

        <div>
          <label
            htmlFor="weight-input"
            className="mb-1 block text-[11px] font-medium text-zinc-400"
          >
            Load weight
          </label>
          <div className="relative">
            <input
              id="weight-input"
              type="number"
              min={0}
              max={200000}
              step={1000}
              value={loadWeight}
              onChange={(e) => setLoadWeight(Number(e.target.value))}
              required
              className="font-mono-num w-full rounded-lg border border-zinc-800 bg-zinc-900/70 py-2 pl-2.5 pr-9 text-xs text-zinc-100 outline-none transition focus:border-zinc-600"
            />
            <span className="pointer-events-none absolute right-2.5 top-1/2 -translate-y-1/2 text-[11px] text-zinc-500">
              lb
            </span>
          </div>
        </div>
      </div>

      {/* Sampling Interval + Active Load Rule Note */}
      <div className="flex items-center justify-between gap-2">
        <span className="text-[11px] font-medium text-zinc-400">
          Weather interval
        </span>
        <div className="inline-flex rounded-lg border border-zinc-800 bg-zinc-900/70 p-0.5">
          {([10, 25, 50] as SampleIntervalMiles[]).map((val) => (
            <button
              key={val}
              type="button"
              onClick={() => setIntervalMiles(val)}
              className={`rounded-md px-2.5 py-1 text-[11px] font-medium transition ${
                intervalMiles === val
                  ? "bg-zinc-100 text-zinc-950"
                  : "text-zinc-400 hover:text-zinc-200"
              }`}
            >
              {val} mi
            </button>
          ))}
        </div>
      </div>

      <p
        className={`text-[11px] ${
          loadRuleStatus.active ? "text-amber-400/90" : "text-zinc-500"
        }`}
      >
        {loadRuleStatus.text}
      </p>

      <button
        type="submit"
        disabled={loading}
        className="flex w-full items-center justify-center gap-2 rounded-lg bg-zinc-100 px-4 py-2.5 text-[13px] font-semibold text-zinc-950 transition hover:bg-white active:scale-[0.995] disabled:cursor-not-allowed disabled:opacity-60"
      >
        {loading ? (
          <>
            <Loader2 className="h-3.5 w-3.5 animate-spin" />
            Evaluating routes &amp; 48h forecast…
          </>
        ) : (
          "Evaluate Routes"
        )}
      </button>
    </form>
  );
}
