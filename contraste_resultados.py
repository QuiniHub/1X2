"""Segunda comprobacion de los resultados de liga con una fuente independiente (22/12/2026).

Codex, 22/12/2026: las rachas de la ficha salen de una sola fuente (ESPN, o el calendario del
repo en Primera y Segunda). Si esa fuente trae un marcador mal, la racha esta mal y nadie lo ve.
Aqui se comparan, partido a partido, con los CSV publicos de football-data.co.uk (gratis, sin
clave; un fichero por liga y temporada).

Como se casan los equipos: las dos fuentes los llaman distinto ("Man United", "Nott'm Forest"),
asi que no se casan por nombre sino por lo que han jugado: el equipo de la otra fuente cuyos
partidos (dia, campo y marcador) coinciden con los suyos. Si un marcador difiere, el equipo
sigue casando por el resto de sus partidos y esa diferencia es justo lo que se ensena.

La segunda fuente se actualiza un par de veces por semana: lo jugado despues de su ultimo
partido publicado no cuenta como diferencia, se dice que aun no esta publicado.

SOLO INFORMA. No corrige ningun dato ni toca ninguna probabilidad.
"""
import csv
import io
from datetime import date, datetime

import requests

import actualizar_europa as ae

FUENTE = "football-data.co.uk"
URL = "https://www.football-data.co.uk/mmz4281/{temporada}/{fichero}.csv"
FICHEROS = {"eng.1": "E0", "eng.2": "E1", "sco.1": "SC0", "ita.1": "I1", "ger.1": "D1", "fra.1": "F1",
            "por.1": "P1", "ned.1": "N1", "esp.1": "SP1", "esp.2": "SP2"}
MINIMO_COMUN = 3      # menos partidos en comun no bastan para decir que es el mismo equipo
PARTE_COMUN = 0.6
MAX_DIFERENCIAS = 5


def _fecha(texto):
    for formato in ("%d/%m/%Y", "%d/%m/%y"):
        try:
            return datetime.strptime(str(texto).strip(), formato).date().isoformat()
        except ValueError:
            pass
    return None


def leer_csv(texto):
    """CSV de football-data -> [{fecha, local, visitante, gl, gv}], solo las filas completas."""
    salida = []
    for fila in csv.DictReader(io.StringIO(str(texto or "").lstrip("\ufeff"))):
        try:
            p = {"fecha": _fecha(fila.get("Date")), "local": (fila.get("HomeTeam") or "").strip(),
                 "visitante": (fila.get("AwayTeam") or "").strip(), "gl": int(fila.get("FTHG")), "gv": int(fila.get("FTAG"))}
        except (TypeError, ValueError):
            continue
        if p["fecha"] and p["local"] and p["visitante"]:
            salida.append(p)
    return salida


def pedir_csv(codigo, temporada):
    r = requests.get(URL.format(temporada=temporada[2:4] + temporada[7:9], fichero=FICHEROS[codigo]),
                     headers=ae.CABECERAS, timeout=30)
    r.raise_for_status()
    return r.content.decode("utf-8-sig", errors="replace")


def _suyos(partidos, equipo):
    """Partidos de un equipo vistos desde el: [{fecha, casa, rival, gf, gc}]."""
    return [{"fecha": p["fecha"], "casa": p["local"] == equipo, "rival": p["visitante"] if p["local"] == equipo else p["local"],
             "gf": p["gl"] if p["local"] == equipo else p["gv"], "gc": p["gv"] if p["local"] == equipo else p["gl"]}
            for p in partidos if equipo in (p["local"], p["visitante"])]


def _cerca(a, b):
    return abs((date.fromisoformat(a) - date.fromisoformat(b)).days) <= 1   # una fuente va en hora local y la otra en UTC


def _comunes(mios, otros):
    return sum(any(m["casa"] == o["casa"] and (m["gf"], m["gc"]) == (o["gf"], o["gc"]) and _cerca(m["fecha"], o["fecha"])
                   for o in otros) for m in mios)


def emparejar(nuestros, suyos):
    """{equipo nuestro: equipo de la otra fuente}, por los partidos que comparten. Solo entra
    la pareja en la que cada uno es el mejor candidato del otro y comparten lo bastante."""
    de_ellos = {e: _suyos(suyos, e) for e in {p[l] for p in suyos for l in ("local", "visitante")}}
    puntos = []
    for e in {p[l] for p in nuestros for l in ("local", "visitante")}:
        mios = _suyos(nuestros, e)
        for otro, lista in de_ellos.items():
            n = _comunes(mios, lista)
            if n >= max(MINIMO_COMUN, PARTE_COMUN * min(len(mios), len(lista))):
                puntos.append((n, e, otro))
    parejas, usados = {}, set()
    for n, e, otro in sorted(puntos, key=lambda x: (-x[0], x[1], x[2])):
        if e not in parejas and otro not in usados:
            parejas[e] = otro
            usados.add(otro)
    return parejas


def contraste_equipo(equipo, parejas, nuestros, suyos, hasta=None):
    """Compara los partidos de liga de 'equipo' anteriores a 'hasta' con los de la otra fuente."""
    otro = parejas.get(equipo)
    if not otro:
        return {"fuente": FUENTE, "estado": "sin_datos", "motivo": "no se ha encontrado este equipo en la segunda fuente"}
    tope = max(p["fecha"] for p in suyos)
    antes = lambda f: (not hasta or f < hasta)
    mios = [m for m in _suyos(nuestros, equipo) if antes(m["fecha"])]
    ellos = [o for o in _suyos(suyos, otro) if antes(o["fecha"])]
    diferencias, fechas, vistos, sueltos, iguales, sin_publicar = [], [], [], [], 0, 0
    for m in sorted(mios, key=lambda x: x["fecha"], reverse=True):
        o = next((o for o in ellos if o not in vistos and o["casa"] == m["casa"] and _cerca(m["fecha"], o["fecha"])), None)
        if not o:
            sueltos.append(m)
            continue
        vistos.append(o)
        if parejas.get(m["rival"]) not in (None, o["rival"]):
            diferencias.append(f"{m['fecha']}: rival distinto ({m['rival']} frente a {o['rival']})")
        elif (m["gf"], m["gc"]) != (o["gf"], o["gc"]):
            diferencias.append(f"{m['fecha']} contra {m['rival']}: {m['gf']}-{m['gc']} aqui, {o['gf']}-{o['gc']} en la segunda fuente")
        else:
            iguales += 1
    for m in sueltos:
        # El mismo partido con otro dia: un aplazado o un suspendido que cada fuente fecha a su manera.
        o = next((o for o in ellos if o not in vistos and o["casa"] == m["casa"] and (o["gf"], o["gc"]) == (m["gf"], m["gc"])
                  and parejas.get(m["rival"]) == o["rival"]), None)
        if o:
            vistos.append(o)
            fechas.append(f"contra {m['rival']} ({m['gf']}-{m['gc']}): {m['fecha']} aqui, {o['fecha']} en la segunda fuente")
        elif m["fecha"] > tope:
            sin_publicar += 1        # la segunda fuente aun no ha llegado a ese dia
        else:
            diferencias.append(f"{m['fecha']}: {m['gf']}-{m['gc']} contra {m['rival']} no aparece en la segunda fuente")
    for o in ellos:
        if o not in vistos:
            diferencias.append(f"{o['fecha']}: {o['gf']}-{o['gc']} contra {o['rival']} esta en la segunda fuente y no aqui")
    estado = "difiere" if diferencias else ("fecha_distinta" if fechas else ("coincide" if iguales else "sin_datos"))
    return {"fuente": FUENTE, "estado": estado,
            "nombre_en_fuente": otro, "comparados": len(mios) - sin_publicar, "coinciden": iguales, "sin_publicar": sin_publicar,
            "publicado_hasta": tope, "diferencias": (sorted(diferencias, reverse=True) + fechas)[:MAX_DIFERENCIAS]}


def enriquecer(forma, datos, pedir=pedir_csv, hoy=None):
    """Pone en cada ficha de 'forma' su 'contraste'. Devuelve una linea de resumen."""
    temporada = (datos or {}).get("temporada") or ae.temporada_de(hoy or date.today())
    fichas = [(f.get("fecha"), f[lado]) for f in (forma.get("partidos") or {}).values() for lado in ("local", "visitante")
              if (f.get(lado) or {}).get("estado") == "ok"]
    ligas, cuenta = {}, {"coincide": 0, "fecha_distinta": 0, "difiere": 0, "sin_datos": 0}
    for hasta, ficha in fichas:
        codigo = ficha.get("codigo")
        if codigo not in ligas:
            nuestros = ((datos.get("competiciones") or {}).get(codigo) or {}).get("partidos") or []
            try:
                suyos = leer_csv(pedir(codigo, temporada)) if codigo in FICHEROS else []
            except Exception as e:
                print(f"  segunda fuente {codigo}: {e}")
                suyos = []
            ligas[codigo] = (nuestros, suyos, emparejar(nuestros, suyos) if suyos else {})
        nuestros, suyos, parejas = ligas[codigo]
        if not suyos:
            ficha["contraste"] = {"fuente": FUENTE, "estado": "sin_datos", "motivo": "la segunda fuente no tiene esta liga o no responde"}
        else:
            ficha["contraste"] = contraste_equipo(ficha["nombre_fuente"], parejas, nuestros, suyos, hasta)
        cuenta[ficha["contraste"]["estado"]] += 1
    forma.setdefault("fuentes", {})["contraste"] = f"{FUENTE} (CSV publicos por liga y temporada)"
    return (f"Contraste con {FUENTE}: {cuenta['coincide']} equipos coinciden, {cuenta['fecha_distinta']} con una fecha distinta, "
            f"{cuenta['difiere']} difieren, {cuenta['sin_datos']} sin datos.")
