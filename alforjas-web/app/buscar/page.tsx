"use client";

import Link from "next/link";
import { useRouter, useSearchParams } from "next/navigation";
import { Suspense, useEffect, useState } from "react";
import { Icon, KINDS } from "@/components/Icons";
import { Protected, TopBar } from "@/components/Shell";
import { api } from "@/lib/api";
import type { SearchHit } from "@/lib/types";

const EXAMPLES = ["dónde dormimos", "se rompió la bici", "comimos bien", "lluvia"];

export default function SearchPage() {
  return (
    <Protected>
      {/* useSearchParams necesita Suspense para que Next pueda precompilar la página */}
      <Suspense>
        <Search />
      </Suspense>
    </Protected>
  );
}

function Search() {
  const router = useRouter();
  const query = useSearchParams().get("q")?.trim() ?? "";
  const [text, setText] = useState(query);
  const [result, setResult] = useState<{ query: string; hits: SearchHit[]; error?: string } | null>(null);

  useEffect(() => {
    setText(query);
    if (!query) return;
    let stale = false; // si llega tarde la respuesta de una búsqueda anterior, se ignora
    setResult(null);
    api<SearchHit[]>(`/api/search?q=${encodeURIComponent(query)}&limit=20`)
      .then((hits) => !stale && setResult({ query, hits }))
      .catch((e) => !stale && setResult({ query, hits: [], error: e.message }));
    return () => {
      stale = true;
    };
  }, [query]);

  const run = (q: string) => router.replace(q.trim() ? `/buscar?q=${encodeURIComponent(q.trim())}` : "/buscar");
  const done = query && result?.query === query ? result : null;

  return (
    <div className="solo">
      <TopBar />
      <Link href="/" className="back">
        <Icon name="left" size={16} /> Todos los viajes
      </Link>
      <h1 className="page-title">Buscar</h1>

      <form
        className="search-form"
        role="search"
        onSubmit={(e) => {
          e.preventDefault();
          run(text);
        }}
      >
        <input
          type="search"
          value={text}
          onChange={(e) => setText(e.target.value)}
          maxLength={200}
          placeholder="Un sitio, un momento, una avería…"
          aria-label="Qué buscas"
          autoFocus
        />
        <button className="btn">
          <Icon name="search" size={18} /> Buscar
        </button>
      </form>

      {!query && (
        <>
          <p className="muted">Busca en tus diarios y paradas con tus propias palabras. Por ejemplo:</p>
          <div className="search-examples">
            {EXAMPLES.map((q) => (
              <button key={q} type="button" className="link" onClick={() => run(q)}>
                {q}
              </button>
            ))}
          </div>
        </>
      )}

      <div aria-live="polite">
        {query && !done && <p className="muted">Buscando…</p>}
        {done?.error && <p className="error">{done.error}</p>}
        {done && !done.error && done.hits.length === 0 && (
          <p className="muted">No he encontrado nada para «{query}». Prueba con otras palabras o con el nombre del sitio.</p>
        )}
        {done && done.hits.length > 0 && (
          <ul className="search-hits">
            {done.hits.map((h) => (
              <Hit key={`${h.trip_id}-${h.poi_id}`} hit={h} />
            ))}
          </ul>
        )}
      </div>
    </div>
  );
}

function Hit({ hit }: { hit: SearchHit }) {
  const kind = hit.kind ? KINDS[hit.kind] : null;
  const href = `/viajes/${hit.trip_id}${hit.poi_id ? `#parada-${hit.poi_id}` : ""}`;
  return (
    <li>
      <Link href={href} className="stop search-hit">
        <span className="stop-badge" style={{ background: kind?.color ?? "var(--ridge)" }}>
          <Icon name={kind?.icon ?? "bike"} size={18} />
        </span>
        <span className="stop-body">
          <strong>{hit.title}</strong>
          <span className="stop-meta">{kind ? `${kind.label} · ${hit.trip_title}` : "Viaje y diario"}</span>
          {hit.snippet && <span className="search-snippet">{hit.snippet}</span>}
        </span>
      </Link>
    </li>
  );
}
