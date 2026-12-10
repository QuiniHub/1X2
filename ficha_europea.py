"""Ficha europea por equipo (10/12/2026, tras la J28).

En jornadas europeas la racha casa/fuera de la web salia vacia: los calendarios son solo
de Primera y Segunda. Este modulo reconstruye, con los resultados que YA estan en
data/jornadas de esta temporada, como le ha ido a cada equipo en sus partidos europeos
de quiniela: total, en casa y fuera.

Desde el 10/12 por la tarde usa primero los resultados COMPLETOS de la fase liga de
Champions, Europa League y Conference (data/memoria_ia/europa, ver actualizar_europa.py):
puesto y puntos ANTES del partido, calculados con los resultados anteriores a esa fecha.
Si el equipo no aparece ahi, cae al historial parcial de La Quiniela y lo dice.
Una jornada cuenta como europea si la previa de Losilla (detalles_jN.json) marca al
menos 4 partidos con division 5 (extranjero contra extranjero): asi la Copa del Rey no entra.
"""
import json
import re
import unicodedata
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parent
JORNADAS = ROOT / "data" / "jornadas"
INICIO_TEMPORADA = "2026-08-10"
MIN_EXTRANJEROS = 4
DIVISIONES_NACIONALES = {1, 2, 3, 10}  # Primera, Segunda, categorias inferiores y Liga F en la previa de Losilla
_SOBRAN = {"fc", "cf", "fa", "sk", "fk", "sc", "club", "de", "1907"}
EUROPA = ROOT / "data" / "memoria_ia" / "europa"
# Nombres en castellano o abreviados de La Quiniela -> como los escribe la fuente europea.
_PALABRAS = {"oporto": "porto", "brujas": "brugge", "napoles": "napoli", "praga": "prague", "atenas": "athens",
             "marsella": "marseille", "copenhague": "kobenhavn", "munchen": "munich", "ferencvarosi": "ferencvaros"}
_FRASES = {"inter milan": "internazionale", "inter": "internazionale", "sporting lisboa": "sporting cp",
           "sporting portugal": "sporting cp", "b munich": "bayern munich", "bayern": "bayern munich",
           "b dortmund": "borussia dortmund", "psg": "paris saint germain", "csu craiova": "universitatea craiova",
           "estrella roja": "red star belgrade", "ol marseille": "marseille", "olympique marseille": "marseille"}
_SOBRAN_EUROPA = _SOBRAN | {"afc", "as", "vfb", "rb", "rc", "ud", "cd", "sd", "ac", "balompie", "futbol", "d"}


def clave(nombre):
    t = unicodedata.normalize("NFKD", str(nombre or "")).encode("ascii", "ignore").decode().lower()
    t = t.replace("man.", "manchester ").replace("-", " ")
    return " ".join(x for x in re.sub(r"[^a-z0-9() ]", " ", t).split() if x not in _SOBRAN)


def clave_europea(nombre):
    t = str(nombre or "").lower().replace("ø", "o").replace("æ", "ae")
    t = unicodedata.normalize("NFKD", t).encode("ascii", "ignore").decode()
    t = t.replace("man.", "manchester ")
    palabras = [_PALABRAS.get(x, x) for x in re.sub(r"[^a-z0-9() ]", " ", t).split()]
    frase = " ".join(x for x in palabras if x not in _SOBRAN_EUROPA)
    return _FRASES.get(frase, frase)


def cargar_europa(directorio=None):
    """El fichero de europa de la temporada mas reciente, o {}."""
    ficheros = sorted(Path(directorio or EUROPA).glob("*.json"))
    return (_json(ficheros[-1]) or {}) if ficheros else {}


def equipo_en_europa(nombre, europa):
    """(codigo de competicion, nombre en la fuente) o (None, None). Casa por clave igual o,
    si no, por palabras contenidas cuando solo hay UN candidato entre las tres competiciones."""
    k = clave_europea(nombre)
    if not k or "(f)" in str(nombre).lower():
        return None, None
    palabras, exactos, parciales = set(k.split()), [], []
    for codigo, c in (europa.get("competiciones") or {}).items():
        equipos = {p[lado] for p in c.get("partidos") or [] for lado in ("local", "visitante")}
        for e in equipos:
            ke = clave_europea(e)
            if ke == k:
                exactos.append((codigo, e))
            elif ke and (set(ke.split()) <= palabras or palabras <= set(ke.split())):
                parciales.append((codigo, e))
    if len(exactos) == 1:
        return exactos[0]
    if not exactos and len(parciales) == 1:
        return parciales[0]
    return None, None


def tabla_antes_de(partidos, hasta):
    """Clasificacion de la fase liga con los partidos anteriores a 'hasta':
    {equipo: (puesto, puntos, jugados)}. Desempates: diferencia de goles y goles a favor."""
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


def _linea_completa(nombre, lado, hasta, europa):
    """(texto, balance) con los resultados completos, o (None, None) si no esta en la fuente."""
    codigo, e = equipo_en_europa(nombre, europa or {})
    if not e:
        return None, None
    c = europa["competiciones"][codigo]
    jugados = [{**p, "fecha": date.fromisoformat(p["fecha"])} for p in c["partidos"] if p.get("fase") == "league-phase"]
    b = balance(e, hasta, jugados)
    if not sum(b["total"]):
        return None, None
    puesto, puntos, _ = tabla_antes_de(c["partidos"], hasta)[e]
    total = len(tabla_antes_de(c["partidos"], hasta))
    return (f"{nombre}, {c.get('nombre', codigo)}: {puesto}.º de {total} con {puntos} punto{'' if puntos == 1 else 's'} "
            f"({_ved(b['total'])}; {'en casa' if lado == 'casa' else 'fuera'} {_ved(b[lado])})"), b


def _json(ruta):
    try:
        return json.loads(Path(ruta).read_text(encoding="utf-8"))
    except Exception:
        return None


def historial(directorio=None):
    """Partidos europeos de quiniela ya jugados esta temporada: [{fecha, local, visitante, gl, gv}]."""
    directorio = Path(directorio or JORNADAS)
    salida = []
    for ruta in directorio.glob("jornada_*.json"):
        jor = _json(ruta) or {}
        partidos = [p for p in jor.get("partidos") or [] if isinstance(p.get("num"), int) and p["num"] <= 14]
        fechas = [str(p.get("fecha") or "") for p in partidos if p.get("fecha")]
        if not fechas or min(fechas) < INICIO_TEMPORADA:
            continue
        det = _json(directorio / f"detalles_j{jor.get('jornada')}.json") or {}
        division = {p.get("num"): p.get("division") for p in det.get("partidos") or []}
        partidos = [p for p in partidos if division.get(p["num"]) not in DIVISIONES_NACIONALES]
        if sum(1 for p in det.get("partidos") or [] if p.get("division") == 5 and (p.get("num") or 99) <= 14) < MIN_EXTRANJEROS:
            continue
        pleno = jor.get("pleno15") or jor.get("pleno_al_15")
        for p in partidos + ([pleno] if isinstance(pleno, dict) else []):
            m = re.fullmatch(r"\s*(\d+)\s*-\s*(\d+)\s*", str(p.get("resultado") or ""))
            if not m or "(f)" in str(p.get("local")).lower() or "(f)" in str(p.get("visitante")).lower():
                continue
            try:
                f = date.fromisoformat(str(p.get("fecha"))[:10])
            except ValueError:
                continue
            salida.append({"fecha": f, "local": p.get("local"), "visitante": p.get("visitante"),
                           "gl": int(m.group(1)), "gv": int(m.group(2))})
    return sorted(salida, key=lambda x: x["fecha"])


def balance(equipo, hasta, partidos):
    """V-E-D del equipo antes de 'hasta': total, en casa y fuera, y el detalle."""
    k = clave(equipo)
    b = {"total": [0, 0, 0], "casa": [0, 0, 0], "fuera": [0, 0, 0], "detalle": []}
    if not k:
        return b
    for p in partidos:
        if p["fecha"] >= hasta:
            continue
        if clave(p["local"]) == k:
            lado, gf, gc, rival = "casa", p["gl"], p["gv"], p["visitante"]
        elif clave(p["visitante"]) == k:
            lado, gf, gc, rival = "fuera", p["gv"], p["gl"], p["local"]
        else:
            continue
        i = 0 if gf > gc else 1 if gf == gc else 2
        b["total"][i] += 1
        b[lado][i] += 1
        b["detalle"].append(f"{'en casa' if lado == 'casa' else 'fuera'} {gf}-{gc} con {rival}")
    return b


def _ved(t):
    return f"{t[0]}V {t[1]}E {t[2]}D"


def ficha(local, visitante, hasta, fijo, partidos, europa=None):
    """(texto, senales) para un fijo. Las senales usan umbrales sencillos SIN medir:
    estan para que se vean, no pesan en ninguna probabilidad."""
    tl, bl = _linea_completa(local, "casa", hasta, europa)
    tv, bv = _linea_completa(visitante, "fuera", hasta, europa)
    parcial = False
    if bl is None:
        bl = balance(local, hasta, partidos)
        if sum(bl["total"]):
            tl, parcial = f"{local} en Europa: {_ved(bl['total'])} (en casa {_ved(bl['casa'])})", True
    if bv is None:
        bv = balance(visitante, hasta, partidos)
        if sum(bv["total"]):
            tv, parcial = f"{visitante} en Europa: {_ved(bv['total'])} (fuera {_ved(bv['fuera'])})", True
    if not sum(bl["total"]) and not sum(bv["total"]):
        return None, []
    trozos = [t for t in (tl, tv) if t]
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
    cola = " Sin resultados completos de algun equipo: de ese solo cuentan los partidos de La Quiniela." if parcial else ""
    return ". ".join(trozos) + "." + cola, senales
