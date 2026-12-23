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

23/12/2026 (mantenimiento autorizado por Marc): la lectura llevaba parada desde el 12/12
y nada lo decia con claridad; el 18-19/12 se dieron por sancionados dos jugadores que
ya habian cumplido. Desde ahora cada division dice si su dato esta DESACTUALIZADO y por
que (la fuente no responde desde hace horas, o lo guardado es de una jornada de liga que
ya no es la que toca), y el aviso de un fallo dice que devolvio el servidor.
publicar_disponibilidad.py no publica sancionados de otra jornada, y los de la jornada
correcta que la fuente ya no confirma los publica con el aviso.

DIAGNOSTICO (23/12/2026, sondeo desde el servidor): a las maquinas de GitHub la web les
responde HTTP 502 a este cliente identificado en TODAS sus direcciones, robots.txt
incluido; desde un PC domestico el mismo cliente lee bien. Los dos unicos 'ok' anteriores
(11 y 12/12) fueron lecturas hechas desde el PC. La lectura no se arregla desde el
servidor sin cambiar como se identifica el cliente, y eso lo decide Marc: aqui NO se
falsea un navegador. Mientras tanto vale la lectura hecha desde el PC
(python actualizar_fuente_sanciones_laliga.py), que el servidor conserva y marca.
"""
import json
import re
import sys
import time
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

import requests
from bs4 import BeautifulSoup

ROOT = Path(__file__).resolve().parent
SALIDA = ROOT / "data" / "memoria_ia" / "fuente_sanciones_laliga.json"
URLS = {
    "primera": "https://www.futbolfantasy.com/laliga/sancionados",
    "segunda": "https://www.futbolfantasy.com/laliga2/sancionados",
}
CABECERAS = {"User-Agent": "quiniela-ia-pipeline/1.0 (python-requests)",
             "Accept": "text/html,application/xhtml+xml", "Accept-Language": "es"}
TIMEOUT = 20
# Una jornada guardada sigue "en juego" si le queda un partido fechado en esta ventana de
# dias respecto a hoy. Un aplazado sin fecha cercana no la mantiene viva.
VENTANA_EN_JUEGO = (-1, 5)


class LecturaFallida(Exception):
    """La fuente no devolvio una pagina utilizable; el mensaje dice que devolvio."""


def pedir_pagina(url, intentos=2, espera=4, get=None, dormir=time.sleep):
    """HTML de la pagina con el cliente identificado. Reintenta una vez. Si no hay pagina,
    lanza LecturaFallida diciendo el codigo HTTP y el tamaño: asi el aviso distingue un
    bloqueo (403, pagina vacia) de una caida o de un cambio de diseño."""
    ultimo = "sin respuesta"
    for n in range(intentos):
        try:
            r = (get or requests.get)(url, headers=CABECERAS, timeout=TIMEOUT)
            texto = r.text or ""
            if r.status_code == 200 and "<title" in texto.lower():
                return texto
            inicio = _texto(re.sub(r"<[^>]+>", " ", texto))[:60]
            ultimo = f"HTTP {r.status_code}, {len(texto)} caracteres" + (f", empieza por {inicio!r}" if inicio else ", sin contenido")
        except Exception as exc:
            ultimo = f"{type(exc).__name__}: {str(exc)[:70]}"
        if n + 1 < intentos:
            dormir(espera)
    raise LecturaFallida(ultimo)


SONDAS = ("https://www.futbolfantasy.com/robots.txt",)


def sondear(get=None):
    """Que responde la misma web, al mismo cliente, en otras direcciones. Solo se llama si la
    lectura ha fallado: separa 'la web rechaza a este cliente' de 'falla esa pagina'."""
    partes = []
    for url in SONDAS:
        try:
            r = (get or requests.get)(url, headers=CABECERAS, timeout=TIMEOUT)
            partes.append(f"{url.split('.com')[-1]} HTTP {r.status_code} ({len(r.text or '')} caracteres)")
        except Exception as exc:
            partes.append(f"{url.split('.com')[-1]} {type(exc).__name__}")
    return "; ".join(partes)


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


def leer_calendario(division):
    try:
        return json.loads((ROOT / "data" / f"calendario_{division}.json").read_text(encoding="utf-8"))
    except Exception:
        return {}


def _dia(texto):
    try:
        return date.fromisoformat(str(texto)[:10])
    except Exception:
        return None


def jornada_en_juego(division, numero, hoy=None, calendario=None):
    """True si a esa jornada de liga le queda algun partido por jugar con fecha cercana
    (VENTANA_EN_JUEGO). Un partido aplazado a otra semana no cuenta: si contara, la jornada
    guardada no avanzaria nunca."""
    hoy = hoy or datetime.now(timezone.utc).date()
    calendario = leer_calendario(division) if calendario is None else calendario
    desde, hasta = hoy + timedelta(days=VENTANA_EN_JUEGO[0]), hoy + timedelta(days=VENTANA_EN_JUEGO[1])
    for j in calendario.get("jornadas") or []:
        if j.get("jornada") == numero:
            for p in j.get("partidos") or []:
                dia = _dia(p.get("fecha"))
                if p.get("estado") != "Jugado" and dia and desde <= dia <= hasta:
                    return True
    return False


def jornada_que_toca(division, calendario=None):
    """La jornada de liga cuyas sanciones interesan ahora: la primera a la que le queda por
    jugar al menos la mitad de sus partidos. None si no hay calendario."""
    calendario = leer_calendario(division) if calendario is None else calendario
    for j in sorted(calendario.get("jornadas") or [], key=lambda x: x.get("jornada") or 0):
        partidos = j.get("partidos") or []
        pendientes = sum(1 for p in partidos if p.get("estado") != "Jugado")
        if partidos and pendientes * 2 >= len(partidos):
            return j.get("jornada")
    return None


def _horas_desde(texto, ahora):
    try:
        antes = datetime.fromisoformat(str(texto))
        if antes.tzinfo is None:
            antes = antes.replace(tzinfo=timezone.utc)
        return (ahora - antes).total_seconds() / 3600
    except Exception:
        return None


def _hace(horas):
    if horas < 1:
        return "menos de una hora"
    return f"{horas:.0f} horas" if horas < 48 else f"{horas / 24:.0f} días"


def vigencia(bloque, ahora, toca=None, en_juego=False):
    """(desactualizado, motivo, de_otra_jornada). Dos maneras de estar desactualizado:
    - de_otra_jornada: lo guardado no es de la jornada de liga que toca (ni de una que siga
      en juego), o no hay nada guardado. Esos sancionados NO valen.
    - la fuente ha fallado en esta lectura: lo guardado es de la jornada correcta pero nadie
      lo confirma desde la ultima lectura buena. Vale con aviso, diciendo de cuando es."""
    jornada = bloque.get("jornada_liga")
    if not isinstance(jornada, int):
        return True, "no hay ninguna lectura buena guardada", True
    motivos = []
    otra = isinstance(toca, int) and jornada != toca and not en_juego
    if otra:
        motivos.append(f"lo guardado es de la jornada {jornada} de liga y la que toca es la {toca}")
    if not str(bloque.get("estado") or "").startswith("ok"):
        cuando = bloque.get("comprobado_en") or bloque.get("leido_en")
        horas = _horas_desde(cuando, ahora)
        motivos.append("la fuente no responde y no consta cuándo fue la última lectura buena" if horas is None else
                       f"la fuente no responde; la última lectura buena es de hace {_hace(max(horas, 0))} ({str(cuando)[:16].replace('T', ' ')} UTC)")
    return bool(motivos), ("; ".join(motivos) or None), bool(otra)


def construir(anterior=None, pedir=None, ahora=None, pendiente=None, toca=jornada_que_toca, sonda=None):
    ahora = ahora or datetime.now(timezone.utc)
    anterior = anterior or {}
    if pendiente is None:
        def pendiente(division, numero):
            return jornada_en_juego(division, numero, ahora.date())
    pedir = pedir or pedir_pagina
    salida = {
        "version": "1.1",
        "fuente": "futbolfantasy.com (LaLiga EA Sports + Hypermotion)",
        "urls": URLS,
        "actualizado_en": ahora.replace(microsecond=0).isoformat(),
        "nota": ("Sancionados para la PROXIMA jornada de liga de cada division (la que dice 'jornada_liga'). "
                 "Un equipo que no aparece no tiene sancionados segun la fuente. Solo se archiva. "
                 "'desactualizado': true significa que la fuente no ha confirmado el dato en esta lectura; "
                 "si ademas lleva 'de_otra_jornada': true, sus sancionados NO valen para la jornada que toca."),
        "divisiones": {},
        "equipos": {},
        "avisos": [],
        "desactualizado": [],
    }
    for division, url in URLS.items():
        try:
            html = pedir(url)
            equipos, jornada = extraer_sancionados(html)
            # 12/12/2026: la fuente pasa a la jornada siguiente en cuanto se juega el primer
            # partido (viernes). Mientras la jornada guardada tenga partidos pendientes, sus
            # sancionados siguen valiendo: no se pisan con la lista (casi vacia) de la siguiente.
            previa = (anterior.get("divisiones") or {}).get(division) or {}
            guardada = previa.get("jornada_liga")
            if isinstance(guardada, int) and isinstance(jornada, int) and jornada > guardada and pendiente(division, guardada):
                salida["divisiones"][division] = {**previa, "estado": "ok", "fuente_ya_en_jornada": jornada,
                                                  "comprobado_en": salida["actualizado_en"],
                                                  "nota": f"se conserva la jornada {guardada}: aun tiene partidos pendientes"}
                for nombre, filas in (anterior.get("equipos") or {}).items():
                    propias = [f for f in filas if f.get("division") == division]
                    if propias:
                        salida["equipos"][nombre] = propias
                continue
            salida["divisiones"][division] = {"estado": "ok", "jornada_liga": jornada, "leido_en": salida["actualizado_en"],
                                              "comprobado_en": salida["actualizado_en"],
                                              "equipos_con_sancionados": len(equipos)}
            for nombre, filas in equipos.items():
                salida["equipos"][nombre] = [{**f, "division": division} for f in filas]
        except Exception as exc:
            previa = (anterior.get("divisiones") or {}).get(division) or {}
            salida["divisiones"][division] = {**previa, "estado": f"fallo: {type(exc).__name__}; se conserva lo anterior"} if previa \
                else {"estado": f"fallo: {type(exc).__name__}; sin dato"}
            salida["avisos"].append(f"{division}: no se pudo leer ({type(exc).__name__}: {str(exc)[:140]})")
            for nombre, filas in (anterior.get("equipos") or {}).items():
                propias = [f for f in filas if f.get("division") == division]
                if propias:
                    salida["equipos"][nombre] = propias
    if any("no se pudo leer" in a for a in salida["avisos"]) and sonda:
        salida["diagnostico"] = "Con el mismo cliente, la misma web responde: " + sonda()
    for division in URLS:
        bloque = salida["divisiones"][division]
        for clave in ("desactualizado", "motivo_desactualizado", "jornada_que_toca", "de_otra_jornada"):
            bloque.pop(clave, None)          # se recalculan en cada pasada
        numero = toca(division) if toca else None
        guardada = bloque.get("jornada_liga")
        en_juego = bool(isinstance(guardada, int) and pendiente(division, guardada))
        viejo, motivo, otra = vigencia(bloque, ahora, numero, en_juego)
        bloque["jornada_que_toca"] = numero
        bloque["desactualizado"] = viejo
        bloque["de_otra_jornada"] = otra
        if viejo:
            bloque["motivo_desactualizado"] = motivo
            salida["desactualizado"].append(division)
            salida["avisos"].append(f"{division}: DATO DESACTUALIZADO, {motivo}")
    return salida


def main():
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    try:
        anterior = json.loads(SALIDA.read_text(encoding="utf-8")) if SALIDA.exists() else {}
    except Exception:
        anterior = {}
    datos = construir(anterior, sonda=sondear)
    SALIDA.parent.mkdir(parents=True, exist_ok=True)
    SALIDA.write_text(json.dumps(datos, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    total = sum(len(v) for v in datos["equipos"].values())
    print(f"Sancionados LaLiga: {total} jugadores en {len(datos['equipos'])} equipos; "
          + "; ".join(f"{d}: {v.get('estado')} (jornada {v.get('jornada_liga')}"
                      + (", DESACTUALIZADO" if v.get("desactualizado") else "") + ")" for d, v in datos["divisiones"].items()))
    for aviso in datos["avisos"]:
        print("  AVISO: " + aviso)
    if datos.get("diagnostico"):
        print("  DIAGNOSTICO: " + datos["diagnostico"])


if __name__ == "__main__":
    main()
