"use client";

import dynamic from "next/dynamic";
import Link from "next/link";
import { useParams, useRouter } from "next/navigation";
import { useEffect, useMemo, useRef, useState } from "react";
import { Icon } from "@/components/Icons";
import { Protected, TopBar } from "@/components/Shell";
import { api, apiUrl, ApiError, json } from "@/lib/api";
import { n0, n1, plural } from "@/lib/format";
import { DISTANCES, PLAN_KINDS, SEARCH_KINDS, STAGE_COLORS, downloadBlob, fmtPlanDate, lodgingLinks, nearestOnLine } from "@/lib/plan";
import type { PlanDetail, PlanKind, PlanWaypoint, SearchKind } from "@/lib/types";

// Leaflet necesita `window`: solo se carga en el navegador.
const PlanMap = dynamic(() => import("@/components/PlanMap"), { ssr: false, loading: () => <div className="map map-loading" /> });

export default function PlanPage() {
  return (
    <Protected>
      <Planner />
    </Protected>
  );
}

type Picking = "cut" | "waypoint" | null;

function Planner() {
  const { id } = useParams<{ id: string }>();
  const router = useRouter();
  const [plan, setPlan] = useState<PlanDetail | null>(null);
  const [error, setError] = useState("");
  const [note, setNote] = useState("");
  const [busy, setBusy] = useState<string | null>(null);
  const [picking, setPicking] = useState<Picking>(null);
  const [fitKey, setFitKey] = useState(0);
  const base = `/api/plans/${id}`;

  useEffect(() => {
    api<PlanDetail>(base)
      .then((p) => {
        setPlan(p);
        setFitKey((k) => k + 1);
      })
      .catch((e) => setError(e.message));
  }, [base]);

  /** Llama a la API y deja el plan que devuelve. `label` dice qué se está haciendo mientras tanto. */
  const run = async (label: string, path: string, init: RequestInit) => {
    setBusy(label);
    setError("");
    setNote("");
    try {
      const p = await api<PlanDetail>(path, init);
      setPlan(p);
      return p;
    } catch (e) {
      setError((e as Error).message);
      return null;
    } finally {
      setBusy(null);
    }
  };
  const patch = (body: object) => run("Guardando…", base, { method: "PATCH", body: json(body) });

  const [draft, setDraft] = useState<{ lat: number; lon: number } | null>(null);

  const onMapClick = (lat: number, lon: number, mpp: number) => {
    if (!plan || !picking) return;
    if (picking === "waypoint") {
      setDraft({ lat, lon });
      return;
    }
    const near = nearestOnLine(plan.line, lat, lon);
    if (near.distM > Math.max(80, 30 * mpp)) {
      setNote("Pulsa sobre el trazado para marcar dónde empieza una etapa.");
      return;
    }
    patch({ cuts: [...plan.cuts, near.km] });
  };
  const onCutMove = (i: number, lat: number, lon: number) => {
    if (!plan) return;
    const near = nearestOnLine(plan.line, lat, lon);
    patch({ cuts: plan.cuts.map((c, j) => (j === i ? near.km : c)) });
  };
  const onCutRemove = (i: number) => plan && patch({ cuts: plan.cuts.filter((_, j) => j !== i) });
  const onWaypointRemove = (w: PlanWaypoint) => run("Quitando…", `${base}/waypoints/${encodeURIComponent(w.id)}`, { method: "DELETE" });

  if (!plan) {
    return (
      <div className="solo">
        <TopBar />
        {error ? <p className="error">{error}</p> : <p className="muted">Cargando la ruta…</p>}
      </div>
    );
  }

  return (
    <div className="split planner">
      <div className="pane">
        <TopBar />
        <div className="pane-body">
          <Link href="/planificar" className="back">
            <Icon name="left" size={16} /> Planificaciones
          </Link>
          <h1 className="trip-title">{plan.name}</h1>
          <p className="figures">
            <span><b>{n0(plan.distance_km)}</b> km</span>
            <span><b>{n0(plan.elevation_gain_m)}</b> m de subida</span>
            <span><b>{plan.stage_count}</b> {plan.stage_count === 1 ? "etapa" : "etapas"}</span>
          </p>

          <div className="planner-status" aria-live="polite">
            {busy && <p className="status">{busy}</p>}
            {error && <p className="error">{error}</p>}
            {note && <p className="status">{note}</p>}
          </div>

          <Step n={1} title="Carga tu ruta">
            <p className="muted small">
              Archivo: {plan.source_filename || "sin nombre"}. Para usar otra ruta, <Link href="/planificar" className="link">sube un GPX o KML nuevo</Link>.
            </p>
            <div className="row-actions">
              <button className="btn-quiet" onClick={() => run("Dando la vuelta a la ruta…", `${base}/reverse`, { method: "POST" })} disabled={!!busy}>
                <Icon name="swap" size={16} /> Invertir sentido del track
              </button>
            </div>
            <p className="verdict yes small-verdict">Track cargado. Ya puedes diseñar las etapas.</p>
          </Step>

          <Step n={2} title="Diseña las etapas">
            <StageDesigner plan={plan} busy={!!busy} picking={picking} setPicking={setPicking} patch={patch} run={run} base={base} />
          </Step>

          <Step n={3} title="Enriquece el track">
            <Enrich plan={plan} busy={!!busy} picking={picking} setPicking={setPicking} draft={draft} setDraft={setDraft} run={run} base={base} />
          </Step>

          <Step n={4} title="Descarga">
            <Downloads plan={plan} base={base} onError={setError} />
            <div className="row-actions danger-zone">
              <button
                className="btn-danger"
                onClick={async () => {
                  if (!confirm(`¿Borrar la planificación «${plan.name}»? No se puede deshacer.`)) return;
                  await api(base, { method: "DELETE" }).catch((e) => setError(e.message));
                  router.push("/planificar");
                }}
              >
                <Icon name="trash" size={16} /> Borrar la planificación
              </button>
            </div>
          </Step>
        </div>
      </div>
      <div className="map-col">
        <PlanMap
          plan={plan}
          picking={picking}
          draftPoint={draft}
          fitKey={fitKey}
          onMapClick={onMapClick}
          onCutMove={onCutMove}
          onCutRemove={onCutRemove}
          onWaypointRemove={onWaypointRemove}
        />
        {picking && (
          <p className="map-hint">
            {picking === "cut" ? "Pulsa sobre el trazado donde empezará cada nueva etapa." : "Pulsa en el mapa donde quieras el waypoint."}
          </p>
        )}
      </div>
    </div>
  );
}

/** Un paso plegable: «1. Carga tu ruta −». */
function Step({ n, title, children }: { n: number; title: string; children: React.ReactNode }) {
  const [open, setOpen] = useState(true);
  return (
    <section className="step">
      <h2>
        <button className="step-head" aria-expanded={open} onClick={() => setOpen(!open)}>
          <span>{n}. {title}</span>
          <span className="step-toggle" aria-hidden>{open ? "−" : "+"}</span>
        </button>
      </h2>
      {open && <div className="step-body">{children}</div>}
    </section>
  );
}

type Run = (label: string, path: string, init: RequestInit) => Promise<PlanDetail | null>;

function StageDesigner({ plan, busy, picking, setPicking, patch, run, base }: {
  plan: PlanDetail;
  busy: boolean;
  picking: Picking;
  setPicking: (p: Picking) => void;
  patch: (body: object) => Promise<PlanDetail | null>;
  run: Run;
  base: string;
}) {
  const [mode, setMode] = useState<"manual" | "auto">("manual");
  const [by, setBy] = useState<"km" | "days">("km");
  const [value, setValue] = useState("60");
  const [start, setStart] = useState(plan.start_date ?? "");
  const [adults, setAdults] = useState(String(plan.adults));
  const [rooms, setRooms] = useState(String(plan.rooms));
  const timer = useRef<ReturnType<typeof setTimeout>>(undefined);

  // Fechas y viajeros se guardan solos, un momento después de dejar de escribir.
  const saveTravel = (next: { start?: string; adults?: string; rooms?: string }) => {
    const s = next.start ?? start, a = Number(next.adults ?? adults), r = Number(next.rooms ?? rooms);
    clearTimeout(timer.current);
    if (!(a >= 1 && a <= 30 && r >= 1 && r <= 30)) return;
    timer.current = setTimeout(() => patch({ start_date: s || null, adults: a, rooms: r }), 600);
  };

  const autoSplit = () => {
    const v = Number(value.replace(",", "."));
    run("Repartiendo las etapas…", `${base}/auto-stages`, { method: "POST", body: json(by === "km" ? { km_per_day: v } : { days: Math.round(v) }) });
  };

  return (
    <>
      <div className="segmented" role="tablist">
        <button role="tab" aria-selected={mode === "manual"} onClick={() => setMode("manual")}>Manual</button>
        <button role="tab" aria-selected={mode === "auto"} onClick={() => { setMode("auto"); setPicking(null); }}>Automático</button>
      </div>

      {mode === "manual" ? (
        <>
          <p className="small">Pulsa sobre el trazado para indicar dónde comenzará cada nueva etapa. Después podrás mover los marcadores.</p>
          <button className={picking === "cut" ? "btn" : "btn-outline"} onClick={() => setPicking(picking === "cut" ? null : "cut")}>
            <Icon name="flag" size={18} /> {picking === "cut" ? "Terminar de marcar" : "Marcar etapas en el mapa"}
          </button>
        </>
      ) : (
        <div className="auto-split">
          <fieldset className="row">
            <legend className="sr-only">Cómo repartir</legend>
            <label className="radio"><input type="radio" checked={by === "km"} onChange={() => { setBy("km"); setValue("60"); }} /> Km por día</label>
            <label className="radio"><input type="radio" checked={by === "days"} onChange={() => { setBy("days"); setValue("3"); }} /> Número de días</label>
          </fieldset>
          <div className="row">
            <label className="narrow">
              {by === "km" ? "Km por día" : "Días"}
              <input inputMode="decimal" value={value} onChange={(e) => setValue(e.target.value)} />
            </label>
            <button className="btn" onClick={autoSplit} disabled={busy || !(Number(value.replace(",", ".")) > 0)}>Repartir</button>
          </div>
          <p className="muted small">Etapas de la misma longitud. Si ya has buscado campings, albergues o refugios, cada corte se acerca al más próximo.</p>
        </div>
      )}

      <fieldset className="travel">
        <legend>Fechas y viajeros (opcional)</legend>
        <div className="row">
          <label>
            Inicio
            <input type="date" value={start} onChange={(e) => { setStart(e.target.value); saveTravel({ start: e.target.value }); }} />
          </label>
          <label className="narrow">
            Adultos
            <input type="number" min={1} max={30} value={adults} onChange={(e) => { setAdults(e.target.value); saveTravel({ adults: e.target.value }); }} />
          </label>
          <label className="narrow">
            Habitaciones
            <input type="number" min={1} max={30} value={rooms} onChange={(e) => { setRooms(e.target.value); saveTravel({ rooms: e.target.value }); }} />
          </label>
        </div>
      </fieldset>

      {plan.profile.length > 1 && <StageProfile plan={plan} />}

      <ol className="plan-stages">
        {plan.stages.map((s, i) => {
          const last = i === plan.stages.length - 1;
          const links = last ? null : lodgingLinks(s.end, s.date, plan.adults, plan.rooms);
          return (
            <li key={s.n} style={{ "--k": STAGE_COLORS[i % STAGE_COLORS.length] } as React.CSSProperties}>
              <span className="stage-n">Etapa {s.n}</span>
              <span className="stage-fig">
                {n1(s.distance_km)} km · +{n0(s.gain_m)} / −{n0(s.loss_m)} m
              </span>
              <span className="stage-when muted small">
                {s.date ? fmtPlanDate(s.date) : `km ${n0(s.start_km)} → ${n0(s.end_km)}`}
              </span>
              {links && (
                <span className="stage-sleep small">
                  Dormir al final: <a href={links.booking} target="_blank" rel="noopener noreferrer">Booking</a> · <a href={links.airbnb} target="_blank" rel="noopener noreferrer">Airbnb</a>
                </span>
              )}
            </li>
          );
        })}
      </ol>

      {plan.cuts.length > 0 && (
        <button className="btn-danger" onClick={() => patch({ cuts: [] })} disabled={busy}>
          <Icon name="trash" size={16} /> Eliminar las etapas
        </button>
      )}
    </>
  );
}

/** Perfil de la ruta con una raya donde empieza cada etapa. */
function StageProfile({ plan }: { plan: PlanDetail }) {
  const W = 1000, H = 90;
  const pts = plan.profile;
  const total = plan.distance_km || 1;
  const eles = pts.map((p) => p[1]);
  const lo = Math.min(...eles), hi = Math.max(...eles);
  const span = Math.max(hi - lo, 150);
  const x = (km: number) => (km / total) * W;
  const y = (e: number) => H - 4 - ((e - lo) / span) * (H - 12);
  const d = `M0 ${H} ` + pts.map((p) => `L${x(p[0]).toFixed(1)} ${y(p[1]).toFixed(1)}`).join(" ") + ` L${W} ${H} Z`;
  return (
    <figure className="plan-profile">
      <svg viewBox={`0 0 ${W} ${H}`} preserveAspectRatio="none" role="img" aria-label={`Perfil: de ${n0(lo)} a ${n0(hi)} m de altitud`}>
        <path d={d} fill="#2F4858" />
        {plan.cuts.map((c) => (
          <line key={c} x1={x(c)} x2={x(c)} y1={0} y2={H} className="plan-profile-cut" />
        ))}
      </svg>
      <figcaption className="muted small">
        Altitud entre {n0(lo)} y {n0(hi)} m
      </figcaption>
    </figure>
  );
}

function Enrich({ plan, busy, picking, setPicking, draft, setDraft, run, base }: {
  plan: PlanDetail;
  busy: boolean;
  picking: Picking;
  setPicking: (p: Picking) => void;
  draft: { lat: number; lon: number } | null;
  setDraft: (d: { lat: number; lon: number } | null) => void;
  run: Run;
  base: string;
}) {
  const [kinds, setKinds] = useState<Set<SearchKind>>(new Set(plan.waypoint_kinds.length ? plan.waypoint_kinds : ["agua", "camping", "supermercado"]));
  const [distance, setDistance] = useState(plan.max_distance_m);
  const [name, setName] = useState("");
  const [kind, setKind] = useState<PlanKind>("otro");

  const counts = useMemo(() => {
    const m = new Map<PlanKind, number>();
    plan.waypoints.forEach((w) => m.set(w.kind, (m.get(w.kind) ?? 0) + 1));
    return [...m.entries()];
  }, [plan.waypoints]);
  const manual = plan.waypoints.filter((w) => w.source === "manual");

  const toggle = (k: SearchKind) => {
    const next = new Set(kinds);
    if (next.has(k)) next.delete(k);
    else next.add(k);
    setKinds(next);
  };

  const search = () =>
    run("Buscando en OpenStreetMap… En rutas largas puede tardar un par de minutos.", `${base}/waypoints/search`, {
      method: "POST",
      body: json({ kinds: SEARCH_KINDS.filter((k) => kinds.has(k)), max_distance_m: distance }),
    });

  const addManual = async () => {
    if (!draft || !name.trim()) return;
    const p = await run("Guardando el waypoint…", `${base}/waypoints`, { method: "POST", body: json({ ...draft, name, kind }) });
    if (p) {
      setDraft(null);
      setName("");
      setPicking(null);
    }
  };

  return (
    <>
      <fieldset className="kind-picker">
        <legend>Qué buscar cerca de la ruta</legend>
        {SEARCH_KINDS.map((k) => (
          <label key={k} className="kind-chip" style={{ "--k": PLAN_KINDS[k].color } as React.CSSProperties}>
            <input type="checkbox" checked={kinds.has(k)} onChange={() => toggle(k)} />
            <Icon name={PLAN_KINDS[k].icon} size={15} /> {PLAN_KINDS[k].label}
            {k === "bano" && <span className="chip-note"> (mejor en España)</span>}
          </label>
        ))}
      </fieldset>

      <div className="row">
        <label className="narrow">
          Distancia máxima al track
          <select value={distance} onChange={(e) => setDistance(Number(e.target.value))}>
            {DISTANCES.map((d) => (
              <option key={d} value={d}>{d < 1000 ? `${d} m` : `${d / 1000} km`}</option>
            ))}
          </select>
        </label>
      </div>
      <div className="row-actions">
        <button className="btn" onClick={search} disabled={busy || kinds.size === 0}>
          <Icon name="search" size={18} /> Buscar waypoints
        </button>
        <button className={picking === "waypoint" ? "btn" : "btn-outline"} onClick={() => { setPicking(picking === "waypoint" ? null : "waypoint"); setDraft(null); }}>
          <Icon name="plus" size={18} /> {picking === "waypoint" ? "Cancelar" : "Añadir waypoint manual"}
        </button>
      </div>

      {picking === "waypoint" && draft && (
        <div className="form waypoint-form">
          <label>
            Nombre
            <input autoFocus value={name} onChange={(e) => setName(e.target.value)} placeholder="Fuente de la plaza" maxLength={200} />
          </label>
          <label className="narrow">
            Tipo
            <select value={kind} onChange={(e) => setKind(e.target.value as PlanKind)}>
              {(Object.keys(PLAN_KINDS) as PlanKind[]).map((k) => (
                <option key={k} value={k}>{PLAN_KINDS[k].label}</option>
              ))}
            </select>
          </label>
          <button className="btn" onClick={addManual} disabled={busy || !name.trim()}>Guardar waypoint</button>
        </div>
      )}

      {plan.waypoints.length > 0 && (
        <div className="wpt-summary">
          <p className="small">
            {plural(plan.waypoints.length, "waypoint", "waypoints")} en la ruta. Pulsa uno en el mapa para quitarlo.
          </p>
          <ul className="wpt-counts">
            {counts.map(([k, c]) => (
              <li key={k} style={{ "--k": PLAN_KINDS[k].color } as React.CSSProperties}>
                <Icon name={PLAN_KINDS[k].icon} size={14} /> {PLAN_KINDS[k].label}: <b>{c}</b>
              </li>
            ))}
          </ul>
          {manual.length > 0 && (
            <ul className="wpt-manual">
              {manual.map((w) => (
                <li key={w.id}>
                  <span>
                    {w.name}{" "}
                    <span className="muted small">
                      · km {n1(w.km)}
                      {w.distance_m >= 200 && ` · a ${w.distance_m < 1000 ? `${w.distance_m} m` : `${n1(w.distance_m / 1000)} km`} de la ruta`}
                    </span>
                  </span>
                  <button className="icon-btn" aria-label={`Quitar ${w.name}`} onClick={() => run("Quitando…", `${base}/waypoints/${encodeURIComponent(w.id)}`, { method: "DELETE" })}>
                    <Icon name="close" size={16} />
                  </button>
                </li>
              ))}
            </ul>
          )}
          <button className="link small" onClick={() => confirm("¿Quitar todos los waypoints, también los puestos a mano?") && run("Quitando…", `${base}/waypoints`, { method: "DELETE" })}>
            Quitar todos los waypoints
          </button>
        </div>
      )}
    </>
  );
}

function Downloads({ plan, base, onError }: { plan: PlanDetail; base: string; onError: (m: string) => void }) {
  const [busy, setBusy] = useState<number | "all" | null>(null);
  const get = async (stage: number | null) => {
    setBusy(stage ?? "all");
    try {
      const res = await fetch(apiUrl(`${base}/gpx${stage ? `?stage=${stage}` : ""}`), { credentials: "include", cache: "no-store" });
      if (!res.ok) throw new ApiError(res.status, (await res.json().catch(() => null))?.detail ?? "No se pudo descargar el GPX.");
      await downloadBlob(res, "ruta.gpx");
    } catch (e) {
      onError((e as Error).message);
    } finally {
      setBusy(null);
    }
  };
  return (
    <>
      <button className="btn btn-big" onClick={() => get(null)} disabled={busy !== null}>
        <Icon name="download" size={20} /> {busy === "all" ? "Preparando…" : "GPX con todas las etapas"}
      </button>
      <p className="muted small">
        Un solo fichero con un track por etapa{plan.waypoints.length ? ` y ${plural(plan.waypoints.length, "waypoint", "waypoints")}` : ""}. Garmin, Komoot y Wikiloc muestran cada etapa por separado.
      </p>
      {plan.stages.length > 1 && (
        <div className="stage-downloads">
          <span className="small">O una etapa suelta, con sus waypoints:</span>
          {plan.stages.map((s) => (
            <button key={s.n} className="btn-outline btn-small" onClick={() => get(s.n)} disabled={busy !== null}>
              <Icon name="download" size={14} /> Etapa {s.n}
            </button>
          ))}
        </div>
      )}
    </>
  );
}
