"use client";

import Link from "next/link";
import { useParams, useRouter } from "next/navigation";
import { useEffect, useMemo, useRef, useState } from "react";
import Diary from "@/components/Diary";
import { Icon } from "@/components/Icons";
import Lightbox from "@/components/Lightbox";
import MapView, { type MapLine } from "@/components/Map";
import Packing from "@/components/Packing";
import Photos from "@/components/Photos";
import Profile from "@/components/Profile";
import RideData from "@/components/RideData";
import { Protected, TopBar } from "@/components/Shell";
import Stops from "@/components/Stops";
import { api, json } from "@/lib/api";
import { fmtRange, n0 } from "@/lib/format";
import type { Photo, Poi, ProfilePoint, TripDetail, TripSummary } from "@/lib/types";

type Picking = { kind: "poi"; label: string } | { kind: "photo"; photo: Photo } | null;

const TABS = [
  ["diario", "Diario"],
  ["equipaje", "Equipaje"],
  ["datos", "Datos"],
  ["paradas", "Paradas"],
  ["fotos", "Fotos"],
] as const;
type Tab = (typeof TABS)[number][0];

export default function TripPage() {
  return (
    <Protected>
      <Trip />
    </Protected>
  );
}

function Trip() {
  const { id } = useParams<{ id: string }>();
  const router = useRouter();
  const [trip, setTrip] = useState<TripDetail | null>(null);
  const [photos, setPhotos] = useState<Photo[]>([]);
  const [pois, setPois] = useState<Poi[]>([]);
  const [error, setError] = useState("");
  const [tab, setTab] = useState<Tab>("diario");
  const [hover, setHover] = useState<ProfilePoint | null>(null);
  const [lb, setLb] = useState<number | null>(null);
  const [picking, setPicking] = useState<Picking>(null);
  const [picked, setPicked] = useState<{ lat: number; lon: number } | null>(null);
  const mapRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    api<TripDetail>(`/api/trips/${id}`)
      .then((t) => {
        // Al desplegar, la web se publica antes que la API: hasta entonces faltan estos dos campos.
        setTrip({ ...t, quote: t.quote ?? "", packing: t.packing ?? [] });
        setPhotos(t.photos);
        setPois(t.pois);
      })
      .catch((e) => setError(e.message));
  }, [id]);

  // Desde la búsqueda se llega con #parada-N: la lista no existe hasta que carga el viaje.
  useEffect(() => {
    if (trip && /^#parada-\d+$/.test(window.location.hash)) setTab("paradas");
  }, [trip?.id]); // eslint-disable-line react-hooks/exhaustive-deps
  useEffect(() => {
    const { hash } = window.location;
    const stop = tab === "paradas" && /^#parada-\d+$/.test(hash) && document.querySelector(hash);
    if (!stop) return;
    stop.classList.add("found");
    stop.scrollIntoView({ block: "center" });
  }, [tab]);

  const lines: MapLine[] = useMemo(
    () => (trip ? [{ id: trip.id, color: trip.color, segments: trip.stages.flatMap((s) => s.geometry) }] : []),
    [trip],
  );

  const startPicking = (p: NonNullable<Picking>) => {
    setPicking(p);
    if (window.matchMedia("(max-width: 900px)").matches) mapRef.current?.scrollIntoView({ behavior: "smooth" });
  };

  const onMapClick = async (lat: number, lon: number) => {
    if (!picking) return;
    if (picking.kind === "photo") {
      const u = await api<Photo>(`/api/photos/${picking.photo.id}`, { method: "PATCH", body: json({ lat, lon }) });
      setPhotos((ps) => ps.map((p) => (p.id === u.id ? u : p)));
    } else {
      setPicked({ lat, lon });
    }
    setPicking(null);
  };

  const remove = async () => {
    if (!trip) return;
    if (!confirm(`¿Borrar «${trip.title}»? Se borran también sus fotos y paradas, y no se puede deshacer.`)) return;
    await api(`/api/trips/${trip.id}`, { method: "DELETE" });
    router.push("/");
  };

  if (error)
    return (
      <div className="solo">
        <TopBar />
        <p className="error">{error}</p>
        <Link href="/" className="link">Volver a todos los viajes</Link>
      </div>
    );
  if (!trip) return <div className="booting" aria-busy="true" />;

  const placingId = picking?.kind === "photo" ? picking.photo.id : null;

  const onSaved = (t: TripSummary) => setTrip((prev) => prev && { ...prev, ...t });

  const openTab = (k: Tab) => {
    setTab(k);
    // En el móvil las pestañas quedan debajo del perfil: al elegir una, se sube hasta su contenido.
    if (window.matchMedia("(max-width: 900px)").matches)
      requestAnimationFrame(() => document.getElementById(`panel-${k}`)?.scrollIntoView({ block: "start" }));
  };

  const onTabKey = (e: React.KeyboardEvent) => {
    const step = { ArrowRight: 1, ArrowLeft: -1 }[e.key];
    if (!step) return;
    const next = TABS[(TABS.findIndex(([k]) => k === tab) + step + TABS.length) % TABS.length][0];
    setTab(next);
    document.getElementById(`tab-${next}`)?.focus();
  };

  // Todas las pestañas siguen montadas: cambiar de una a otra no pierde lo que se está escribiendo.
  const panel = (name: Tab, content: React.ReactNode) => (
    <div role="tabpanel" id={`panel-${name}`} aria-labelledby={`tab-${name}`} className="panel" hidden={tab !== name}>
      {content}
    </div>
  );

  return (
    <div className="trip">
      <div className="trip-pane">
        <TopBar />
        <header className="trip-head">
          <Link href="/" className="back">
            <Icon name="left" size={16} /> Todos los viajes
          </Link>
          <h1 className="trip-title">{trip.title}</h1>
          <p className="trip-when">
            {fmtRange(trip.start_time, trip.end_time)}
            {trip.region && `, ${trip.region}`}
          </p>
          <p className="figures">
            <span><b>{n0(trip.distance_km)}</b> km</span>
            <span><b>{n0(trip.elevation_gain_m)}</b> m de subida</span>
            <span><b>{trip.days}</b> {trip.days === 1 ? "día" : "días"}</span>
          </p>
        </header>
        <div className="tabs" role="tablist" aria-label="Partes del viaje" onKeyDown={onTabKey}>
          {TABS.map(([k, label]) => (
            <button
              key={k}
              role="tab"
              id={`tab-${k}`}
              aria-controls={`panel-${k}`}
              aria-selected={tab === k}
              tabIndex={tab === k ? 0 : -1}
              onClick={() => openTab(k)}
            >
              {label}
            </button>
          ))}
        </div>
        {panel("diario", <Diary trip={trip} onSaved={onSaved} onDelete={remove} />)}
        {panel("equipaje", <Packing trip={trip} onSaved={onSaved} />)}
        {panel("datos", <RideData trip={trip} onCompleted={setTrip} />)}
        {panel(
          "paradas",
          <Stops
            tripId={trip.id}
            pois={pois}
            setPois={setPois}
            picked={picked}
            picking={picking?.kind === "poi"}
            startPicking={(label) => startPicking({ kind: "poi", label })}
            stopPicking={() => (setPicking(null), setPicked(null))}
          />,
        )}
        {panel(
          "fotos",
          <Photos
            tripId={trip.id}
            photos={photos}
            setPhotos={setPhotos}
            onOpen={(p) => setLb(photos.findIndex((x) => x.id === p.id))}
            placingId={placingId}
            startPlacing={(p) => startPicking({ kind: "photo", photo: p })}
          />,
        )}
      </div>
      <div className="map-col" ref={mapRef}>
        {picking && (
          <div className="pick-banner" role="status">
            <span>
              Toca el mapa para situar {picking.kind === "photo" ? (picking.photo.caption ? `«${picking.photo.caption}»` : "la foto") : picking.label}.
            </span>
            <button className="btn-quiet" onClick={() => setPicking(null)}>
              Cancelar
            </button>
          </div>
        )}
        <MapView
          lines={lines}
          photos={photos}
          pois={pois}
          fitKey={trip.id}
          drawIn
          hoverPoint={hover ? { lat: hover[2], lon: hover[3] } : null}
          draftPoint={picked}
          picking={!!picking}
          onMapClick={onMapClick}
          onPhotoClick={(p) => setLb(photos.findIndex((x) => x.id === p.id))}
        />
      </div>
      <div className="trip-profile">
        <Profile
          profile={trip.profile}
          stages={trip.stages}
          photos={photos}
          pois={pois}
          color={trip.color}
          onHover={setHover}
          onPhotoClick={(p) => setLb(photos.findIndex((x) => x.id === p.id))}
        />
      </div>
      {lb !== null && lb >= 0 && <Lightbox photos={photos} index={lb} onChange={setLb} onClose={() => setLb(null)} />}
    </div>
  );
}
