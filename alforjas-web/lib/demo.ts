/**
 * Modo demo (NEXT_PUBLIC_DEMO=1): un backend falso en memoria con viajes de ejemplo.
 * Sirve para ver y probar la interfaz sin tener la API levantada. Nada se guarda.
 */
import { haversineKm } from "./geo";
import { parseGpxFile, preview } from "./gpx";
import type { Metrics, Photo, Poi, PoiKind, ProfilePoint, SearchHit, Stage, TripDetail, TripListItem, TripSummary } from "./types";

type Pt = { lat: number; lon: number; ele: number | null; t: number | null };
type Wp = [number, number, number]; // lat, lon, ele

function rng(seed: number) {
  return () => {
    seed |= 0;
    seed = (seed + 0x6d2b79f5) | 0;
    let t = Math.imul(seed ^ (seed >>> 15), 1 | seed);
    t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t;
    return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
  };
}

/** Traza sintética entre puntos de paso, con curvas y altimetría verosímiles. */
function synthStage(wps: Wp[], startMs: number, hours: number, seed: number): Pt[] {
  const r = rng(seed);
  const pts: Pt[] = [];
  const phase = r() * 10;
  for (let w = 0; w < wps.length - 1; w++) {
    const [la1, lo1, e1] = wps[w];
    const [la2, lo2, e2] = wps[w + 1];
    const d = haversineKm(la1, lo1, la2, lo2);
    const n = Math.max(8, Math.round(d / 0.25));
    const nx = -(la2 - la1);
    const ny = lo2 - lo1;
    const nl = Math.hypot(nx, ny) || 1;
    const amp = Math.min(0.06, d * 0.0035);
    for (let i = 0; i < n; i++) {
      const f = i / n;
      const taper = Math.sin(Math.PI * f);
      const wig = taper * amp * (Math.sin(f * 9 + phase + w) * 0.6 + Math.sin(f * 23 + w * 2.1) * 0.4);
      const ease = (1 - Math.cos(Math.PI * f)) / 2;
      const ele = e1 + (e2 - e1) * ease + taper * (Math.sin(f * 17 + w) * 22 + Math.sin(f * 41) * 8);
      pts.push({
        lat: la1 + (la2 - la1) * f + (ny / nl) * wig * 0.7,
        lon: lo1 + (lo2 - lo1) * f + (nx / nl) * wig,
        ele: Math.max(0, ele),
        t: null,
      });
    }
  }
  const [la, lo, e] = wps[wps.length - 1];
  pts.push({ lat: la, lon: lo, ele: e, t: null });
  pts.forEach((p, i) => (p.t = startMs + (hours * 3600_000 * i) / (pts.length - 1)));
  return pts;
}

interface Store {
  trips: Map<number, { summary: TripSummary; stages: { name: string; pts: Pt[] }[] }>;
  photos: Photo[];
  pois: Poi[];
  nextId: number;
}

function landscape(seed: number, hue: number) {
  const r = rng(seed);
  const sky = `hsl(${hue},45%,${72 + r() * 10}%)`;
  const sky2 = `hsl(${(hue + 30) % 360},55%,88%)`;
  const ridge = (y: number, amp: number, light: number) => {
    let d = `M0 ${y}`;
    for (let x = 0; x <= 400; x += 20) d += ` L${x} ${y - Math.abs(Math.sin(x / 37 + r() * 3)) * amp - r() * amp * 0.4}`;
    return `<path d="${d} L400 300 L0 300Z" fill="hsl(${(hue + 180) % 360},25%,${light}%)"/>`;
  };
  const svg = `<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 400 300"><defs><linearGradient id="g" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="${sky}"/><stop offset="1" stop-color="${sky2}"/></linearGradient></defs><rect width="400" height="300" fill="url(#g)"/><circle cx="${80 + r() * 240}" cy="${60 + r() * 40}" r="${16 + r() * 10}" fill="#fff6d8" opacity=".9"/>${ridge(170, 70, 58)}${ridge(215, 55, 40)}${ridge(260, 35, 24)}</svg>`;
  return `data:image/svg+xml;utf8,${encodeURIComponent(svg)}`;
}

const DEMO_TRIPS: {
  title: string;
  region: string;
  bike: string;
  tags: string;
  color: string;
  rating: number;
  start: string;
  hours: number[];
  stages: { name: string; wps: Wp[] }[];
  description: string;
  quote?: string;
  packing?: string[];
  photos: { at: number; caption: string; hue: number }[];
  pois: { at: number; kind: PoiKind; name: string; description?: string; cost?: number; rating?: number }[];
}[] = [
  {
    title: "Transpirenaica de Hendaia a Jaca",
    quote: "No hay que llegar: hay que seguir",
    packing: ["Tienda de una plaza", "Saco de verano", "Hornillo y cazo", "Dos cámaras", "Parches", "Multiherramienta", "Chubasquero", "Culote de repuesto", "Frontal", "Batería externa", "Crema solar", "Botiquín"],
    region: "Pirineo navarro y aragonés",
    bike: "Gravel con alforjas",
    tags: "bikepacking, montaña, puertos",
    color: "#2F4858",
    rating: 5,
    start: "2025-07-08T06:30:00Z",
    hours: [6, 7, 8, 7.5],
    stages: [
      { name: "Hendaia – Elizondo", wps: [[43.36, -1.77, 10], [43.28, -1.68, 60], [43.2, -1.47, 602], [43.14, -1.51, 200]] },
      { name: "Elizondo – Burguete", wps: [[43.14, -1.51, 200], [43.03, -1.43, 912], [43.05, -1.37, 640], [42.99, -1.33, 890]] },
      { name: "Burguete – Isaba", wps: [[42.99, -1.33, 890], [42.91, -1.09, 765], [42.88, -1.0, 1129], [42.86, -0.92, 818]] },
      { name: "Isaba – Jaca", wps: [[42.86, -0.92, 818], [42.81, -0.88, 1250], [42.76, -0.83, 860], [42.74, -0.75, 833], [42.66, -0.68, 1100], [42.57, -0.55, 820]] },
    ],
    description:
      "Salimos de la playa de Hendaia con niebla y la idea de no mirar el reloj. El primer día es un calentamiento engañoso: valles verdes, caseríos y un puerto corto que se hace largo con las alforjas.\n\nEl segundo día empieza la montaña de verdad. Comimos en Burguete un plato de alubias que todavía recuerdo y dormimos con la ventana abierta.\n\nLa etapa reina fue la tercera: Ochagavía, el bosque y el silencio. Llegamos a Isaba con las piernas vacías y el agua justa. Lección aprendida: en el Pirineo las fuentes no siempre están donde dice el mapa.",
    photos: [
      { at: 0.03, caption: "Salida desde la bahía de Txingudi", hue: 200 },
      { at: 0.18, caption: "Primer puerto, primera parada", hue: 140 },
      { at: 0.36, caption: "Hayedo antes de Burguete", hue: 110 },
      { at: 0.55, caption: "Bajada hacia Ochagavía", hue: 35 },
      { at: 0.82, caption: "Valle de Hecho al atardecer", hue: 20 },
      { at: -1, caption: "", hue: 260 },
    ],
    pois: [
      { at: 0.22, kind: "alojamiento", name: "Hostal en Elizondo", description: "Garaje para bicis y desayuno temprano.", cost: 48, rating: 4 },
      { at: 0.47, kind: "comida", name: "Casa de comidas en Burguete", description: "Menú del día con alubias.", cost: 16, rating: 5 },
      { at: 0.6, kind: "agua", name: "Fuente del puerto", description: "Seca a finales de julio. No contar con ella." },
      { at: 0.73, kind: "camping", name: "Camping en Isaba", cost: 14, rating: 3 },
      { at: 0.9, kind: "taller", name: "Taller en Jaca", description: "Cambiaron la cadena en media hora." },
    ],
  },
  {
    title: "Vía de la Plata, Mérida a Salamanca",
    region: "Extremadura y Castilla y León",
    bike: "Trekking",
    tags: "camino, historia, calor",
    color: "#B5446E",
    rating: 4,
    start: "2025-04-12T07:00:00Z",
    hours: [5, 6, 6.5, 5.5, 4.5],
    stages: [
      { name: "Mérida – Cáceres", wps: [[38.92, -6.34, 220], [39.2, -6.36, 330], [39.47, -6.37, 440]] },
      { name: "Cáceres – Plasencia", wps: [[39.47, -6.37, 440], [39.79, -6.39, 390], [40.03, -6.09, 355]] },
      { name: "Plasencia – Baños de Montemayor", wps: [[40.03, -6.09, 355], [40.18, -5.98, 520], [40.32, -5.86, 710]] },
      { name: "Baños – Guijuelo", wps: [[40.32, -5.86, 710], [40.39, -5.83, 950], [40.56, -5.67, 1010]] },
      { name: "Guijuelo – Salamanca", wps: [[40.56, -5.67, 1010], [40.75, -5.65, 880], [40.97, -5.66, 800]] },
    ],
    description: "Cinco días siguiendo la calzada romana entre encinas. Mucho llano, mucho sol y el puerto de Béjar como único muro.",
    photos: [
      { at: 0.02, caption: "Puente romano de Mérida", hue: 40 },
      { at: 0.3, caption: "Dehesa camino de Plasencia", hue: 70 },
      { at: 0.62, caption: "Subiendo a Béjar", hue: 160 },
      { at: 0.97, caption: "Llegada a Salamanca", hue: 30 },
    ],
    pois: [
      { at: 0.2, kind: "alojamiento", name: "Albergue de peregrinos en Cáceres", cost: 12, rating: 4 },
      { at: 0.58, kind: "actividad", name: "Termas de Baños de Montemayor", description: "Baño de piernas obligatorio.", cost: 9, rating: 5 },
      { at: 0.8, kind: "comida", name: "Ibéricos en Guijuelo", cost: 22, rating: 5 },
    ],
  },
  {
    title: "Costa cantábrica, Santander a Gijón",
    region: "Cantabria y Asturias",
    bike: "Gravel",
    tags: "costa, lluvia, sidra",
    color: "#3BA389",
    rating: 4,
    start: "2024-09-02T07:30:00Z",
    hours: [6, 5.5, 5],
    stages: [
      { name: "Santander – San Vicente", wps: [[43.46, -3.8, 10], [43.43, -4.05, 160], [43.39, -4.29, 40], [43.38, -4.4, 20]] },
      { name: "San Vicente – Ribadesella", wps: [[43.38, -4.4, 20], [43.4, -4.58, 180], [43.42, -4.75, 20], [43.46, -5.06, 15]] },
      { name: "Ribadesella – Gijón", wps: [[43.46, -5.06, 15], [43.45, -5.25, 260], [43.48, -5.43, 20], [43.54, -5.66, 10]] },
    ],
    description: "Tres días de sube y baja junto al mar. Llovió dos de tres, pero el tercero valió por todos.",
    photos: [
      { at: 0.15, caption: "Comillas desde el camino", hue: 190 },
      { at: 0.5, caption: "Playa en Llanes", hue: 210 },
      { at: 0.88, caption: "Sidrería en Villaviciosa", hue: 90 },
    ],
    pois: [
      { at: 0.33, kind: "alojamiento", name: "Pensión en San Vicente de la Barquera", cost: 55, rating: 4 },
      { at: 0.7, kind: "transporte", name: "Tren de vuelta desde Gijón", description: "Feve con hueco para dos bicis." },
    ],
  },
  {
    title: "Clásica de los puertos de la Sierra",
    region: "Sierra de Guadarrama",
    bike: "Carretera",
    tags: "puertos, día largo",
    color: "#7B5EA7",
    rating: 5,
    start: "2026-05-17T06:45:00Z",
    hours: [7.5],
    stages: [
      {
        name: "Collado Villalba – Navacerrada – Canencia",
        wps: [[40.63, -4.0, 900], [40.72, -4.0, 1200], [40.78, -4.01, 1858], [40.9, -3.88, 1160], [40.87, -3.75, 1500], [40.81, -3.76, 1150], [40.73, -3.86, 900], [40.63, -4.0, 900]],
      },
    ],
    description: "Un día, tres puertos y la bajada de Canencia con el sol de cara.",
    photos: [{ at: 0.3, caption: "Cima de Navacerrada", hue: 220 }],
    pois: [{ at: 0.55, kind: "comida", name: "Bocadillo en Rascafría", cost: 8, rating: 4 }],
  },
];

let store: Store | null = null;

function profileOf(stages: { pts: Pt[] }[]): { profile: ProfilePoint[]; starts: number[] } {
  const profile: ProfilePoint[] = [];
  const starts: number[] = [];
  let km = 0;
  let lastEle = 0;
  for (const s of stages) {
    starts.push(km);
    s.pts.forEach((p, i) => {
      if (i > 0) km += haversineKm(s.pts[i - 1].lat, s.pts[i - 1].lon, p.lat, p.lon);
      lastEle = p.ele ?? lastEle;
      if (!profile.length || km - profile[profile.length - 1][0] >= 0.3 || i === s.pts.length - 1) {
        profile.push([km, lastEle, p.lat, p.lon, ...demoSensors(s.pts, i)]);
      }
    });
  }
  return { profile, starts };
}

/** Velocidad, pulso y temperatura inventados, pero que suben y bajan con la pendiente y la hora. */
function demoSensors(pts: Pt[], i: number): number[] {
  const p = pts[i];
  const q = pts[Math.max(0, i - 4)];
  if (p.t == null || q.t == null || i === 0) return [];
  const km = haversineKm(q.lat, q.lon, p.lat, p.lon) || 0.01;
  const grade = ((p.ele ?? 0) - (q.ele ?? 0)) / km / 10;
  const hour = new Date(p.t).getUTCHours();
  return [Math.max(6, Math.min(52, 19 - grade * 2)), Math.round(Math.max(95, Math.min(178, 128 + grade * 6))), 14 + hour * 0.8];
}

function demoMetrics(pts: Pt[]): Metrics {
  const rows = pts.map((_, i) => demoSensors(pts, i)).filter((r) => r.length);
  const col = (i: number) => rows.map((r) => r[i]);
  const mean = (v: number[]) => v.reduce((a, b) => a + b, 0) / v.length;
  const eles = pts.map((p) => p.ele ?? 0);
  const { km } = stats(pts);
  const elapsed = ((pts.at(-1)!.t ?? 0) - (pts[0].t ?? 0)) / 1000;
  const moving = elapsed * 0.82;
  const top = eles.indexOf(Math.max(...eles));
  const low = eles.indexOf(Math.min(...eles.slice(0, top + 1)));
  const climbKm = stats(pts.slice(low, top + 1)).km;
  return {
    distance_km: km, elapsed_s: elapsed, moving_s: moving, avg_kmh: (km / moving) * 3600,
    max_kmh: rows.length ? Math.max(...col(0)) : null,
    descent_m: stats([...pts].reverse()).gain, ele_min: Math.min(...eles), ele_max: Math.max(...eles),
    hr_avg: rows.length ? mean(col(1)) : null, hr_max: rows.length ? Math.max(...col(1)) : null,
    temp_avg: rows.length ? mean(col(2)) : null, temp_min: rows.length ? Math.min(...col(2)) : null, temp_max: rows.length ? Math.max(...col(2)) : null,
    cadence_avg: null, cadence_max: null, power_avg: null, power_max: null,
    climb: climbKm ? { start_km: 0, length_km: climbKm, gain_m: eles[top] - eles[low], grade_pct: (eles[top] - eles[low]) / climbKm / 10 } : null,
    stops: elapsed ? [{ start: new Date(pts[Math.floor(pts.length / 2)].t!).toISOString(), minutes: 55, km: km / 2 }] : [],
  };
}

function demoTotal(ms: Metrics[]): Metrics {
  const sum = (k: "distance_km" | "elapsed_s" | "moving_s" | "descent_m") => ms.reduce((a, m) => a + (m[k] ?? 0), 0);
  const top = (k: "max_kmh" | "ele_max" | "hr_max" | "temp_max") => Math.max(...ms.map((m) => m[k] ?? 0));
  const mean = (k: "hr_avg" | "temp_avg") => ms.reduce((a, m) => a + (m[k] ?? 0), 0) / ms.length;
  return {
    ...ms[0], distance_km: sum("distance_km"), elapsed_s: sum("elapsed_s"), moving_s: sum("moving_s"), descent_m: sum("descent_m"),
    avg_kmh: (sum("distance_km") / sum("moving_s")) * 3600, max_kmh: top("max_kmh"), ele_max: top("ele_max"),
    ele_min: Math.min(...ms.map((m) => m.ele_min ?? 0)), hr_avg: mean("hr_avg"), hr_max: top("hr_max"),
    temp_avg: mean("temp_avg"), temp_max: top("temp_max"), temp_min: Math.min(...ms.map((m) => m.temp_min ?? 0)), climb: null, stops: [],
  };
}

function stats(pts: Pt[]) {
  let km = 0;
  let gain = 0;
  let ref: number | null = null;
  pts.forEach((p, i) => {
    if (i > 0) km += haversineKm(pts[i - 1].lat, pts[i - 1].lon, p.lat, p.lon);
    if (p.ele == null) return;
    if (ref == null) ref = p.ele;
    else if (p.ele > ref + 4) {
      gain += p.ele - ref;
      ref = p.ele;
    } else if (p.ele < ref - 4) ref = p.ele;
  });
  return { km, gain };
}

function addTrip(s: Store, base: Omit<TripSummary, "id" | "distance_km" | "elevation_gain_m" | "days" | "start_time" | "end_time">, stages: { name: string; pts: Pt[] }[]) {
  const id = s.nextId++;
  const all = stages.flatMap((x) => x.pts);
  const times = all.map((p) => p.t).filter((t): t is number => t != null);
  const st = stages.map((x) => stats(x.pts));
  const days = new Set(times.map((t) => new Date(t).toISOString().slice(0, 10))).size || stages.length;
  const summary: TripSummary = {
    ...base,
    id,
    distance_km: st.reduce((a, b) => a + b.km, 0),
    elevation_gain_m: st.reduce((a, b) => a + b.gain, 0),
    days,
    start_time: times.length ? new Date(Math.min(...times)).toISOString() : null,
    end_time: times.length ? new Date(Math.max(...times)).toISOString() : null,
  };
  s.trips.set(id, { summary, stages });
  return summary;
}

function init(): Store {
  const s: Store = { trips: new Map(), photos: [], pois: [], nextId: 1 };
  DEMO_TRIPS.forEach((t, ti) => {
    const startMs = Date.parse(t.start);
    const stages = t.stages.map((st, i) => ({
      name: st.name,
      pts: synthStage(st.wps, startMs + i * 86400_000, t.hours[i], ti * 100 + i),
    }));
    const summary = addTrip(
      s,
      { title: t.title, description: t.description, quote: t.quote ?? "", packing: t.packing ?? [], region: t.region, bike: t.bike, tags: t.tags, rating: t.rating, color: t.color },
      stages,
    );
    const { profile } = profileOf(stages);
    const all = stages.flatMap((x) => x.pts);
    t.photos.forEach((p, i) => {
      const placed = p.at >= 0;
      const pt = placed ? all[Math.floor(p.at * (all.length - 1))] : null;
      const img = landscape(ti * 50 + i, p.hue);
      s.photos.push({
        id: s.nextId++,
        trip_id: summary.id,
        caption: p.caption,
        original_name: `IMG_${2040 + ti * 10 + i}.jpg`,
        lat: pt?.lat ?? null,
        lon: pt?.lon ?? null,
        location_source: placed ? (i % 2 ? "track" : "exif") : null,
        taken_at: pt?.t ? new Date(pt.t).toISOString() : null,
        width: 400,
        height: 300,
        thumb_url: img,
        web_url: img,
      });
    });
    t.pois.forEach((p) => {
      const pt = profile[Math.floor(p.at * (profile.length - 1))];
      const ptFull = all[Math.floor(p.at * (all.length - 1))];
      s.pois.push({
        id: s.nextId++,
        trip_id: summary.id,
        kind: p.kind,
        name: p.name,
        description: p.description ?? "",
        lat: pt[2],
        lon: pt[3],
        day: ptFull.t ? new Date(ptFull.t).toISOString().slice(0, 10) : null,
        cost: p.cost ?? null,
        url: "",
        rating: p.rating ?? null,
      });
    });
  });
  return s;
}

function db() {
  if (!store) store = init();
  return store;
}

const ok = (data: unknown, status = 200) =>
  new Response(JSON.stringify(data), { status, headers: { "Content-Type": "application/json" } });
const fail = (status: number, detail: string) => ok({ detail }, status);
const sample = <T,>(arr: T[], n: number) => (arr.length <= n ? arr : arr.filter((_, i) => i % Math.ceil(arr.length / n) === 0 || i === arr.length - 1));

function listItem(s: Store, id: number): TripListItem {
  const t = s.trips.get(id)!;
  const { profile } = profileOf(t.stages);
  return {
    ...t.summary,
    geometry: t.stages.map((st) => sample(st.pts, 200).map((p) => [p.lat, p.lon])),
    profile: sample(profile, 160).map((p) => [p[0], p[1]]),
    photo_count: s.photos.filter((p) => p.trip_id === id).length,
  };
}

function detail(s: Store, id: number): TripDetail {
  const t = s.trips.get(id)!;
  const { profile, starts } = profileOf(t.stages);
  const stages: Stage[] = t.stages.map((st, i) => {
    const { km, gain } = stats(st.pts);
    return {
      id: id * 100 + i,
      name: st.name,
      filename: `${st.name}.gpx`,
      distance_km: km,
      elevation_gain_m: gain,
      start_time: st.pts[0].t ? new Date(st.pts[0].t).toISOString() : null,
      end_time: st.pts.at(-1)?.t ? new Date(st.pts.at(-1)!.t!).toISOString() : null,
      start_km: starts[i],
      geometry: [sample(st.pts, 900).map((p) => [p.lat, p.lon])],
      activity: "gravel_cycling",
      garmin_url: null,
      metrics: demoMetrics(st.pts),
    };
  });
  return {
    ...t.summary,
    stages,
    metrics: demoTotal(stages.map((x) => x.metrics!)),
    profile,
    photos: s.photos.filter((p) => p.trip_id === id).sort((a, b) => (a.taken_at ?? "z").localeCompare(b.taken_at ?? "z")),
    pois: s.pois.filter((p) => p.trip_id === id),
  };
}

const wait = (ms: number) => new Promise((r) => setTimeout(r, ms));

const plain = (s: string) => s.toLowerCase().normalize("NFD").replace(/\p{M}/gu, "");

/** La demo solo busca palabras sueltas; la API de verdad busca además por significado. */
function demoSearch(s: ReturnType<typeof db>, query: string): SearchHit[] {
  const words = plain(query).split(/\s+/).filter((w) => w.length > 2);
  const match = (...texts: string[]) => words.some((w) => plain(texts.join(" ")).includes(w));
  const trips: SearchHit[] = [...s.trips.values()]
    .map((t) => t.summary)
    .filter((t) => match(t.title, t.region, t.tags, t.description, t.quote, ...t.packing))
    .map((t) => ({
      trip_id: t.id, trip_title: t.title, poi_id: null, source: "diario", kind: null,
      title: t.title, snippet: t.description, score: 1,
    }));
  const stops: SearchHit[] = s.pois
    .filter((p) => match(p.name, p.description))
    .map((p) => ({
      trip_id: p.trip_id, trip_title: s.trips.get(p.trip_id)?.summary.title ?? "", poi_id: p.id,
      source: "parada", kind: p.kind, title: p.name, snippet: p.description, score: 1,
    }));
  return [...stops, ...trips];
}

export async function demoFetch(path: string, init: RequestInit): Promise<Response> {
  await wait(120);
  const s = db();
  const method = (init.method ?? "GET").toUpperCase();
  const body = typeof init.body === "string" ? JSON.parse(init.body) : null;
  let m: RegExpMatchArray | null;

  if (path === "/api/auth/login") return body?.password ? ok({ ok: true }) : fail(401, "Escribe la contraseña");
  if (path === "/api/auth/logout" || path === "/api/auth/me") return ok({ ok: true, user: "demo" });

  if (path.startsWith("/api/search?")) return ok(demoSearch(s, new URLSearchParams(path.split("?")[1]).get("q") ?? ""));

  if (path === "/api/trips" && method === "GET") {
    const ids = [...s.trips.values()].sort((a, b) => (b.summary.start_time ?? "").localeCompare(a.summary.start_time ?? "")).map((t) => t.summary.id);
    return ok(ids.map((id) => listItem(s, id)));
  }

  if (path === "/api/trips/import" && init.body instanceof FormData) {
    const fd = init.body;
    const files = fd.getAll("files") as File[];
    try {
      const parsed = await Promise.all(files.map(parseGpxFile));
      const stages = parsed.map((p) => ({ name: p.name, pts: p.segments.flat() }));
      const summary = preview(parsed).summary;
      if (fd.get("dry_run") === "true") return ok(summary);
      if (!summary.eligible) return fail(422, `${summary.rule}.`);
      const title = String(fd.get("title") || parsed[0].name);
      const trip = addTrip(s, { title, description: "", quote: "", packing: [], region: "", bike: "", tags: "", rating: null, color: "#4C6A92" }, stages);
      return ok(trip);
    } catch (e) {
      return fail(400, (e as Error).message);
    }
  }

  if ((m = path.match(/^\/api\/trips\/(\d+)$/))) {
    const id = Number(m[1]);
    const t = s.trips.get(id);
    if (!t) return fail(404, "Este viaje ya no existe");
    if (method === "GET") return ok(detail(s, id));
    if (method === "PATCH") {
      Object.assign(t.summary, body);
      return ok(t.summary);
    }
    if (method === "DELETE") {
      s.trips.delete(id);
      s.photos = s.photos.filter((p) => p.trip_id !== id);
      s.pois = s.pois.filter((p) => p.trip_id !== id);
      return ok({ ok: true });
    }
  }

  if ((m = path.match(/^\/api\/trips\/(\d+)\/gpx$/))) return ok(detail(s, Number(m[1])));
  if ((m = path.match(/^\/api\/trips\/(\d+)\/photos$/)) && init.body instanceof FormData) {
    const tripId = Number(m[1]);
    const files = init.body.getAll("files") as File[];
    return ok(
      files.map((f) => {
        if (!f.type.startsWith("image/")) return { file: f.name, error: "No es una imagen" };
        const url = URL.createObjectURL(f);
        const photo: Photo = {
          id: s.nextId++, trip_id: tripId, caption: "", original_name: f.name, lat: null, lon: null,
          location_source: null, taken_at: null, width: 0, height: 0, thumb_url: url, web_url: url,
        };
        s.photos.push(photo);
        return { file: f.name, photo };
      }),
    );
  }
  if (path === "/api/photos") return ok(s.photos.filter((p) => p.lat != null));
  if ((m = path.match(/^\/api\/photos\/(\d+)$/))) {
    const p = s.photos.find((x) => x.id === Number(m![1]));
    if (!p) return fail(404, "Esta foto ya no existe");
    if (method === "DELETE") {
      s.photos = s.photos.filter((x) => x !== p);
      return ok({ ok: true });
    }
    if ("caption" in body) p.caption = body.caption;
    if ("lat" in body) {
      p.lat = body.lat;
      p.lon = body.lon;
      p.location_source = body.lat == null ? null : "manual";
    }
    return ok(p);
  }

  if (path === "/api/pois") return ok(s.pois);
  if ((m = path.match(/^\/api\/trips\/(\d+)\/pois$/))) {
    const poi: Poi = { id: s.nextId++, trip_id: Number(m[1]), ...body };
    s.pois.push(poi);
    return ok(poi);
  }
  if ((m = path.match(/^\/api\/pois\/(\d+)$/))) {
    const p = s.pois.find((x) => x.id === Number(m![1]));
    if (!p) return fail(404, "Esta parada ya no existe");
    if (method === "DELETE") {
      s.pois = s.pois.filter((x) => x !== p);
      return ok({ ok: true });
    }
    Object.assign(p, body);
    return ok(p);
  }
  return fail(404, `Ruta de demo no implementada: ${method} ${path}`);
}
