// useGrouping "always": en español, Intl no separa los miles en cifras de 4 dígitos (6357 → 6.357).
const nf0 = new Intl.NumberFormat("es-ES", { maximumFractionDigits: 0, useGrouping: "always" } as Intl.NumberFormatOptions);
const nf1 = new Intl.NumberFormat("es-ES", { maximumFractionDigits: 1, useGrouping: "always" } as Intl.NumberFormatOptions);
const dayFmt = new Intl.DateTimeFormat("es-ES", { day: "numeric", month: "long", year: "numeric" });
const shortFmt = new Intl.DateTimeFormat("es-ES", { day: "numeric", month: "short" });
const monthFmt = new Intl.DateTimeFormat("es-ES", { month: "long", year: "numeric" });
const timeFmt = new Intl.DateTimeFormat("es-ES", { day: "numeric", month: "short", hour: "2-digit", minute: "2-digit" });

export const n0 = (v: number) => nf0.format(v);
export const n1 = (v: number) => nf1.format(v);
export const fmtDay = (s: string | null) => (s ? dayFmt.format(new Date(s)) : "");
export const fmtShort = (s: string | null) => (s ? shortFmt.format(new Date(s)) : "");
export const fmtMonth = (s: string | null) => (s ? monthFmt.format(new Date(s)) : "Sin fecha");
export const fmtTime = (s: string | null) => (s ? timeFmt.format(new Date(s)) : "Sin hora");
const clockFmt = new Intl.DateTimeFormat("es-ES", { hour: "2-digit", minute: "2-digit" });
export const fmtClock = (s: string) => clockFmt.format(new Date(s));
/** 5 h 07 min, 45 min */
export const fmtDuration = (seconds: number) => {
  const min = Math.round(seconds / 60);
  return min < 60 ? `${min} min` : `${n0(Math.floor(min / 60))} h ${String(min % 60).padStart(2, "0")} min`;
};
export const toDateInput = (s: string | null) => (s ? s.slice(0, 10) : "");
export const plural = (n: number, one: string, many: string) => `${n0(n)} ${n === 1 ? one : many}`;

const monthYear = new Intl.DateTimeFormat("es-ES", { month: "long", year: "numeric" });
const dayOnly = new Intl.DateTimeFormat("es-ES", { day: "numeric" });
const dayMonth = new Intl.DateTimeFormat("es-ES", { day: "numeric", month: "long" });

/** "8–11 de julio de 2025", "30 de abril – 2 de mayo de 2025" */
export function fmtRange(a: string | null, b: string | null) {
  if (!a) return "";
  const s = new Date(a);
  const e = b ? new Date(b) : s;
  if (s.toDateString() === e.toDateString()) return dayFmt.format(s);
  if (s.getMonth() === e.getMonth() && s.getFullYear() === e.getFullYear())
    return `${dayOnly.format(s)}–${dayOnly.format(e)} de ${monthYear.format(e)}`;
  if (s.getFullYear() === e.getFullYear()) return `${dayMonth.format(s)} – ${dayMonth.format(e)} de ${e.getFullYear()}`;
  return `${dayFmt.format(s)} – ${dayFmt.format(e)}`;
}

export const capitalize = (s: string) => (s ? s[0].toUpperCase() + s.slice(1) : s);
