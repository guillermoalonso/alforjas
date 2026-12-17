"use client";

import { useState } from "react";
import { api } from "@/lib/api";
import { fmtClock, fmtDuration, n0, n1 } from "@/lib/format";
import type { Metrics, TripDetail } from "@/lib/types";

const ACTIVITY: Record<string, string> = {
  cycling: "Ciclismo",
  road_biking: "Carretera",
  mountain_biking: "Montaña",
  gravel_cycling: "Gravel",
  touring: "Cicloturismo",
  e_bike_fitness: "Bici eléctrica",
};

const hasSensors = (m: Metrics | null) => !!m && [m.hr_avg, m.temp_avg, m.cadence_avg, m.power_avg].some((v) => v != null);

/** [nombre, cifra, unidad, detalle]. Solo lo que el GPX trae: nada de huecos con guiones. */
function figures(m: Metrics, gain: number): [string, string, string, string?][] {
  const out: [string, string, string, string?][] = [];
  if (m.moving_s) out.push(["En marcha", fmtDuration(m.moving_s), "", m.elapsed_s ? `${fmtDuration(m.elapsed_s)} con paradas` : ""]);
  if (m.avg_kmh != null) out.push(["Velocidad media", n1(m.avg_kmh), "km/h", m.max_kmh != null ? `máxima ${n1(m.max_kmh)}` : ""]);
  if (m.descent_m != null) out.push(["Desnivel", `+${n0(gain)}`, "m", `−${n0(m.descent_m)} m de bajada`]);
  if (m.ele_max != null) out.push(["Punto más alto", n0(m.ele_max), "m", `el más bajo, ${n0(m.ele_min ?? 0)} m`]);
  if (m.hr_avg != null) out.push(["Pulso medio", n0(m.hr_avg), "ppm", `máximo ${n0(m.hr_max ?? 0)}`]);
  if (m.temp_avg != null) out.push(["Temperatura", n0(m.temp_avg), "°C", `de ${n0(m.temp_min ?? 0)} a ${n0(m.temp_max ?? 0)} °C`]);
  if (m.cadence_avg != null) out.push(["Cadencia media", n0(m.cadence_avg), "rpm", `máxima ${n0(m.cadence_max ?? 0)}`]);
  if (m.power_avg != null) out.push(["Potencia media", n0(m.power_avg), "W", `máxima ${n0(m.power_max ?? 0)}`]);
  return out;
}

export default function RideData({ trip, onCompleted }: { trip: TripDetail; onCompleted: (t: TripDetail) => void }) {
  const [day, setDay] = useState<number | null>(trip.stages.length === 1 ? 0 : null);
  const [status, setStatus] = useState("");
  const [error, setError] = useState("");

  const stage = day == null ? null : trip.stages[day];
  const m = stage ? stage.metrics : trip.metrics;
  const climbs = (stage ? [stage] : trip.stages).flatMap((s) => (s.metrics?.climb ? [{ s, c: s.metrics.climb }] : []));
  const climb = climbs.sort((a, b) => b.c.gain_m - a.c.gain_m)[0];

  const complete = async (files: File[]) => {
    if (!files.length) return;
    setError("");
    setStatus("Leyendo el GPX…");
    const fd = new FormData();
    files.forEach((f) => fd.append("files", f));
    try {
      const t = await api<TripDetail>(`/api/trips/${trip.id}/gpx`, { method: "POST", body: fd });
      onCompleted(t);
      setStatus(hasSensors(t.metrics) ? "Datos añadidos." : "Ese GPX no trae pulso, temperatura, cadencia ni potencia.");
    } catch (e) {
      setStatus("");
      setError((e as Error).message);
    }
  };

  return (
    <section className="block ride" aria-labelledby="datos">
      <h2 id="datos" className="sr-only">Datos de la ruta</h2>
      {trip.stages.length > 1 && (
        <select className="ride-day" aria-label="Qué datos ver" value={day ?? ""} onChange={(e) => setDay(e.target.value === "" ? null : Number(e.target.value))}>
          <option value="">Todo el viaje</option>
          {trip.stages.map((s, i) => (
            <option key={s.id} value={i}>
              Día {i + 1}: {s.name}
            </option>
          ))}
        </select>
      )}

      {m ? (
        <dl className="ride-figures">
          {figures(m, stage ? stage.elevation_gain_m : trip.elevation_gain_m).map(([name, value, unit, note]) => (
            <div key={name}>
              <dt>{name}</dt>
              <dd>
                <b>{value}</b> {unit}
                {note && <small>{note}</small>}
              </dd>
            </div>
          ))}
          {climb && (
            <div>
              <dt>Mayor subida</dt>
              <dd>
                <b>{n0(climb.c.gain_m)}</b> m
                <small>
                  {n1(climb.c.length_km)} km al {n1(climb.c.grade_pct)} %
                  {!stage && `, día ${trip.stages.indexOf(climb.s) + 1}`}
                </small>
              </dd>
            </div>
          )}
        </dl>
      ) : (
        <p className="block-note">Este viaje se guardó antes de que se leyeran estos datos. Sube otra vez su GPX para calcularlos.</p>
      )}

      {!stage && (
        <table className="ride-days">
          <thead>
            <tr>
              <th scope="col">Día</th>
              <th scope="col">Etapa</th>
              <th scope="col">km</th>
              <th scope="col">m +</th>
              <th scope="col">km/h</th>
            </tr>
          </thead>
          <tbody>
            {trip.stages.map((s, i) => (
              <tr key={s.id}>
                <td>{i + 1}</td>
                <td>
                  <button className="link" onClick={() => setDay(i)}>
                    {s.name}
                  </button>
                </td>
                <td>{n0(s.distance_km)}</td>
                <td>{n0(s.elevation_gain_m)}</td>
                <td>{s.metrics?.avg_kmh != null ? n1(s.metrics.avg_kmh) : ""}</td>
              </tr>
            ))}
          </tbody>
        </table>
      )}

      {stage && (
        <ul className="ride-notes">
          {stage.start_time && stage.end_time && (
            <li>
              Salida a las {fmtClock(stage.start_time)} y llegada a las {fmtClock(stage.end_time)}.
            </li>
          )}
          {!!stage.metrics?.stops.length && (
            <li>
              Paradas largas:{" "}
              {stage.metrics.stops.map((s) => `${fmtClock(s.start)}, ${fmtDuration(s.minutes * 60)} en el km ${n0(s.km)}`).join("; ")}.
            </li>
          )}
          {(stage.activity || stage.garmin_url) && (
            <li>
              {stage.activity && `Actividad: ${ACTIVITY[stage.activity] ?? stage.activity.replaceAll("_", " ")}. `}
              {stage.garmin_url && (
                <a className="link" href={stage.garmin_url} target="_blank" rel="noopener noreferrer">
                  Ver en Garmin Connect
                </a>
              )}
            </li>
          )}
        </ul>
      )}

      {!hasSensors(trip.metrics) && (
        <p className="block-note">
          ¿Tu Garmin grabó pulso o temperatura?{" "}
          <label className="link file-btn ride-upload">
            Añádelos con el GPX original
            <input
              type="file"
              accept=".gpx"
              multiple
              onChange={(e) => {
                complete(Array.from(e.target.files ?? []));
                e.target.value = "";
              }}
            />
          </label>
        </p>
      )}
      {status && (
        <p className="status" role="status">
          {status}
        </p>
      )}
      {error && (
        <p className="error" role="alert">
          {error}
        </p>
      )}
    </section>
  );
}
