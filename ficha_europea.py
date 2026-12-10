"""Ficha europea por equipo (10/12/2026, tras la J28).

Como llega cada equipo en su competicion europea: puesto y puntos ANTES del corte
(calculados con los resultados anteriores a esa fecha) y balance total, en casa y fuera.
Datos: resultados completos de la fase liga de Champions, Europa League y Conference
(data/memoria_ia/europa, ver actualizar_europa.py).

Reglas de identidad (auditoria de Codex del 10/12/2026, que reprodujo 11 cruces falsos:
Espanyol de Barcelona -> Barcelona, Sporting -> Sporting CP, Real Sociedad B -> Real
Sociedad y ocho equipos femeninos "W" -> su homonimo masculino):
- El nombre casa solo por clave IGUAL tras quitar adornos y aplicar los alias de abajo.
  Nada de "palabras contenidas".
- Los equipos femeninos y los filiales no se buscan.
- Solo hay ficha si los DOS equipos del partido estan en la MISMA competicion europea.
  Asi un partido de Liga de una jornada mixta no recibe el balance europeo de nadie.
Si un nombre nuevo no casa, no hay ficha: se anade su alias aqui.
"""
import json
import re
import unicodedata
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parent
EUROPA = ROOT / "data" / "memoria_ia" / "europa"
# Nombres en castellano o abreviados de La Quiniela -> como los escribe la fuente europea.
_PALABRAS = {"oporto": "porto", "brujas": "brugge", "napoles": "napoli", "praga": "prague", "atenas": "athens",
             "marsella": "marseille", "copenhague": "kobenhavn", "munchen": "munich", "ferencvarosi": "ferencvaros"}
_FRASES = {"inter milan": "internazionale", "inter": "internazionale", "sporting lisboa": "sporting cp",
           "sporting portugal": "sporting cp", "b munich": "bayern munich", "bayern": "bayern munich",
           "b dortmund": "borussia dortmund", "psg": "paris saint germain", "csu craiova": "universitatea craiova",
           "estrella roja": "red star belgrade", "ol marseille": "marseille", "olympique marseille": "marseille",
           "psv": "psv eindhoven", "feyenoord": "feyenoord rotterdam", "brighton": "brighton hove albion",
           "uniao torreense": "torreense", "olympique lyon": "lyon", "ol lyon": "lyon"}
_SOBRAN = {"fc", "cf", "fa", "sk", "fk", "sc", "club", "de", "1907", "afc", "as", "vfb", "rb", "rc", "ud", "cd", "sd",
           "ac", "balompie", "futbol", "d"}
_NO_PRIMER_EQUIPO = re.compile(r"\(f\)|\bw$|\bfem(enino|enina)?\b|\bb$|\bii$|\bu\d\d\b|\bjuvenil\b", re.I)


def no_es_primer_equipo(nombre):
    """True para femeninos ('(F)', sufijo 'W', 'Femenino') y filiales ('B', 'II', 'U19')."""
    return bool(_NO_PRIMER_EQUIPO.search(str(nombre or "").strip()))


def clave_europea(nombre):
    t = str(nombre or "").lower().replace("ø", "o").replace("æ", "ae")
    t = unicodedata.normalize("NFKD", t).encode("ascii", "ignore").decode()
    t = t.replace("man.", "manchester ")
    palabras = [_PALABRAS.get(x, x) for x in re.sub(r"[^a-z0-9 ]", " ", t).split()]
    frase = " ".join(x for x in palabras if x not in _SOBRAN)
    return _FRASES.get(frase, frase)


def _json(ruta):
    try:
        return json.loads(Path(ruta).read_text(encoding="utf-8"))
    except Exception:
        return None


def cargar_europa(directorio=None):
    """El fichero de europa de la temporada mas reciente, o {}."""
    ficheros = sorted(Path(directorio or EUROPA).glob("*.json"))
    return (_json(ficheros[-1]) or {}) if ficheros else {}


def equipo_en_europa(nombre, europa):
    """(codigo de competicion, nombre en la fuente) o (None, None). Solo por clave igual
    y solo si hay UN candidato entre las tres competiciones."""
    if no_es_primer_equipo(nombre):
        return None, None
    k = clave_europea(nombre)
    if not k:
        return None, None
    iguales = []
    for codigo, c in ((europa or {}).get("competiciones") or {}).items():
        equipos = {p[lado] for p in c.get("partidos") or [] for lado in ("local", "visitante")}
        iguales.extend((codigo, e) for e in equipos if clave_europea(e) == k)
    return iguales[0] if len(iguales) == 1 else (None, None)


def nombres_de_calendario(jornada, directorio=None):
    """{num: (local, visitante)} tal como los escribe data/jornadas/jornada_N.json. La
    prediccion a veces trae otro nombre ('Olympique' por 'Marseille', J28 P12)."""
    datos = _json(Path(directorio or ROOT / "data" / "jornadas") / f"jornada_{jornada}.json") or {}
    return {p["num"]: (p.get("local"), p.get("visitante")) for p in datos.get("partidos") or []
            if isinstance(p.get("num"), int)}


def ficha_con_alternativa(parejas, hasta, fijo, europa):
    """ficha() con la primera pareja (local, visitante) que la fuente reconozca."""
    for local, visitante in parejas:
        if local and visitante:
            texto, senales = ficha(local, visitante, hasta, fijo, europa)
            if texto:
                return texto, senales
    return None, []


def balance(equipo, hasta, partidos):
    """V-E-D del equipo (nombre de la fuente) antes de 'hasta': total, en casa y fuera."""
    b = {"total": [0, 0, 0], "casa": [0, 0, 0], "fuera": [0, 0, 0]}
    for p in partidos:
        if p.get("fase") != "league-phase" or str(p["fecha"]) >= hasta.isoformat():
            continue
        if p["local"] == equipo:
            lado, gf, gc = "casa", p["gl"], p["gv"]
        elif p["visitante"] == equipo:
            lado, gf, gc = "fuera", p["gv"], p["gl"]
        else:
            continue
        i = 0 if gf > gc else 1 if gf == gc else 2
        b["total"][i] += 1
        b[lado][i] += 1
    return b


def tabla_antes_de(partidos, hasta):
    """Clasificacion de la fase liga con los partidos anteriores a 'hasta' (por DIA: los
    del mismo dia del corte no cuentan): {equipo: (puesto, puntos, jugados)}.
    Desempates: diferencia de goles y goles a favor."""
    t = {}
    for p in partidos:
        if p.get("fase") != "league-phase":
            continue
        for e in (p["local"], p["visitante"]):
            t.setdefault(e, [0, 0, 0, 0])
        if str(p["fecha"]) >= hasta.isoformat():
            continue
        gl, gv = p["gl"], p["gv"]
        for e, gf, gc in ((p["local"], gl, gv), (p["visitante"], gv, gl)):
            t[e][0] += 3 if gf > gc else 1 if gf == gc else 0
            t[e][1] += gf - gc
            t[e][2] += gf
            t[e][3] += 1
    orden = sorted(t, key=lambda e: (-t[e][0], -t[e][1], -t[e][2], e))
    return {e: (i + 1, t[e][0], t[e][3]) for i, e in enumerate(orden)}


def _ved(t):
    return f"{t[0]}V {t[1]}E {t[2]}D"


def ficha(local, visitante, hasta, fijo, europa):
    """(texto, senales) de un partido, o (None, []) si los dos equipos no estan en la misma
    competicion europea o ninguno ha jugado aun. 'hasta' es un date: cuenta lo anterior.
    Las senales usan umbrales sencillos SIN medir: estan para que se vean, no pesan en
    ninguna probabilidad."""
    cl, el = equipo_en_europa(local, europa)
    cv, ev = equipo_en_europa(visitante, europa)
    if not el or not ev or cl != cv:
        return None, []
    c = europa["competiciones"][cl]
    bl, bv = balance(el, hasta, c["partidos"]), balance(ev, hasta, c["partidos"])
    if not sum(bl["total"]) and not sum(bv["total"]):
        return None, []
    tabla = tabla_antes_de(c["partidos"], hasta)

    def linea(nombre, e, b, lado):
        puesto, puntos, _ = tabla[e]
        return (f"{nombre}, {c.get('nombre', cl)}: {puesto}.º de {len(tabla)} con {puntos} punto{'' if puntos == 1 else 's'} "
                f"({_ved(b['total'])}; {'en casa' if lado == 'casa' else 'fuera'} {_ved(b[lado])})")

    senales = []
    if fijo == "1":
        n = sum(bl["total"])
        if n >= 3 and bl["total"][0] <= 1:
            senales.append(f"El fijo ha ganado {bl['total'][0]} de sus {n} partidos europeos")
        nf = sum(bv["fuera"])
        if nf >= 2 and bv["fuera"][2] == 0:
            senales.append(f"El visitante no ha perdido fuera en Europa ({_ved(bv['fuera'])})")
    elif fijo == "2":
        nf = sum(bv["fuera"])
        if nf >= 2 and bv["fuera"][0] == 0:
            senales.append(f"El fijo no ha ganado fuera en Europa ({_ved(bv['fuera'])})")
        nc = sum(bl["casa"])
        if nc >= 2 and bl["casa"][2] == 0:
            senales.append(f"El local no ha perdido en casa en Europa ({_ved(bl['casa'])})")
    return linea(local, el, bl, "casa") + ". " + linea(visitante, ev, bv, "fuera") + ".", senales
