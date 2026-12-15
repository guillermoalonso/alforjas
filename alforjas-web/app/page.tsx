"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useEffect, useMemo, useState } from "react";
import { Icon } from "@/components/Icons";
import Lightbox from "@/components/Lightbox";
import MapView, { type MapLine } from "@/components/Map";
import Ridge from "@/components/Ridge";
import { Protected, TopBar } from "@/components/Shell";
import { api } from "@/lib/api";
import { capitalize, fmtMonth, n0, plural } from "@/lib/format";
import type { Photo, TripListItem } from "@/lib/types";

export default function Home() {
  return (
    <Protected>
      <Cordillera />
    </Protected>
  );
}

function Cordillera() {
  const router = useRouter();
  const [trips, setTrips] = useState<TripListItem[] | null>(null);
  const [photos, setPhotos] = useState<Photo[]>([]);
  const [active, setActive] = useState<number | null>(null);
  const [lb, setLb] = useState<number | null>(null);
  const [error, setError] = useState("");

  useEffect(() => {
    Promise.all([api<TripListItem[]>("/api/trips"), api<Photo[]>("/api/photos")])
      .then(([t, p]) => {
        setTrips(t);
        setPhotos(p);
      })
      .catch((e) => setError(e.message));
  }, []);

  const scale = useMemo(() => {
    const all = trips ?? [];
    return {
      maxEle: Math.max(1000, ...all.flatMap((t) => t.profile.map((p) => p[1]))),
      maxKm: Math.max(1, ...all.map((t) => t.distance_km)),
    };
  }, [trips]);

  const years = useMemo(() => {
    const m = new Map<string, TripListItem[]>();
    (trips ?? []).forEach((t) => {
      const y = t.start_time ? String(new Date(t.start_time).getFullYear()) : "Sin fecha";
      m.set(y, [...(m.get(y) ?? []), t]);
    });
    return [...m.entries()];
  }, [trips]);

  const lines: MapLine[] = (trips ?? []).map((t) => ({ id: t.id, color: t.color, segments: t.geometry }));
  const total = (trips ?? []).reduce((a, t) => ({ km: a.km + t.distance_km, m: a.m + t.elevation_gain_m, d: a.d + t.days }), { km: 0, m: 0, d: 0 });

  return (
    <div className="split">
      <div className="pane">
        <TopBar />
        <div className="pane-body">
          <header className="home-head">
            <h1>Tus viajes</h1>
            {trips && trips.length > 0 && (
              <p className="home-summary">
                {plural(trips.length, "viaje", "viajes")}, {n0(total.km)} km pedaleados y {n0(total.m)} m de subida en {plural(total.d, "día", "días")} sobre la bici.
              </p>
            )}
            <Link href="/importar" className="btn">
              <Icon name="upload" size={18} /> Importar un viaje
            </Link>
          </header>

          {error && <p className="error">{error}</p>}

          {trips?.length === 0 && (
            <div className="empty-range">
              <svg viewBox="0 0 400 60" aria-hidden>
                <path d="M0 50 H400" stroke="var(--ink)" strokeWidth="2" strokeDasharray="6 6" />
              </svg>
              <p>Aquí cada viaje será una montaña con la forma de su perfil. De momento está todo llano.</p>
              <Link href="/importar" className="btn">
                Importar el primer GPX
              </Link>
            </div>
          )}

          <div className={`range${active != null ? " has-active" : ""}`}>
            {years.map(([year, list]) => (
              <section key={year} aria-labelledby={`y${year}`}>
                <h2 className="year" id={`y${year}`}>
                  {year}
                </h2>
                {list.map((t) => (
                  <Link
                    key={t.id}
                    href={`/viajes/${t.id}`}
                    className={`trip-row${active === t.id ? " is-active" : ""}`}
                    onMouseEnter={() => setActive(t.id)}
                    onMouseLeave={() => setActive(null)}
                    onFocus={() => setActive(t.id)}
                    onBlur={() => setActive(null)}
                  >
                    <h3>{t.title}</h3>
                    <p className="trip-when">
                      {capitalize(fmtMonth(t.start_time))}
                      {t.region && `, ${t.region}`}
                    </p>
                    <Ridge profile={t.profile} color={t.color} maxEle={scale.maxEle} maxKm={scale.maxKm} height={70} />
                    <p className="figures">
                      <span><b>{n0(t.distance_km)}</b> km</span>
                      <span><b>{n0(t.elevation_gain_m)}</b> m de subida</span>
                      <span><b>{t.days}</b> {t.days === 1 ? "día" : "días"}</span>
                      {t.photo_count > 0 && <span><b>{t.photo_count}</b> {t.photo_count === 1 ? "foto" : "fotos"}</span>}
                    </p>
                  </Link>
                ))}
              </section>
            ))}
          </div>
          {trips && trips.length > 1 && (
            <p className="scale-note">Todas las montañas están dibujadas a la misma escala: el ancho es la distancia y la altura, la altitud.</p>
          )}
        </div>
      </div>
      <div className="map-col">
        <MapView
          lines={lines}
          photos={active != null ? photos.filter((p) => p.trip_id === active) : []}
          activeId={active}
          fitKey={trips?.length ?? 0}
          onLineHover={(id) => setActive(id as number | null)}
          onLineClick={(id) => router.push(`/viajes/${id}`)}
          onPhotoClick={(p) => setLb(photos.findIndex((x) => x.id === p.id))}
        />
      </div>
      {lb !== null && <Lightbox photos={photos} index={lb} onChange={setLb} onClose={() => setLb(null)} />}
    </div>
  );
}
