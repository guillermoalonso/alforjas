/** Multilínea: [[[lat, lon], ...], ...] — un array por segmento */
export type Segments = number[][][];
/** Perfil resumido: [km, altitud] */
export type ProfileLite = [number, number][];
/** Perfil detallado: [km acumulado, altitud, lat, lon, km/h, pulso, °C, rpm, W]. Desde km/h pueden faltar. */
export type ProfilePoint = [number, number, number, number, ...(number | null)[]];

/** Datos de una etapa o del viaje entero. Nulo = el GPX no lo trae. */
export interface Metrics {
  distance_km: number;
  elapsed_s: number | null;
  moving_s: number | null;
  avg_kmh: number | null;
  max_kmh: number | null;
  descent_m: number | null;
  ele_min: number | null;
  ele_max: number | null;
  hr_avg: number | null;
  hr_max: number | null;
  temp_avg: number | null;
  temp_min: number | null;
  temp_max: number | null;
  cadence_avg: number | null;
  cadence_max: number | null;
  power_avg: number | null;
  power_max: number | null;
  climb: { start_km: number; length_km: number; gain_m: number; grade_pct: number } | null;
  stops: { start: string; minutes: number; km: number }[];
}

export interface TripSummary {
  id: number;
  title: string;
  description: string;
  quote: string;
  packing: string[];
  region: string;
  bike: string;
  tags: string;
  rating: number | null;
  color: string;
  distance_km: number;
  elevation_gain_m: number;
  days: number;
  start_time: string | null;
  end_time: string | null;
}

export interface TripListItem extends TripSummary {
  geometry: Segments;
  profile: ProfileLite;
  photo_count: number;
}

export interface Stage {
  id: number;
  name: string;
  filename: string;
  distance_km: number;
  elevation_gain_m: number;
  start_time: string | null;
  end_time: string | null;
  start_km: number;
  geometry: Segments;
  activity: string;
  garmin_url: string | null;
  metrics: Metrics | null;
}

export interface Photo {
  id: number;
  trip_id: number;
  caption: string;
  original_name: string;
  lat: number | null;
  lon: number | null;
  location_source: "exif" | "track" | "manual" | null;
  taken_at: string | null;
  width: number;
  height: number;
  thumb_url: string;
  web_url: string;
}

export type PoiKind = "alojamiento" | "comida" | "actividad" | "agua" | "taller" | "camping" | "transporte" | "otro";

export interface Poi {
  id: number;
  trip_id: number;
  kind: PoiKind;
  name: string;
  description: string;
  lat: number;
  lon: number;
  day: string | null;
  cost: number | null;
  url: string;
  rating: number | null;
}

export interface TripDetail extends TripSummary {
  stages: Stage[];
  metrics: Metrics | null;
  profile: ProfilePoint[];
  photos: Photo[];
  pois: Poi[];
}

/** Un resultado de `/api/search`: del viaje y su diario, o de una parada. */
export interface SearchHit {
  trip_id: number;
  trip_title: string;
  poi_id: number | null;
  source: "diario" | "parada";
  kind: PoiKind | null;
  title: string;
  snippet: string;
  score: number;
}

export interface ImportSummary {
  distance_km: number;
  elevation_gain_m: number;
  days: number;
  has_times: boolean;
  start_time: string | null;
  end_time: string | null;
  eligible: boolean;
  reasons: string[];
  rule: string;
  stages: { name: string; filename: string; distance_km: number; elevation_gain_m: number; points: number }[];
}

// ── Planificador de etapas ─────────────────────────────────────────────
export type PlanKind =
  | "agua" | "camping" | "supermercado" | "restaurante" | "albergue" | "tren"
  | "bus" | "carga" | "refugio" | "taller" | "bano" | "otro";
export type SearchKind = Exclude<PlanKind, "otro">;

export interface PlanWaypoint {
  id: string;
  kind: PlanKind;
  name: string;
  lat: number;
  lon: number;
  /** Dónde queda en la ruta y a qué distancia de ella. */
  km: number;
  distance_m: number;
  source: "osm" | "manual";
}

export interface PlanStage {
  n: number;
  start_km: number;
  end_km: number;
  distance_km: number;
  gain_m: number;
  loss_m: number;
  /** Con fecha de inicio, el día de la etapa (AAAA-MM-DD). */
  date: string | null;
  start: [number, number];
  end: [number, number];
}

export interface PlanListItem {
  id: number;
  name: string;
  distance_km: number;
  elevation_gain_m: number;
  stage_count: number;
  start_date: string | null;
  updated_at: string;
}

export interface PlanDetail extends PlanListItem {
  source_filename: string;
  /** [[lat, lon, km], ...] en orden de marcha */
  line: [number, number, number][];
  /** [[km, altitud], ...]; vacío si la ruta no trae altitud */
  profile: [number, number][];
  cuts: number[];
  stages: PlanStage[];
  adults: number;
  rooms: number;
  waypoints: PlanWaypoint[];
  waypoint_kinds: SearchKind[];
  max_distance_m: number;
}
