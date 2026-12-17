"use client";

import { useEffect, useMemo, useState } from "react";
import { Stars } from "./Diary";
import { Icon, KINDS } from "./Icons";
import { api, json } from "@/lib/api";
import { capitalize, fmtDay, n0 } from "@/lib/format";
import type { Poi, PoiKind } from "@/lib/types";

type Draft = Omit<Poi, "id" | "trip_id" | "lat" | "lon" | "cost" | "day"> & {
  id?: number;
  lat: number | null;
  lon: number | null;
  cost: string;
  day: string;
};

const blank: Draft = { kind: "alojamiento", name: "", description: "", lat: null, lon: null, day: "", cost: "", url: "", rating: null };

export default function Stops({
  tripId,
  pois,
  setPois,
  picked,
  picking,
  startPicking,
  stopPicking,
}: {
  tripId: number;
  pois: Poi[];
  setPois: (p: Poi[]) => void;
  picked: { lat: number; lon: number } | null;
  picking: boolean;
  startPicking: (label: string) => void;
  stopPicking: () => void;
}) {
  const [draft, setDraft] = useState<Draft | null>(null);
  const [error, setError] = useState("");

  useEffect(() => {
    if (picked && draft) setDraft({ ...draft, lat: picked.lat, lon: picked.lon });
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [picked]);

  const open = (p?: Poi) => {
    setError("");
    if (p) setDraft({ ...p, cost: p.cost?.toString() ?? "", day: p.day ?? "" });
    else {
      setDraft({ ...blank });
      startPicking("la parada");
    }
  };
  const close = () => {
    setDraft(null);
    stopPicking();
  };

  const save = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!draft) return;
    if (draft.lat == null || draft.lon == null) {
      setError("Falta situar la parada: toca el mapa en el lugar donde está.");
      startPicking("la parada");
      return;
    }
    const body = {
      kind: draft.kind,
      name: draft.name.trim(),
      description: draft.description,
      lat: draft.lat,
      lon: draft.lon,
      day: draft.day || null,
      cost: draft.cost === "" ? null : Number(draft.cost),
      url: draft.url.trim(),
      rating: draft.rating || null,
    };
    try {
      if (draft.id) {
        const u = await api<Poi>(`/api/pois/${draft.id}`, { method: "PATCH", body: json(body) });
        setPois(pois.map((p) => (p.id === u.id ? u : p)));
      } else {
        const c = await api<Poi>(`/api/trips/${tripId}/pois`, { method: "POST", body: json(body) });
        setPois([...pois, c]);
      }
      close();
    } catch (err) {
      setError((err as Error).message);
    }
  };

  const remove = async (p: Poi) => {
    if (!confirm(`¿Borrar la parada «${p.name}»?`)) return;
    await api(`/api/pois/${p.id}`, { method: "DELETE" });
    setPois(pois.filter((x) => x.id !== p.id));
  };

  const groups = useMemo(() => {
    const m = new Map<string, Poi[]>();
    [...pois]
      .sort((a, b) => (a.day ?? "9999").localeCompare(b.day ?? "9999") || a.id - b.id)
      .forEach((p) => {
        const k = p.day ?? "";
        m.set(k, [...(m.get(k) ?? []), p]);
      });
    return [...m.entries()];
  }, [pois]);
  const spent = pois.reduce((s, p) => s + (p.cost ?? 0), 0);

  return (
    <section className="block" aria-labelledby="paradas">
      <div className="block-head">
        <h2 id="paradas" className="sr-only">Paradas</h2>
        {!draft && (
          <button className="btn-quiet" onClick={() => open()}>
            <Icon name="plus" size={16} /> Añadir parada
          </button>
        )}
      </div>

      {draft && (
        <form className="form stop-form" onSubmit={save}>
          <fieldset className="kind-picker">
            <legend>¿Qué es?</legend>
            {(Object.keys(KINDS) as PoiKind[]).map((k) => (
              <label key={k} className="kind-chip" style={{ "--k": KINDS[k].color } as React.CSSProperties}>
                <input type="radio" name="kind" value={k} checked={draft.kind === k} onChange={() => setDraft({ ...draft, kind: k })} />
                <Icon name={KINDS[k].icon} size={18} />
                {KINDS[k].label}
              </label>
            ))}
          </fieldset>
          <label>
            Nombre
            <input value={draft.name} onChange={(e) => setDraft({ ...draft, name: e.target.value })} required maxLength={200} />
          </label>
          <p className={`locator${picking ? " is-active" : ""}`}>
            <Icon name="locate" size={18} />
            {draft.lat != null ? (
              <>
                Situada en el mapa.{" "}
                <button type="button" className="link" onClick={() => startPicking("la parada")}>
                  Moverla
                </button>
              </>
            ) : (
              "Toca el mapa donde está la parada."
            )}
          </p>
          <label>
            Notas
            <textarea rows={3} value={draft.description} onChange={(e) => setDraft({ ...draft, description: e.target.value })} />
          </label>
          <div className="row">
            <label>
              Día
              <input type="date" value={draft.day} onChange={(e) => setDraft({ ...draft, day: e.target.value })} />
            </label>
            <label>
              Coste en euros
              <input type="number" min={0} step="0.01" inputMode="decimal" value={draft.cost} onChange={(e) => setDraft({ ...draft, cost: e.target.value })} />
            </label>
          </div>
          <label>
            Enlace
            <input type="url" value={draft.url} placeholder="https://" onChange={(e) => setDraft({ ...draft, url: e.target.value })} />
          </label>
          <Stars value={draft.rating ?? 0} onChange={(n) => setDraft({ ...draft, rating: n })} label="¿La recomendarías?" />
          {error && <p className="error">{error}</p>}
          <div className="row-actions">
            <button className="btn">{draft.id ? "Guardar parada" : "Añadir parada"}</button>
            <button type="button" className="btn-quiet" onClick={close}>
              Cancelar
            </button>
          </div>
        </form>
      )}

      {!draft && pois.length === 0 && (
        <button className="empty-invite" onClick={() => open()}>
          Guarda dónde dormiste, comiste o encontraste agua. La próxima vez lo agradecerás.
        </button>
      )}

      {!draft &&
        groups.map(([day, list]) => (
          <div key={day} className="stop-day">
            <h3>{day ? capitalize(fmtDay(day)) : "Sin día"}</h3>
            <ul>
              {list.map((p) => {
                const k = KINDS[p.kind] ?? KINDS.otro;
                return (
                  <li key={p.id} className="stop" id={`parada-${p.id}`}>
                    <span className="stop-badge" style={{ background: k.color }} title={k.label}>
                      <Icon name={k.icon} size={17} />
                    </span>
                    <div className="stop-body">
                      <strong>{p.name}</strong>
                      <span className="stop-meta">
                        {k.label}
                        {p.cost != null && `, ${n0(p.cost)} €`}
                      </span>
                      {!!p.rating && <Stars value={p.rating} label="Valoración" />}
                      {p.description && <p>{p.description}</p>}
                      {p.url && (
                        <a href={p.url} target="_blank" rel="noopener noreferrer" className="link">
                          Abrir enlace
                        </a>
                      )}
                    </div>
                    <div className="stop-actions">
                      <button className="icon-btn" onClick={() => open(p)} aria-label={`Editar ${p.name}`}>
                        <Icon name="edit" size={17} />
                      </button>
                      <button className="icon-btn" onClick={() => remove(p)} aria-label={`Borrar ${p.name}`}>
                        <Icon name="trash" size={17} />
                      </button>
                    </div>
                  </li>
                );
              })}
            </ul>
          </div>
        ))}
      {!draft && spent > 0 && <p className="spent">Gasto anotado en las paradas: {n0(spent)} €.</p>}
    </section>
  );
}
