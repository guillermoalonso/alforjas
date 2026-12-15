import type { ProfilePoint } from "./types";

const R = 6371.0088;

export function haversineKm(lat1: number, lon1: number, lat2: number, lon2: number) {
  const p1 = (lat1 * Math.PI) / 180;
  const p2 = (lat2 * Math.PI) / 180;
  const dp = p2 - p1;
  const dl = ((lon2 - lon1) * Math.PI) / 180;
  const h = Math.sin(dp / 2) ** 2 + Math.cos(p1) * Math.cos(p2) * Math.sin(dl / 2) ** 2;
  return 2 * R * Math.asin(Math.min(1, Math.sqrt(h)));
}

/** Índice del punto del perfil más cercano a (lat, lon). Aproximación rápida, suficiente para pintar. */
export function nearestIndex(profile: ProfilePoint[], lat: number, lon: number) {
  let best = -1;
  let bestD = Infinity;
  const k = Math.cos((lat * Math.PI) / 180);
  for (let i = 0; i < profile.length; i++) {
    const dy = profile[i][2] - lat;
    const dx = (profile[i][3] - lon) * k;
    const d = dx * dx + dy * dy;
    if (d < bestD) {
      bestD = d;
      best = i;
    }
  }
  return { index: best, distKm: Math.sqrt(bestD) * 111.2 };
}

/** Índice del perfil para un km dado (búsqueda binaria). */
export function indexAtKm(profile: ProfilePoint[], km: number) {
  let lo = 0;
  let hi = profile.length - 1;
  while (lo < hi) {
    const mid = (lo + hi) >> 1;
    if (profile[mid][0] < km) lo = mid + 1;
    else hi = mid;
  }
  if (lo > 0 && Math.abs(profile[lo - 1][0] - km) < Math.abs(profile[lo][0] - km)) return lo - 1;
  return lo;
}
