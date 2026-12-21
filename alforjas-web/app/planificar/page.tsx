"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useEffect, useState } from "react";
import { Icon } from "@/components/Icons";
import { Protected, TopBar } from "@/components/Shell";
import { api } from "@/lib/api";
import { fmtDay, n0, plural } from "@/lib/format";
import type { PlanDetail, PlanListItem } from "@/lib/types";

export default function PlansPage() {
  return (
    <Protected>
      <Plans />
    </Protected>
  );
}

function Plans() {
  const router = useRouter();
  const [plans, setPlans] = useState<PlanListItem[] | null>(null);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const [over, setOver] = useState(false);

  useEffect(() => {
    api<PlanListItem[]>("/api/plans").then(setPlans).catch((e) => setError(e.message));
  }, []);

  const upload = async (list: File[]) => {
    const file = list[0];
    if (!file) return;
    if (!/\.(gpx|kml)$/i.test(file.name)) {
      setError("Sube un fichero .gpx o .kml.");
      return;
    }
    setBusy(true);
    setError("");
    const fd = new FormData();
    fd.append("file", file);
    try {
      const plan = await api<PlanDetail>("/api/plans", { method: "POST", body: fd });
      router.push(`/planificar/${plan.id}`);
    } catch (e) {
      setError((e as Error).message);
      setBusy(false);
    }
  };

  return (
    <div className="solo plans">
      <TopBar />
      <Link href="/" className="back">
        <Icon name="left" size={16} /> Todos los viajes
      </Link>
      <h1 className="page-title">Planificar una ruta</h1>
      <p className="lede">Sube el track de una ruta que quieras hacer, pártela en etapas, añade agua, campings o talleres de OpenStreetMap y llévatela en GPX.</p>

      <label
        className={`drop${over ? " is-over" : ""}`}
        aria-busy={busy}
        onDragOver={(e) => (e.preventDefault(), setOver(true))}
        onDragLeave={() => setOver(false)}
        onDrop={(e) => {
          e.preventDefault();
          setOver(false);
          upload(Array.from(e.dataTransfer.files));
        }}
      >
        <input type="file" accept=".gpx,.kml,application/gpx+xml,application/vnd.google-earth.kml+xml" disabled={busy} onChange={(e) => upload(Array.from(e.target.files ?? []))} />
        <Icon name="upload" size={28} />
        <span className="drop-main">{busy ? "Leyendo la ruta…" : "Sube un GPX o KML"}</span>
        <span className="drop-sub">Arrástralo aquí o pulsa para buscarlo</span>
      </label>

      {error && <p className="error">{error}</p>}

      {plans && plans.length > 0 && (
        <section className="block">
          <div className="block-head">
            <h2>Tus planificaciones</h2>
          </div>
          <ul className="plan-list">
            {plans.map((p) => (
              <li key={p.id}>
                <Link href={`/planificar/${p.id}`} className="plan-row">
                  <strong>{p.name}</strong>
                  <span className="muted small">
                    {n0(p.distance_km)} km · {n0(p.elevation_gain_m)} m de subida · {plural(p.stage_count, "etapa", "etapas")}
                    {p.start_date && ` · desde el ${fmtDay(p.start_date)}`}
                  </span>
                </Link>
              </li>
            ))}
          </ul>
        </section>
      )}
    </div>
  );
}
