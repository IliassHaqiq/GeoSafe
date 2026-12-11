import { useEffect, useState } from "react";
import {
  acknowledgeAlert,
  getAlerts,
  getAnalysis,
  getCities,
  getDashboard,
  getHydro,
  getMbr,
  getMeasurements,
  getSensors,
  getZones,
  liveSocketUrl,
  runBenchmark,
} from "./api";
import type {
  AlertProps,
  Analysis,
  BenchmarkRow,
  CityProps,
  Dashboard,
  GeoCollection,
  HydroProps,
  LiveEvent,
  Measurement,
  SensorProps,
  ZoneProps,
} from "./types";
import MapPanel from "./components/MapPanel";
import SidePanel from "./components/SidePanel";

type Tab = "alerts" | "measures" | "analysis" | "perf";
export type Theme = "dark" | "light";

function initialTheme(): Theme {
  return document.documentElement.dataset.theme === "light" ? "light" : "dark";
}

const EMPTY_LAYERS = {
  city: true,
  zones: true,
  hydro: true,
  sensors: true,
  alerts: true,
  mbr: false,
  buffer: true,
};

export default function App() {
  const [cities, setCities] = useState<GeoCollection<CityProps> | null>(null);
  const [zones, setZones] = useState<GeoCollection<ZoneProps> | null>(null);
  const [hydro, setHydro] = useState<GeoCollection<HydroProps> | null>(null);
  const [mbr, setMbr] = useState<GeoCollection<{ name: string; risk_level: string }> | null>(null);
  const [sensors, setSensors] = useState<GeoCollection<SensorProps> | null>(null);
  const [alerts, setAlerts] = useState<GeoCollection<AlertProps> | null>(null);
  const [measurements, setMeasurements] = useState<Measurement[]>([]);
  const [dashboard, setDashboard] = useState<Dashboard | null>(null);
  const [selected, setSelected] = useState<string | null>(null);
  const [analysis, setAnalysis] = useState<Analysis | null>(null);
  const [focus, setFocus] = useState<{ lat: number; lon: number; nonce: number } | null>(null);
  const [layers, setLayers] = useState(EMPTY_LAYERS);
  const [tab, setTab] = useState<Tab>("alerts");
  const [error, setError] = useState<string | null>(null);
  const [benchmark, setBenchmark] = useState<BenchmarkRow[] | null>(null);
  const [benchmarkRunning, setBenchmarkRunning] = useState(false);
  const [benchmarkError, setBenchmarkError] = useState<string | null>(null);
  const [theme, setTheme] = useState<Theme>(initialTheme);
  const [stream, setStream] = useState<"connecting" | "open" | "closed">("connecting");
  const [flash, setFlash] = useState<{ code: string; token: number } | null>(null);
  const [freshId, setFreshId] = useState<number | null>(null);

  useEffect(() => {
    document.documentElement.dataset.theme = theme;
    localStorage.setItem("geosafe-theme", theme);
  }, [theme]);

  useEffect(() => {
    let stop = false;
    Promise.all([getCities(), getZones(), getHydro(), getMbr()])
      .then(([nextCities, nextZones, nextHydro, nextMbr]) => {
        if (stop) return;
        setCities(nextCities);
        setZones(nextZones);
        setHydro(nextHydro);
        setMbr(nextMbr);
      })
      .catch((err: unknown) => {
        if (!stop) setError(err instanceof Error ? err.message : "Carte indisponible");
      });
    return () => {
      stop = true;
    };
  }, []);

  useEffect(() => {
    let stop = false;
    let socket: WebSocket | null = null;
    let retry = 1000;
    let timer = 0;

    function apply(event: LiveEvent) {
      setMeasurements((current) => {
        if (current.some((item) => item.id === event.measurement.id)) return current;
        return [event.measurement, ...current].slice(0, 18);
      });
      setSensors((current) => {
        if (!current) return current;
        return {
          ...current,
          features: current.features.map((feature) =>
            feature.properties.code === event.measurement.sensor_code
              ? {
                  ...feature,
                  properties: {
                    ...feature.properties,
                    rainfall_mm: event.measurement.rainfall_mm,
                    water_level_m: event.measurement.water_level_m,
                    susceptibility: event.measurement.susceptibility,
                    recorded_at: event.measurement.recorded_at,
                  },
                }
              : feature,
          ),
        };
      });
      if (event.alert && event.geometry) {
        const alert = event.alert;
        setAlerts((current) => {
          const feature = { type: "Feature" as const, geometry: event.geometry, properties: alert };
          if (!current) return { type: "FeatureCollection", features: [feature] };
          if (current.features.some((item) => item.properties.id === alert.id)) return current;
          return { ...current, features: [feature, ...current.features] };
        });
      }
      setDashboard((current) => {
        if (!current) return current;
        return {
          ...current,
          ...event.counts,
          last_measurement_at: event.measurement.recorded_at,
          kafka: event.kafka,
        };
      });
      setFreshId(event.measurement.id);
      const token = Date.now();
      setFlash({ code: event.measurement.sensor_code, token });
      window.setTimeout(() => {
        setFlash((current) => (current?.token === token ? null : current));
      }, 1200);
    }

    async function snapshot(): Promise<Set<number>> {
      const [nextSensors, nextAlerts, nextMeasures, nextDash] = await Promise.all([
        getSensors(),
        getAlerts(),
        getMeasurements(),
        getDashboard(),
      ]);
      if (stop) return new Set();
      setSensors(nextSensors);
      setAlerts(nextAlerts);
      setMeasurements(nextMeasures);
      setDashboard(nextDash);
      setError(null);
      return new Set(nextMeasures.map((item) => item.id));
    }

    function connect() {
      if (stop) return;
      setStream("connecting");
      const ws = new WebSocket(liveSocketUrl());
      socket = ws;
      let ready = false;
      const buffered: LiveEvent[] = [];
      ws.onopen = () => {
        retry = 1000;
        snapshot()
          .then((known) => {
            if (stop || socket !== ws) return;
            ready = true;
            setStream("open");
            for (const event of buffered) {
              if (!known.has(event.measurement.id)) apply(event);
            }
            buffered.length = 0;
          })
          .catch((err: unknown) => {
            if (!stop) setError(err instanceof Error ? err.message : "API indisponible");
          });
      };
      ws.onmessage = (message) => {
        const event = JSON.parse(String(message.data)) as LiveEvent;
        if (event.type !== "measurement") return;
        if (!ready) buffered.push(event);
        else apply(event);
      };
      ws.onerror = () => ws.close();
      ws.onclose = () => {
        if (stop || socket !== ws) return;
        setStream("closed");
        timer = window.setTimeout(connect, retry);
        retry = Math.min(retry * 2, 8000);
      };
    }

    connect();
    return () => {
      stop = true;
      window.clearTimeout(timer);
      socket?.close();
    };
  }, []);

  const selectedReading = sensors?.features.find((feature) => feature.properties.code === selected)?.properties
    .recorded_at;

  useEffect(() => {
    if (!selected) {
      setAnalysis(null);
      return;
    }
    let stop = false;
    getAnalysis(selected)
      .then((next) => {
        if (!stop) setAnalysis(next);
      })
      .catch((err: unknown) => {
        if (!stop) setError(err instanceof Error ? err.message : "Analyse indisponible");
      });
    return () => {
      stop = true;
    };
  }, [selected, selectedReading]);

  function selectSensor(code: string, lat: number, lon: number) {
    setSelected(code);
    setFocus({ lat, lon, nonce: Date.now() });
    setTab("analysis");
  }

  async function onAcknowledge(id: number) {
    const level = alerts?.features.find((feature) => feature.properties.id === id)?.properties.level;
    try {
      await acknowledgeAlert(id);
      setAlerts((current) =>
        current
          ? { ...current, features: current.features.filter((feature) => feature.properties.id !== id) }
          : current,
      );
      setDashboard((current) => {
        if (!current || !level) return current;
        return {
          ...current,
          open_alerts: Math.max(0, current.open_alerts - 1),
          watch: level === "watch" ? Math.max(0, current.watch - 1) : current.watch,
          warning: level === "warning" ? Math.max(0, current.warning - 1) : current.warning,
          severe: level === "severe" ? Math.max(0, current.severe - 1) : current.severe,
        };
      });
    } catch (err) {
      setError(err instanceof Error ? err.message : "Acquittement impossible");
    }
  }

  async function onBenchmark() {
    setBenchmarkRunning(true);
    setBenchmarkError(null);
    try {
      setBenchmark(await runBenchmark());
    } catch (err) {
      setBenchmarkError(err instanceof Error ? err.message : "Benchmark interrompu");
    } finally {
      setBenchmarkRunning(false);
    }
  }

  const kafka = dashboard?.kafka;
  return (
    <div className="app">
      <header className="topbar">
        <div className="brand">
          <span className="logo" aria-hidden="true">
            <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
              <path d="M12 2.5c3.5 4.2 6 7.6 6 11a6 6 0 0 1-12 0c0-3.4 2.5-6.8 6-11Z" />
              <path d="M9 14.5a3 3 0 0 0 3 3" />
            </svg>
          </span>
          <div>
            <h1>GeoSafe Maroc</h1>
            <p>Risques d'inondation — Casablanca, limite communale réelle</p>
          </div>
        </div>
        <div className="pipeline" aria-label="Chaîne de traitement">
          <span>Capteurs</span>
          <i>→</i>
          <span>Kafka</span>
          <i>→</i>
          <span>PostGIS</span>
          <i>→</i>
          <span className={stream === "open" ? "hot" : ""}>WebSocket</span>
          <i>→</i>
          <span>Carte</span>
        </div>
        <div className="topbar-actions">
          <div className={`live${stream === "open" && kafka?.connected ? " on" : ""}`}>
            {stream === "open" && kafka?.connected ? (
              <>
                <b>{kafka.ingested}</b>
                <span>en direct</span>
              </>
            ) : (
              "Flux en connexion"
            )}
          </div>
          <button
            className="theme-toggle"
            onClick={() => setTheme((current) => (current === "dark" ? "light" : "dark"))}
            aria-label={theme === "dark" ? "Passer en mode clair" : "Passer en mode sombre"}
            title={theme === "dark" ? "Mode clair" : "Mode sombre"}
          >
            {theme === "dark" ? (
              <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round">
                <circle cx="12" cy="12" r="4" />
                <path d="M12 2v2M12 20v2M4.9 4.9l1.4 1.4M17.7 17.7l1.4 1.4M2 12h2M20 12h2M4.9 19.1l1.4-1.4M17.7 6.3l1.4-1.4" />
              </svg>
            ) : (
              <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
                <path d="M20.5 14.5A8.5 8.5 0 0 1 9.5 3.5a8.5 8.5 0 1 0 11 11Z" />
              </svg>
            )}
          </button>
        </div>
      </header>
      {error && <p className="banner">{error}</p>}
      <main className="main">
        <MapPanel
          theme={theme}
          cities={cities}
          zones={zones}
          hydro={hydro}
          mbr={mbr}
          sensors={sensors}
          alerts={alerts}
          buffer={layers.buffer ? analysis?.buffer_300m ?? null : null}
          selected={selected}
          flash={flash?.code ?? null}
          focus={focus}
          layers={layers}
          onToggle={(key) => setLayers((current) => ({ ...current, [key]: !current[key] }))}
          onSelect={selectSensor}
        />
        <SidePanel
          tab={tab}
          onTab={setTab}
          dashboard={dashboard}
          alerts={alerts}
          measurements={measurements}
          freshId={freshId}
          analysis={analysis}
          selected={selected}
          benchmark={benchmark}
          benchmarkRunning={benchmarkRunning}
          benchmarkError={benchmarkError}
          onAcknowledge={onAcknowledge}
          onOpenAlert={(alert, lat, lon) => selectSensor(alert.sensor_code, lat, lon)}
          onBenchmark={onBenchmark}
        />
      </main>
      <p className="disclaimer">
        Limite communale et arrondissements : OpenStreetMap. Niveaux calés sur les axes de crue connus
        (oued Bouskoura, médina et port, quartiers bas). Les mesures restent simulées. Ce n'est pas une carte
        officielle de prévention. Stockage EPSG:4326, calculs métriques EPSG:32629.
      </p>
    </div>
  );
}
