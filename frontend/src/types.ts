export type RiskLevel = "low" | "medium" | "high" | "critical";
export type AlertLevel = "watch" | "warning" | "severe";

export interface GeoFeature<P> {
  type: "Feature";
  geometry: { type: string; coordinates: number[] | number[][] | number[][][] };
  properties: P;
}

export interface GeoCollection<P> {
  type: "FeatureCollection";
  features: GeoFeature<P>[];
}

export interface SensorProps {
  code: string;
  name: string;
  profile: string;
  installed_on: string;
  zone_level: RiskLevel | null;
  zone_name: string | null;
  rainfall_mm: number | null;
  water_level_m: number | null;
  susceptibility: number | null;
  recorded_at: string | null;
}

export interface ZoneProps {
  id: number;
  name: string;
  risk_level: RiskLevel;
  description: string;
  area_m2: number;
  perimeter_m: number;
}

export interface HydroProps {
  name: string;
  length_m: number;
}

export interface CityProps {
  name: string;
  code: string;
}

export interface AlertProps {
  id: number;
  level: AlertLevel;
  reason: string;
  rainfall_mm: number;
  water_level_m: number;
  susceptibility: number | null;
  created_at: string;
  sensor_code: string;
  sensor_name: string;
  zone_name: string;
  zone_level: RiskLevel;
}

export interface Measurement {
  id: number;
  sensor_code: string;
  sensor_name: string;
  recorded_at: string;
  rainfall_mm: number;
  water_level_m: number;
  susceptibility: number | null;
  alert_level: AlertLevel | null;
}

export interface Dashboard {
  sensors: number;
  open_alerts: number;
  watch: number;
  warning: number;
  severe: number;
  measurements_15min: number;
  within_count: number;
  buffer_intersects_count: number;
  dwithin_count: number;
  last_measurement_at: string | null;
  kafka: {
    connected: boolean;
    ingested: number;
    alerts_created: number;
    last_error: string | null;
  };
}

export interface ZoneRelation {
  id: number;
  name: string;
  risk_level: RiskLevel;
  within: boolean;
  intersects: boolean;
  dwithin_300: boolean;
  distance_m: number;
  area_m2: number;
}

export interface Analysis {
  sensor: {
    code: string;
    name: string;
    profile: string;
    latitude: number;
    longitude: number;
  };
  zones: ZoneRelation[];
  nearest: { code: string; name: string; distance_m: number }[];
  raster: { susceptibility: number | null; srid: number };
  latest: {
    recorded_at: string;
    rainfall_mm: number;
    water_level_m: number;
    susceptibility: number | null;
  } | null;
  buffer_300m: { type: "Polygon"; coordinates: number[][][] } | null;
  predicates: Record<string, string>;
}

export interface LiveEvent {
  type: "measurement";
  measurement: Measurement;
  geometry: { type: "Point"; coordinates: number[] };
  alert: AlertProps | null;
  counts: {
    open_alerts: number;
    watch: number;
    warning: number;
    severe: number;
    measurements_15min: number;
  };
  kafka: Dashboard["kafka"];
}

export interface BenchmarkRow {
  id: number;
  run_id: string;
  query_name: string;
  with_gist: boolean;
  elapsed_ms: number;
  row_count: number;
  plan: string;
  created_at: string;
}

export const ZONE_LABEL: Record<string, string> = {
  low: "Faible",
  medium: "Moyen",
  high: "Élevé",
  critical: "Critique",
};

export const ALERT_LABEL: Record<string, string> = {
  watch: "Veille",
  warning: "Alerte",
  severe: "Grave",
};

export const PROFILE_LABEL: Record<string, string> = {
  exposed: "Exposé",
  moderate: "Modéré",
  sheltered: "Abrité",
};

export function formatNumber(value: number | null | undefined, digits = 1): string {
  if (value === null || value === undefined || Number.isNaN(value)) return "—";
  return value.toLocaleString("fr-FR", {
    minimumFractionDigits: digits,
    maximumFractionDigits: digits,
  });
}

export function formatWhen(value: string | null | undefined): string {
  if (!value) return "—";
  const date = new Date(value);
  if (Number.isNaN(date.getTime())) return value;
  return date.toLocaleString("fr-FR", { hour: "2-digit", minute: "2-digit", second: "2-digit" });
}
