"""Ficha deportiva de cada equipo de la jornada: clasificacion, forma y descanso (22/12/2026).

Por que existe: la J32 es entera de futbol britanico y la ficha de cada partido no decia
ni en que puesto va cada equipo ni que ha hecho en sus ultimos partidos. El repo solo
tenia clasificacion de Primera y Segunda; el motor marcaba esos partidos como
"calidad media_baja" con un historial de siete partidos.

Que guarda:
- data/memoria_ia/ligas_extranjeras/<temporada>.json: clasificacion y TODOS los
  resultados de liga de cada liga extranjera con equipos en la jornada, y las copas
  nacionales de las tres ultimas semanas ("copas").
- data/memoria_ia/forma_equipos.json: por partido de la jornada (1 a 14 y el pleno),
  la ficha de cada equipo: puesto, puntos, ultimos cinco, ultimos cinco en casa del
  local y fuera del visitante, su ultimo partido en cualquier competicion, los dias de
  descanso y los partidos de copa o de Europa de las dos ultimas semanas. La lee la portada.

De donde sale:
- Ligas extranjeras y copas: marcador publico de ESPN (gratis, sin clave; el mismo de
  actualizar_europa.py). Solo admite un dia por consulta: el fichero recuerda los dias
  ya consultados y cada ejecucion pide los nuevos y repite los tres ultimos.
- Primera y Segunda: clasificacion oficial y calendario que ya estan en el repo.
- Europa: data/memoria_ia/europa/ (actualizar_europa.py).

Ademas (22/12/2026, a propuesta de Codex), al terminar:
- alineaciones_equipos.py anade a cada ficha 'rotacion': habituales, titulares entre semana,
  minutos en 7 y 14 dias y descanso de los jugadores.
- contraste_resultados.py anade 'contraste': los mismos resultados de liga vistos en una
  segunda fuente independiente (football-data.co.uk).
- data/memoria_ia/fichas_pre_cierre/<temporada>/jornada_N.json: la foto de las fichas
  antes del cierre, que ya no se toca despues.

SOLO INFORMA: no pesa en ninguna probabilidad ni mueve ningun signo.
"""
import json
import re
import sys
import time
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

import actualizar_europa as ae
import cronologia_jornadas as cj
from ficha_europea import cargar_europa, clave_europea, no_es_primer_equipo

ROOT = Path(__file__).resolve().parent
DATA = ROOT / "data"
DIRECTORIO = DATA / "memoria_ia" / "ligas_extranjeras"
PREDICCION = DATA / "predicciones" / "ultima_prediccion.json"
JORNADAS = DATA / "jornadas"
SALIDA = DATA / "memoria_ia" / "forma_equipos.json"
FOTOS = DATA / "memoria_ia" / "fichas_pre_cierre"
LIGAS = {
    "eng.1": "Premier League", "eng.2": "Championship", "sco.1": "Premiership de Escocia",
    "ita.1": "Serie A", "ger.1": "Bundesliga", "fra.1": "Ligue 1", "por.1": "Liga de Portugal",
    "ned.1": "Eredivisie",
}
ESPANA = {
    "esp.1": {"nombre": "Primera División", "tabla": "primera", "calendario": "calendario_primera.json"},
    "esp.2": {"nombre": "Segunda División", "tabla": "segunda", "calendario": "calendario_segunda.json"},
}
LIGA_DE_COMPETICION = {"primera_division": "esp.1", "segunda_division": "esp.2"}
COMPETICION_EXTRANJERA = "liga_extranjera"
# Copas nacionales por pais (codigos del marcador de ESPN comprobados el 22/12/2026). El
# nombre de cada una se toma de la propia fuente.
COPAS = {"eng": ("eng.fa", "eng.league_cup"), "sco": ("sco.tennents", "sco.cis"),
         "esp": ("esp.copa_del_rey", "esp.super_cup")}
# Estado del partido en ESPN -> (hubo prorroga, hubo penaltis). Lo demas no es un partido acabado.
FINALES = {"STATUS_FULL_TIME": (False, False), "STATUS_FINAL": (False, False),
           "STATUS_FINAL_AET": (True, False), "STATUS_FINAL_PEN": (True, True)}
REPETIR_ULTIMOS_DIAS = 3
DIAS_COPAS = 21
DIAS_RECIENTES = 14
ULTIMOS = 5
FUENTE = "marcador publico de ESPN (site.api.espn.com), sin clave"
FUENTE_ESPANA = "clasificacion oficial y calendario del repositorio"


def _json(ruta):
    try:
        return json.loads(Path(ruta).read_text(encoding="utf-8"))
    except Exception:
        return {}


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


def partidos_de_copa(datos):
    """Partidos ACABADOS de un marcador de copa, tambien los de prorroga y penaltis:
    [{fecha, local, visitante, gl, gv, prorroga, penaltis, gana}]. El marcador es el del
    final del partido (con la prorroga); 'gana' dice quien pasa cuando la fuente lo marca."""
    salida = []
    for ev in (datos or {}).get("events") or []:
        for comp in ev.get("competitions") or []:
            nombre = ((comp.get("status") or {}).get("type") or {}).get("name")
            if nombre not in FINALES:
                continue
            lados = {c.get("homeAway"): c for c in comp.get("competitors") or []}
            if "home" not in lados or "away" not in lados:
                continue
            try:
                gl, gv = int(lados["home"].get("score")), int(lados["away"].get("score"))
            except (TypeError, ValueError):
                continue
            gana = "local" if lados["home"].get("winner") else ("visitante" if lados["away"].get("winner") else None)
            salida.append({"fecha": str(ev.get("date") or "")[:10],
                           "local": (lados["home"].get("team") or {}).get("displayName", ""),
                           "visitante": (lados["away"].get("team") or {}).get("displayName", ""),
                           "gl": gl, "gv": gv, "prorroga": FINALES[nombre][0], "penaltis": FINALES[nombre][1], "gana": gana})
    return salida


def datos_espana(data=None):
    """Primera y Segunda con la misma forma que las ligas de ESPN, desde los ficheros del repo.
    Los nombres son los del calendario; la tabla se casa con ellos ('Tenerife' -> 'CD Tenerife')."""
    data = Path(data or DATA)
    tablas = _json(data / "clasificaciones_oficiales.json")
    salida = {}
    for codigo, cfg in ESPANA.items():
        cal = _json(data / cfg["calendario"])
        todos = [p for j in cal.get("jornadas") or [] for p in j.get("partidos") or [] if p.get("local") and p.get("visitante")]
        equipos = sorted({p[lado] for p in todos for lado in ("local", "visitante")})
        partidos = []
        for p in todos:
            m = re.fullmatch(r"\s*(\d+)\s*-\s*(\d+)\s*", str(p.get("resultado") or ""))
            if p.get("estado") == "Jugado" and m and p.get("fecha"):
                partidos.append({"fecha": str(p["fecha"])[:10], "local": p["local"], "visitante": p["visitante"],
                                 "gl": int(m[1]), "gv": int(m[2])})
        tabla = []
        for f in tablas.get(cfg["tabla"]) or []:
            nombre = f.get("equipo")
            suyos = [nombre] if nombre in equipos else [e for e in equipos if cj.mismo_equipo(nombre, e)]
            try:
                if len(suyos) == 1:
                    tabla.append({"equipo": suyos[0], "pos": int(f["posicion"]), "pts": int(f["puntos"]), "pj": int(f["pj"]),
                                  "g": int(f["g"]), "e": int(f["e"]), "p": int(f["p"]), "gf": int(f["gf"]), "gc": int(f["gc"])})
            except (KeyError, TypeError, ValueError):
                continue
        salida[codigo] = {"nombre": cfg["nombre"], "fuente": FUENTE_ESPANA, "partidos": partidos,
                          "clasificacion": sorted(tabla, key=lambda x: x["pos"]),
                          "clasificacion_capturada_en": tablas.get("actualizado_en")}
    return salida


def con_espana(datos, data=None):
    """Los datos de ESPN mas Primera y Segunda del repo, cada una con como la llama ESPN."""
    espana = datos_espana(data)
    for codigo, c in espana.items():
        c["nombres_espn"] = nombres_espn(c["clasificacion"], ((datos or {}).get("tablas_espn") or {}).get(codigo))
    return {**(datos or {}), "competiciones": {**((datos or {}).get("competiciones") or {}), **espana}}


def _unico(lista):
    return lista[0] if len(lista) == 1 else None


def buscar_equipo(nombre, datos, liga=None):
    """(codigo de liga, nombre en la fuente) o (None, None). Por nombre igual; si no, por nombre
    contenido ('Newcastle' en 'Newcastle United'); si no, por el emparejado del repo
    ('R. Sociedad B'). Siempre con UN solo candidato: 'Dundee' es el Dundee y no el Dundee
    United porque el nombre igual manda. Con 'liga' solo se busca en esa (un filial que juega
    en Segunda es un equipo de Segunda); sin ella, femeninos y filiales no se buscan."""
    if not nombre or (liga is None and no_es_primer_equipo(nombre)):
        return None, None
    k = clave_europea(nombre)
    todos = [(codigo, f["equipo"]) for codigo, c in ((datos or {}).get("competiciones") or {}).items()
             if (codigo == liga if liga else codigo in LIGAS or codigo in ESPANA) for f in c.get("clasificacion") or []]
    iguales = [x for x in todos if x[1] == nombre] or [x for x in todos if k and clave_europea(x[1]) == k]
    if iguales:
        return _unico(iguales) or (None, None)
    palabras = set(k.split())
    contenidos = [x for x in todos if palabras and palabras <= set(clave_europea(x[1]).split())]
    if contenidos:
        return _unico(contenidos) or (None, None)
    return _unico([x for x in todos if x[0] in ESPANA and cj.mismo_equipo(nombre, x[1])]) or (None, None)


def nombre_en_espn(nombre, candidatos):
    """Como llama ESPN (copas, Europa) a un equipo, entre 'candidatos': solo por nombre igual
    una vez quitados los adornos. Por nombre contenido no: 'Deportivo' esta en 'Deportivo
    Alaves' y es el de La Coruna. Los filiales no juegan copas: no se buscan."""
    if no_es_primer_equipo(nombre):
        return None
    k = clave_europea(nombre)
    return _unico(sorted({c for c in candidatos if k and clave_europea(c) == k}))


def nombres_espn(tabla, tabla_espn):
    """{nombre del calendario: nombre en ESPN} de una liga espanola, a partir de las dos
    clasificaciones. Candidatos por nombre igual, contenido en cualquier sentido o por el
    emparejado del repo; si hay varios decide la fila con los mismos partidos, puntos y goles,
    y despues se descarta el que ya es de otro ('Deportivo' no es el Alaves si el Alaves
    tiene 'Alavés'). Solo se devuelven los que quedan con UN candidato."""
    def cifras(f):
        return tuple(f.get(k) for k in ("pj", "pts", "gf", "gc"))
    cand = {}
    for o in tabla or []:
        ko, po = clave_europea(o["equipo"]), set(clave_europea(o["equipo"]).split())
        iguales = [e for e in tabla_espn or [] if clave_europea(e["equipo"]) == ko]
        lista = iguales or [e for e in tabla_espn or [] if set(clave_europea(e["equipo"]).split()) <= po
                            or po <= set(clave_europea(e["equipo"]).split()) or cj.mismo_equipo(o["equipo"], e["equipo"])]
        if len(lista) > 1 and len([e for e in lista if cifras(e) == cifras(o)]) == 1:
            lista = [e for e in lista if cifras(e) == cifras(o)]
        cand[o["equipo"]] = [e["equipo"] for e in lista]
    cambio = True
    while cambio:
        cambio = False
        fijos = {v[0] for v in cand.values() if len(v) == 1}
        for k, v in cand.items():
            if len(v) > 1 and any(x in fijos for x in v):
                cand[k], cambio = [x for x in v if x not in fijos], True
    return {k: v[0] for k, v in cand.items() if len(v) == 1}


def dias_pendientes(consultados, hoy, inicio):
    """Dias entre 'inicio' y 'hoy' sin consultar, mas los ultimos (un partido pudo
    consultarse antes de acabar). En una liga se juega cualquier dia de la semana."""
    hechos, salida, d = set(consultados or []), [], inicio
    while d <= hoy:
        if (hoy - d).days < REPETIR_ULTIMOS_DIAS or d.isoformat() not in hechos:
            salida.append(d)
        d += timedelta(days=1)
    return salida


def _pedir_dias(c, codigo, dias, pedir, pausa, leer, con_nombre=False):
    fallos = 0
    for d in dias:
        try:
            datos = pedir(f"{ae.BASE}/site/v2/sports/soccer/{codigo}/scoreboard", {"dates": d.strftime("%Y%m%d")})
        except Exception as e:
            fallos += 1
            print(f"  {c['nombre']} {d}: {e}")
            if fallos >= 5:
                break
            continue
        if con_nombre and ((datos or {}).get("leagues") or [{}])[0].get("name"):
            c["nombre"] = datos["leagues"][0]["name"]
        c["partidos"] = ae.fusionar(c.get("partidos") or [], [{k: v for k, v in p.items() if k != "fase"} for p in leer(datos)])
        if d.isoformat() not in c["dias_consultados"]:
            c["dias_consultados"].append(d.isoformat())
        time.sleep(pausa)
    c["dias_consultados"].sort()
    return fallos


def actualizar(equipos, paises=(), hoy=None, directorio=None, pedir=ae._pedir, pausa=ae.PAUSA_S):
    """Refresca la clasificacion de las ligas extranjeras y los resultados de las que tienen
    algun equipo de 'equipos', y las copas de sus paises y de 'paises'. Devuelve (datos, resumen)."""
    hoy = hoy or datetime.now(timezone.utc).date()
    temporada = ae.temporada_de(hoy)
    inicio = date(int(temporada[:4]), 7, 25)
    datos = ae.cargar(temporada, directorio or DIRECTORIO)  # sin esto leeria el fichero de las copas europeas
    datos.update({"temporada": temporada, "fuente": FUENTE})
    comps = datos.setdefault("competiciones", {})
    resumen = {}
    if equipos:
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
    if "esp" in paises:  # como llama ESPN a los de Primera y Segunda, para casar sus copas
        for codigo in ESPANA:
            try:
                tabla = clasificacion_de(pedir(f"{ae.BASE}/v2/sports/soccer/{codigo}/standings", {"season": temporada[:4]}))
                if tabla:
                    datos.setdefault("tablas_espn", {})[codigo] = tabla
            except Exception as e:
                print(f"  {ESPANA[codigo]['nombre']} (nombres ESPN): {e}")
            time.sleep(pausa)
    con_equipo = {buscar_equipo(e, datos)[0] for e in equipos} - {None}
    for codigo in sorted(con_equipo):
        c = comps[codigo]
        fallos = _pedir_dias(c, codigo, dias_pendientes(c.get("dias_consultados"), hoy, inicio), pedir, pausa, ae.partidos_de_marcador)
        resumen[c["nombre"]] = (len(c["partidos"]), len(c.get("clasificacion") or []), fallos)
    copas = datos.setdefault("copas", {})
    for pais in sorted({c.split(".")[0] for c in con_equipo} | set(paises)):
        for codigo in COPAS.get(pais, ()):
            c = copas.setdefault(codigo, {"nombre": codigo, "dias_consultados": [], "partidos": []})
            dias = dias_pendientes(c.get("dias_consultados"), hoy, hoy - timedelta(days=DIAS_COPAS))
            fallos = _pedir_dias(c, codigo, dias, pedir, pausa, partidos_de_copa, con_nombre=True)
            resumen[c["nombre"]] = (len(c["partidos"]), 0, fallos)
    datos["actualizado_en"] = datetime.now(timezone.utc).isoformat(timespec="seconds")
    destino = ae.ruta(temporada, directorio or DIRECTORIO)
    destino.parent.mkdir(parents=True, exist_ok=True)
    destino.write_text(json.dumps(datos, ensure_ascii=False, indent=1) + "\n", encoding="utf-8", newline="\n")
    return datos, resumen


def _fila(p, equipo, competicion=None):
    casa = p["local"] == equipo
    gf, gc = (p["gl"], p["gv"]) if casa else (p["gv"], p["gl"])
    fila = {"fecha": p["fecha"], "casa": casa, "rival": p["visitante"] if casa else p["local"],
            "gf": gf, "gc": gc, "r": "V" if gf > gc else ("E" if gf == gc else "D")}
    if competicion:
        fila["competicion"] = competicion
        if p.get("prorroga"):
            fila["prorroga"] = True
        if p.get("penaltis"):
            fila.update({"penaltis": True, **({"pasa": p["gana"] == ("local" if casa else "visitante")} if p.get("gana") else {})})
    return fila


def _balance(filas):
    return {"pj": len(filas), "g": sum(f["r"] == "V" for f in filas), "e": sum(f["r"] == "E" for f in filas),
            "p": sum(f["r"] == "D" for f in filas), "gf": sum(f["gf"] for f in filas), "gc": sum(f["gc"] for f in filas)}


def otros_partidos(nombre, en_fuente, datos, europa, hasta=None):
    """Partidos de copa y de Europa del equipo, del mas reciente al mas antiguo.
    'en_fuente' es su nombre en ESPN si se conoce."""
    torneos = list(((datos or {}).get("copas") or {}).items()) + list(((europa or {}).get("competiciones") or {}).items())
    filas = []
    for codigo, t in torneos:
        nombres = {p[lado] for p in t.get("partidos") or [] for lado in ("local", "visitante")}
        suyo = en_fuente if en_fuente in nombres else nombre_en_espn(nombre, nombres)
        if suyo:  # 'codigo' y 'equipo_fuente' sirven para buscar despues la alineacion de ese partido
            filas.extend({**_fila(p, suyo, t.get("nombre")), "codigo": codigo, "equipo_fuente": suyo} for p in t.get("partidos") or []
                         if suyo in (p["local"], p["visitante"]) and (not hasta or p["fecha"] < hasta))
    return sorted(filas, key=lambda f: f["fecha"], reverse=True)


def _dias(desde, hasta):
    try:
        return (date.fromisoformat(hasta) - date.fromisoformat(desde)).days
    except (TypeError, ValueError):
        return None


def ficha_equipo(nombre, lado, datos, hasta=None, liga=None, europa=None):
    """Ficha de un equipo con lo jugado ANTES de 'hasta' (fecha ISO de su partido): despues de
    jugarse, la ficha no debe ensenar el propio partido como 'ultimo'."""
    codigo, en_fuente = buscar_equipo(nombre, datos, liga)
    if not codigo:
        return {"equipo": nombre, "estado": "sin_fuente"}
    c = datos["competiciones"][codigo]
    tabla = c.get("clasificacion") or []
    puesto = next((f for f in tabla if f["equipo"] == en_fuente), {})
    jugados = sorted((p for p in c.get("partidos") or [] if en_fuente in (p["local"], p["visitante"])
                      and (not hasta or p["fecha"] < hasta)), key=lambda p: p["fecha"], reverse=True)
    filas = [_fila(p, en_fuente) for p in jugados]
    suyas = [f for f in filas if f["casa"] == (lado == "local")]
    # Primera y Segunda salen del repo: su nombre en ESPN solo se sabe si las dos tablas casan.
    en_espn = (c.get("nombres_espn") or {}).get(en_fuente) if codigo in ESPANA else en_fuente
    otros = otros_partidos(nombre, en_espn or en_fuente, datos, europa, hasta)
    ultimo = max([{**f, "competicion": c.get("nombre")} for f in filas[:1]] + otros[:1], key=lambda f: f["fecha"], default=None)
    desde = (date.fromisoformat(hasta) - timedelta(days=DIAS_RECIENTES)).isoformat() if hasta else None
    return {
        "equipo": nombre, "estado": "ok", "nombre_fuente": en_fuente, "nombre_espn": en_espn, "liga": c.get("nombre"), "codigo": codigo,
        "fuente": c.get("fuente") or FUENTE,
        "pos": puesto.get("pos"), "de": len(tabla), **{k: puesto.get(k) for k in ("pts", "pj", "g", "e", "p", "gf", "gc")},
        "clasificacion_capturada_en": c.get("clasificacion_capturada_en"),
        "partidos_en_fuente": len(filas),
        # La clasificacion puede ir por delante de 'hasta' una vez empezada la jornada.
        "cuadra_con_clasificacion": len(filas) == puesto.get("pj"),
        "balance": _balance(filas),
        "ultimos": filas[:ULTIMOS],
        "en_su_campo": {"donde": "casa" if lado == "local" else "fuera", "balance": _balance(suyas), "ultimos": suyas[:ULTIMOS]},
        "ultimo_partido": ultimo,
        "descanso_dias": _dias(ultimo["fecha"], hasta) if ultimo and hasta else None,
        "otros_recientes": [f for f in otros if desde and f["fecha"] >= desde],
    }


def _partidos_de(prediccion):
    partidos = [p for p in prediccion.get("partidos") or [] if isinstance(p.get("num"), int) and 1 <= p["num"] <= 14]
    pleno = prediccion.get("pleno15") or prediccion.get("pleno_al_15")
    if isinstance(pleno, dict) and pleno.get("local"):
        partidos = partidos + [{**pleno, "num": 15}]
    return partidos


def competiciones_y_fechas(prediccion, jornada):
    """({num: competicion}, {num: fecha ISO}) del fichero de la jornada, solo si es la misma
    jornada (mismos equipos): el fichero puede ser del mismo numero de otra temporada."""
    import publicar_disponibilidad as disp
    comp = disp.competiciones_de(jornada, _partidos_de(prediccion))
    por_num = {p.get("num"): p for p in (jornada or {}).get("partidos") or []}
    if isinstance((jornada or {}).get("pleno15"), dict):
        por_num[15] = jornada["pleno15"]
    fechas = {n: str(por_num[n].get("fecha"))[:10] for n in comp
              if re.fullmatch(r"\d{4}-\d{2}-\d{2}", str(por_num[n].get("fecha"))[:10])}
    return comp, fechas


def construir_forma(prediccion, datos, competiciones=None, fechas=None, europa=None, ahora=None):
    ahora = ahora or datetime.now(timezone.utc)
    competiciones, fechas = competiciones or {}, fechas or {}
    primer_dia = min(fechas.values()) if fechas else None
    filas = {}
    for p in _partidos_de(prediccion):
        comp = competiciones.get(p["num"])
        hasta = fechas.get(p["num"]) or primer_dia
        filas[str(p["num"])] = {"fecha": fechas.get(p["num"]), **{
            lado: ficha_equipo(p.get(lado), lado, datos, hasta, LIGA_DE_COMPETICION.get(comp), europa)
            for lado in ("local", "visitante")}}
    return {
        "jornada": prediccion.get("jornada"),
        "generado_en": ahora.replace(microsecond=0).isoformat(),
        "fuentes": {"ligas_extranjeras_y_copas": FUENTE, "primera_y_segunda": FUENTE_ESPANA,
                    "europa": "data/memoria_ia/europa (actualizar_europa.py)"},
        "nota": ("Puesto, puntos y ultimos partidos de LIGA de cada equipo, con lo jugado antes de su partido; ultimo "
                 "partido en cualquier competicion, dias de descanso y copas o Europa de las dos ultimas semanas. 'rotacion' "
                 "(alineaciones_equipos.py) y 'contraste' (contraste_resultados.py) se anaden despues si hay datos. "
                 "'sin_fuente' significa que no se ha encontrado el equipo, no que no haya jugado. "
                 "SOLO INFORMA: no pesa en ninguna probabilidad."),
        "partidos": filas,
    }


def completar(forma, datos):
    """Anade a las fichas las rotaciones (alineaciones de ESPN) y el contraste de resultados con
    una segunda fuente. Cada parte es independiente: si una falla, la ficha sale sin ella."""
    lineas = []
    try:
        import alineaciones_equipos as al
        guardadas, r = al.actualizar(forma)
        bien, mal = al.enriquecer(forma, guardadas)
        lineas.append(f"Alineaciones: {r['partidos']} partidos, {r['resumenes_pedidos']} descargados ahora, "
                      f"{r['sin_identificador']} sin localizar; rotaciones de {bien} equipos, {mal} con datos insuficientes.")
    except Exception as e:
        lineas.append(f"Alineaciones: no se han podido completar ({e}).")
    try:
        import contraste_resultados as cr
        lineas.append(cr.enriquecer(forma, datos))
    except Exception as e:
        lineas.append(f"Contraste de resultados: no se ha podido hacer ({e}).")
    return lineas


def guardar_foto(forma, jornada, ahora=None, directorio=None, ruta_cierres=None):
    """Copia de las fichas tal como estaban ANTES del cierre, para medir despues si rotaciones,
    descanso y senales ayudan frente a las cuotas. Pasado el cierre no se toca: una ficha
    rehecha con lo que se supo despues no mide nada."""
    import cierre_ventas
    import guardar_snapshot_prediccion as gs
    ahora = ahora or datetime.now(timezone.utc)
    inicio = gs.primer_inicio_jornada(jornada or {})
    if not inicio:
        return "Foto de las fichas: no se guarda (no se sabe cuando empieza la jornada)."
    limite = cierre_ventas.corte(forma.get("jornada"), inicio, ruta_cierres)
    if ahora >= limite:
        return f"Foto de las fichas: no se toca, la J{forma.get('jornada')} cerro el {limite.isoformat(timespec='minutes')}."
    destino = Path(directorio or FOTOS) / ae.temporada_de(inicio.date()) / f"jornada_{forma.get('jornada')}.json"
    destino.parent.mkdir(parents=True, exist_ok=True)
    foto = {**forma, "foto_tomada_en": ahora.replace(microsecond=0).isoformat(), "cierre": limite.isoformat(timespec="minutes"),
            "cierre_es": "cierre de ventas" if limite < inicio else "primer partido"}
    destino.write_text(json.dumps(foto, ensure_ascii=False, indent=1) + "\n", encoding="utf-8", newline="\n")
    return f"Foto de las fichas guardada antes del cierre ({foto['cierre_es']}, {foto['cierre']})."


def equipos_extranjeros(prediccion, competiciones):
    return [p[lado] for p in _partidos_de(prediccion) if competiciones.get(p["num"]) == COMPETICION_EXTRANJERA
            for lado in ("local", "visitante") if p.get(lado)]


def main():
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    prediccion = _json(PREDICCION)
    if not prediccion.get("partidos"):
        print("Forma de equipos: sin prediccion, no se hace nada.")
        return 0
    jornada = _json(JORNADAS / f"jornada_{prediccion.get('jornada')}.json")
    comp, fechas = competiciones_y_fechas(prediccion, jornada)
    equipos = equipos_extranjeros(prediccion, comp)
    paises = ("esp",) if any(c in LIGA_DE_COMPETICION for c in comp.values()) else ()
    datos, resumen = actualizar(equipos, paises)
    datos = con_espana(datos)
    forma = construir_forma(prediccion, datos, comp, fechas, cargar_europa())
    for linea in completar(forma, datos):
        print(linea)
    SALIDA.write_text(json.dumps(forma, ensure_ascii=False, indent=1) + "\n", encoding="utf-8", newline="\n")
    print(guardar_foto(forma, jornada if fechas else {}))
    fichas = [f[lado] for f in forma["partidos"].values() for lado in ("local", "visitante")]
    for nombre, (n, t, fallos) in resumen.items():
        print(f"{nombre}: {n} partidos" + (f", clasificacion de {t} equipos" if t else "") + (f", {fallos} consultas fallidas" if fallos else ""))
    print(f"Forma J{forma['jornada']}: {sum(f['estado'] == 'ok' for f in fichas)} de {len(fichas)} equipos con ficha; "
          f"{sum(1 for f in fichas if f['estado'] == 'ok' and not f['cuadra_con_clasificacion'])} no cuadran con la clasificacion.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
