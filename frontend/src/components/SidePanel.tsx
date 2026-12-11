import type { AlertProps, Analysis, BenchmarkRow, Dashboard, GeoCollection, Measurement } from "../types";
import { ALERT_LABEL, PROFILE_LABEL, ZONE_LABEL, formatNumber, formatWhen } from "../types";

interface Props {
  tab: "alerts" | "measures" | "analysis" | "perf";
  onTab: (tab: Props["tab"]) => void;
  dashboard: Dashboard | null;
  alerts: GeoCollection<AlertProps> | null;
  measurements: Measurement[];
  freshId: number | null;
  analysis: Analysis | null;
  selected: string | null;
  benchmark: BenchmarkRow[] | null;
  benchmarkRunning: boolean;
  benchmarkError: string | null;
  onAcknowledge: (id: number) => void;
  onOpenAlert: (alert: AlertProps, lat: number, lon: number) => void;
  onBenchmark: () => void;
}

function yes(value: boolean) {
  return value ? <span className="yes">oui</span> : <span className="no">non</span>;
}

export default function SidePanel(props: Props) {
  const dash = props.dashboard;
  return (
    <aside className="panel">
      <div className="stats">
        <div className={`stat${dash?.open_alerts ? " alert" : ""}`}>
          <b>{dash?.open_alerts ?? "—"}</b>
          <span>Alertes</span>
        </div>
        <div className="stat">
          <b>{dash?.within_count ?? "—"}</b>
          <span>ST_Within</span>
        </div>
        <div className="stat">
          <b>{dash?.dwithin_count ?? "—"}</b>
          <span>ST_DWithin</span>
        </div>
        <div className="stat">
          <b>{dash?.measurements_15min ?? "—"}</b>
          <span>Mesures</span>
        </div>
      </div>
      <div className="tabs">
        {(
          [
            ["alerts", "Alertes"],
            ["measures", "Mesures"],
            ["analysis", "Analyse"],
            ["perf", "GiST"],
          ] as const
        ).map(([id, label]) => (
          <button key={id} className={props.tab === id ? "active" : ""} onClick={() => props.onTab(id)}>
            {label}
          </button>
        ))}
      </div>
      <div className="scroll">
        {props.tab === "alerts" && <Alerts {...props} />}
        {props.tab === "measures" && (
          <Measures measurements={props.measurements} freshId={props.freshId} />
        )}
        {props.tab === "analysis" && <AnalysisView analysis={props.analysis} selected={props.selected} />}
        {props.tab === "perf" && (
          <Performance
            rows={props.benchmark}
            running={props.benchmarkRunning}
            error={props.benchmarkError}
            onRun={props.onBenchmark}
            dashboard={dash}
          />
        )}
      </div>
    </aside>
  );
}

function Alerts(props: Props) {
  const features = props.alerts?.features ?? [];
  if (features.length === 0) {
    return <div className="empty">Aucune alerte ouverte. Le flux Kafka continue d'enregistrer les mesures.</div>;
  }
  return (
    <>
      {features.map((feature) => {
        const item = feature.properties;
        const [lon, lat] = feature.geometry.coordinates as number[];
        return (
          <article className="card" key={item.id}>
            <header>
              <h3>{item.sensor_name}</h3>
              <span className={`badge ${item.level}`}>{ALERT_LABEL[item.level]}</span>
            </header>
            <p>{item.reason}</p>
            <p>
              {formatWhen(item.created_at)} · {formatNumber(item.rainfall_mm)} mm ·{" "}
              {formatNumber(item.water_level_m, 2)} m
            </p>
            <div className="row-actions">
              <button className="ghost" onClick={() => props.onOpenAlert(item, lat, lon)}>
                Voir
              </button>
              <button className="ghost" onClick={() => props.onAcknowledge(item.id)}>
                Acquitter
              </button>
            </div>
          </article>
        );
      })}
    </>
  );
}

function Measures({ measurements, freshId }: { measurements: Measurement[]; freshId: number | null }) {
  if (measurements.length === 0) {
    return <div className="empty">En attente de la première mesure sur le topic sensor-measurements.</div>;
  }
  return (
    <>
      {measurements.map((item) => (
        <div className={`measure${item.id === freshId ? " fresh" : ""}`} key={item.id}>
          <div>
            <strong>{item.sensor_name}</strong>
            <div className="note">
              {formatWhen(item.recorded_at)} · susceptibilité {formatNumber(item.susceptibility, 2)}
            </div>
          </div>
          <div className="measure-values">
            <div>{formatNumber(item.rainfall_mm)} mm</div>
            <div className="note">{formatNumber(item.water_level_m, 2)} m</div>
            {item.alert_level && <span className={`badge ${item.alert_level}`}>{ALERT_LABEL[item.alert_level]}</span>}
          </div>
        </div>
      ))}
    </>
  );
}

function AnalysisView({ analysis, selected }: { analysis: Analysis | null; selected: string | null }) {
  if (!selected || !analysis) {
    return (
      <div className="empty">
        Cliquez un capteur. La fiche exécute ST_Within, ST_Intersects, ST_DWithin, le voisinage {"<->"} et ST_Value.
      </div>
    );
  }
  const raster = analysis.raster.susceptibility ?? 0;
  return (
    <>
      <article className="card">
        <header>
          <h3>{analysis.sensor.name}</h3>
          <span className="badge">{PROFILE_LABEL[analysis.sensor.profile] ?? analysis.sensor.profile}</span>
        </header>
        <p>
          Dernière mesure {formatWhen(analysis.latest?.recorded_at)} · {formatNumber(analysis.latest?.rainfall_mm)} mm ·{" "}
          {formatNumber(analysis.latest?.water_level_m, 2)} m
        </p>
        <p>Susceptibilité raster (EPSG:{analysis.raster.srid}) {formatNumber(raster, 2)}</p>
        <div className="raster-bar">
          <span style={{ width: `${Math.round(raster * 100)}%` }} />
        </div>
      </article>
      <table>
        <thead>
          <tr>
            <th>Zone</th>
            <th>m</th>
            <th>Within</th>
            <th>≤ 300</th>
          </tr>
        </thead>
        <tbody>
          {analysis.zones.map((zone) => (
            <tr key={zone.id}>
              <td>
                {zone.name}
                <div className="note">{ZONE_LABEL[zone.risk_level]}</div>
              </td>
              <td>{formatNumber(zone.distance_m, 0)}</td>
              <td>{yes(zone.within)}</td>
              <td>{yes(zone.dwithin_300)}</td>
            </tr>
          ))}
        </tbody>
      </table>
      <p className="note">Voisins par l'opérateur {"<->"}, distance affichée en mètres (ST_Distance, UTM 29N).</p>
      {analysis.nearest.map((item) => (
        <div className="measure" key={item.code}>
          <strong>{item.name}</strong>
          <span>{formatNumber(item.distance_m, 0)} m</span>
        </div>
      ))}
    </>
  );
}

function Performance({
  rows,
  running,
  error,
  onRun,
  dashboard,
}: {
  rows: BenchmarkRow[] | null;
  running: boolean;
  error: string | null;
  onRun: () => void;
  dashboard: Dashboard | null;
}) {
  return (
    <>
      <article className="card">
        <h3>Index GiST</h3>
        <p>
          25 000 points et 40 tampons sur l'emprise de Casablanca. La même requête est chronométrée sans index, puis
          avec un index GiST. Le plan montre un Seq Scan ou un Index Scan.
        </p>
        <p>
          Tampon 50 m qui intersecte une zone : {dashboard?.buffer_intersects_count ?? "—"} capteurs (ST_Intersects +
          ST_Buffer).
        </p>
        <div className="row-actions">
          <button className="primary" disabled={running} onClick={onRun}>
            {running ? "Mesure en cours…" : "Lancer la comparaison"}
          </button>
        </div>
        {error && <p>{error}</p>}
      </article>
      {rows && rows.length > 0 && (
        <table>
          <thead>
            <tr>
              <th>Requête</th>
              <th>Index</th>
              <th>ms</th>
            </tr>
          </thead>
          <tbody>
            {rows.map((row) => (
              <tr key={row.id}>
                <td>{row.query_name}</td>
                <td>{row.with_gist ? "GiST" : "aucun"}</td>
                <td>{formatNumber(row.elapsed_ms, 1)}</td>
              </tr>
            ))}
          </tbody>
        </table>
      )}
      {rows?.map((row) => (
        <details key={`plan-${row.id}`} className="card">
          <summary>
            Plan {row.query_name} {row.with_gist ? "avec GiST" : "sans GiST"}
          </summary>
          <pre>{row.plan}</pre>
        </details>
      ))}
    </>
  );
}
