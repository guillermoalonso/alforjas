/**
 * Lectura de GPX en el navegador para la vista previa instantánea al importar.
 * El backend vuelve a validar al guardar: esto solo adelanta lo que vas a ver.
 */
import { haversineKm } from "./geo";
import type { ImportSummary, ProfileLite, Segments } from "./types";

export const MIN_KM = Number(process.env.NEXT_PUBLIC_MIN_KM ?? 100);
export const MIN_DAYS = Number(process.env.NEXT_PUBLIC_MIN_DAYS ?? 2);

interface Pt {
  lat: number;
  lon: number;
  ele: number | null;
  t: number | null;
}

export interface ParsedGpx {
  name: string;
  filename: string;
  segments: Pt[][];
}

export async function parseGpxFile(file: File): Promise<ParsedGpx> {
  const text = await file.text();
  const doc = new DOMParser().parseFromString(text, "application/xml");
  if (doc.querySelector("parsererror")) throw new Error(`${file.name}: no es un GPX válido`);
  const readPts = (nodes: Iterable<Element>): Pt[] =>
    Array.from(nodes).map((n) => {
      const ele = n.getElementsByTagName("ele")[0]?.textContent;
      const time = n.getElementsByTagName("time")[0]?.textContent;
      return {
        lat: parseFloat(n.getAttribute("lat") || "0"),
        lon: parseFloat(n.getAttribute("lon") || "0"),
        ele: ele != null && ele !== "" ? parseFloat(ele) : null,
        t: time ? Date.parse(time) : null,
      };
    });

  const segments: Pt[][] = [];
  for (const seg of Array.from(doc.getElementsByTagName("trkseg"))) {
    const pts = readPts(seg.getElementsByTagName("trkpt"));
    if (pts.length > 1) segments.push(pts);
  }
  if (!segments.length) {
    const pts = readPts(doc.getElementsByTagName("rtept"));
    if (pts.length > 1) segments.push(pts);
  }
  if (!segments.length) throw new Error(`${file.name}: no contiene ninguna traza`);
  const name =
    doc.querySelector("trk > name")?.textContent ||
    doc.querySelector("metadata > name")?.textContent ||
    file.name.replace(/\.gpx$/i, "");
  return { name, filename: file.name, segments };
}

function gain(eles: (number | null)[], th = 4) {
  let g = 0;
  let ref: number | null = null;
  for (const e of eles) {
    if (e == null) continue;
    if (ref == null) ref = e;
    else if (e > ref + th) {
      g += e - ref;
      ref = e;
    } else if (e < ref - th) ref = e;
  }
  return g;
}

export interface Preview {
  summary: ImportSummary;
  geometry: Segments;
  profile: ProfileLite;
}

export function preview(tracks: ParsedGpx[], tz = "Europe/Madrid"): Preview {
  const sorted = [...tracks].sort(
    (a, b) => (a.segments[0][0].t ?? Infinity) - (b.segments[0][0].t ?? Infinity),
  );
  const days = new Set<string>();
  const dayFmt = new Intl.DateTimeFormat("en-CA", { timeZone: tz });
  const profile: ProfileLite = [];
  const geometry: Segments = [];
  let km = 0;
  let totalGain = 0;
  let start: number | null = null;
  let end: number | null = null;
  const stages: ImportSummary["stages"] = [];

  for (const tr of sorted) {
    let stageKm = 0;
    let stageGain = 0;
    let points = 0;
    for (const seg of tr.segments) {
      geometry.push(seg.filter((_, i) => i % 3 === 0 || i === seg.length - 1).map((p) => [p.lat, p.lon]));
      stageGain += gain(seg.map((p) => p.ele));
      for (let i = 0; i < seg.length; i++) {
        const p = seg[i];
        points++;
        if (i > 0) {
          const d = haversineKm(seg[i - 1].lat, seg[i - 1].lon, p.lat, p.lon);
          stageKm += d;
          km += d;
        }
        if (p.t != null) {
          days.add(dayFmt.format(p.t));
          start = start == null ? p.t : Math.min(start, p.t);
          end = end == null ? p.t : Math.max(end, p.t);
        }
        if (p.ele != null && (profile.length === 0 || km - profile[profile.length - 1][0] > 0.15)) {
          profile.push([km, p.ele]);
        }
      }
    }
    totalGain += stageGain;
    stages.push({ name: tr.name, filename: tr.filename, distance_km: stageKm, elevation_gain_m: stageGain, points });
  }

  const nDays = days.size || sorted.length;
  const reasons: string[] = [];
  if (km >= MIN_KM) reasons.push(`${Math.round(km)} km`);
  if (nDays >= MIN_DAYS) reasons.push(`${nDays} días`);
  return {
    geometry,
    profile,
    summary: {
      distance_km: km,
      elevation_gain_m: totalGain,
      days: nDays,
      has_times: days.size > 0,
      start_time: start != null ? new Date(start).toISOString() : null,
      end_time: end != null ? new Date(end).toISOString() : null,
      eligible: reasons.length > 0,
      reasons,
      rule: `Hacen falta más de ${MIN_KM} km o ${MIN_DAYS} días`,
      stages,
    },
  };
}
