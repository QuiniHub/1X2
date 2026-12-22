"""Alineaciones, rotaciones y minutos de los equipos de la jornada (22/12/2026).

Codex, 22/12/2026: ESPN da gratis la alineacion de cada partido ya jugado en
`.../soccer/<competicion>/summary?event=<id>` (titulares, cambios y el minuto de cada cambio).
Con eso se puede distinguir el descanso del EQUIPO del descanso de sus JUGADORES: Liverpool y
Everton jugaron Copa la misma semana, uno con siete cambios y el otro con tres.

Que hace:
  1. Busca el identificador de cada partido reciente de cada equipo (marcador de ese dia).
  2. Descarga su alineacion una sola vez y la guarda en data/memoria_ia/alineaciones/.
  3. Calcula, por equipo: quienes son sus habituales (titulares en el 60 % o mas de sus
     ultimos partidos de liga con alineacion), cuantos salieron de inicio entre semana, cuantos
     cambios hubo respecto a la liga anterior, los minutos de los habituales en 7 y 14 dias
     y cuantos dias llevan sin jugar.

Los minutos son ESTIMADOS con el minuto de cada cambio: no cuentan el descuento. Si de un
suplente no se sabe en que minuto entro, sus minutos quedan como DESCONOCIDOS (None): no se
cuentan como cero y la ficha dice cuantas apariciones van sin minuto. Si falta la alineacion
de los partidos de liga, la ficha dice "datos_insuficientes" y no inventa nada.

Ausencias (22/12/2026, Codex): los habituales que no jugaron el ultimo partido de liga, cada uno
con su linea (porteria, defensa, medio, ataque), cuantas veces fue titular, que parte de los
minutos jugo y sus goles y asistencias en esos partidos; y si se juntan varias en una misma
linea. ESPN no dice POR QUE no jugo: puede ser lesion, sancion o descanso. Un expulsado en el
ultimo partido de liga se marca como "probable sancion", sin confirmar.

SOLO INFORMA. No pesa en ninguna probabilidad ni mueve ningun signo: se guarda antes del
cierre para medir despues si ayuda frente a las cuotas.
"""
import json
import math
import re
import time
from collections import Counter
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

import actualizar_europa as ae

ROOT = Path(__file__).resolve().parent
DIRECTORIO = ROOT / "data" / "memoria_ia" / "alineaciones"
FUENTE = "resumen de partido de ESPN (site.api.espn.com, summary?event=), sin clave"
CON_PRORROGA = {"STATUS_FINAL_AET", "STATUS_FINAL_PEN"}
MAX_RESUMENES = 220        # tope de descargas por pasada; lo que falte entra en la siguiente
MINIMO_DE_LIGA = 3         # con menos partidos de liga con alineacion no se dice quien es habitual
PARTE_HABITUAL = 0.6       # titular en el 60 % o mas: 3 de 5, 3 de 4, 2 de 3
VENTANAS = (7, 14)
REPETIR_DIAS = 3           # un partido reciente sin alineacion se vuelve a pedir estos dias
VERSION = 2                # 2: cada jugador lleva linea, goles, asistencias y expulsion
LINEAS = (("Goalkeeper", "porteria"), ("Defender", "defensa"), ("Back", "defensa"), ("Midfielder", "medio"),
          ("Forward", "ataque"), ("Striker", "ataque"), ("Winger", "ataque"))
ACUMULACION = 2            # ausencias de habituales en una misma linea para avisar


def _minuto(texto, tope):
    m = re.match(r"\s*(\d+)", str(texto or ""))
    return min(int(m.group(1)), tope) if m else None


def linea_de(posicion):
    """'Center Left Defender' -> 'defensa'. Los suplentes no traen posicion: None."""
    nombre = str((posicion or {}).get("displayName") or "")
    return next((linea for clave, linea in LINEAS if clave in nombre), None)


def _numero(jugador, abreviatura):
    for s in jugador.get("stats") or []:
        if s.get("abbreviation") == abreviatura:
            try:
                return int(float(s.get("displayValue")))
            except (TypeError, ValueError):
                return 0
    return 0


def alineacion_de(resumen):
    """Resumen de ESPN -> {duracion, equipos: {nombre: [{id, n, t, min, l, g, a, r}]}} con los que
    jugaron. 't' es 1 si fue titular; 'min', los minutos estimados (None si no se sabe); 'l', su
    linea ese dia; 'g', 'a' y 'r', goles, asistencias y expulsion, solo si los hubo. Un equipo sin
    once titulares identificados no se guarda: es mejor no tener el dato que tenerlo a medias."""
    comp = (((resumen or {}).get("header") or {}).get("competitions") or [{}])[0]
    duracion = 120 if ((comp.get("status") or {}).get("type") or {}).get("name") in CON_PRORROGA else 90
    equipos = {}
    for r in (resumen or {}).get("rosters") or []:
        nombre = (r.get("team") or {}).get("displayName")
        jugadores = []
        for x in r.get("roster") or []:
            titular, atleta = bool(x.get("starter")), x.get("athlete") or {}
            if not atleta.get("id") or not (titular or x.get("subbedIn")):
                continue
            reloj = lambda p: _minuto((p.get("clock") or {}).get("displayValue"), duracion)
            cambios = [m for m in (reloj(p) for p in x.get("plays") or [] if p.get("substitution")) if m is not None]
            roja = next((m for m in (reloj(p) for p in x.get("plays") or [] if p.get("redCard")) if m is not None), None)
            entra = 0 if titular else (cambios[0] if cambios else None)
            fuera = cambios[1 - titular:][:1] if x.get("subbedOut") else []
            sale = min(fuera + ([roja] if roja is not None else []), default=duracion)
            j = {"id": str(atleta["id"]), "n": atleta.get("displayName") or "", "t": int(titular),
                 "min": max(0, sale - entra) if entra is not None else None}
            extras = {"l": linea_de(x.get("position")) if titular else None, "g": _numero(x, "G"), "a": _numero(x, "A"),
                      "r": int(roja is not None or _numero(x, "RC") > 0)}
            jugadores.append({**j, **{k: v for k, v in extras.items() if v}})
        if nombre and sum(j["t"] for j in jugadores) == 11:
            equipos[nombre] = jugadores
    return {"duracion": duracion, "equipos": equipos}


def convocatoria_de(resumen):
    """Resumen de ESPN -> {terminado, equipos: {nombre: {fiable, jugadores: {id: papel}, nombres: {id: nombre}}}}.
    papel: titular, suplente_que_jugo o suplente_sin_jugar. 'fiable' es que ESPN lista el banquillo
    (hay algun suplente que no jugo): solo entonces 'no esta en la lista' quiere decir 'no fue
    convocado'. Un equipo sin once titulares no se guarda."""
    comp = (((resumen or {}).get("header") or {}).get("competitions") or [{}])[0]
    tipo = (comp.get("status") or {}).get("type") or {}
    equipos = {}
    for r in (resumen or {}).get("rosters") or []:
        nombre, papeles, nombres = (r.get("team") or {}).get("displayName"), {}, {}
        for x in r.get("roster") or []:
            atleta = x.get("athlete") or {}
            if not atleta.get("id"):
                continue
            papeles[str(atleta["id"])] = "titular" if x.get("starter") else ("suplente_que_jugo" if x.get("subbedIn") else "suplente_sin_jugar")
            nombres[str(atleta["id"])] = atleta.get("displayName") or ""
        if nombre and sum(p == "titular" for p in papeles.values()) == 11:
            equipos[nombre] = {"fiable": "suplente_sin_jugar" in papeles.values(), "jugadores": papeles, "nombres": nombres}
    return {"terminado": bool(tipo.get("completed")) or tipo.get("name") in CON_PRORROGA | {"STATUS_FULL_TIME"}, "equipos": equipos}


def eventos_de_marcador(datos):
    """Marcador de un dia -> [{id, local, visitante}], jugados o no."""
    salida = []
    for ev in (datos or {}).get("events") or []:
        for comp in ev.get("competitions") or []:
            lados = {c.get("homeAway"): (c.get("team") or {}).get("displayName", "") for c in comp.get("competitors") or []}
            if ev.get("id") and "home" in lados and "away" in lados:
                salida.append({"id": str(ev["id"]), "local": lados["home"], "visitante": lados["away"]})
    return salida


def partidos_de_ficha(ficha):
    """Los partidos de una ficha que hacen falta, del mas reciente al mas antiguo:
    sus ultimos de liga y los de copa o Europa de las dos ultimas semanas."""
    if (ficha or {}).get("estado") != "ok":
        return []
    filas = [{"codigo": ficha.get("codigo"), "fecha": f["fecha"], "equipo": ficha.get("nombre_espn"), "casa": f["casa"],
              "liga": True, "competicion": ficha.get("liga"), "rival": f.get("rival")} for f in ficha.get("ultimos") or []]
    filas += [{"codigo": f.get("codigo"), "fecha": f["fecha"], "equipo": f.get("equipo_fuente"), "casa": f["casa"],
               "liga": False, "competicion": f.get("competicion"), "rival": f.get("rival")} for f in ficha.get("otros_recientes") or []]
    return sorted((f for f in filas if f["codigo"] and f["equipo"]), key=lambda f: f["fecha"], reverse=True)


def _dias_cerca(fecha):
    """El dia del partido y sus vecinos: el calendario espanol va en hora local y ESPN en UTC."""
    try:
        d = date.fromisoformat(fecha)
    except (TypeError, ValueError):
        return []
    return [d.isoformat(), (d - timedelta(days=1)).isoformat(), (d + timedelta(days=1)).isoformat()]


def buscar_evento(marcadores, partido, solo_dia=None):
    """Identificador del partido en el indice de marcadores, o None."""
    for dia in ([solo_dia] if solo_dia else _dias_cerca(partido["fecha"])):
        for ev in ((marcadores.get(partido["codigo"]) or {}).get(dia)) or []:
            if ev["local" if partido["casa"] else "visitante"] == partido["equipo"]:
                return ev["id"]
    return None


def ruta(temporada, directorio=None):
    return Path(directorio or DIRECTORIO) / f"{temporada}.json"


def cargar(temporada, directorio=None):
    try:
        datos = json.loads(ruta(temporada, directorio).read_text(encoding="utf-8"))
    except Exception:
        datos = {}
    datos.setdefault("marcadores", {})
    datos.setdefault("partidos", {})
    return datos


def actualizar(forma, hoy=None, directorio=None, pedir=ae._pedir, pausa=ae.PAUSA_S, maximo=MAX_RESUMENES):
    """Descarga los identificadores y las alineaciones que falten de los partidos de 'forma'.
    Devuelve (datos, resumen). No vuelve a pedir lo que ya tiene."""
    hoy = hoy or datetime.now(timezone.utc).date()
    temporada = ae.temporada_de(hoy)
    datos = cargar(temporada, directorio)
    datos.update({"temporada": temporada, "fuente": FUENTE})
    marcadores, guardados = datos["marcadores"], datos["partidos"]
    necesarios = [p for f in (forma.get("partidos") or {}).values() for lado in ("local", "visitante")
                  for p in partidos_de_ficha(f.get(lado))]
    resumen = {"partidos": 0, "marcadores_pedidos": 0, "resumenes_pedidos": 0, "sin_identificador": 0, "fallos": 0}
    ids = {}
    for p in necesarios:
        ident = buscar_evento(marcadores, p)
        for dia in ([] if ident else _dias_cerca(p["fecha"])):
            if dia in (marcadores.get(p["codigo"]) or {}):
                continue
            try:
                d = pedir(f"{ae.BASE}/site/v2/sports/soccer/{p['codigo']}/scoreboard", {"dates": dia.replace("-", "")})
                marcadores.setdefault(p["codigo"], {})[dia] = eventos_de_marcador(d)
                resumen["marcadores_pedidos"] += 1
            except Exception as e:
                resumen["fallos"] += 1
                print(f"  marcador {p['codigo']} {dia}: {e}")
            time.sleep(pausa)
            ident = buscar_evento(marcadores, p, dia)
            if ident:
                break
        if ident:
            ids[ident] = p
        else:
            resumen["sin_identificador"] += 1
    resumen["partidos"] = len(ids)
    for ident, p in sorted(ids.items(), key=lambda par: par[1]["fecha"], reverse=True):
        ya = guardados.get(ident)
        reciente = (hoy - date.fromisoformat(p["fecha"])).days <= REPETIR_DIAS
        if ya and ya.get("v") == VERSION and (ya.get("equipos") or not reciente):
            continue
        if resumen["resumenes_pedidos"] >= maximo:
            break
        try:
            a = alineacion_de(pedir(f"{ae.BASE}/site/v2/sports/soccer/{p['codigo']}/summary", {"event": ident}))
            guardados[ident] = {"v": VERSION, "codigo": p["codigo"], "fecha": p["fecha"], **a}
            resumen["resumenes_pedidos"] += 1
        except Exception as e:
            resumen["fallos"] += 1
            print(f"  alineacion {p['codigo']} {ident}: {e}")
        time.sleep(pausa)
    datos["actualizado_en"] = datetime.now(timezone.utc).isoformat(timespec="seconds")
    destino = ruta(temporada, directorio)
    destino.parent.mkdir(parents=True, exist_ok=True)
    destino.write_text(json.dumps(datos, ensure_ascii=False, separators=(",", ":")) + "\n", encoding="utf-8", newline="\n")
    return datos, resumen


def _dias(desde, hasta):
    return (date.fromisoformat(hasta) - date.fromisoformat(desde)).days


def rotacion(partidos, hasta):
    """Rotaciones y desgaste de un equipo. 'partidos': del mas reciente al mas antiguo,
    [{fecha, liga, competicion, rival, jugadores | None}], todos anteriores a 'hasta'."""
    liga = [p for p in partidos if p["liga"]]
    con = [p for p in liga if p.get("jugadores")]
    if len(con) < MINIMO_DE_LIGA:
        return {"estado": "datos_insuficientes",
                "motivo": f"hay alineacion de {len(con)} de sus {len(liga)} ultimos partidos de liga; hacen falta {MINIMO_DE_LIGA}"}
    once = lambda p: {j["id"] for j in p["jugadores"] if j["t"]}
    veces, nombres = Counter(i for p in con for i in once(p)), {j["id"]: j["n"] for p in con for j in p["jugadores"]}
    umbral = math.ceil(PARTE_HABITUAL * len(con))
    habituales = {i for i, n in veces.items() if n >= umbral}

    def cambios(p):
        anterior = next((q for q in con if q["fecha"] < p["fecha"]), None)
        return 11 - len(once(p) & once(anterior)) if anterior else None

    def fila(p):
        base = {"fecha": p["fecha"], "competicion": p.get("competicion"), "rival": p.get("rival")}
        if not p.get("jugadores"):
            return {**base, "estado": "sin_alineacion"}
        return {**base, "estado": "ok", "habituales_de_inicio": len(once(p) & habituales), "cambios": cambios(p)}

    salida = {"estado": "ok", "partidos_de_liga": len(con), "partidos_de_liga_mirados": len(liga), "umbral": umbral,
              "habituales": len(habituales),
              "habituales_nombres": [nombres[i] for i, _ in veces.most_common() if i in habituales],
              "entre_semana": [fila(p) for p in partidos if not p["liga"]],
              "ultimo": fila(partidos[0]) if partidos else None,
              "ultima_liga": fila(con[0])}
    ultimos3 = partidos[:3]
    salida["titulares_en_los_3_ultimos"] = (len(set.intersection(*(once(p) for p in ultimos3)))
                                            if len(ultimos3) == 3 and all(p.get("jugadores") for p in ultimos3) else None)
    if not habituales or not hasta:
        return salida
    salida["minutos"] = {}
    for dias in VENTANAS:
        desde = (date.fromisoformat(hasta) - timedelta(days=dias)).isoformat()
        ventana = [p for p in partidos if p["fecha"] >= desde]
        suyos = [j for p in ventana for j in p.get("jugadores") or [] if j["id"] in habituales]
        conocidos = [j["min"] for j in suyos if j.get("min") is not None]
        # Un minuto desconocido no es un cero: la media sale solo de lo que se sabe y se dice cuanto falta.
        salida["minutos"][str(dias)] = {"partidos": len(ventana), "sin_alineacion": sum(1 for p in ventana if not p.get("jugadores")),
                                        "media_por_habitual": round(sum(conocidos) / len(habituales)),
                                        "apariciones_sin_minuto": len(suyos) - len(conocidos)}
    ultima = {}
    for p in partidos:  # del mas reciente al mas antiguo: la primera vez que aparece es la ultima que jugo
        for j in p.get("jugadores") or []:
            if j["id"] in habituales and (j["t"] or j.get("min") != 0):   # sin minuto conocido tambien jugo
                ultima.setdefault(j["id"], p["fecha"])
    descansos = [_dias(f, hasta) for f in ultima.values()]
    salida["descanso_habituales_dias"] = round(sum(descansos) / len(descansos), 1) if descansos else None
    salida["habituales_detalle"], salida["ausencias"] = ausencias(partidos, con, habituales, veces)
    return salida


def ausencias(partidos, con, habituales, veces):
    """(lo que pesa cada habitual, los que no jugaron el ultimo partido de liga).
    'partidos': todos los del equipo (reciente primero); 'con': los de liga con alineacion."""
    ultimo = con[0]
    jugaron = {j["id"] for j in ultimo["jugadores"]}
    fichas = {}
    for p in con:
        for j in p["jugadores"]:
            f = fichas.setdefault(j["id"], {"n": j["n"], "lineas": Counter(), "min": 0, "sin_minuto": 0, "g": 0, "a": 0})
            f["lineas"].update([j["l"]] if j.get("l") else [])
            f["min"] += j.get("min") or 0
            f["sin_minuto"] += j.get("min") is None
            f["g"], f["a"] = f["g"] + j.get("g", 0), f["a"] + j.get("a", 0)
    posibles = sum(p.get("duracion") or 90 for p in con)
    con_dato = [p for p in partidos if p.get("jugadores")]
    todos = []
    for i in sorted(habituales, key=lambda i: (-veces[i], fichas[i]["n"])):
        f = fichas[i]
        seguidos = next((k for k, p in enumerate(con_dato) if any(j["id"] == i for j in p["jugadores"])), len(con_dato))
        todos.append({"n": f["n"], "linea": f["lineas"].most_common(1)[0][0] if f["lineas"] else None,
                      "titular": veces[i], "de": len(con), "minutos_pct": round(100 * f["min"] / posibles),
                      **({"minutos_sin_dato": f["sin_minuto"]} if f["sin_minuto"] else {}),
                      "goles": f["g"], "asistencias": f["a"], "partidos_seguidos_sin_jugar": seguidos, "id": i})
    filas = [f for f in todos if f["id"] not in jugaron]      # con su id: sirve para mirar despues si jugo el partido siguiente
    por_linea = Counter(f["linea"] for f in filas if f["linea"])
    return todos, {"partido": {"fecha": ultimo["fecha"], "competicion": ultimo.get("competicion"), "rival": ultimo.get("rival")},
            "motivo": "desconocido: ESPN no dice si fue lesion, sancion o descanso",
            "habituales": filas,
            "titulares_equivalentes": round(sum(f["minutos_pct"] for f in filas) / 100, 1),
            "por_linea": dict(por_linea),
            "acumulacion": sorted(l for l, n in por_linea.items() if n >= ACUMULACION),
            "expulsados": [j["n"] for j in ultimo["jugadores"] if j.get("r")],
            "expulsados_id": [j["id"] for j in ultimo["jugadores"] if j.get("r")]}


def enriquecer(forma, datos):
    """Pone en cada ficha de 'forma' su bloque 'rotacion'. Devuelve (con dato, sin dato)."""
    marcadores, guardados = datos.get("marcadores") or {}, datos.get("partidos") or {}
    bien = mal = 0
    for f in (forma.get("partidos") or {}).values():
        for lado in ("local", "visitante"):
            ficha = f.get(lado) or {}
            if ficha.get("estado") != "ok":
                continue
            partidos = []
            for p in partidos_de_ficha(ficha):
                g = guardados.get(buscar_evento(marcadores, p) or "") or {}
                partidos.append({**p, "jugadores": (g.get("equipos") or {}).get(p["equipo"]), "duracion": g.get("duracion")})
            if not ficha.get("nombre_espn"):
                ficha["rotacion"] = {"estado": "datos_insuficientes", "motivo": "no se sabe como llama ESPN a este equipo"}
            else:
                ficha["rotacion"] = rotacion(partidos, f.get("fecha"))
            bien, mal = bien + (ficha["rotacion"]["estado"] == "ok"), mal + (ficha["rotacion"]["estado"] != "ok")
    forma.setdefault("fuentes", {})["alineaciones"] = FUENTE
    return bien, mal
