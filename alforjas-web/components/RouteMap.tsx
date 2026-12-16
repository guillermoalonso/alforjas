"use client";

import "leaflet/dist/leaflet.css";
import L from "leaflet";
import { useEffect, useMemo, useRef } from "react";
import { CircleMarker, LayersControl, MapContainer, Marker, Polyline, Popup, TileLayer, useMap, useMapEvents } from "react-leaflet";
import { KINDS, iconSvg } from "./Icons";
import { apiUrl } from "@/lib/api";
import type { Photo, Poi, Segments } from "@/lib/types";

export interface MapLine {
  id: number | string;
  color: string;
  segments: Segments;
}

export interface MapProps {
  lines: MapLine[];
  photos?: Photo[];
  pois?: Poi[];
  activeId?: MapLine["id"] | null;
  hoverPoint?: { lat: number; lon: number } | null;
  /** Punto elegido en el mapa que aún no se ha guardado. */
  draftPoint?: { lat: number; lon: number } | null;
  picking?: boolean;
  /** Al cambiar, el mapa vuelve a encuadrar (y, si `drawIn`, dibuja la ruta). */
  fitKey?: string | number;
  drawIn?: boolean;
  onLineHover?: (id: MapLine["id"] | null) => void;
  onLineClick?: (id: MapLine["id"]) => void;
  onPhotoClick?: (p: Photo) => void;
  onMapClick?: (lat: number, lon: number) => void;
}

const reducedMotion = () => typeof window !== "undefined" && window.matchMedia("(prefers-reduced-motion: reduce)").matches;

function Fit({ lines, fitKey }: { lines: MapLine[]; fitKey?: MapProps["fitKey"] }) {
  const map = useMap();
  useEffect(() => {
    const pts = lines.flatMap((l) => l.segments.flat()) as [number, number][];
    if (pts.length) map.fitBounds(L.latLngBounds(pts), { padding: [36, 36], animate: false });
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [fitKey, map]);
  return null;
}

function Clicks({ onMapClick }: { onMapClick?: MapProps["onMapClick"] }) {
  useMapEvents({ click: (e) => onMapClick?.(e.latlng.lat, e.latlng.lng) });
  return null;
}

/** Una ruta: contorno blanco + línea de color, como en un mapa de papel. */
function Route({ line, state, drawIn, fitKey, onHover, onClick }: {
  line: MapLine;
  state: "normal" | "active" | "dim";
  drawIn?: boolean;
  fitKey?: MapProps["fitKey"];
  onHover?: MapProps["onLineHover"];
  onClick?: MapProps["onLineClick"];
}) {
  const ref = useRef<L.Polyline>(null);
  useEffect(() => {
    if (!drawIn || reducedMotion()) return;
    const el = ref.current?.getElement() as SVGPathElement | undefined;
    if (!el?.getTotalLength) return;
    const len = el.getTotalLength();
    el.style.transition = "none";
    el.style.strokeDasharray = `${len}`;
    el.style.strokeDashoffset = `${len}`;
    el.getBoundingClientRect();
    el.style.transition = "stroke-dashoffset 1.6s cubic-bezier(.45,.05,.2,1)";
    el.style.strokeDashoffset = "0";
    const done = () => {
      el.style.strokeDasharray = "";
      el.style.strokeDashoffset = "";
      el.style.transition = "";
    };
    el.addEventListener("transitionend", done, { once: true });
    return () => el.removeEventListener("transitionend", done);
  }, [fitKey, drawIn]);

  const weight = state === "active" ? 6 : 4;
  const handlers = {
    mouseover: () => onHover?.(line.id),
    mouseout: () => onHover?.(null),
    click: () => onClick?.(line.id),
  };
  const positions = line.segments as [number, number][][];
  return (
    <>
      <Polyline positions={positions} interactive={false} pathOptions={{ color: "#fff", weight: weight + 4, opacity: state === "dim" ? 0.4 : 0.95, lineCap: "round", lineJoin: "round" }} />
      <Polyline
        ref={ref}
        positions={positions}
        eventHandlers={handlers}
        pathOptions={{ color: line.color, weight, opacity: state === "dim" ? 0.35 : 1, lineCap: "round", lineJoin: "round", className: "route-line" }}
      />
    </>
  );
}

// La web no envía `Referer` (ver next.config.mjs), pero los servidores de teselas de OpenStreetMap lo
// exigen y bloquean sin él. Solo en las teselas se envía el origen (el dominio, sin la ruta de la página).
const TILE_REFERRER = "origin";

export default function RouteMap(props: MapProps) {
  const { lines, photos = [], pois = [], activeId, hoverPoint, picking, fitKey, drawIn } = props;
  const placed = useMemo(() => photos.filter((p) => p.lat != null && p.lon != null), [photos]);

  const photoIcon = (p: Photo) =>
    L.divIcon({
      className: "",
      html: `<span class="pin-photo"><img src="${apiUrl(p.thumb_url)}" alt=""/></span>`,
      iconSize: [32, 32],
      iconAnchor: [16, 16],
    });
  const poiIcon = (p: Poi) => {
    const k = KINDS[p.kind] ?? KINDS.otro;
    return L.divIcon({
      className: "",
      html: `<span class="pin-poi" style="--k:${k.color}">${iconSvg(k.icon, 13)}</span>`,
      iconSize: [24, 24],
      iconAnchor: [12, 12],
    });
  };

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

      {lines.map((l) => (
        <Route
          key={l.id}
          line={l}
          state={activeId == null ? "normal" : activeId === l.id ? "active" : "dim"}
          drawIn={drawIn}
          fitKey={fitKey}
          onHover={props.onLineHover}
          onClick={props.onLineClick}
        />
      ))}

      {placed.map((p) => (
        <Marker key={`f${p.id}`} position={[p.lat!, p.lon!]} icon={photoIcon(p)} eventHandlers={{ click: () => props.onPhotoClick?.(p) }} title={p.caption || "Foto"} />
      ))}

      {pois.map((p) => (
        <Marker key={`p${p.id}`} position={[p.lat, p.lon]} icon={poiIcon(p)} title={p.name}>
          <Popup>
            <strong>{p.name}</strong>
            <div className="popup-kind">{KINDS[p.kind]?.label}</div>
            {p.description && <p>{p.description}</p>}
          </Popup>
        </Marker>
      ))}

      {props.draftPoint && (
        <Marker
          position={[props.draftPoint.lat, props.draftPoint.lon]}
          interactive={false}
          icon={L.divIcon({ className: "", html: '<span class="pin-draft"></span>', iconSize: [22, 22], iconAnchor: [11, 11] })}
        />
      )}

      {hoverPoint && (
        <CircleMarker center={[hoverPoint.lat, hoverPoint.lon]} radius={8} interactive={false} pathOptions={{ color: "#1D2B3A", weight: 3, fillColor: "#F2C14E", fillOpacity: 1 }} />
      )}

      <Fit lines={lines} fitKey={fitKey} />
      <Clicks onMapClick={props.onMapClick} />
    </MapContainer>
  );
}
