"""Capturas fechadas del mercado por jornada (auditoria externa del 09/12/2026).

Hasta ahora solo se guardaba la ULTIMA lectura de Losilla por jornada, sin
saber si era de antes o de despues del cierre, y con el "mercado" ya mezclado
(media de tecnicos, quinielista, LAE y real). Este modulo guarda, sin mezclar
y con su hora, cada lectura distinta:

    data/memoria_ia/capturas_mercado/<temporada>/jornada_<N>.json
    {"jornada": N, "temporada": "2026_2027",
     "capturas": [{"capturado_en": ISO-UTC,
                   "partidos": [{"num", "local", "visitante",
                                 "real": {1,X,2},        # cuotas (Betfair/casas, segun Losilla)
                                 "lae": {1,X,2},         # lo que juega la masa en LAE
                                 "quinielista": {1,X,2}, # lo que juegan los usuarios de Losilla
                                 "tecnicos": {1,X,2}}]}]}

Solo se anade una captura si algun porcentaje cambio respecto a la ultima.
Es un registro: no lo lee el motor. Sirve para medir contra cuotas puras al
mismo corte (captura_al_corte) y para ver el movimiento antes del cierre.
"""
import json
import math
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent
DIRECTORIO = ROOT / "data" / "memoria_ia" / "capturas_mercado"
FUENTES = ("real", "lae", "quinielista", "tecnicos")
SIGNOS = ("1", "X", "2")


def temporada_de(momento):
    """'2026_2027' para cualquier fecha entre el 1 de agosto de 2026 y el 31 de julio de 2027."""
    inicio = momento.year if momento.month >= 8 else momento.year - 1
    return f"{inicio}_{inicio + 1}"


def _parsear(iso):
    try:
        d = datetime.fromisoformat(str(iso).replace("Z", "+00:00"))
    except (TypeError, ValueError):
        return None
    return d if d.tzinfo else d.replace(tzinfo=timezone.utc)


def _terna(valor):
    if not isinstance(valor, dict):
        return None
    try:
        t = {s: float(valor[s]) for s in SIGNOS}
    except (KeyError, TypeError, ValueError):
        return None
    # porcentajes finitos, no negativos y que sumen ~100 (Losilla redondea a enteros)
    if not all(math.isfinite(v) and v >= 0 for v in t.values()) or not 90 <= sum(t.values()) <= 110:
        return None
    return t


def partidos_de_captura(probabilidades):
    """Extrae de un bloque 'probabilidades' de fuente_losilla las ternas sin mezclar."""
    salida = []
    bloque = probabilidades or {}
    for p in bloque.get("partidos_1x2") or bloque.get("partidos") or []:
        detalle = p.get("fuentes_detalle") or {}
        fila = {f: _terna(detalle.get(f)) for f in FUENTES}
        if not any(fila.values()):
            continue
        try:
            num = int(p.get("numero"))
        except (TypeError, ValueError):
            continue
        if not 1 <= num <= 14:
            continue
        salida.append({"num": num, "local": p.get("local"), "visitante": p.get("visitante"),
                       **{f: v for f, v in fila.items() if v}})
    return sorted(salida, key=lambda x: x["num"])


def ruta(temporada, jornada, directorio=None):
    return Path(directorio or DIRECTORIO) / temporada / f"jornada_{int(jornada)}.json"


def registrar_captura(probabilidades, ahora=None, directorio=None):
    """Anade la lectura actual si cambio. Devuelve 'nueva', 'sin_cambios' o 'sin_datos'."""
    partidos = partidos_de_captura(probabilidades)
    try:
        jornada = int((probabilidades or {}).get("jornada"))
    except (TypeError, ValueError):
        return "sin_datos"
    if not partidos:
        return "sin_datos"
    ahora = ahora or _parsear((probabilidades or {}).get("extraido_en")) or datetime.now(timezone.utc)
    if ahora.tzinfo is None:
        ahora = ahora.replace(tzinfo=timezone.utc)
    destino = ruta(temporada_de(ahora), jornada, directorio)
    datos = {"jornada": jornada, "temporada": temporada_de(ahora), "capturas": []}
    if destino.exists():
        try:
            previo = json.loads(destino.read_text(encoding="utf-8"))
            if isinstance(previo, dict) and isinstance(previo.get("capturas"), list):
                datos = previo
        except (OSError, ValueError):
            pass  # fichero ilegible: se empieza de nuevo antes que perder la captura
    if datos["capturas"] and datos["capturas"][-1].get("partidos") == partidos:
        return "sin_cambios"
    captura = {"capturado_en": ahora.astimezone(timezone.utc).isoformat(), "partidos": partidos}
    # De donde venia la lectura (23/12/2026): hora de cada columna segun Losilla, cuotas con
    # decimales y cabeceras de cache. No entra en la comparacion de arriba ni en ningun calculo.
    origen = (probabilidades or {}).get("origen")
    if isinstance(origen, dict) and any(origen.values()):
        captura["origen"] = origen
    datos["capturas"].append(captura)
    destino.parent.mkdir(parents=True, exist_ok=True)
    destino.write_text(json.dumps(datos, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    return "nueva"


def captura_al_corte(temporada, jornada, corte, directorio=None):
    """Ultima captura con hora ANTERIOR O IGUAL al corte (datetime o ISO). None si no hay."""
    corte = corte if isinstance(corte, datetime) else _parsear(corte)
    if corte is not None and corte.tzinfo is None:
        corte = corte.replace(tzinfo=timezone.utc)
    destino = ruta(temporada, jornada, directorio)
    if corte is None or not destino.exists():
        return None
    try:
        capturas = json.loads(destino.read_text(encoding="utf-8")).get("capturas") or []
    except (OSError, ValueError):
        return None
    elegibles = [c for c in capturas if (_parsear(c.get("capturado_en")) or corte.max.replace(tzinfo=timezone.utc)) <= corte]
    return max(elegibles, key=lambda c: _parsear(c["capturado_en"])) if elegibles else None


def ternas_al_corte(temporada, jornada, corte, fuente="real", directorio=None, validar=None):
    """Por partido, la ultima terna de UNA fuente anterior o igual al corte, con su hora.

    A diferencia de captura_al_corte, una lectura posterior que no traiga esa fuente
    no tapa la ultima valida. Devuelve {num: {"terna": {...}, "capturado_en": ISO}}.

    'validar(num, local, visitante)' (opcional): solo cuentan las ternas cuyo partido
    pasa esa comprobacion. Revision de Codex 10/12/2026: una lectura parcial posterior
    con otro rival en la casilla 1 pisaba la terna buena y cambiaba el boleto.
    """
    corte = corte if isinstance(corte, datetime) else _parsear(corte)
    destino = ruta(temporada, jornada, directorio)
    if corte is None or not destino.exists():
        return {}
    if corte.tzinfo is None:
        corte = corte.replace(tzinfo=timezone.utc)
    try:
        capturas = json.loads(destino.read_text(encoding="utf-8")).get("capturas") or []
    except (OSError, ValueError):
        return {}
    salida = {}
    for c in sorted(capturas, key=lambda c: str(c.get("capturado_en"))):
        hora = _parsear(c.get("capturado_en"))
        if hora is None or hora > corte:
            continue
        for p in c.get("partidos") or []:
            if p.get(fuente) and (validar is None or validar(p.get("num"), p.get("local"), p.get("visitante"))):
                salida[p["num"]] = {"terna": p[fuente], "capturado_en": c["capturado_en"],
                                    "local": p.get("local"), "visitante": p.get("visitante")}
    return salida


# ---------------------------------------------------------------------------
# Estabilidad de la columna de cuotas (revision de Codex, 23/12/2026)
#
# La columna 'real' de Losilla salta a veces a otra serie y vuelve: el 23/12 a las 10:49 y a
# las 11:28 UTC los nueve partidos ingleses quedaron casi iguales a la columna de tecnicos
# (Brentford 52 % en vez de 56 %) y las cuotas de otra casa daban la razon a la serie de
# siempre. Aqui solo se mide y se avisa: ninguna captura se descarta ni se corrige sola.
# ---------------------------------------------------------------------------
UMBRAL_DE_SALTO = 20  # puntos sumados en las 42 casillas; entre capturas normales seguidas son 2 a 8


def _capturas(temporada, jornada, directorio=None):
    try:
        return json.loads(ruta(temporada, jornada, directorio).read_text(encoding="utf-8")).get("capturas") or []
    except (OSError, ValueError):
        return []


def probabilidades_de(captura, fuente="real"):
    """{num: {signo: probabilidad}} de las 14 casillas, sin margen; None si falta alguna."""
    salida = {}
    for p in (captura or {}).get("partidos") or []:
        terna = _terna(p.get(fuente))
        if terna and sum(terna.values()) > 0:
            total = sum(terna.values())
            salida[p["num"]] = {s: terna[s] / total for s in SIGNOS}
    return salida if all(n in salida for n in range(1, 15)) else None


def salto(anterior, nueva, fuente="real"):
    """Puntos que se mueve una columna entre dos capturas (suma de diferencias); None si no se puede."""
    a, b = probabilidades_de(anterior, fuente), probabilidades_de(nueva, fuente)
    if not a or not b:
        return None
    return round(100 * sum(abs(a[n][s] - b[n][s]) for n in range(1, 15) for s in SIGNOS), 1)


def aciertos_del_boleto(signos, probs):
    """(P de 14, P de 13 o mas) de un boleto directo con unas probabilidades dadas."""
    cubre = [sum(probs[n][s] for s in SIGNOS if s in signos[n - 1]) for n in range(1, 15)]
    p14 = math.prod(cubre)
    p13 = sum((1 - cubre[i]) * math.prod(c for j, c in enumerate(cubre) if j != i) for i in range(14))
    return p14, p14 + p13


def valorar_boletos(capturas, boletos, fuente="real"):
    """Cada boleto con CADA captura: todos se comparan siempre con la misma lectura.

    'boletos' es {nombre: [14 signos]}. Devuelve una fila por captura completa con el 14 y
    el 13 o mas de cada boleto, sus puestos por el 14 y el salto respecto a la captura anterior.
    'puestos' es una lista de grupos: los boletos con el mismo 14 comparten puesto (Codex,
    23/12/2026: ordenarlos por nombre daba el primer puesto a uno solo de dos boletos iguales)."""
    filas, previa = [], None
    for c in capturas:
        probs = probabilidades_de(c, fuente)
        if not probs:
            continue
        valores = {}
        for nombre, signos in boletos.items():
            p14, p13 = aciertos_del_boleto(signos, probs)
            valores[nombre] = {"p14": p14, "p13_mas": p13}
        filas.append({"capturado_en": c.get("capturado_en"), "valores": valores,
                      "puestos": puestos_de({n: v["p14"] for n, v in valores.items()}),
                      "salto": salto(previa, c, fuente) if previa else None})
        previa = c
    return filas


def _empatan(a, b):
    return math.isclose(a, b, rel_tol=1e-12, abs_tol=0.0)


def puestos_de(valores):
    """[[nombres del primer puesto], [del segundo], ...]: los que empatan comparten puesto."""
    puestos = []
    for nombre in sorted(valores, key=lambda n: (-valores[n], n)):
        if puestos and _empatan(valores[puestos[-1][0]], valores[nombre]):
            puestos[-1].append(nombre)
        else:
            puestos.append([nombre])
    return puestos


def boletos_identicos(boletos):
    """Grupos de nombres que son el MISMO boleto (los mismos 14 signos), de dos o mas."""
    grupos = {}
    for nombre, signos in boletos.items():
        grupos.setdefault(tuple("".join(sorted(str(s).upper())) for s in signos), []).append(nombre)
    return sorted(sorted(g) for g in grupos.values() if len(g) > 1)


def estabilidad_del_orden(filas, boletos=None):
    """Cuantas veces queda cada boleto primero y cuantas gana cada uno a cada otro.

    El primer puesto se cuenta de dos maneras que no se mezclan: 'primero_en_solitario' (ningun
    otro boleto tiene ese 14) y 'primero_compartido' (empata con otro en cabeza). Con 'boletos'
    se dice ademas que nombres son el mismo boleto: entre ellos el empate no es un resultado."""
    nombres = sorted({n for f in filas for n in f["valores"]})
    cabeza = lambda f: f["puestos"][0] if f.get("puestos") else []
    solitario = {n: sum(1 for f in filas if cabeza(f) == [n]) for n in nombres}
    compartido = {n: sum(1 for f in filas if n in cabeza(f) and len(cabeza(f)) > 1) for n in nombres}
    pares = {}
    for i, a in enumerate(nombres):
        for b in nombres[i + 1:]:
            iguales = sum(1 for f in filas if _empatan(f["valores"][a]["p14"], f["valores"][b]["p14"]))
            gana_a = sum(1 for f in filas if f["valores"][a]["p14"] > f["valores"][b]["p14"] and not _empatan(f["valores"][a]["p14"], f["valores"][b]["p14"]))
            pares[f"{a} > {b}"] = {"veces": gana_a, "al_reves": len(filas) - gana_a - iguales, "iguales": iguales}
    return {"capturas": len(filas), "ordenes_distintos": len({tuple(tuple(g) for g in f["puestos"]) for f in filas}),
            "primero_en_solitario": solitario, "primero_compartido": compartido,
            "boletos_identicos": boletos_identicos(boletos) if boletos else [], "pares": pares}


def aviso_de_estabilidad(temporada, jornada, corte=None, directorio=None, ultimas=10):
    """Aviso si la ultima captura de cuotas salta respecto a la anterior o trae cuotas mas viejas.

    Devuelve None si no hay nada que decir. Es informacion para quien lee el 14: ni el
    revisor ni la portada cambian de captura por esto."""
    corte = corte if isinstance(corte, datetime) or corte is None else _parsear(corte)
    capturas = [c for c in sorted(_capturas(temporada, jornada, directorio), key=lambda c: str(c.get("capturado_en")))
                if probabilidades_de(c) and (corte is None or (_parsear(c.get("capturado_en")) or corte) <= corte)]
    if len(capturas) < 2:
        return None
    ultima, tramo = capturas[-1], capturas[-(ultimas + 1):]
    saltos = [salto(a, b) for a, b in zip(tramo, tramo[1:])]
    hora_cuotas = lambda c: _parsear(((c.get("origen") or {}).get("modificado") or {}).get("betfair"))
    anteriores = [h for h in (hora_cuotas(c) for c in capturas[:-1]) if h]
    retrocede = bool(hora_cuotas(ultima) and anteriores and hora_cuotas(ultima) < max(anteriores))
    grandes = sum(1 for s in saltos if s is not None and s >= UMBRAL_DE_SALTO)
    if not retrocede and not (saltos and saltos[-1] is not None and saltos[-1] >= UMBRAL_DE_SALTO) and grandes < 2:
        return None
    partes = []
    if retrocede:
        partes.append("las cuotas de la ultima captura son MAS ANTIGUAS que las de una captura anterior "
                      f"(Losilla las fecha a las {hora_cuotas(ultima).isoformat()[:16]} UTC)")
    if saltos and saltos[-1] is not None and saltos[-1] >= UMBRAL_DE_SALTO:
        partes.append(f"la ultima captura salta {saltos[-1]:.0f} puntos respecto a la anterior")
    if grandes:
        partes.append(f"{grandes} saltos de {UMBRAL_DE_SALTO} puntos o mas en las ultimas {len(saltos)} capturas")
    return {"capturado_en": ultima.get("capturado_en"), "salto": saltos[-1] if saltos else None,
            "saltos_recientes": grandes, "retrocede": retrocede,
            "texto": "Cuotas inestables: " + "; ".join(partes)
                     + ". Comparar los boletos con varias capturas (python capturas_mercado.py estabilidad) antes de fiarse de una diferencia pequena."}


def _boletos_guardados(temporada, jornada):
    """Las alternativas guardadas de la jornada (decisiones_boleto.py alternativa), por id y autor."""
    fichero = ROOT / "data" / "memoria_ia" / "alternativas_boleto" / temporada / f"jornada_{int(jornada)}.json"
    try:
        alternativas = json.loads(fichero.read_text(encoding="utf-8")).get("alternativas") or []
    except (OSError, ValueError):
        return {}
    return {f"{a.get('autor')}/{a.get('estrategia') or a.get('id')}": a["signos"]
            for a in alternativas if len(a.get("signos") or []) == 14}


def main(argv=None):
    import argparse
    ap = argparse.ArgumentParser(description="Estabilidad de las cuotas capturadas y del orden de los boletos guardados")
    sub = ap.add_subparsers(dest="orden", required=True)
    e = sub.add_parser("estabilidad", help="valora cada boleto guardado con cada una de las ultimas capturas")
    e.add_argument("--jornada", type=int, required=True)
    e.add_argument("--temporada", default=None)
    e.add_argument("--ultimas", type=int, default=14)
    e.add_argument("--boleto", action="append", default=[], help="nombre=14 signos separados por espacios (repetible)")
    args = ap.parse_args(argv)
    temporada = args.temporada or temporada_de(datetime.now(timezone.utc))
    boletos = _boletos_guardados(temporada, args.jornada)
    for b in args.boleto:
        nombre, _, signos = b.partition("=")
        boletos[nombre.strip()] = signos.upper().split()
    if not boletos:
        print("Sin boletos que valorar.")
        return 1
    filas = valorar_boletos(sorted(_capturas(temporada, args.jornada), key=lambda c: str(c.get("capturado_en"))), boletos)[-args.ultimas:]
    nombres = sorted(boletos)
    print(f"J{args.jornada} {temporada}: 14 aciertos (%) de cada boleto con cada captura; el salto es respecto a la captura anterior")
    for i, n in enumerate(nombres, 1):
        print(f"  [{i}] {n}: {' '.join(boletos[n])}")
    for f in filas:
        marca = " SALTO" if f["salto"] is not None and f["salto"] >= UMBRAL_DE_SALTO else ""
        print(f"  {str(f['capturado_en'])[:16]} | " + " ".join(f"{100 * f['valores'][n]['p14']:.4f}" for n in nombres)
              + " | orden " + ">".join("=".join(str(nombres.index(n) + 1) for n in grupo) for grupo in f["puestos"])
              + (f" | salto {f['salto']:.0f}{marca}" if f["salto"] is not None else ""))
    est = estabilidad_del_orden(filas, boletos)
    print(f"  Ordenes distintos en {est['capturas']} capturas: {est['ordenes_distintos']}.")
    for grupo in est["boletos_identicos"]:
        print(f"  Son el mismo boleto (su empate no es un resultado): {' = '.join(grupo)}")
    for n in nombres:
        print(f"    {n}: primero en solitario {est['primero_en_solitario'][n]}, primero compartido {est['primero_compartido'][n]}")
    for par, v in est["pares"].items():
        print(f"    {par}: {v['veces']} de {est['capturas']} (al reves {v['al_reves']}, iguales {v['iguales']})")
    aviso = aviso_de_estabilidad(temporada, args.jornada)
    if aviso:
        print("  " + aviso["texto"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
