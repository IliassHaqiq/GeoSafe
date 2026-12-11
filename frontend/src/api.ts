import type { Analysis, BenchmarkRow, Dashboard, GeoCollection, Measurement } from "./types";
import type { AlertProps, CityProps, HydroProps, SensorProps, ZoneProps } from "./types";

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const response = await fetch(path, { cache: "no-store", ...init });
  if (!response.ok) {
    let detail = response.statusText;
    try {
      const body = await response.json();
      detail = body.detail ?? detail;
    } catch {
      /* corps non JSON */
    }
    throw new Error(typeof detail === "string" ? detail : "Erreur API");
  }
  return response.json() as Promise<T>;
}

export function getSensors() {
  return request<GeoCollection<SensorProps>>("/api/sensors");
}

export function getZones() {
  return request<GeoCollection<ZoneProps>>("/api/risk-zones");
}

export function getCities() {
  return request<GeoCollection<CityProps>>("/api/cities");
}

export function getHydro() {
  return request<GeoCollection<HydroProps>>("/api/hydrography");
}

export function getMbr() {
  return request<GeoCollection<{ name: string; risk_level: string }>>("/api/risk-zones/mbr");
}

export function getAlerts() {
  return request<GeoCollection<AlertProps>>("/api/alerts");
}

export function getMeasurements() {
  return request<Measurement[]>("/api/measurements?limit=18");
}

export function getDashboard() {
  return request<Dashboard>("/api/dashboard");
}

export function getAnalysis(code: string) {
  return request<Analysis>(`/api/sensors/${encodeURIComponent(code)}/analysis`);
}

export function acknowledgeAlert(id: number) {
  return request<{ id: number }>(`/api/alerts/${id}/acknowledge`, { method: "POST" });
}

export function runBenchmark() {
  return request<BenchmarkRow[]>("/api/benchmark", { method: "POST" });
}

export function liveSocketUrl() {
  const protocol = window.location.protocol === "https:" ? "wss:" : "ws:";
  return `${protocol}//${window.location.host}/api/live`;
}
