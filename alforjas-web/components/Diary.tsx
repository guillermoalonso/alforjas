"use client";

import { useState } from "react";
import { Icon } from "./Icons";
import { api, json } from "@/lib/api";
import type { TripDetail, TripSummary } from "@/lib/types";

export const ROUTE_COLORS = ["#2F4858", "#4C6A92", "#7B5EA7", "#B5446E", "#3BA389", "#2E86AB", "#8A6D3B", "#5C6B73"];

function Stars({ value, onChange, label }: { value: number; onChange?: (n: number) => void; label: string }) {
  if (!onChange) {
    return value ? (
      <span className="stars" aria-label={`${value} de 5`}>
        {"★".repeat(value)}
        <span className="stars-off">{"★".repeat(5 - value)}</span>
      </span>
    ) : null;
  }
  return (
    <fieldset className="stars-input">
      <legend>{label}</legend>
      {[1, 2, 3, 4, 5].map((n) => (
        <button
          type="button"
          key={n}
          className={n <= value ? "on" : ""}
          aria-pressed={n <= value}
          aria-label={`${n} de 5`}
          onClick={() => onChange(n === value ? 0 : n)}
        >
          ★
        </button>
      ))}
    </fieldset>
  );
}
export { Stars };

export default function Diary({ trip, onSaved }: { trip: TripDetail; onSaved: (t: TripSummary) => void }) {
  const [editing, setEditing] = useState(false);
  const [f, setF] = useState(trip);
  const [error, setError] = useState("");
  const [saving, setSaving] = useState(false);

  const set = (k: keyof TripSummary) => (e: React.ChangeEvent<HTMLInputElement | HTMLTextAreaElement>) =>
    setF({ ...f, [k]: e.target.value });

  const save = async (e: React.FormEvent) => {
    e.preventDefault();
    setSaving(true);
    setError("");
    try {
      const t = await api<TripSummary>(`/api/trips/${trip.id}`, {
        method: "PATCH",
        body: json({
          title: f.title,
          description: f.description,
          region: f.region,
          bike: f.bike,
          tags: f.tags,
          rating: f.rating || null,
          color: f.color,
        }),
      });
      onSaved(t);
      setEditing(false);
    } catch (err) {
      setError((err as Error).message);
    } finally {
      setSaving(false);
    }
  };

  if (!editing) {
    const paras = trip.description.split(/\n{2,}/).filter(Boolean);
    return (
      <section className="block" aria-labelledby="diario">
        <div className="block-head">
          <h2 id="diario">Diario</h2>
          <button className="btn-quiet" onClick={() => (setF(trip), setEditing(true))}>
            <Icon name="edit" size={16} /> Editar
          </button>
        </div>
        {paras.length ? (
          <div className="diary-text">
            {paras.map((p, i) => (
              <p key={i}>{p}</p>
            ))}
          </div>
        ) : (
          <button className="empty-invite" onClick={() => (setF(trip), setEditing(true))}>
            Cuenta cómo fue: el mejor momento, dónde comiste, qué cambiarías la próxima vez.
          </button>
        )}
        {(trip.bike || trip.tags || trip.rating) && (
          <dl className="facts">
            {trip.bike && (
              <div>
                <dt>Bici</dt>
                <dd>{trip.bike}</dd>
              </div>
            )}
            {trip.tags && (
              <div>
                <dt>Etiquetas</dt>
                <dd>{trip.tags.split(",").map((t) => t.trim()).filter(Boolean).join(", ")}</dd>
              </div>
            )}
            {!!trip.rating && (
              <div>
                <dt>Valoración</dt>
                <dd>
                  <Stars value={trip.rating} label="Valoración" />
                </dd>
              </div>
            )}
          </dl>
        )}
      </section>
    );
  }

  return (
    <section className="block" aria-labelledby="diario">
      <form className="form" onSubmit={save}>
        <h2 id="diario">Editar diario</h2>
        <label>
          Título
          <input value={f.title} onChange={set("title")} required maxLength={200} />
        </label>
        <label>
          Diario
          <textarea className="read" rows={10} value={f.description} onChange={set("description")} placeholder="Deja una línea en blanco entre párrafos." />
        </label>
        <div className="row">
          <label>
            Región
            <input value={f.region} onChange={set("region")} placeholder="Pirineo aragonés" />
          </label>
          <label>
            Bici
            <input value={f.bike} onChange={set("bike")} placeholder="Gravel con alforjas" />
          </label>
        </div>
        <label>
          Etiquetas, separadas por comas
          <input value={f.tags} onChange={set("tags")} placeholder="bikepacking, montaña" />
        </label>
        <Stars value={f.rating ?? 0} onChange={(n) => setF({ ...f, rating: n })} label="Valoración" />
        <fieldset className="swatches">
          <legend>Color de la ruta</legend>
          {ROUTE_COLORS.map((c) => (
            <label key={c} className="swatch" style={{ background: c }}>
              <input type="radio" name="color" value={c} checked={f.color === c} onChange={() => setF({ ...f, color: c })} />
              <span className="sr-only">{c}</span>
            </label>
          ))}
        </fieldset>
        {error && <p className="error">{error}</p>}
        <div className="row-actions">
          <button className="btn" disabled={saving}>
            {saving ? "Guardando…" : "Guardar diario"}
          </button>
          <button type="button" className="btn-quiet" onClick={() => setEditing(false)}>
            Cancelar
          </button>
        </div>
      </form>
    </section>
  );
}
