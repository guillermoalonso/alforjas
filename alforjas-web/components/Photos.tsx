"use client";

import { useState } from "react";
import { Icon } from "./Icons";
import { api, apiUrl, json } from "@/lib/api";
import type { Photo } from "@/lib/types";

interface UploadResult {
  file: string;
  photo?: Photo;
  error?: string;
}

const SOURCE: Record<string, string> = {
  exif: "Ubicada por el GPS de la foto",
  track: "Ubicada por la hora, sobre la ruta",
  manual: "Situada a mano",
};

export default function Photos({
  tripId,
  photos,
  setPhotos,
  onOpen,
  placingId,
  startPlacing,
}: {
  tripId: number;
  photos: Photo[];
  setPhotos: (p: Photo[] | ((prev: Photo[]) => Photo[])) => void;
  onOpen: (p: Photo) => void;
  placingId: number | null;
  startPlacing: (p: Photo) => void;
}) {
  const [status, setStatus] = useState("");
  const [errors, setErrors] = useState<string[]>([]);
  const [editing, setEditing] = useState<number | null>(null);

  const upload = async (files: File[]) => {
    if (!files.length) return;
    setErrors([]);
    let placed = 0;
    let added = 0;
    const errs: string[] = [];
    for (let i = 0; i < files.length; i += 4) {
      setStatus(`Subiendo ${Math.min(i + 4, files.length)} de ${files.length}…`);
      const fd = new FormData();
      files.slice(i, i + 4).forEach((f) => fd.append("files", f));
      try {
        const res = await api<UploadResult[]>(`/api/trips/${tripId}/photos`, { method: "POST", body: fd });
        const ok = res.filter((r) => r.photo).map((r) => r.photo!);
        added += ok.length;
        placed += ok.filter((p) => p.lat != null).length;
        res.filter((r) => r.error).forEach((r) => errs.push(`${r.file}: ${r.error}`));
        setPhotos((prev) => [...prev, ...ok]);
      } catch (e) {
        errs.push((e as Error).message);
      }
    }
    setErrors(errs);
    const unplaced = added - placed;
    setStatus(
      added
        ? `${added} ${added === 1 ? "foto añadida" : "fotos añadidas"}. ${
            unplaced ? `${unplaced} sin ubicación: sitúalas a mano.` : "Todas ubicadas en el mapa."
          }`
        : "",
    );
  };

  const saveCaption = async (p: Photo, caption: string) => {
    setEditing(null);
    if (caption === p.caption) return;
    const u = await api<Photo>(`/api/photos/${p.id}`, { method: "PATCH", body: json({ caption }) });
    setPhotos((prev) => prev.map((x) => (x.id === u.id ? u : x)));
  };

  const remove = async (p: Photo) => {
    if (!confirm("¿Borrar esta foto? Se borra también el original.")) return;
    await api(`/api/photos/${p.id}`, { method: "DELETE" });
    setPhotos((prev) => prev.filter((x) => x.id !== p.id));
  };

  return (
    <section className="block" aria-labelledby="fotos">
      <div className="block-head">
        <h2 id="fotos" className="sr-only">Fotos</h2>
        <label className="btn-quiet file-btn">
          <Icon name="camera" size={16} /> Añadir fotos
          <input
            type="file"
            accept="image/*,.heic,.heif"
            multiple
            onChange={(e) => {
              upload(Array.from(e.target.files ?? []));
              e.target.value = "";
            }}
          />
        </label>
      </div>
      <p className="block-note">
        Se colocan solas en el mapa con el GPS de la foto o, si no lo tiene, con la hora en que la hiciste.
      </p>
      {status && (
        <p className="status" role="status">
          {status}
        </p>
      )}
      {errors.length > 0 && (
        <ul className="error">
          {errors.map((e) => (
            <li key={e}>{e}</li>
          ))}
        </ul>
      )}

      {photos.length === 0 ? (
        <label className="empty-invite file-btn">
          Arrastra aquí las fotos del viaje o pulsa para elegirlas.
          <input type="file" accept="image/*,.heic,.heif" multiple onChange={(e) => upload(Array.from(e.target.files ?? []))} />
        </label>
      ) : (
        <ul className="contact-sheet">
          {photos.map((p) => (
            <li key={p.id} className={`${p.lat == null ? "unplaced" : ""}${placingId === p.id ? " placing" : ""}`}>
              <button className="thumb" onClick={() => onOpen(p)} aria-label={`Ver ${p.caption || "foto"}`}>
                {/* eslint-disable-next-line @next/next/no-img-element */}
                <img src={apiUrl(p.thumb_url)} alt="" loading="lazy" />
                {p.lat == null && <span className="tag-unplaced">Sin ubicar</span>}
              </button>
              {editing === p.id ? (
                <input
                  className="caption-input"
                  autoFocus
                  defaultValue={p.caption}
                  maxLength={300}
                  onBlur={(e) => saveCaption(p, e.target.value)}
                  onKeyDown={(e) => e.key === "Enter" && (e.target as HTMLInputElement).blur()}
                  aria-label="Pie de foto"
                />
              ) : (
                <button className="caption" onClick={() => setEditing(p.id)}>
                  {p.caption || <span className="muted">Añadir pie de foto</span>}
                </button>
              )}
              <div className="photo-tools">
                <span className="muted small">{p.location_source ? SOURCE[p.location_source] : "Sin ubicación"}</span>
                <span className="photo-tools-btns">
                  <button className="icon-btn" onClick={() => startPlacing(p)} aria-label={p.lat == null ? "Situar en el mapa" : "Mover en el mapa"} title={p.lat == null ? "Situar en el mapa" : "Mover en el mapa"}>
                    <Icon name="locate" size={16} />
                  </button>
                  <button className="icon-btn" onClick={() => remove(p)} aria-label="Borrar foto" title="Borrar foto">
                    <Icon name="trash" size={16} />
                  </button>
                </span>
              </div>
            </li>
          ))}
        </ul>
      )}
    </section>
  );
}
