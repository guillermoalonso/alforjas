import type { ProfileLite } from "@/lib/types";

/**
 * Silueta de altimetría. `maxEle` y `maxKm` permiten dibujar todos los viajes a la misma escala,
 * así una cordillera de viajes se compara de un vistazo.
 */
export default function Ridge({
  profile,
  color,
  maxEle,
  maxKm,
  height = 64,
  baseline = 0,
}: {
  profile: ProfileLite;
  color: string;
  maxEle?: number;
  maxKm?: number;
  height?: number;
  baseline?: number;
}) {
  if (profile.length < 2) return <svg className="ridge" height={height} aria-hidden />;
  const W = 1000;
  const totalKm = profile[profile.length - 1][0] || 1;
  const width = maxKm ? Math.max(0.28, totalKm / maxKm) * W : W;
  const top = maxEle ?? Math.max(...profile.map((p) => p[1]));
  const base = Math.min(baseline, ...profile.map((p) => p[1]));
  const span = Math.max(top - base, 300);
  const y = (e: number) => height - 2 - ((e - base) / span) * (height - 6);
  const x = (km: number) => (km / totalKm) * width;
  let d = `M0 ${height} L0 ${y(profile[0][1]).toFixed(1)}`;
  for (const [km, e] of profile) d += ` L${x(km).toFixed(1)} ${y(e).toFixed(1)}`;
  d += ` L${width.toFixed(1)} ${height} Z`;
  return (
    <svg className="ridge" viewBox={`0 0 ${W} ${height}`} preserveAspectRatio="none" height={height} aria-hidden>
      <path d={d} fill={color} />
    </svg>
  );
}
