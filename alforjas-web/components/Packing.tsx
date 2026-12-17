"use client";

import { useState } from "react";
import { Icon } from "./Icons";
import { api, json } from "@/lib/api";
import { plural } from "@/lib/format";
import type { TripSummary } from "@/lib/types";

/** Lo que se llevó en la ruta. Cada cambio se guarda al momento. */
export default function Packing({ trip, onSaved }: { trip: TripSummary; onSaved: (t: TripSummary) => void }) {
  const [text, setText] = useState("");
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState("");

  const save = async (packing: string[]) => {
    setSaving(true);
    setError("");
    try {
      onSaved(await api<TripSummary>(`/api/trips/${trip.id}`, { method: "PATCH", body: json({ packing }) }));
      return true;
    } catch (e) {
      setError((e as Error).message);
      return false;
    } finally {
      setSaving(false);
    }
  };

  /** Admite varios de golpe, separados por comas o en líneas (al pegar una lista). */
  const add = async (raw: string) => {
    const seen = new Set(trip.packing.map((x) => x.toLowerCase()));
    const fresh = raw
      .split(/[,\n]/)
      .map((x) => x.trim())
      .filter((x) => x && !seen.has(x.toLowerCase()) && seen.add(x.toLowerCase()));
    if (!fresh.length || (await save([...trip.packing, ...fresh]))) setText("");
  };

  return (
    <section className="block" aria-labelledby="equipaje">
      <h2 id="equipaje" className="sr-only">Equipaje</h2>
      <form
        className="packing-form"
        onSubmit={(e) => {
          e.preventDefault();
          if (!saving) add(text);
        }}
      >
        <label>
          ¿Qué te llevaste?
          <input
            value={text}
            onChange={(e) => setText(e.target.value)}
            onPaste={(e) => {
              const pasted = e.clipboardData.getData("text");
              if (!pasted.includes("\n") || saving) return;
              e.preventDefault();
              add(pasted);
            }}
            placeholder="Hornillo, saco, cámaras de repuesto"
            enterKeyHint="done"
          />
        </label>
        <button className="btn" disabled={saving || !text.trim()}>
          Añadir
        </button>
      </form>
      {error && <p className="error">{error}</p>}
      {trip.packing.length ? (
        <>
          <ul className="packing">
            {trip.packing.map((item, i) => (
              <li key={`${i}-${item}`}>
                <span>{item}</span>
                <button className="icon-btn" disabled={saving} onClick={() => save(trip.packing.filter((_, j) => j !== i))} aria-label={`Quitar ${item}`}>
                  <Icon name="trash" size={15} />
                </button>
              </li>
            ))}
          </ul>
          <p className="block-note">{plural(trip.packing.length, "cosa", "cosas")} en las alforjas.</p>
        </>
      ) : (
        <p className="block-note">Apunta lo que llevabas. En la próxima ruta sabrás qué repetir y qué dejar en casa.</p>
      )}
    </section>
  );
}
