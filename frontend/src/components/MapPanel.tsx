import { useEffect, useRef } from "react";
import {
  CircleMarker,
  GeoJSON,
  MapContainer,
  Marker,
  Popup,
  TileLayer,
  Tooltip,
  useMap,
  ZoomControl,
} from "react-leaflet";
import L from "leaflet";
import type { AlertProps, CityProps, GeoCollection, GeoFeature, HydroProps, SensorProps, ZoneProps } from "../types";
import { ALERT_LABEL, PROFILE_LABEL, ZONE_LABEL, formatNumber } from "../types";

const PALETTE = {
  dark: {
    zone: { low: "#3ecf8e", medium: "#f5c542", high: "#ff8a3d", critical: "#ff5a4e" },
    alert: { watch: "#f5c542", warning: "#ff8a3d", severe: "#ff5a4e" },
    outline: "#fafafa",
    mbr: "#a1a1a1",
    hydro: "#4fb3ff",
    sensorStroke: "#000000",
    neutral: "#8f8f8f",
  },
  light: {
    zone: { low: "#12a36b", medium: "#c99400", high: "#e3670f", critical: "#dc2f24" },
    alert: { watch: "#c99400", warning: "#e3670f", severe: "#dc2f24" },
    outline: "#0a0a0a",
    mbr: "#5f5f5f",
    hydro: "#1a73e8",
    sensorStroke: "#ffffff",
    neutral: "#8f8f8f",
  },
} as const;

interface Layers {
  city: boolean;
  zones: boolean;
  hydro: boolean;
  sensors: boolean;
  alerts: boolean;
  mbr: boolean;
  buffer: boolean;
}

interface Props {
  theme: "dark" | "light";
  cities: GeoCollection<CityProps> | null;
  zones: GeoCollection<ZoneProps> | null;
  hydro: GeoCollection<HydroProps> | null;
  mbr: GeoCollection<{ name: string; risk_level: string }> | null;
  sensors: GeoCollection<SensorProps> | null;
  alerts: GeoCollection<AlertProps> | null;
  buffer: { type: "Polygon"; coordinates: number[][][] } | null;
  selected: string | null;
  flash: string | null;
  focus: { lat: number; lon: number; nonce: number } | null;
  layers: Layers;
  onToggle: (key: keyof Layers) => void;
  onSelect: (code: string, lat: number, lon: number) => void;
}

function pointOf(feature: { geometry: { coordinates: number[] | number[][] | number[][][] } }): [number, number] {
  const [lon, lat] = feature.geometry.coordinates as number[];
  return [lon, lat];
}

function FitCity({ cities }: { cities: GeoCollection<CityProps> | null }) {
  const map = useMap();
  const fitted = useRef(false);
  useEffect(() => {
    if (fitted.current || !cities || cities.features.length === 0) return;
    const layer = L.geoJSON(cities as unknown as GeoJSON.FeatureCollection);
    const bounds = layer.getBounds();
    if (bounds.isValid()) {
      map.fitBounds(bounds, { padding: [28, 28] });
      fitted.current = true;
    }
  }, [cities, map]);
  return null;
}

function FlyTo({ focus }: { focus: Props["focus"] }) {
  const map = useMap();
  useEffect(() => {
    if (!focus) return;
    map.flyTo([focus.lat, focus.lon], 14, { duration: 0.7 });
  }, [focus, map]);
  return null;
}

function alertIcon(level: string) {
  return L.divIcon({
    className: "alert-icon",
    html: `<span class="ping ${level}"></span>`,
    iconSize: [22, 22],
    iconAnchor: [11, 11],
  });
}

const liveIcon = L.divIcon({
  className: "alert-icon",
  html: `<span class="ping live"></span>`,
  iconSize: [22, 22],
  iconAnchor: [11, 11],
});

export default function MapPanel(props: Props) {
  const palette = PALETTE[props.theme];
  const ZONE_COLOR: Record<string, string> = palette.zone;
  const ALERT_COLOR: Record<string, string> = palette.alert;
  const alertLevel = new Map(
    (props.alerts?.features ?? []).map((feature) => [feature.properties.sensor_code, feature.properties.level]),
  );

  return (
    <div className="map-wrap">
      <MapContainer
        center={[33.58, -7.6]}
        zoom={12}
        zoomControl={false}
        style={{ height: "100%", width: "100%" }}
      >
        <TileLayer
          attribution='&copy; OpenStreetMap'
          url="https://tile.openstreetmap.org/{z}/{x}/{y}.png"
        />
        <ZoomControl position="topright" />
        <FitCity cities={props.cities} />
        <FlyTo focus={props.focus} />
        {props.layers.city && props.cities && (
          <GeoJSON
            key={`city-${props.theme}`}
            data={props.cities as unknown as GeoJSON.FeatureCollection}
            style={{ color: palette.outline, weight: 1.2, opacity: 0.7, dashArray: "6 6", fillOpacity: 0 }}
          />
        )}
        {props.layers.mbr && props.mbr && (
          <GeoJSON
            key={`mbr-${props.theme}`}
            data={props.mbr as unknown as GeoJSON.FeatureCollection}
            style={{ color: palette.mbr, weight: 1, dashArray: "4 4", fillOpacity: 0 }}
          />
        )}
        {props.layers.zones && props.zones && (
          <GeoJSON
            key={`zones-${props.theme}`}
            data={props.zones as unknown as GeoJSON.FeatureCollection}
            style={(feature) => {
              const level = String(feature?.properties?.risk_level ?? "low");
              return {
                color: ZONE_COLOR[level] ?? palette.neutral,
                weight: 1.5,
                fillColor: ZONE_COLOR[level] ?? palette.neutral,
                fillOpacity: props.theme === "dark" ? 0.22 : 0.18,
              };
            }}
            onEachFeature={(feature, layer) => {
              const name = String(feature.properties?.name ?? "");
              const level = String(feature.properties?.risk_level ?? "");
              layer.bindTooltip(`${name} · ${ZONE_LABEL[level] ?? level}`);
            }}
          />
        )}
        {props.layers.hydro && props.hydro && (
          <GeoJSON
            key={`hydro-${props.theme}`}
            data={props.hydro as unknown as GeoJSON.FeatureCollection}
            style={{ color: palette.hydro, weight: 3, opacity: 0.9 }}
          />
        )}
        {props.layers.buffer && props.buffer && (
          <GeoJSON
            key={`${props.selected ?? "buffer"}-${props.theme}`}
            data={props.buffer as unknown as GeoJSON.GeoJsonObject}
            style={{ color: palette.outline, weight: 1, dashArray: "3 4", fillColor: palette.outline, fillOpacity: 0.08 }}
          />
        )}
        {props.layers.sensors &&
          props.sensors?.features.map((feature: GeoFeature<SensorProps>) => {
            const [lon, lat] = pointOf(feature);
            const level = alertLevel.get(feature.properties.code) ?? feature.properties.zone_level;
            const color = (level && (ALERT_COLOR[level] || ZONE_COLOR[level])) || palette.neutral;
            const selected = props.selected === feature.properties.code;
            const flashing = props.flash === feature.properties.code;
            return (
              <CircleMarker
                key={feature.properties.code}
                center={[lat, lon]}
                radius={selected ? 11 : flashing ? 10 : 7}
                pathOptions={{
                  color: selected ? palette.outline : palette.sensorStroke,
                  weight: selected ? 3 : 2,
                  fillColor: color,
                  fillOpacity: 1,
                }}
                eventHandlers={{ click: () => props.onSelect(feature.properties.code, lat, lon) }}
              >
                <Tooltip>{feature.properties.name}</Tooltip>
                <Popup>
                  <strong>{feature.properties.name}</strong>
                  <div>{feature.properties.code}</div>
                  <div>Profil {PROFILE_LABEL[feature.properties.profile] ?? feature.properties.profile}</div>
                  <div>
                    {feature.properties.zone_name
                      ? `${feature.properties.zone_name} · ${ZONE_LABEL[feature.properties.zone_level ?? ""] ?? ""}`
                      : "Hors zone"}
                  </div>
                  <div>
                    Pluie {formatNumber(feature.properties.rainfall_mm)} mm · eau{" "}
                    {formatNumber(feature.properties.water_level_m, 2)} m
                  </div>
                </Popup>
              </CircleMarker>
            );
          })}
        {props.layers.sensors &&
          props.flash &&
          props.sensors?.features
            .filter((feature) => feature.properties.code === props.flash)
            .map((feature) => {
              const [lon, lat] = pointOf(feature);
              return (
                <Marker key={`live-${feature.properties.code}`} position={[lat, lon]} icon={liveIcon} interactive={false} />
              );
            })}
        {props.layers.alerts &&
          props.alerts?.features.map((feature) => {
            const [lon, lat] = pointOf(feature);
            return (
              <Marker
                key={feature.properties.id}
                position={[lat, lon]}
                icon={alertIcon(feature.properties.level)}
                eventHandlers={{ click: () => props.onSelect(feature.properties.sensor_code, lat, lon) }}
              >
                <Popup>
                  <strong>{ALERT_LABEL[feature.properties.level]}</strong>
                  <div>{feature.properties.sensor_name}</div>
                  <div>{feature.properties.reason}</div>
                </Popup>
              </Marker>
            );
          })}
      </MapContainer>
      <aside className="legend">
        <div className="legend-section">
          <span className="legend-title">Couches</span>
          {(
            [
              ["city", "Emprise ville"],
              ["zones", "Zones à risque"],
              ["hydro", "Oued"],
              ["sensors", "Capteurs"],
              ["alerts", "Alertes"],
              ["buffer", "Tampon 300 m"],
              ["mbr", "MBR des zones"],
            ] as const
          ).map(([key, label]) => (
            <label key={key}>
              <input
                type="checkbox"
                checked={props.layers[key]}
                onChange={() => props.onToggle(key)}
              />
              {label}
            </label>
          ))}
        </div>
        <div className="legend-section">
          <span className="legend-title">Zones</span>
          {Object.entries(ZONE_LABEL).map(([key, label]) => (
            <div key={key} className="legend-key">
              <i className="swatch" style={{ background: ZONE_COLOR[key] }} />
              <span>{label}</span>
            </div>
          ))}
        </div>
      </aside>
    </div>
  );
}
