"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useState } from "react";
import { Icon } from "@/components/Icons";
import MapView from "@/components/Map";
import Ridge from "@/components/Ridge";
import { Protected, TopBar } from "@/components/Shell";
import { api } from "@/lib/api";
import { fmtRange, n0 } from "@/lib/format";
import { MIN_DAYS, MIN_KM, parseGpxFile, preview, type Preview } from "@/lib/gpx";
import type { TripSummary } from "@/lib/types";

export default function ImportPage() {
  return (
    <Protected>
      <Importer />
    </Protected>
  );
}

function Importer() {
  const router = useRouter();
  const [files, setFiles] = useState<File[]>([]);
  const [pv, setPv] = useState<Preview | null>(null);
  const [title, setTitle] = useState("");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const [over, setOver] = useState(false);

  const take = async (list: File[]) => {
    const gpx = list.filter((f) => /\.gpx$/i.test(f.name));
    setError("");
    setPv(null);
    if (!gpx.length) {
      if (list.length) setError("Solo se admiten ficheros .gpx.");
      return;
    }
    setFiles(gpx);
    try {
      const parsed = await Promise.all(gpx.map(parseGpxFile));
      const p = preview(parsed);
      setPv(p);
      setTitle(parsed.length === 1 ? parsed[0].name : "");
    } catch (e) {
      setError((e as Error).message);
    }
  };

  const save = async () => {
    setBusy(true);
    setError("");
    const fd = new FormData();
    files.forEach((f) => fd.append("files", f));
    fd.append("title", title);
    try {
      const trip = await api<TripSummary>("/api/trips/import", { method: "POST", body: fd });
      router.push(`/viajes/${trip.id}`);
    } catch (e) {
      setError((e as Error).message);
      setBusy(false);
    }
  };

  const s = pv?.summary;

  return (
    <div className="split">
      <div className="pane">
        <TopBar />
        <div className="pane-body">
          <Link href="/" className="back">
            <Icon name="left" size={16} /> Todos los viajes
          </Link>
          <h1 className="page-title">Importar un viaje</h1>
          <p className="lede">
            Sube el GPX del viaje o uno por cada día. Se guardan los viajes de más de {MIN_KM} km o de {MIN_DAYS} días o más; las salidas cortas se quedan fuera.
          </p>

          <label
            className={`drop${over ? " is-over" : ""}`}
            onDragOver={(e) => (e.preventDefault(), setOver(true))}
            onDragLeave={() => setOver(false)}
            onDrop={(e) => {
              e.preventDefault();
              setOver(false);
              take(Array.from(e.dataTransfer.files));
            }}
          >
            <input type="file" accept=".gpx,application/gpx+xml" multiple onChange={(e) => take(Array.from(e.target.files ?? []))} />
            <Icon name="upload" size={28} />
            <span className="drop-main">{files.length ? `${files.length} ${files.length === 1 ? "fichero" : "ficheros"}: ${files.map((f) => f.name).join(", ")}` : "Arrastra aquí tus GPX"}</span>
            <span className="drop-sub">{files.length ? "Pulsa para cambiarlos" : "o pulsa para buscarlos"}</span>
          </label>

          {error && <p className="error">{error}</p>}

          {s && pv && (
            <div className="verdict-block">
              <p className={`verdict ${s.eligible ? "yes" : "no"}`}>
                {s.eligible
                  ? `Entra: ${s.reasons.join(" y ")}.`
                  : `Se queda corto: ${n0(s.distance_km)} km en ${s.days} ${s.days === 1 ? "día" : "días"}. ${s.rule}.`}
              </p>
              <Ridge profile={pv.profile} color={s.eligible ? "#2F4858" : "#9AA8A3"} height={90} />
              <p className="figures">
                <span><b>{n0(s.distance_km)}</b> km</span>
                <span><b>{n0(s.elevation_gain_m)}</b> m de subida</span>
                <span><b>{s.days}</b> {s.days === 1 ? "día" : "días"}</span>
              </p>
              {s.start_time && <p className="muted">{fmtRange(s.start_time, s.end_time)}</p>}
              {!s.has_times && <p className="muted small">El GPX no tiene horas, así que se cuenta un día por fichero.</p>}

              {s.stages.length > 1 && (
                <ol className="stage-list">
                  {s.stages.map((st, i) => (
                    <li key={i}>
                      <span className="stage-n">Día {i + 1}</span>
                      <span className="stage-name">{st.name}</span>
                      <span className="stage-fig">{n0(st.distance_km)} km, {n0(st.elevation_gain_m)} m</span>
                    </li>
                  ))}
                </ol>
              )}

              {s.eligible && (
                <div className="form">
                  <label>
                    Nombre del viaje
                    <input value={title} onChange={(e) => setTitle(e.target.value)} placeholder="Transpirenaica en cuatro días" />
                  </label>
                  <button className="btn btn-big" onClick={save} disabled={busy}>
                    {busy ? "Guardando…" : "Guardar viaje"}
                  </button>
                </div>
              )}
            </div>
          )}
        </div>
      </div>
      <div className="map-col">
        <MapView lines={pv ? [{ id: "preview", color: s?.eligible ? "#2F4858" : "#9AA8A3", segments: pv.geometry }] : []} fitKey={`${files.map((f) => f.name).join()}-${pv ? "ok" : "none"}`} drawIn />
      </div>
    </div>
  );
}
