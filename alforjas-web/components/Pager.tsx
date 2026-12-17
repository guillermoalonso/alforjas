"use client";

import { useEffect, useRef, useState } from "react";
import { Icon } from "./Icons";

const GAP = 40;

/**
 * Texto largo en páginas, como un cuaderno: en pantallas grandes se pasa página en vez de hacer scroll.
 * Son columnas CSS del ancho exacto del hueco; en el móvil el texto sigue entero (ver globals.css).
 */
export default function Pager({ children, label }: { children: React.ReactNode; label: string }) {
  const box = useRef<HTMLDivElement>(null);
  const [pages, setPages] = useState(1);
  const [page, setPage] = useState(0);

  useEffect(() => {
    const el = box.current;
    if (!el) return;
    const measure = () => {
      if (!el.clientWidth) return; // pestaña oculta
      el.style.setProperty("--page", `${el.clientWidth}px`);
      const step = el.clientWidth + GAP;
      setPages(Math.max(1, Math.round((el.scrollWidth + GAP) / step)));
      setPage(Math.round(el.scrollLeft / step));
    };
    const ro = new ResizeObserver(measure);
    ro.observe(el);
    measure();
    document.fonts?.ready.then(measure);
    return () => ro.disconnect();
  }, [children]);

  const go = (n: number) => {
    const el = box.current;
    const still = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
    el?.scrollTo({ left: n * (el.clientWidth + GAP), behavior: still ? "auto" : "smooth" });
  };

  return (
    <div className="pager">
      <div
        className="pager-text diary-text"
        ref={box}
        style={{ columnGap: GAP }}
        onScroll={(e) => setPage(Math.round(e.currentTarget.scrollLeft / (e.currentTarget.clientWidth + GAP)))}
      >
        {children}
      </div>
      {pages > 1 && (
        <nav className="pager-nav" aria-label={`Páginas de ${label}`}>
          <button className="icon-btn" onClick={() => go(page - 1)} disabled={page === 0} aria-label="Página anterior">
            <Icon name="left" size={20} />
          </button>
          <span aria-live="polite">
            {page + 1} de {pages}
          </span>
          <button className="icon-btn pager-next" onClick={() => go(page + 1)} disabled={page >= pages - 1} aria-label="Página siguiente">
            <Icon name="left" size={20} />
          </button>
        </nav>
      )}
    </div>
  );
}
