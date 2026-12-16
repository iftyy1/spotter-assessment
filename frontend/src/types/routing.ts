export type RiskLevel = "low" | "moderate" | "high" | "severe" | "no_travel";

export type SampleIntervalMiles = 10 | 25 | 50;

export type HeatmapMetric = "risk" | "wind" | "rain" | "snow";

export interface GeocodeResult {
  label: string;
  short_name: string;
  lat: number;
  lon: number;
}

export interface LocationPoint {
  label: string;
  lat: number;
  lon: number;
}

export interface CheckpointWeather {
  wind_mph: number;
  wind_gust_mph: number;
  rain_in_hr: number;
  snow_in_hr: number;
  temperature_f: number;
  weather_code: number;
  condition: string;
}

export interface CheckpointRisk {
  level: RiskLevel;
  label: string;
  score: number;
  wind_level: RiskLevel;
  base_wind_level: RiskLevel;
  rain_level: RiskLevel;
  snow_level: RiskLevel;
  load_escalated: boolean;
  escalation_reason: string | null;
  primary_factors: string[];
}

export interface Checkpoint {
  index: number;
  lat: number;
  lon: number;
  distance_miles: number;
  segment_miles: number;
  eta_offset_seconds: number;
  eta_iso: string;
  weather: CheckpointWeather;
  risk: CheckpointRisk;
}

export interface RiskSegment {
  risk_level: RiskLevel;
  coordinates: [number, number][];
}

export interface RouteSummary {
  total_distance_miles: number;
  total_duration_seconds: number;
  checkpoint_count: number;
  average_risk: number;
  max_risk_level: RiskLevel;
  max_risk_label: string;
  max_risk_score: number;
  has_no_travel: boolean;
  load_escalated_checkpoints: number;
  miles_by_risk: Record<RiskLevel, number>;
  checkpoints_by_risk: Record<RiskLevel, number>;
  no_travel_miles: number;
  severe_miles: number;
  high_miles: number;
  moderate_miles: number;
  low_miles: number;
  peak_wind_mph: number;
  peak_rain_in_hr: number;
  peak_snow_in_hr: number;
}

export interface EvaluatedRoute {
  id: string;
  name: string;
  via_label: string;
  rank: number;
  is_recommended: boolean;
  recommendation_note: string;
  arrival_iso: string;
  summary: RouteSummary;
  geometry: {
    type: "LineString";
    coordinates: [number, number][];
  };
  risk_segments: RiskSegment[];
  checkpoints: Checkpoint[];
}

export interface HeatmapPoint {
  lat: number;
  lon: number;
  wind: number[];
  rain: number[];
  snow: number[];
  risk: number[];
  score: number[];
}

export interface CorridorHeatmap {
  horizon_hours: number;
  hours: string[];
  bounds: {
    min_lat: number;
    max_lat: number;
    min_lon: number;
    max_lon: number;
  } | null;
  point_count: number;
  points: HeatmapPoint[];
}

export interface TripRecommendation {
  recommended_route_id: string;
  recommended_route_name: string;
  reason: string;
  all_routes_no_travel: boolean;
  criteria_order: string[];
}

export interface PlanRouteResponse {
  trip: {
    origin: LocationPoint;
    destination: LocationPoint;
    departure_iso: string;
    load_weight_lbs: number;
    sample_interval_miles: SampleIntervalMiles;
  };
  recommendation: TripRecommendation;
  routes: EvaluatedRoute[];
  heatmap: CorridorHeatmap;
}

export interface PlanRoutePayload {
  origin: string;
  destination: string;
  origin_lat?: number | null;
  origin_lon?: number | null;
  destination_lat?: number | null;
  destination_lon?: number | null;
  departure_time: string;
  load_weight_lbs: number;
  sample_interval_miles: SampleIntervalMiles;
}
