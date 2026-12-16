"""¿Encuentra el modelo lo que se le pide? `make eval` (necesita `make model`).

No es un test: da una nota para comparar modelos o umbrales antes de cambiarlos.
"""

from alforjas.embeddings import OnnxEmbedder
from alforjas.services.search import _MIN_SIMILARITY

DOCS = {
    "puerto": "Subida durísima al puerto, con rampas del 12 % y mucho calor; casi me quedo sin agua.",
    "albergue": "Dormimos en un albergue municipal junto al río, muy limpio y barato.",
    "cambio": "Se me rompió el cambio trasero y en el taller del pueblo me lo arreglaron en una hora.",
    "cocido": "Cenamos un cocido espectacular en un bar de carretera.",
    "lluvia": "Día de lluvia y viento de cara por la meseta, interminable.",
    "fuente": "Fuente de agua potable a la entrada del pueblo, al lado de la iglesia.",
    "camping": "Camping La Pineda: plantamos la tienda bajo los pinos, duchas calientes.",
    "tren": "Volvimos en tren desde Burgos; las bicis van en el último vagón sin reserva.",
    "pinchazo": "Dos pinchazos seguidos por culpa de las zarzas del camino.",
    "vistas": "Desde el collado se veía todo el valle y los picos nevados. Merecía la pena.",
    "caida": "Me caí en la bajada de grava y me raspé la rodilla y el codo.",
    "castillo": "Visitamos el castillo y el casco antiguo medieval antes de salir.",
    "piscina": "Acabamos la tarde bañándonos en una poza del río, agua helada.",
    "niebla": "Amanecer con niebla cerrada y apenas cuatro grados; guantes puestos hasta mediodía.",
    "perros": "Unos mastines nos persiguieron junto a la majada de las ovejas.",
    "pan": "Panadería Ramos: empanada y bollos recién hechos para el almuerzo.",
}
QUERIES = [
    ("avería mecánica de la bici", {"cambio", "pinchazo"}),
    ("dónde pasar la noche", {"albergue", "camping"}),
    ("sitios para comer bien", {"cocido", "pan"}),
    ("rellenar el bidón", {"fuente"}),
    ("mal tiempo", {"lluvia", "niebla"}),
    ("cuesta empinada", {"puerto"}),
    ("accidente y heridas", {"caida"}),
    ("hizo mucho frío", {"niebla"}),
    ("transporte de vuelta a casa", {"tren"}),
    ("paisajes bonitos", {"vistas"}),
    ("monumentos que ver", {"castillo"}),
    ("darse un chapuzón", {"piscina"}),
    ("animales peligrosos", {"perros"}),
    ("problemas con las ruedas", {"pinchazo"}),
]
NOISE = ["declaración de la renta", "criptomonedas", "contraseña del wifi", "elecciones municipales"]


def main() -> None:
    embedder = OnnxEmbedder("models")
    keys = list(DOCS)
    docs = embedder.embed([DOCS[k] for k in keys])

    def ranking(query: str) -> list[tuple[float, str]]:
        v = embedder.embed([query])[0]
        scores = [sum(a * b for a, b in zip(v, d, strict=True)) for d in docs]
        return sorted(
            ((s, k) for s, k in zip(scores, keys, strict=True) if s >= _MIN_SIMILARITY), reverse=True
        )

    first = top3 = 0
    for query, good in QUERIES:
        found = [k for _, k in ranking(query)[:3]]
        first += bool(found) and found[0] in good
        top3 += bool(good & set(found))
        if not good & set(found):
            print(f"  falla: {query!r} -> {found}")
    silent = sum(not ranking(q) for q in NOISE)
    print(f"Acierto a la primera: {first}/{len(QUERIES)} · entre los 3 primeros: {top3}/{len(QUERIES)}")
    print(f"Consultas sin respuesta que no devuelven nada: {silent}/{len(NOISE)} (umbral {_MIN_SIMILARITY})")


if __name__ == "__main__":
    main()
