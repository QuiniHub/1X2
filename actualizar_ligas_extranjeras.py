"""Clasificacion y forma de los equipos de ligas extranjeras (22/12/2026).

Por que existe: la J32 es entera de futbol britanico y la ficha de cada partido no decia
ni en que puesto va cada equipo ni que ha hecho en sus ultimos partidos. El repo solo
tenia clasificacion de Primera y Segunda; el motor marcaba esos partidos como
"calidad media_baja" con un historial de siete partidos.

Que guarda:
- data/memoria_ia/ligas_extranjeras/<temporada>.json: clasificacion y TODOS los
  resultados de liga de la temporada de cada liga que tenga equipos en la jornada.
- data/memoria_ia/forma_equipos.json: por partido de la jornada, la ficha de cada
  equipo (puesto, puntos, ultimos cinco, ultimos cinco en casa del local y fuera del
  visitante). La lee la portada.

Fuente: marcador publico de ESPN (gratis, sin clave; el mismo de actualizar_europa.py).
Solo admite un dia por consulta: el fichero recuerda los dias ya consultados y cada
ejecucion pide los nuevos y repite los tres ultimos.

Que no es: solo partidos de LIGA (no hay copas), y SOLO INFORMA. No pesa en ninguna
probabilidad ni mueve ningun signo. Si la jornada no tiene ligas extranjeras no pide nada.
"""
import json
import sys
import time
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

import actualizar_europa as ae
from ficha_europea import clave_europea, no_es_primer_equipo

ROOT = Path(__file__).resolve().parent
DIRECTORIO = ROOT / "data" / "memoria_ia" / "ligas_extranjeras"
PREDICCION = ROOT / "data" / "predicciones" / "ultima_prediccion.json"
JORNADAS = ROOT / "data" / "jornadas"
SALIDA = ROOT / "data" / "memoria_ia" / "forma_equipos.json"
LIGAS = {
    "eng.1": "Premier League", "eng.2": "Championship", "sco.1": "Premiership de Escocia",
    "ita.1": "Serie A", "ger.1": "Bundesliga", "fra.1": "Ligue 1", "por.1": "Liga de Portugal",
    "ned.1": "Eredivisie",
}
COMPETICION_EXTRANJERA = "liga_extranjera"
REPETIR_ULTIMOS_DIAS = 3
ULTIMOS = 5
FUENTE = "marcador publico de ESPN (site.api.espn.com), sin clave"


def clasificacion_de(datos):
    """[{equipo, pos, pts, pj, g, e, p, gf, gc}] ordenada por puesto."""
    salida = []
    for grupo in (datos or {}).get("children") or []:
        for e in ((grupo.get("standings") or {}).get("entries")) or []:
            st = {s.get("name"): s.get("value") for s in e.get("stats") or []}
            try:
                salida.append({
                    "equipo": (e.get("team") or {}).get("displayName", ""),
                    "pos": int(st["rank"]), "pts": int(st["points"]), "pj": int(st["gamesPlayed"]),
                    "g": int(st["wins"]), "e": int(st["ties"]), "p": int(st["losses"]),
                    "gf": int(st["pointsFor"]), "gc": int(st["pointsAgainst"]),
                })
            except (KeyError, TypeError, ValueError):
                continue
    return sorted(salida, key=lambda x: x["pos"])


def buscar_equipo(nombre, datos):
    """(codigo de liga, nombre en la fuente) o (None, None). Primero por nombre igual; si no,
    por nombre contenido ('Newcastle' en 'Newcastle United'), y solo si hay UN candidato:
    'Dundee' es el Dundee y no el Dundee United porque el nombre igual manda."""
    if no_es_primer_equipo(nombre):
        return None, None
    k = clave_europea(nombre)
    if not k:
        return None, None
    todos = [(codigo, f["equipo"]) for codigo, c in ((datos or {}).get("competiciones") or {}).items()
             if codigo in LIGAS for f in c.get("clasificacion") or []]
    iguales = [x for x in todos if clave_europea(x[1]) == k]
    if len(iguales) == 1:
        return iguales[0]
    if iguales:
        return None, None
    palabras = set(k.split())
    contenidos = [x for x in todos if palabras <= set(clave_europea(x[1]).split())]
    return contenidos[0] if len(contenidos) == 1 else (None, None)


def dias_pendientes(consultados, hoy, inicio):
    """Dias entre 'inicio' y 'hoy' sin consultar, mas los ultimos (un partido pudo
    consultarse antes de acabar). En una liga se juega cualquier dia de la semana."""
    hechos, salida, d = set(consultados or []), [], inicio
    while d <= hoy:
        if (hoy - d).days < REPETIR_ULTIMOS_DIAS or d.isoformat() not in hechos:
            salida.append(d)
        d += timedelta(days=1)
    return salida


def actualizar(equipos, hoy=None, directorio=None, pedir=ae._pedir, pausa=ae.PAUSA_S):
    """Refresca la clasificacion de todas las ligas y los resultados de las que tienen
    algun equipo de 'equipos'. Devuelve (datos, resumen)."""
    hoy = hoy or datetime.now(timezone.utc).date()
    temporada = ae.temporada_de(hoy)
    inicio = date(int(temporada[:4]), 7, 25)
    datos = ae.cargar(temporada, directorio or DIRECTORIO)  # sin esto leeria el fichero de las copas europeas
    datos.update({"temporada": temporada, "fuente": FUENTE})
    comps = datos.setdefault("competiciones", {})
    for codigo, nombre in LIGAS.items():
        c = comps.setdefault(codigo, {"nombre": nombre, "dias_consultados": [], "partidos": []})
        try:
            tabla = clasificacion_de(pedir(f"{ae.BASE}/v2/sports/soccer/{codigo}/standings", {"season": temporada[:4]}))
            if tabla:
                c["clasificacion"] = tabla
                c["clasificacion_capturada_en"] = datetime.now(timezone.utc).isoformat(timespec="seconds")
        except Exception as e:
            print(f"  {nombre} clasificacion: {e}")
        time.sleep(pausa)
    con_equipo = {buscar_equipo(e, datos)[0] for e in equipos} - {None}
    resumen = {}
    for codigo in sorted(con_equipo):
        c, fallos = comps[codigo], 0
        for d in dias_pendientes(c.get("dias_consultados"), hoy, inicio):
            try:
                nuevos = ae.partidos_de_marcador(pedir(f"{ae.BASE}/site/v2/sports/soccer/{codigo}/scoreboard",
                                                       {"dates": d.strftime("%Y%m%d")}))
            except Exception as e:
                fallos += 1
                print(f"  {c['nombre']} {d}: {e}")
                if fallos >= 5:
                    break
                continue
            c["partidos"] = ae.fusionar(c.get("partidos") or [], [{k: v for k, v in p.items() if k != "fase"} for p in nuevos])
            if d.isoformat() not in c["dias_consultados"]:
                c["dias_consultados"].append(d.isoformat())
            time.sleep(pausa)
        c["dias_consultados"].sort()
        resumen[c["nombre"]] = (len(c["partidos"]), len(c.get("clasificacion") or []), fallos)
    datos["actualizado_en"] = datetime.now(timezone.utc).isoformat(timespec="seconds")
    destino = ae.ruta(temporada, directorio or DIRECTORIO)
    destino.parent.mkdir(parents=True, exist_ok=True)
    destino.write_text(json.dumps(datos, ensure_ascii=False, indent=1) + "\n", encoding="utf-8", newline="\n")
    return datos, resumen


def _fila(p, equipo):
    casa = p["local"] == equipo
    gf, gc = (p["gl"], p["gv"]) if casa else (p["gv"], p["gl"])
    return {"fecha": p["fecha"], "casa": casa, "rival": p["visitante"] if casa else p["local"],
            "gf": gf, "gc": gc, "r": "V" if gf > gc else ("E" if gf == gc else "D")}


def _balance(filas):
    return {"pj": len(filas), "g": sum(f["r"] == "V" for f in filas), "e": sum(f["r"] == "E" for f in filas),
            "p": sum(f["r"] == "D" for f in filas), "gf": sum(f["gf"] for f in filas), "gc": sum(f["gc"] for f in filas)}


def ficha_equipo(nombre, lado, datos, hasta=None):
    """Ficha de un equipo con lo jugado ANTES de 'hasta' (fecha ISO del primer partido de la
    jornada): despues de jugarse, la ficha no debe ensenar el propio partido como 'ultimo'."""
    codigo, en_fuente = buscar_equipo(nombre, datos)
    if not codigo:
        return {"equipo": nombre, "estado": "sin_fuente"}
    c = datos["competiciones"][codigo]
    tabla = c.get("clasificacion") or []
    puesto = next((f for f in tabla if f["equipo"] == en_fuente), {})
    jugados = sorted((p for p in c.get("partidos") or [] if en_fuente in (p["local"], p["visitante"])
                      and (not hasta or p["fecha"] < hasta)), key=lambda p: p["fecha"], reverse=True)
    filas = [_fila(p, en_fuente) for p in jugados]
    suyas = [f for f in filas if f["casa"] == (lado == "local")]
    return {
        "equipo": nombre, "estado": "ok", "nombre_fuente": en_fuente, "liga": c.get("nombre"), "codigo": codigo,
        "pos": puesto.get("pos"), "de": len(tabla), **{k: puesto.get(k) for k in ("pts", "pj", "g", "e", "p", "gf", "gc")},
        "clasificacion_capturada_en": c.get("clasificacion_capturada_en"),
        "partidos_en_fuente": len(filas),
        # La clasificacion puede ir por delante de 'hasta' una vez empezada la jornada.
        "cuadra_con_clasificacion": len(filas) == puesto.get("pj"),
        "ultimos": filas[:ULTIMOS],
        "en_su_campo": {"donde": "casa" if lado == "local" else "fuera", "balance": _balance(suyas), "ultimos": suyas[:ULTIMOS]},
    }


def construir_forma(prediccion, datos, hasta=None, ahora=None):
    ahora = ahora or datetime.now(timezone.utc)
    partidos = [p for p in prediccion.get("partidos") or [] if isinstance(p.get("num"), int) and 1 <= p["num"] <= 14]
    pleno = prediccion.get("pleno15") or prediccion.get("pleno_al_15")
    if isinstance(pleno, dict) and pleno.get("local"):
        partidos = partidos + [{**pleno, "num": 15}]
    filas = {str(p["num"]): {lado: ficha_equipo(p.get(lado), lado, datos, hasta) for lado in ("local", "visitante")}
             for p in partidos}
    return {
        "jornada": prediccion.get("jornada"),
        "generado_en": ahora.replace(microsecond=0).isoformat(),
        "hasta": hasta,
        "fuente": FUENTE,
        "nota": ("Puesto, puntos y ultimos partidos de LIGA de cada equipo de una liga extranjera, con lo jugado "
                 "antes de la jornada. No incluye copas. 'sin_fuente' significa que no se ha encontrado el equipo, "
                 "no que no haya jugado. SOLO INFORMA: no pesa en ninguna probabilidad."),
        "partidos": filas,
    }


def equipos_extranjeros(prediccion, jornada):
    """Equipos de los partidos marcados como liga extranjera en el fichero de la jornada."""
    import publicar_disponibilidad as disp
    partidos = [p for p in prediccion.get("partidos") or [] if isinstance(p.get("num"), int)]
    pleno = prediccion.get("pleno15") or prediccion.get("pleno_al_15")
    if isinstance(pleno, dict) and pleno.get("local"):
        partidos = [p for p in partidos if p["num"] <= 14] + [{**pleno, "num": 15}]
    comp = disp.competiciones_de(jornada, partidos)
    return [p[lado] for p in partidos if comp.get(p["num"]) == COMPETICION_EXTRANJERA
            for lado in ("local", "visitante") if p.get(lado)]


def primer_dia(jornada):
    fechas = sorted(str(p.get("fecha"))[:10] for p in (jornada or {}).get("partidos") or []
                    if str(p.get("fecha") or "")[:4].isdigit())
    return fechas[0] if fechas else None


def _json(ruta):
    try:
        return json.loads(Path(ruta).read_text(encoding="utf-8"))
    except Exception:
        return {}


def main():
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    prediccion = _json(PREDICCION)
    if not prediccion.get("partidos"):
        print("Ligas extranjeras: sin prediccion, no se hace nada.")
        return 0
    jornada = _json(JORNADAS / f"jornada_{prediccion.get('jornada')}.json")
    equipos = equipos_extranjeros(prediccion, jornada)
    if not equipos:
        print(f"Ligas extranjeras: la J{prediccion.get('jornada')} no tiene ninguna; no se pide nada.")
        return 0
    datos, resumen = actualizar(equipos)
    forma = construir_forma(prediccion, datos, primer_dia(jornada))
    SALIDA.write_text(json.dumps(forma, ensure_ascii=False, indent=1) + "\n", encoding="utf-8", newline="\n")
    fichas = [f[lado] for f in forma["partidos"].values() for lado in ("local", "visitante")]
    for nombre, (n, t, fallos) in resumen.items():
        print(f"{nombre}: {n} partidos, clasificacion de {t} equipos" + (f", {fallos} consultas fallidas" if fallos else ""))
    print(f"Forma J{forma['jornada']}: {sum(f['estado'] == 'ok' for f in fichas)} de {len(fichas)} equipos con ficha; "
          f"{sum(1 for f in fichas if f['estado'] == 'ok' and not f['cuadra_con_clasificacion'])} no cuadran con la clasificacion.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
