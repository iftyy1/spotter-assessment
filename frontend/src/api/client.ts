import type {
  GeocodeResult,
  PlanRoutePayload,
  PlanRouteResponse,
} from "../types/routing";

const RAW_API_BASE = (import.meta.env.VITE_API_BASE_URL || "").trim();
const NORMALIZED_HOST =
  RAW_API_BASE &&
  !/^https?:\/\//i.test(RAW_API_BASE) &&
  !RAW_API_BASE.split(/[/:]/)[0].includes(".") &&
  !RAW_API_BASE.startsWith("localhost")
    ? `${RAW_API_BASE.split(/[/:]/)[0]}.onrender.com`
    : RAW_API_BASE;
const API_BASE = NORMALIZED_HOST
  ? (/^https?:\/\//i.test(NORMALIZED_HOST)
      ? NORMALIZED_HOST
      : `https://${NORMALIZED_HOST}`
    ).replace(/\/$/, "")
  : "";

export async function searchLocations(
  query: string,
  signal?: AbortSignal
): Promise<GeocodeResult[]> {
  if (query.trim().length < 2) return [];
  const url = `${API_BASE}/api/geocode/?q=${encodeURIComponent(query.trim())}&limit=6`;
  const resp = await fetch(url, { signal });
  if (!resp.ok) return [];
  const data = await resp.json();
  return data.results ?? [];
}

export async function planTripRoutes(
  payload: PlanRoutePayload
): Promise<PlanRouteResponse> {
  const resp = await fetch(`${API_BASE}/api/plan-route/`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload),
  });

  const data = await resp.json().catch(() => ({}));
  if (!resp.ok) {
    const detailMsg =
      data.details && typeof data.details === "object"
        ? Object.entries(data.details)
            .map(([k, v]) => `${k}: ${Array.isArray(v) ? v.join(", ") : String(v)}`)
            .join(" | ")
        : "";
    throw new Error(detailMsg || data.error || `Request failed (${resp.status})`);
  }
  return data as PlanRouteResponse;
}
