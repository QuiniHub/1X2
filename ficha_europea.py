"""Ficha europea por equipo (10/12/2026, tras la J28).

En jornadas europeas la racha casa/fuera de la web salia vacia: los calendarios son solo
de Primera y Segunda. Este modulo reconstruye, con los resultados que YA estan en
data/jornadas de esta temporada, como le ha ido a cada equipo en sus partidos europeos
de quiniela: total, en casa y fuera.

Limite declarado: solo cuenta los partidos que entraron en La Quiniela (historial
parcial) y no distingue Champions de Europa League o Conference. No lee clasificaciones.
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
_SOBRAN = {"fc", "cf", "fa", "sk", "fk", "sc", "club", "de", "1907"}


def clave(nombre):
    t = unicodedata.normalize("NFKD", str(nombre or "")).encode("ascii", "ignore").decode().lower()
    t = t.replace("man.", "manchester ").replace("-", " ")
    return " ".join(x for x in re.sub(r"[^a-z0-9() ]", " ", t).split() if x not in _SOBRAN)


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


def ficha(local, visitante, hasta, fijo, partidos):
    """(texto, senales) para un fijo. Las senales usan umbrales sencillos SIN medir:
    estan para que se vean, no pesan en ninguna probabilidad."""
    bl, bv = balance(local, hasta, partidos), balance(visitante, hasta, partidos)
    if not sum(bl["total"]) and not sum(bv["total"]):
        return None, []
    trozos = []
    if sum(bl["total"]):
        trozos.append(f"{local} en Europa: {_ved(bl['total'])} (en casa {_ved(bl['casa'])})")
    if sum(bv["total"]):
        trozos.append(f"{visitante} en Europa: {_ved(bv['total'])} (fuera {_ved(bv['fuera'])})")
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
    return ". ".join(trozos) + ". Solo partidos que entraron en La Quiniela.", senales
