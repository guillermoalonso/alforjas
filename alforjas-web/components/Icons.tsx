import type { PoiKind } from "@/lib/types";

const paths: Record<string, string> = {
  bed: "M3 19v-9 M3 15h18v4 M21 15v-2a3 3 0 0 0-3-3h-7v5 M7 12.5a1.5 1.5 0 1 0 0-.01",
  food: "M7 3v18 M4 3v5a3 3 0 0 0 6 0V3 M17 21V3c-2.2 1.2-3.5 4.2-3.5 8H17",
  star: "M12 3.5l2.6 5.4 5.9.8-4.3 4.1 1 5.8L12 16.8l-5.2 2.8 1-5.8-4.3-4.1 5.9-.8z",
  drop: "M12 3.5c3 4 6 7.4 6 10.8a6 6 0 0 1-12 0c0-3.4 3-6.8 6-10.8z",
  wrench: "M14.7 6.3a4 4 0 0 0-5.3 5.3L3.5 17.5l3 3 5.9-5.9a4 4 0 0 0 5.3-5.3l-2.6 2.6-2.3-.7-.7-2.3z",
  tent: "M2.5 20L12 4l9.5 16z M12 4v16 M8.8 20L12 14l3.2 6",
  train: "M7 3h10a2 2 0 0 1 2 2v9a3 3 0 0 1-3 3H8a3 3 0 0 1-3-3V5a2 2 0 0 1 2-2z M5 10h14 M8.5 14h.01 M15.5 14h.01 M8 17l-2.5 4 M16 17l2.5 4",
  pin: "M12 21s-7-6.2-7-11a7 7 0 0 1 14 0c0 4.8-7 11-7 11z M12 12.5a2.5 2.5 0 1 0 0-5 2.5 2.5 0 0 0 0 5z",
  camera: "M4 8h3l2-3h6l2 3h3v11H4z M12 16.5a3.5 3.5 0 1 0 0-7 3.5 3.5 0 0 0 0 7z",
  plus: "M12 5v14 M5 12h14",
  search: "M11 18a7 7 0 1 0 0-14 7 7 0 0 0 0 14z M16 16l4.5 4.5",
  close: "M6 6l12 12 M18 6L6 18",
  left: "M15 5l-7 7 7 7",
  right: "M9 5l7 7-7 7",
  upload: "M12 16V4 M7 9l5-5 5 5 M4 16v4h16v-4",
  edit: "M4 20h4L19 9l-4-4L4 16z M13.5 6.5l4 4",
  trash: "M4 7h16 M9 7V4h6v3 M6 7l1 13h10l1-13",
  locate: "M12 2v4 M12 18v4 M2 12h4 M18 12h4 M12 16a4 4 0 1 0 0-8 4 4 0 0 0 0 8z",
  cart: "M3 4h2l2.2 10.5h10.6L20 7H6.2 M9 19a1.5 1.5 0 1 0 0-.01 M17 19a1.5 1.5 0 1 0 0-.01",
  bus: "M6 3h12a2 2 0 0 1 2 2v11H4V5a2 2 0 0 1 2-2z M4 11h16 M7.5 14h.01 M16.5 14h.01 M7 16v3 M17 16v3",
  bolt: "M13 2L5 14h6l-1 8 8-12h-6z",
  hut: "M3 11l9-7 9 7 M5 9.5V20h14V9.5 M10 20v-5h4v5",
  swim: "M3 17c2 0 2-1.5 4.5-1.5S9.5 17 12 17s2.5-1.5 4.5-1.5S19 17 21 17 M3 21c2 0 2-1.5 4.5-1.5S9.5 21 12 21s2.5-1.5 4.5-1.5S19 21 21 21 M8 13l3-5 4 2 M15.5 6.5a1.5 1.5 0 1 0 0-.01",
  swap: "M7 4L3 8l4 4 M3 8h14 M17 20l4-4-4-4 M21 16H7",
  download: "M12 4v12 M7 11l5 5 5-5 M4 20h16",
  flag: "M5 21V4 M5 4h11l-2 4 2 4H5",
  bike: "M5.5 17.5a3.5 3.5 0 1 0 0-.01 M18.5 17.5a3.5 3.5 0 1 0 0-.01 M5.5 17.5L9 9h6l3.5 8.5 M12 17.5L9 9 M15 9l-1.5-3H11",
};

export function Icon({ name, size = 20, title }: { name: keyof typeof paths | string; size?: number; title?: string }) {
  return (
    <svg
      width={size}
      height={size}
      viewBox="0 0 24 24"
      fill="none"
      stroke="currentColor"
      strokeWidth={1.8}
      strokeLinecap="round"
      strokeLinejoin="round"
      role={title ? "img" : undefined}
      aria-hidden={title ? undefined : true}
      aria-label={title}
    >
      <path d={paths[name] ?? paths.pin} />
    </svg>
  );
}

export const KINDS: Record<PoiKind, { label: string; icon: string; color: string }> = {
  alojamiento: { label: "Dormir", icon: "bed", color: "#4C6A92" },
  comida: { label: "Comer", icon: "food", color: "#B5446E" },
  actividad: { label: "Ver o hacer", icon: "star", color: "#7B5EA7" },
  agua: { label: "Agua", icon: "drop", color: "#2E86AB" },
  taller: { label: "Taller", icon: "wrench", color: "#2F4858" },
  camping: { label: "Acampar", icon: "tent", color: "#3BA389" },
  transporte: { label: "Transporte", icon: "train", color: "#5C6B73" },
  otro: { label: "Otro", icon: "pin", color: "#8A7F70" },
};

/** SVG como texto para los marcadores de Leaflet. */
export function iconSvg(name: string, size = 16, color = "#fff") {
  return `<svg width="${size}" height="${size}" viewBox="0 0 24 24" fill="none" stroke="${color}" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round"><path d="${paths[name] ?? paths.pin}"/></svg>`;
}

export function Wordmark({ size = 28 }: { size?: number }) {
  return (
    <span className="wordmark" style={{ fontSize: size }}>
      <svg width={size * 1.3} height={size * 0.8} viewBox="0 0 52 32" aria-hidden>
        <path d="M0 32 L12 14 L18 21 L28 6 L38 18 L44 12 L52 32Z" fill="currentColor" />
        <path d="M24.5 11.2 L28 6 L31.6 10.3 L28.4 12.2Z" fill="var(--signal)" />
      </svg>
      Alforjas
    </span>
  );
}
