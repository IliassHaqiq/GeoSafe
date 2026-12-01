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
  runBenchmark,
} from "./api";
import MapPanel from "./components/MapPanel";
import SidePanel from "./components/SidePanel";
import type {
  AlertProps,
  Analysis,
  BenchmarkRow,
  Dashboard,
  GeoCollection,
  Measurement,
} from "./types";
import type { CityProps, HydroProps, SensorProps, ZoneProps } from "./types";

type Tab = "alerts" | "measures" | "analysis" | "perf";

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

  useEffect(() => {
    let stop = false;
    async function load() {
      try {
        const [nextCities, nextZones, nextHydro, nextMbr, nextSensors, nextAlerts, nextMeasures, nextDash] =
          await Promise.all([
            getCities(),
            getZones(),
            getHydro(),
            getMbr(),
            getSensors(),
            getAlerts(),
            getMeasurements(),
            getDashboard(),
          ]);
        if (stop) return;
        setCities((current) => current ?? nextCities);
        setZones((current) => current ?? nextZones);
        setHydro((current) => current ?? nextHydro);
        setMbr((current) => current ?? nextMbr);
        setSensors(nextSensors);
        setAlerts(nextAlerts);
        setMeasurements(nextMeasures);
        setDashboard(nextDash);
        setError(null);
      } catch (err) {
        if (!stop) setError(err instanceof Error ? err.message : "API indisponible");
      }
    }
    load();
    const timer = window.setInterval(load, 3000);
    return () => {
      stop = true;
      window.clearInterval(timer);
    };
  }, []);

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
  }, [selected, dashboard?.measurements_15min]);

  function selectSensor(code: string, lat: number, lon: number) {
    setSelected(code);
    setFocus({ lat, lon, nonce: Date.now() });
    setTab("analysis");
  }

  async function onAcknowledge(id: number) {
    try {
      await acknowledgeAlert(id);
      setAlerts((current) =>
        current
          ? { ...current, features: current.features.filter((feature) => feature.properties.id !== id) }
          : current,
      );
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
          <h1>GeoSafe Maroc</h1>
          <p>Surveillance simulée des risques d'inondation — Casablanca</p>
        </div>
        <div className="pipeline" aria-label="Chaîne de traitement">
          <span>Capteurs</span>
          <i>→</i>
          <span>Kafka</span>
          <i>→</i>
          <span>PostGIS</span>
          <i>→</i>
          <span>ST_*</span>
          <i>→</i>
          <span>Carte</span>
        </div>
        <div className="live">
          {kafka?.connected ? `${kafka.ingested} mesures reçues` : "Flux en connexion"}
        </div>
      </header>
      {error && <p className="banner">{error}</p>}
      <main className="main">
        <MapPanel
          cities={cities}
          zones={zones}
          hydro={hydro}
          mbr={mbr}
          sensors={sensors}
          alerts={alerts}
          buffer={layers.buffer ? analysis?.buffer_300m ?? null : null}
          selected={selected}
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
        Mesures, seuils et zones simulés. Prototype académique : ce n'est pas un système officiel de prévention des
        inondations. Stockage EPSG:4326, calculs métriques EPSG:32629.
      </p>
    </div>
  );
}
