"use client";

import { useEffect, useRef } from "react";
import { Icon } from "./Icons";
import { apiUrl } from "@/lib/api";
import { fmtTime } from "@/lib/format";
import type { Photo } from "@/lib/types";

export default function Lightbox({ photos, index, onChange, onClose }: {
  photos: Photo[];
  index: number;
  onChange: (i: number) => void;
  onClose: () => void;
}) {
  const p = photos[index];
  const closeRef = useRef<HTMLButtonElement>(null);
  const go = (d: number) => onChange((index + d + photos.length) % photos.length);

  useEffect(() => {
    closeRef.current?.focus();
    const onKey = (e: KeyboardEvent) => {
      if (e.key === "Escape") onClose();
      if (e.key === "ArrowRight") go(1);
      if (e.key === "ArrowLeft") go(-1);
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  });

  if (!p) return null;
  return (
    <div className="lightbox" role="dialog" aria-modal="true" aria-label={p.caption || "Foto"} onClick={onClose}>
      <figure onClick={(e) => e.stopPropagation()}>
        {/* eslint-disable-next-line @next/next/no-img-element */}
        <img src={apiUrl(p.web_url)} alt={p.caption} />
        <figcaption>
          <span>{p.caption || "Sin pie de foto"}</span>
          <span className="lb-meta">
            {fmtTime(p.taken_at)}, foto {index + 1} de {photos.length}
          </span>
        </figcaption>
      </figure>
      {photos.length > 1 && (
        <>
          <button className="lb-btn lb-prev" onClick={(e) => (e.stopPropagation(), go(-1))} aria-label="Foto anterior">
            <Icon name="left" size={28} />
          </button>
          <button className="lb-btn lb-next" onClick={(e) => (e.stopPropagation(), go(1))} aria-label="Foto siguiente">
            <Icon name="right" size={28} />
          </button>
        </>
      )}
      <button ref={closeRef} className="lb-btn lb-close" onClick={onClose} aria-label="Cerrar">
        <Icon name="close" size={22} />
      </button>
    </div>
  );
}
