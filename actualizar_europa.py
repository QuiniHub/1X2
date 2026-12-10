"""Resultados y clasificacion de las tres competiciones europeas (10/12/2026).

Tras la J28: la ficha europea de un fijo solo veia los partidos que habian entrado en
La Quiniela (historial parcial) y no sabia en que puesto iba cada equipo. Este script
guarda TODOS los resultados de la fase liga de Champions, Europa League y Conference,
mas la clasificacion publicada, en data/memoria_ia/europa/<temporada>.json.

Fuente: marcador publico de ESPN (gratis, sin clave; el repo ya la usa para los
resultados en directo). Solo admite un dia por consulta, asi que el fichero recuerda
los dias ya consultados y cada ejecucion pide solo los nuevos (y repite los 3 ultimos).
La primera vez recorre martes, miercoles y jueves desde septiembre.
"""
import json
import time
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

import requests

ROOT = Path(__file__).resolve().parent
DIRECTORIO = ROOT / "data" / "memoria_ia" / "europa"
BASE = "https://site.api.espn.com/apis"
CABECERAS = {"User-Agent": "quiniela-ia-pipeline/1.0 (python-requests)"}
COMPETICIONES = {
    "uefa.champions": "Champions",
    "uefa.europa": "Europa League",
    "uefa.europa.conf": "Conference",
}
DIAS_DE_PARTIDO = {1, 2, 3}  # martes, miercoles y jueves
REPETIR_ULTIMOS_DIAS = 3
PAUSA_S = 0.25


def temporada_de(hoy):
    inicio = hoy.year if hoy.month >= 7 else hoy.year - 1
    return f"{inicio}_{inicio + 1}"


def ruta(temporada, directorio=None):
    return Path(directorio or DIRECTORIO) / f"{temporada}.json"


def cargar(temporada, directorio=None):
    try:
        return json.loads(ruta(temporada, directorio).read_text(encoding="utf-8"))
    except Exception:
        return {}


def dias_pendientes(consultados, hoy, inicio):
    """Dias de partido entre 'inicio' y 'hoy' que faltan, mas los ultimos dias (se repiten
    porque un partido pudo consultarse antes de acabar)."""
    hechos, salida, d = set(consultados or []), [], inicio
    while d <= hoy:
        reciente = (hoy - d).days < REPETIR_ULTIMOS_DIAS
        if reciente or (d.weekday() in DIAS_DE_PARTIDO and d.isoformat() not in hechos):
            salida.append(d)
        d += timedelta(days=1)
    return salida


def partidos_de_marcador(datos):
    """Partidos TERMINADOS de un marcador diario: [{fecha, local, visitante, gl, gv, fase}]."""
    salida = []
    for ev in (datos or {}).get("events") or []:
        for comp in ev.get("competitions") or []:
            estado = ((comp.get("status") or {}).get("type") or {})
            if estado.get("name") != "STATUS_FULL_TIME":
                continue
            lados = {c.get("homeAway"): c for c in comp.get("competitors") or []}
            if "home" not in lados or "away" not in lados:
                continue
            try:
                gl, gv = int(lados["home"].get("score")), int(lados["away"].get("score"))
            except (TypeError, ValueError):
                continue
            salida.append({
                "fecha": str(ev.get("date") or "")[:10],
                "local": (lados["home"].get("team") or {}).get("displayName", ""),
                "visitante": (lados["away"].get("team") or {}).get("displayName", ""),
                "gl": gl, "gv": gv,
                "fase": (ev.get("season") or {}).get("slug", ""),
            })
    return salida


def clasificacion_de(datos):
    salida = []
    for grupo in (datos or {}).get("children") or []:
        for e in ((grupo.get("standings") or {}).get("entries")) or []:
            st = {s.get("name"): s.get("value") for s in e.get("stats") or []}
            try:
                salida.append({"equipo": (e.get("team") or {}).get("displayName", ""),
                               "pos": int(st["rank"]), "pts": int(st["points"]), "pj": int(st["gamesPlayed"])})
            except (KeyError, TypeError, ValueError):
                continue
    return sorted(salida, key=lambda x: x["pos"])


def _pedir(url, parametros):
    r = requests.get(url, params=parametros, headers=CABECERAS, timeout=20)
    r.raise_for_status()
    return r.json()


def fusionar(partidos, nuevos):
    por_clave = {(p["fecha"], p["local"], p["visitante"]): p for p in partidos}
    for p in nuevos:
        por_clave[(p["fecha"], p["local"], p["visitante"])] = p
    return sorted(por_clave.values(), key=lambda p: (p["fecha"], p["local"]))


def actualizar(hoy=None, directorio=None, pedir=_pedir, pausa=PAUSA_S):
    hoy = hoy or datetime.now(timezone.utc).date()
    temporada = temporada_de(hoy)
    inicio = date(int(temporada[:4]), 9, 1)
    datos = cargar(temporada, directorio)
    datos.update({"temporada": temporada, "fuente": "marcador publico de ESPN (site.api.espn.com), sin clave"})
    comps = datos.setdefault("competiciones", {})
    resumen = {}
    for codigo, nombre in COMPETICIONES.items():
        c = comps.setdefault(codigo, {"nombre": nombre, "dias_consultados": [], "partidos": []})
        fallos = 0
        for d in dias_pendientes(c.get("dias_consultados"), hoy, inicio):
            try:
                nuevos = partidos_de_marcador(pedir(f"{BASE}/site/v2/sports/soccer/{codigo}/scoreboard",
                                                    {"dates": d.strftime("%Y%m%d")}))
            except Exception as e:
                fallos += 1
                print(f"  {nombre} {d}: {e}")
                if fallos >= 5:
                    break
                continue
            c["partidos"] = fusionar(c.get("partidos") or [], nuevos)
            if d.isoformat() not in c["dias_consultados"]:
                c["dias_consultados"].append(d.isoformat())
            time.sleep(pausa)
        c["dias_consultados"].sort()
        try:
            tabla = clasificacion_de(pedir(f"{BASE}/v2/sports/soccer/{codigo}/standings", {"season": temporada[:4]}))
            if tabla:
                c["clasificacion"] = tabla
                c["clasificacion_capturada_en"] = datetime.now(timezone.utc).isoformat(timespec="seconds")
        except Exception as e:
            print(f"  {nombre} clasificacion: {e}")
        resumen[nombre] = (len(c["partidos"]), len(c.get("clasificacion") or []), fallos)
    datos["actualizado_en"] = datetime.now(timezone.utc).isoformat(timespec="seconds")
    destino = ruta(temporada, directorio)
    destino.parent.mkdir(parents=True, exist_ok=True)
    destino.write_text(json.dumps(datos, ensure_ascii=False, indent=1) + "\n", encoding="utf-8", newline="\n")
    return resumen


def main():
    for nombre, (n, t, fallos) in actualizar().items():
        print(f"{nombre}: {n} partidos, clasificacion de {t} equipos" + (f", {fallos} consultas fallidas" if fallos else ""))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
