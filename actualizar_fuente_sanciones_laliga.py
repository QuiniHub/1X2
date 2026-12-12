"""Sancionados de LaLiga (1a y 2a) desde futbolfantasy.com.

Por que existe (Marc, 11/12/2026: "todo lo que ayude a predecir mas y mejor"): la
lista de lesionados no trae a los sancionados, y la auditoria externa de mejora
predictiva del 11/12/2026 señalo que la unica via que queda para ganar a las cuotas
es saber, ANTES del cierre, quien falta en cada equipo. Esto solo ARCHIVA: no toca
ninguna probabilidad. Lo recoge publicar_disponibilidad.py y queda en la foto
pre-cierre para medirlo dentro de unas jornadas.

Fuente: https://www.futbolfantasy.com/laliga/sancionados y /laliga2/sancionados
(robots.txt sin restricciones, comprobado el 11/12/2026). Cliente identificado, sin
hacerse pasar por un navegador. La pagina es la de la PROXIMA jornada de liga: se
guarda el numero de jornada que dice su titulo para poder contrastarlo.

Si una division falla, conserva lo ultimo bueno de ESA division y deja un aviso;
no detiene el flujo.
"""
import json
import re
import sys
from datetime import datetime, timezone
from pathlib import Path

import requests
from bs4 import BeautifulSoup

ROOT = Path(__file__).resolve().parent
SALIDA = ROOT / "data" / "memoria_ia" / "fuente_sanciones_laliga.json"
URLS = {
    "primera": "https://www.futbolfantasy.com/laliga/sancionados",
    "segunda": "https://www.futbolfantasy.com/laliga2/sancionados",
}
CABECERAS = {"User-Agent": "quiniela-ia-pipeline/1.0 (python-requests)"}
TIMEOUT = 20


def _texto(x):
    return " ".join(str(x or "").split())


def extraer_sancionados(html):
    """({equipo: [{jugador, jugador_url, motivo, noticia_url}]}, jornada_liga | None).
    Lanza ValueError si la pagina no es la de sancionados (para no confundir un error
    o un cambio de diseño con 'no hay sancionados')."""
    soup = BeautifulSoup(html, "html.parser")
    titulo = _texto(soup.title.get_text(" ") if soup.title else "")
    if "sancionados" not in titulo.lower():
        raise ValueError(f"la pagina no es la de sancionados: {titulo[:80]!r}")
    m = re.search(r"jornada\s+(\d+)", titulo, re.I)
    jornada = int(m.group(1)) if m else None
    equipos = {}
    for seccion in soup.select("section.mod.sancionados"):
        cabecera = seccion.select_one("header.title")
        nombre = _texto(cabecera.get_text(" ")) if cabecera else ""
        if not nombre:
            continue
        filas = []
        for el in seccion.select("div.elemento.sancionado"):
            enlace = el.select_one("a.jugador")
            if not enlace:
                continue
            motivo = el.select_one("span.sancion")
            noticia = el.select_one("div.links-c a.link")
            filas.append({
                "jugador": _texto(enlace.get_text(" ")),
                "jugador_url": enlace.get("href"),
                "motivo": next(iter(motivo.stripped_strings), "") if motivo else "",
                "noticia_url": noticia.get("href") if noticia else None,
            })
        if filas:
            equipos[nombre] = filas
    return equipos, jornada


def jornada_con_partidos_pendientes(division, numero):
    """True si esa jornada de liga aun tiene partidos sin jugar segun el calendario del repo."""
    try:
        calendario = json.loads((ROOT / "data" / f"calendario_{division}.json").read_text(encoding="utf-8"))
        for j in calendario.get("jornadas") or []:
            if j.get("jornada") == numero:
                return any(p.get("estado") != "Jugado" for p in j.get("partidos") or [])
    except Exception:
        pass
    return False


def construir(anterior=None, pedir=None, ahora=None, pendiente=jornada_con_partidos_pendientes):
    ahora = ahora or datetime.now(timezone.utc)
    anterior = anterior or {}
    salida = {
        "version": "1.0",
        "fuente": "futbolfantasy.com (LaLiga EA Sports + Hypermotion)",
        "urls": URLS,
        "actualizado_en": ahora.replace(microsecond=0).isoformat(),
        "nota": ("Sancionados para la PROXIMA jornada de liga de cada division (la que dice 'jornada_liga'). "
                 "Un equipo que no aparece no tiene sancionados segun la fuente. Solo se archiva."),
        "divisiones": {},
        "equipos": {},
        "avisos": [],
    }
    for division, url in URLS.items():
        try:
            html = pedir(url) if pedir else requests.get(url, headers=CABECERAS, timeout=TIMEOUT).text
            equipos, jornada = extraer_sancionados(html)
            # 12/12/2026: la fuente pasa a la jornada siguiente en cuanto se juega el primer
            # partido (viernes). Mientras la jornada guardada tenga partidos pendientes, sus
            # sancionados siguen valiendo: no se pisan con la lista (casi vacia) de la siguiente.
            previa = (anterior.get("divisiones") or {}).get(division) or {}
            guardada = previa.get("jornada_liga")
            if isinstance(guardada, int) and isinstance(jornada, int) and jornada > guardada and pendiente(division, guardada):
                salida["divisiones"][division] = {**previa, "estado": "ok", "fuente_ya_en_jornada": jornada,
                                                  "nota": f"se conserva la jornada {guardada}: aun tiene partidos pendientes"}
                for nombre, filas in (anterior.get("equipos") or {}).items():
                    propias = [f for f in filas if f.get("division") == division]
                    if propias:
                        salida["equipos"][nombre] = propias
                continue
            salida["divisiones"][division] = {"estado": "ok", "jornada_liga": jornada, "leido_en": salida["actualizado_en"],
                                              "equipos_con_sancionados": len(equipos)}
            for nombre, filas in equipos.items():
                salida["equipos"][nombre] = [{**f, "division": division} for f in filas]
        except Exception as exc:
            previa = (anterior.get("divisiones") or {}).get(division) or {}
            salida["divisiones"][division] = {**previa, "estado": f"fallo: {type(exc).__name__}; se conserva lo anterior"} if previa \
                else {"estado": f"fallo: {type(exc).__name__}; sin dato"}
            salida["avisos"].append(f"{division}: no se pudo leer ({type(exc).__name__}: {str(exc)[:80]})")
            for nombre, filas in (anterior.get("equipos") or {}).items():
                propias = [f for f in filas if f.get("division") == division]
                if propias:
                    salida["equipos"][nombre] = propias
    return salida


def main():
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    try:
        anterior = json.loads(SALIDA.read_text(encoding="utf-8")) if SALIDA.exists() else {}
    except Exception:
        anterior = {}
    datos = construir(anterior)
    SALIDA.parent.mkdir(parents=True, exist_ok=True)
    SALIDA.write_text(json.dumps(datos, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    total = sum(len(v) for v in datos["equipos"].values())
    print(f"Sancionados LaLiga: {total} jugadores en {len(datos['equipos'])} equipos; "
          + "; ".join(f"{d}: {v.get('estado')} (jornada {v.get('jornada_liga')})" for d, v in datos["divisiones"].items()))
    for aviso in datos["avisos"]:
        print("  AVISO: " + aviso)


if __name__ == "__main__":
    main()
