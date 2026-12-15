import { demoFetch } from "./demo";

export const DEMO = process.env.NEXT_PUBLIC_DEMO === "1";
const API_BASE = (process.env.NEXT_PUBLIC_API_URL ?? "").replace(/\/$/, "");

export class ApiError extends Error {
  constructor(public status: number, message: string) {
    super(message);
  }
}

/** URL absoluta para recursos del backend (p. ej. imágenes). Deja intactas las que ya lo son. */
export function apiUrl(path: string) {
  if (/^(https?:|data:|blob:)/.test(path)) return path;
  return `${API_BASE}${path}`;
}

export async function api<T = unknown>(path: string, init: RequestInit = {}): Promise<T> {
  const headers = new Headers(init.headers);
  if (init.body && !(init.body instanceof FormData) && !headers.has("Content-Type")) {
    headers.set("Content-Type", "application/json");
  }
  const res = DEMO
    ? await demoFetch(path, { ...init, headers })
    : await fetch(apiUrl(path), { ...init, headers, credentials: "include", cache: "no-store" });

  if (res.status === 401 && !path.startsWith("/api/auth/")) {
    window.location.href = "/login";
    throw new ApiError(401, "Tu sesión ha caducado");
  }
  if (!res.ok) {
    let msg = res.statusText || "No se pudo completar la operación";
    try {
      const body = await res.json();
      if (body?.detail) msg = typeof body.detail === "string" ? body.detail : "Revisa los datos del formulario";
    } catch {}
    throw new ApiError(res.status, msg);
  }
  return res.json() as Promise<T>;
}

export const json = (data: unknown) => JSON.stringify(data);
