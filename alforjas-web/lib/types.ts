/** Multilínea: [[[lat, lon], ...], ...] — un array por segmento */
export type Segments = number[][][];
/** Perfil resumido: [km, altitud] */
export type ProfileLite = [number, number][];
/** Perfil detallado: [km acumulado, altitud, lat, lon] */
export type ProfilePoint = [number, number, number, number];

export interface TripSummary {
  id: number;
  title: string;
  description: string;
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
