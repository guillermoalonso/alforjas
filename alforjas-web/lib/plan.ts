import type { PlanDetail, PlanKind, SearchKind } from "./types";

/** Los tipos de waypoint, en el orden en que se ofrecen. `icon` es un nombre de components/Icons. */
export const PLAN_KINDS: Record<PlanKind, { label: string; icon: string; color: string }> = {
  agua: { label: "Agua potable", icon: "drop", color: "#2E86AB" },
  camping: { label: "Campings", icon: "tent", color: "#3BA389" },
  supermercado: { label: "Supermercado", icon: "cart", color: "#C77D2A" },
  restaurante: { label: "Bar/Restaurante", icon: "food", color: "#B5446E" },
  albergue: { label: "Albergues", icon: "bed", color: "#4C6A92" },
  tren: { label: "Tren", icon: "train", color: "#5C6B73" },
  bus: { label: "Bus", icon: "bus", color: "#6D7F8C" },
  carga: { label: "Carga para e-bikes", icon: "bolt", color: "#D9A52A" },
  refugio: { label: "Refugios", icon: "hut", color: "#7B5EA7" },
  taller: { label: "Taller de bicicletas", icon: "wrench", color: "#2F4858" },
  bano: { label: "Zonas de baño gratuitas", icon: "swim", color: "#1F9BB5" },
  otro: { label: "Otro", icon: "pin", color: "#8A7F70" },
};
export const SEARCH_KINDS = (Object.keys(PLAN_KINDS) as PlanKind[]).filter((k) => k !== "otro") as SearchKind[];
export const DISTANCES = [100, 250, 500, 1000, 2000, 5000];

/** Colores alternos para distinguir etapas seguidas en el mapa. */
export const STAGE_COLORS = ["#2F4858", "#C2593F", "#3B7D6E", "#7B5EA7"];

type Line = PlanDetail["line"];

/** Punto de la ruta más cercano a (lat, lon), proyectando sobre cada tramo (no solo los vértices). */
export function nearestOnLine(line: Line, lat: number, lon: number) {
  const k = Math.cos((lat * Math.PI) / 180) * 111_320;
  const ky = 110_540;
  let best = { km: 0, lat: line[0][0], lon: line[0][1], distM: Infinity };
  for (let i = 0; i < line.length - 1; i++) {
    const [aLat, aLon, aKm] = line[i];
    const [bLat, bLon, bKm] = line[i + 1];
    const ax = aLon * k, ay = aLat * ky, bx = bLon * k, by = bLat * ky;
    const px = lon * k, py = lat * ky;
    const dx = bx - ax, dy = by - ay;
    const norm = dx * dx + dy * dy;
    const f = norm ? Math.max(0, Math.min(1, ((px - ax) * dx + (py - ay) * dy) / norm)) : 0;
    const cx = ax + dx * f, cy = ay + dy * f;
    const d = Math.hypot(px - cx, py - cy);
    if (d < best.distM) best = { km: aKm + (bKm - aKm) * f, lat: cy / ky, lon: cx / k, distM: d };
  }
  return best;
}

/** Punto interpolado en el km dado. */
export function pointAtKm(line: Line, km: number): [number, number] {
  if (km <= 0) return [line[0][0], line[0][1]];
  for (let i = 1; i < line.length; i++) {
    if (line[i][2] >= km) {
      const [aLat, aLon, aKm] = line[i - 1];
      const [bLat, bLon, bKm] = line[i];
      const f = bKm > aKm ? (km - aKm) / (bKm - aKm) : 0;
      return [aLat + (bLat - aLat) * f, aLon + (bLon - aLon) * f];
    }
  }
  const last = line[line.length - 1];
  return [last[0], last[1]];
}

/** El tramo entre dos km como [[lat, lon], ...]. */
export function sliceLine(line: Line, from: number, to: number): [number, number][] {
  const inner = line.filter((p) => p[2] > from && p[2] < to).map((p) => [p[0], p[1]] as [number, number]);
  return [pointAtKm(line, from), ...inner, pointAtKm(line, to)];
}

const iso = (d: Date) => d.toISOString().slice(0, 10);
function nextDay(day: string) {
  const d = new Date(`${day}T12:00:00Z`);
  d.setUTCDate(d.getUTCDate() + 1);
  return iso(d);
}

/**
 * Búsquedas de alojamiento alrededor del final de una etapa. Solo son enlaces: se abren en Booking o
 * Airbnb con la noche de esa etapa, los adultos y las habitaciones. No hay ninguna API detrás.
 */
export function lodgingLinks(end: [number, number], night: string | null, adults: number, rooms: number) {
  const [lat, lon] = end;
  const b = new URLSearchParams({
    latitude: lat.toFixed(5),
    longitude: lon.toFixed(5),
    dest_type: "latlong",
    radius: "5",
    group_adults: String(adults),
    no_rooms: String(rooms),
    group_children: "0",
  });
  const d = 0.04; // ~4 km alrededor
  const a = new URLSearchParams({
    ne_lat: (lat + d).toFixed(5),
    ne_lng: (lon + d).toFixed(5),
    sw_lat: (lat - d).toFixed(5),
    sw_lng: (lon - d).toFixed(5),
    search_by_map: "true",
    adults: String(adults),
  });
  if (night) {
    b.set("checkin", night);
    b.set("checkout", nextDay(night));
    a.set("checkin", night);
    a.set("checkout", nextDay(night));
  }
  return {
    booking: `https://www.booking.com/searchresults.html?${b}`,
    airbnb: `https://www.airbnb.es/s/homes?${a}`,
  };
}

/** Guarda una respuesta como fichero (el GPX viene de la API con la cookie de sesión). */
export async function downloadBlob(res: Response, fallback: string) {
  const name = /filename="([^"]+)"/.exec(res.headers.get("content-disposition") ?? "")?.[1] ?? fallback;
  const url = URL.createObjectURL(await res.blob());
  const a = document.createElement("a");
  a.href = url;
  a.download = name;
  document.body.appendChild(a);
  a.click();
  a.remove();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
}

const planDateFmt = new Intl.DateTimeFormat("es-ES", { weekday: "short", day: "numeric", month: "short" });
/** «sáb, 1 may» para una fecha AAAA-MM-DD (a mediodía, para que la zona horaria no cambie el día). */
export const fmtPlanDate = (day: string) => planDateFmt.format(new Date(`${day}T12:00:00`));
