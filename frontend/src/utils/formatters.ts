import type { RiskLevel } from "../types/routing";

export const RISK_COLORS: Record<RiskLevel, string> = {
  low: "#10b981", // emerald-500
  moderate: "#eab308", // yellow-500
  high: "#f97316", // orange-500
  severe: "#ef4444", // red-500
  no_travel: "#d946ef", // fuchsia-500 (high visibility against dark/red)
};

export const RISK_BADGE_STYLES: Record<RiskLevel, string> = {
  low: "bg-emerald-500/15 text-emerald-300 border-emerald-500/35",
  moderate: "bg-yellow-500/15 text-yellow-300 border-yellow-500/35",
  high: "bg-orange-500/15 text-orange-300 border-orange-500/35",
  severe: "bg-red-500/15 text-red-300 border-red-500/40",
  no_travel: "bg-fuchsia-500/20 text-fuchsia-200 border-fuchsia-500/50",
};

export const RISK_LABELS: Record<RiskLevel, string> = {
  low: "Low",
  moderate: "Moderate",
  high: "High",
  severe: "Severe",
  no_travel: "No Travel",
};

export function formatDuration(seconds: number): string {
  const totalMins = Math.round(seconds / 60);
  const hrs = Math.floor(totalMins / 60);
  const mins = totalMins % 60;
  if (hrs === 0) return `${mins}m`;
  return `${hrs}h ${mins.toString().padStart(2, "0")}m`;
}

export function formatEtaShort(isoString: string): string {
  const dt = new Date(isoString);
  if (Number.isNaN(dt.getTime())) return isoString;
  return dt.toLocaleString(undefined, {
    weekday: "short",
    hour: "numeric",
    minute: "2-digit",
  });
}

export function formatEtaFull(isoString: string): string {
  const dt = new Date(isoString);
  if (Number.isNaN(dt.getTime())) return isoString;
  return dt.toLocaleString(undefined, {
    month: "short",
    day: "numeric",
    hour: "numeric",
    minute: "2-digit",
  });
}

export function toLocalDateTimeInputValue(date: Date): string {
  const pad = (n: number) => String(n).padStart(2, "0");
  return `${date.getFullYear()}-${pad(date.getMonth() + 1)}-${pad(date.getDate())}T${pad(date.getHours())}:${pad(date.getMinutes())}`;
}
