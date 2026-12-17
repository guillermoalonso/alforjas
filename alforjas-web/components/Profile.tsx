"use client";

import { useEffect, useLayoutEffect, useMemo, useRef, useState } from "react";
import { KINDS } from "./Icons";
import { indexAtKm, nearestIndex } from "@/lib/geo";
import { n0, n1 } from "@/lib/format";
import type { Photo, Poi, ProfilePoint, Stage } from "@/lib/types";

interface Props {
  profile: ProfilePoint[];
  stages: Stage[];
  photos: Photo[];
  pois: Poi[];
  color: string;
  onHover: (p: ProfilePoint | null) => void;
  onPhotoClick: (p: Photo) => void;
}

const PAD = { l: 48, r: 12, t: 50, b: 26 };

/** Lo que se lee además de la altitud: posición en `ProfilePoint` y unidad. */
const SENSORS = [[4, "km/h"], [5, "ppm"], [6, "°C"], [7, "rpm"], [8, "W"]] as const;

/** Perfil de etapa interactivo: al recorrerlo, el punto se mueve en el mapa. */
export default function Profile({ profile, stages, photos, pois, color, onHover, onPhotoClick }: Props) {
  const wrap = useRef<HTMLDivElement>(null);
  const [w, setW] = useState(0);
  const [idx, setIdx] = useState<number | null>(null);
  const [shown, setShown] = useState(false);
  const [H, setH] = useState(0); // la altura la decide el CSS, según el hueco que haya

  useLayoutEffect(() => {
    const el = wrap.current;
    if (!el) return;
    const ro = new ResizeObserver(([e]) => (setW(e.contentRect.width), setH(e.contentRect.height)));
    ro.observe(el);
    return () => ro.disconnect();
  }, []);

  // Único movimiento automático de la ficha: el perfil se llena de izquierda a derecha.
  useEffect(() => {
    const t = requestAnimationFrame(() => setShown(true));
    return () => cancelAnimationFrame(t);
  }, []);

  const geo = useMemo(() => {
    if (profile.length < 2 || !w || !H) return null;
    const totalKm = profile[profile.length - 1][0] || 1;
    const eles = profile.map((p) => p[1]);
    const minE = Math.min(...eles);
    const maxE = Math.max(...eles);
    const step = maxE - minE > 1200 ? 500 : maxE - minE > 500 ? 250 : 100;
    const lo = Math.max(0, Math.floor(minE / step) * step - step);
    const hi = Math.ceil(maxE / step) * step;
    const iw = w - PAD.l - PAD.r;
    const ih = H - PAD.t - PAD.b;
    const x = (km: number) => PAD.l + (km / totalKm) * iw;
    const y = (e: number) => PAD.t + ih - ((e - lo) / (hi - lo || 1)) * ih;
    let line = "";
    profile.forEach(([km, e], i) => (line += `${i ? "L" : "M"}${x(km).toFixed(1)} ${y(e).toFixed(1)}`));
    const area = `${line}L${x(totalKm).toFixed(1)} ${PAD.t + ih}L${PAD.l} ${PAD.t + ih}Z`;
    const yTicks: number[] = [];
    for (let e = lo; e <= hi; e += step) yTicks.push(e);
    const kmStep = totalKm > 300 ? 50 : totalKm > 120 ? 25 : 10;
    const xTicks: number[] = [];
    for (let k = 0; k <= totalKm; k += kmStep) xTicks.push(k);
    return { totalKm, x, y, line, area, yTicks, xTicks, ih, iw };
  }, [profile, w, H]);

  const photoMarks = useMemo(
    () =>
      photos
        .filter((p) => p.lat != null)
        .map((p) => ({ p, ...nearestIndex(profile, p.lat!, p.lon!) }))
        .filter((m) => m.index >= 0 && m.distKm < 3),
    [photos, profile],
  );
  const poiMarks = useMemo(
    () => pois.map((p) => ({ p, ...nearestIndex(profile, p.lat, p.lon) })).filter((m) => m.index >= 0 && m.distKm < 5),
    [pois, profile],
  );

  const setHover = (i: number | null) => {
    setIdx(i);
    onHover(i == null ? null : profile[i]);
  };

  const onMove = (e: React.PointerEvent<SVGSVGElement>) => {
    if (!geo) return;
    const r = e.currentTarget.getBoundingClientRect();
    const km = ((e.clientX - r.left - PAD.l) / geo.iw) * geo.totalKm;
    setHover(indexAtKm(profile, Math.max(0, Math.min(geo.totalKm, km))));
  };

  const onKey = (e: React.KeyboardEvent) => {
    if (!geo) return;
    const cur = idx == null ? 0 : profile[idx][0];
    const delta = e.shiftKey ? 10 : 1;
    if (e.key === "ArrowRight") setHover(indexAtKm(profile, Math.min(geo.totalKm, cur + delta)));
    else if (e.key === "ArrowLeft") setHover(indexAtKm(profile, Math.max(0, cur - delta)));
    else if (e.key === "Escape") setHover(null);
    else return;
    e.preventDefault();
  };

  if (profile.length < 2) {
    return <p className="profile-empty">Este GPX no tiene altitud, así que no hay perfil que dibujar.</p>;
  }

  const hp = idx != null ? profile[idx] : null;
  const stageAt = (km: number) => stages.reduce((acc, s, i) => (km >= s.start_km ? i : acc), 0);

  return (
    <div className="profile" ref={wrap}>
      {geo && (
        <svg
          width={w}
          height={H}
          className="profile-svg"
          onPointerMove={onMove}
          onPointerLeave={() => setHover(null)}
          tabIndex={0}
          role="img"
          aria-label={`Perfil de ${n0(geo.totalKm)} km. Usa las flechas para recorrerlo.`}
          onKeyDown={onKey}
          onBlur={() => setHover(null)}
        >
          <defs>
            <clipPath id="reveal">
              <rect x="0" y="0" height={H} width={shown ? w : 0} className="reveal-rect" />
            </clipPath>
          </defs>

          {geo.yTicks.map((e) => (
            <g key={`y${e}`}>
              <line x1={PAD.l} x2={w - PAD.r} y1={geo.y(e)} y2={geo.y(e)} className="grid" />
              <text x={PAD.l - 8} y={geo.y(e) + 4} className="tick" textAnchor="end">
                {n0(e)}
              </text>
            </g>
          ))}
          {geo.xTicks.map((k) => (
            <text key={`x${k}`} x={geo.x(k)} y={H - 8} className="tick" textAnchor="middle">
              {k === 0 ? "0 km" : n0(k)}
            </text>
          ))}

          <g clipPath="url(#reveal)">
            <path d={geo.area} fill={color} opacity={0.9} />
            <path d={geo.line} fill="none" stroke="var(--ink)" strokeWidth={1.6} strokeLinejoin="round" />
          </g>

          {stages.map((s, i) => {
            const sx = geo.x(s.start_km);
            const next = stages[i + 1]?.start_km ?? geo.totalKm;
            const room = geo.x(next) - sx;
            return (
              <g key={s.id}>
                {i > 0 && <line x1={sx} x2={sx} y1={PAD.t - 22} y2={PAD.t + geo.ih} className="stage-line" />}
                {stages.length > 1 && room > 34 && (
                  <text x={sx + 6} y={PAD.t - 14} className="stage-label">
                    Día {i + 1}
                  </text>
                )}
              </g>
            );
          })}

          {poiMarks.map(({ p, index }) => (
            <rect
              key={`p${p.id}`}
              x={geo.x(profile[index][0]) - 3}
              y={PAD.t + geo.ih + 2}
              width={6}
              height={6}
              rx={1}
              fill={KINDS[p.kind]?.color ?? "#888"}
            >
              <title>{p.name}</title>
            </rect>
          ))}

          {photoMarks.map(({ p, index }) => (
            <circle
              key={`f${p.id}`}
              cx={geo.x(profile[index][0])}
              cy={geo.y(profile[index][1])}
              r={6}
              className="photo-dot"
              onClick={() => onPhotoClick(p)}
            >
              <title>{p.caption || "Foto"}</title>
            </circle>
          ))}

          {hp && (
            <g className="cursor" pointerEvents="none">
              <line x1={geo.x(hp[0])} x2={geo.x(hp[0])} y1={PAD.t - 4} y2={PAD.t + geo.ih} />
              <circle cx={geo.x(hp[0])} cy={geo.y(hp[1])} r={6.5} />
            </g>
          )}
        </svg>
      )}

      {hp && geo && (
        <div
          className="profile-readout"
          // Se ancla al borde más cercano para no salirse, sea cual sea su ancho.
          style={{ left: geo.x(hp[0]), transform: `translateX(-${(geo.x(hp[0]) / w) * 100}%)` }}
          aria-live="polite"
        >
          <strong>{n0(hp[1])} m</strong>
          <span>
            km {n1(hp[0])}
            {stages.length > 1 && `, día ${stageAt(hp[0]) + 1}`}
            {SENSORS.map(([i, unit]) => hp[i] != null && `, ${n0(hp[i])} ${unit}`)}
          </span>
        </div>
      )}
    </div>
  );
}
