"use client";

import "leaflet/dist/leaflet.css";
import L from "leaflet";
import { useEffect, useMemo } from "react";
import { LayersControl, MapContainer, Marker, Polyline, Popup, TileLayer, useMap, useMapEvents } from "react-leaflet";
import { iconSvg } from "./Icons";
import { n1 } from "@/lib/format";
import { PLAN_KINDS, STAGE_COLORS, pointAtKm, sliceLine } from "@/lib/plan";
import type { PlanDetail, PlanWaypoint } from "@/lib/types";

export interface PlanMapProps {
  plan: PlanDetail;
  /** Pulsar el mapa: marca un corte o un waypoint, según el modo. `metersPerPixel` sirve para la tolerancia. */
  picking?: "cut" | "waypoint" | null;
  draftPoint?: { lat: number; lon: number } | null;
  fitKey?: string | number;
  onMapClick?: (lat: number, lon: number, metersPerPixel: number) => void;
  onCutMove?: (index: number, lat: number, lon: number) => void;
  onCutRemove?: (index: number) => void;
  onWaypointRemove?: (w: PlanWaypoint) => void;
}

const TILE_REFERRER = "origin"; // ver RouteMap.tsx

function Fit({ plan, fitKey }: { plan: PlanDetail; fitKey?: PlanMapProps["fitKey"] }) {
  const map = useMap();
  useEffect(() => {
    if (plan.line.length) map.fitBounds(L.latLngBounds(plan.line.map((p) => [p[0], p[1]] as [number, number])), { padding: [36, 36], animate: false });
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [fitKey, map]);
  return null;
}

function Clicks({ onMapClick }: { onMapClick?: PlanMapProps["onMapClick"] }) {
  const map = useMapEvents({
    click: (e) => {
      const p = map.latLngToContainerPoint(e.latlng);
      const mpp = map.containerPointToLatLng(p).distanceTo(map.containerPointToLatLng(L.point(p.x + 1, p.y)));
      onMapClick?.(e.latlng.lat, e.latlng.lng, mpp);
    },
  });
  return null;
}

const cutIcon = (n: number) =>
  L.divIcon({ className: "", html: `<span class="pin-cut">${n}</span>`, iconSize: [26, 26], iconAnchor: [13, 13] });
const endIcon = (label: string) =>
  L.divIcon({ className: "", html: `<span class="pin-end">${label}</span>`, iconSize: [26, 26], iconAnchor: [13, 13] });
const wptIcon = (w: PlanWaypoint) => {
  const k = PLAN_KINDS[w.kind] ?? PLAN_KINDS.otro;
  return L.divIcon({
    className: "",
    html: `<span class="pin-poi${w.source === "manual" ? " is-manual" : ""}" style="--k:${k.color}">${iconSvg(k.icon, 12)}</span>`,
    iconSize: [22, 22],
    iconAnchor: [11, 11],
  });
};

export default function PlanMap(props: PlanMapProps) {
  const { plan, picking, fitKey } = props;
  const parts = useMemo(() => plan.stages.map((s) => sliceLine(plan.line, s.start_km, s.end_km)), [plan.line, plan.stages]);
  const first = plan.line[0];
  const last = plan.line[plan.line.length - 1];
  const loop = first && last && L.latLng(first[0], first[1]).distanceTo(L.latLng(last[0], last[1])) < 150;

  return (
    <MapContainer center={[40.2, -3.7]} zoom={6} className={`map${picking ? " is-picking" : ""}`} zoomControl={false} attributionControl>
      <LayersControl position="bottomright">
        <LayersControl.BaseLayer checked name="Mapa">
          <TileLayer referrerPolicy={TILE_REFERRER} className="tiles" attribution='&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a>' url="https://tile.openstreetmap.org/{z}/{x}/{y}.png" maxZoom={19} />
        </LayersControl.BaseLayer>
        <LayersControl.BaseLayer name="Ciclismo (CyclOSM)">
          <TileLayer referrerPolicy={TILE_REFERRER} attribution='<a href="https://www.cyclosm.org">CyclOSM</a>, &copy; OpenStreetMap' url="https://{s}.tile-cyclosm.openstreetmap.fr/cyclosm/{z}/{x}/{y}.png" maxZoom={20} />
        </LayersControl.BaseLayer>
        <LayersControl.BaseLayer name="Relieve (OpenTopoMap)">
          <TileLayer referrerPolicy={TILE_REFERRER} attribution='&copy; <a href="https://opentopomap.org">OpenTopoMap</a>, &copy; OpenStreetMap' url="https://{s}.tile.opentopomap.org/{z}/{x}/{y}.png" maxZoom={17} />
        </LayersControl.BaseLayer>
      </LayersControl>

      {parts.map((pts, i) => (
        <Polyline key={`c${i}`} positions={pts} interactive={false} pathOptions={{ color: "#fff", weight: 9, opacity: 0.95, lineCap: "round", lineJoin: "round" }} />
      ))}
      {parts.map((pts, i) => (
        <Polyline key={`s${i}`} positions={pts} interactive={false} pathOptions={{ color: STAGE_COLORS[i % STAGE_COLORS.length], weight: 5, lineCap: "round", lineJoin: "round" }} />
      ))}

      {first && <Marker position={[first[0], first[1]]} icon={endIcon(loop ? "⟲" : "S")} title={loop ? "Salida y llegada" : "Salida"} interactive={false} />}
      {last && !loop && <Marker position={[last[0], last[1]]} icon={endIcon("L")} title="Llegada" interactive={false} />}

      {plan.waypoints.map((w) => (
        <Marker key={w.id} position={[w.lat, w.lon]} icon={wptIcon(w)} title={w.name}>
          <Popup>
            <strong>{w.name}</strong>
            <div className="popup-kind">
              {PLAN_KINDS[w.kind]?.label} · km {n1(w.km)}
              {w.distance_m >= 20 && ` · a ${w.distance_m} m de la ruta`}
            </div>
            {props.onWaypointRemove && (
              <button className="link popup-action" onClick={() => props.onWaypointRemove?.(w)}>
                Quitar este waypoint
              </button>
            )}
          </Popup>
        </Marker>
      ))}

      {plan.cuts.map((km, i) => {
        const [lat, lon] = pointAtKm(plan.line, km);
        return (
          <Marker
            key={`cut${i}-${km}`}
            position={[lat, lon]}
            icon={cutIcon(i + 2)}
            draggable={!!props.onCutMove}
            title={`Empieza la etapa ${i + 2} (km ${n1(km)}). Arrástralo para moverlo.`}
            eventHandlers={{ dragend: (e) => { const ll = (e.target as L.Marker).getLatLng(); props.onCutMove?.(i, ll.lat, ll.lng); } }}
          >
            <Popup>
              <strong>Empieza la etapa {i + 2}</strong>
              <div className="popup-kind">km {n1(km)} · arrástralo para moverlo</div>
              {props.onCutRemove && (
                <button className="link popup-action" onClick={() => props.onCutRemove?.(i)}>
                  Quitar este corte
                </button>
              )}
            </Popup>
          </Marker>
        );
      })}

      {props.draftPoint && (
        <Marker
          position={[props.draftPoint.lat, props.draftPoint.lon]}
          interactive={false}
          icon={L.divIcon({ className: "", html: '<span class="pin-draft"></span>', iconSize: [22, 22], iconAnchor: [11, 11] })}
        />
      )}

      <Fit plan={plan} fitKey={fitKey} />
      <Clicks onMapClick={props.onMapClick} />
    </MapContainer>
  );
}
