"""Que se vio, que se dejo fuera y que habria costado cubrirlo: registro ANTES del cierre.

Por que existe (Marc, 11/12/2026, sobre una propuesta externa: "¿esto lo hace la web?").
La foto pre-cierre guarda lo que dijo la web, pero no el boleto que de verdad se va a
jugar ni, signo a signo, lo que ese boleto deja fuera. Sin eso, al cerrar la jornada no
se puede distinguir "la vimos y no la pagamos" de "cubrirla habria costado otro acierto".

Que guarda `registrar` (antes del cierre; despues se niega):
  - el boleto acordado, el pleno y el Elige 8 (este se evalua aparte);
  - por cada signo dejado fuera con 20 % o mas en las cuotas: las cuotas del partido, si
    estaba nombrado (por la web o a mano, con su motivo de futbol, fuente y hora), cuantas
    bajas tenia cada equipo, y el cambio AL MISMO PRECIO que lo habria cubierto: que
    signo entra, de que partido sale otro y cuanto mueve la probabilidad de 14.

Que hace `evaluar` cuando hay resultados: dice si el signo dejado fuera salio y que
habria hecho ese cambio con el boleto real: aciertos ganados, aciertos perdidos y si
habria dado los 14.

Que guarda `observar` (16/12/2026): lo que se ve de un partido -una rotacion, una baja- con su
fuente, su hora y los signos que sugiere, aunque el signo este al 5 %, ya cubierto o sin cuotas.
Va a su propio fichero (observaciones_partido.py) y `registrar` lo copia junto al boleto. El
20 % solo decide que alternativas se listan, no que se guarda.

SOLO ARCHIVO Y MEDIDA. No toca probabilidades ni signos.

PREGUNTA ESCRITA ANTES DE TENER DATOS (11/12/2026): los cambios al mismo precio para
cubrir un signo NOMBRADO, ¿ganan mas aciertos de los que pierden? Se mira con 30 cambios
nombrados evaluados. Si ganan al menos 20 de 30 (binomial p = 0,049), se propone a Marc
aplicarlos; con cualquier otro resultado se sigue colocando por probabilidad. Es UNA
pregunta; los cambios no nombrados son descripcion.
"""
import argparse
import json
import sys
from datetime import datetime, timezone
from pathlib import Path

import observaciones_partido as op
import revisar_boleto as rb

ROOT = Path(__file__).resolve().parent
DATA = ROOT / "data"
DIR_REGISTROS = DATA / "memoria_ia" / "decisiones_boleto"
MARCADOR = DATA / "memoria_ia" / "marcador_decisiones.json"
PREDICCION = DATA / "predicciones" / "ultima_prediccion.json"
FOTOS = DATA / "backtesting" / "pre_cierre"
S = ("1", "X", "2")
UMBRAL_ALTERNATIVA = 0.20
CRITERIO = {
    "escrito_el": "2026-12-11",
    "pregunta": "Los cambios al mismo precio para cubrir un signo NOMBRADO, ¿ganan mas aciertos de los que pierden?",
    "cuando": "con 30 cambios nombrados evaluados (los que no mueven ningun acierto no cuentan)",
    "decision": {"proponerlo_a_marc": "ganan al menos 20 de 30 (binomial p = 0,049)",
                 "seguir_por_probabilidad": "cualquier otro resultado"},
}


# 12/12/2026 (Marc, sobre una nota externa: "¿la web ya hace esto?"). Faltaba medir si una
# INFORMACION concreta (una baja, una rotacion, una corazonada) ayuda a elegir mejor: se
# guarda el boleto de SOLO CUOTAS con la misma estructura y, signo a signo, en que se
# aparta de el el boleto real y por que. Pregunta escrita antes de tener datos:
CRITERIO_INFORMACION = {
    "escrito_el": "2026-12-12",
    "pregunta": ("Los signos que entran en el boleto real por una informacion (y no estan en el de solo cuotas "
                 "al mismo precio), ¿salen mas de lo que dicen sus cuotas?"),
    "cuando": "con 40 partidos con signos entrados por informacion y evaluados (los signos de un mismo partido cuentan una vez)",
    "decision": {"candidata": "z >= 1,64 (salieron frente a suma de sus cuotas, una cola) Y el boleto real suma mas aciertos que el de solo cuotas",
                 "no_es_regla": "z >= 1,64 pero el boleto real no gana aciertos: lo que se quita para pagar cuesta mas",
                 "cerrar_como_ruido": "cualquier otro resultado"},
    "revisado_el": "2026-12-12, antes de tener datos: unidad = partido y exigencia de saldo de aciertos (revision externa)",
    "nota": "Se registra tambien cuantas veces llega a 14 cada boleto.",
}


def boleto_solo_cuotas(prediccion, signos):
    """El boleto que mas sube el 14 con la MISMA estructura, segun la tabla publicada
    (optimizador_boleto.meta_14.por_estructura). None si no esta."""
    t, d = sum(1 for s in signos if len(s) == 3), sum(1 for s in signos if len(s) == 2)
    fila = ((((prediccion.get("optimizador_boleto") or {}).get("meta_14") or {}).get("por_estructura") or {}).get(f"{t}T+{d}D")) or {}
    try:
        return rb.normalizar_signos(str(fila.get("signos") or "").split()) if fila.get("signos") else None
    except Exception:
        return None


def ficha_elige8(signos, nums, vara):
    apuestas, p = 1, 1.0
    for n in nums:
        apuestas *= len(signos[n - 1])
        p *= sum(vara[n - 1][c] for c in signos[n - 1])
    return {"partidos": sorted(nums), "apuestas": apuestas, "coste_eur": round(apuestas * 0.5, 2), "p_8de8": round(p, 6)}


def elige8_de_la_web(signos_web, vara, apuestas):
    """El Elige 8 que la web elegiria SOLA sobre su boleto, con el mismo numero de apuestas
    que el real (Marc, 12/12/2026: "la misma cantidad... y elige 8 en caso de que se haga"):
    los 8 partidos con mas probabilidad de 8 de 8 cuyo producto de signos da ese numero."""
    from itertools import combinations
    mejor = None
    for nums in combinations(range(1, 15), 8):
        ficha = ficha_elige8(signos_web, nums, vara)
        if ficha["apuestas"] == apuestas and (mejor is None or ficha["p_8de8"] > mejor["p_8de8"]):
            mejor = ficha
    return mejor


def _json(ruta, defecto=None):
    try:
        return json.loads(Path(ruta).read_text(encoding="utf-8"))
    except Exception:
        return defecto


def _hora(texto):
    try:
        h = datetime.fromisoformat(str(texto).replace("Z", "+00:00"))
        return h if h.tzinfo else h.replace(tzinfo=timezone.utc)
    except Exception:
        return None


def _p14(signos, probs):
    p = 1.0
    for s, q in zip(signos, probs):
        p *= sum(q[c] for c in s)
    return p


def partidos_y_consenso(prediccion):
    partidos = {p["num"]: p for p in prediccion.get("partidos") or [] if isinstance(p.get("num"), int) and 1 <= p["num"] <= 14}
    return partidos, [rb.probs_mercado(partidos[n])[0] if n in partidos else None for n in range(1, 15)]


def cuotas_reales(prediccion):
    """(14 ternas, fuente) de la columna real de Losilla para la jornada publicada, o
    (None, motivo). Es la vara de la tarjeta 'A por 14'; el consenso es la del revisor."""
    try:
        import optimizador_boleto as ob
        import publicar_optimizador_boleto as pub
        datos = ob.datos_jornada_actual()
        if datos.get("jornada") != prediccion.get("jornada"):
            return None, "consenso (las cuotas publicadas son de otra jornada)"
        cuotas, fuente = pub.probabilidades_de_referencia(datos)
        return (cuotas, fuente) if str(fuente).startswith("cuotas") else (None, "consenso (sin cuotas reales completas)")
    except Exception as exc:
        return None, f"consenso (sin cuotas reales: {type(exc).__name__})"


def _bajas(prediccion, num, lado):
    ficha = ((((prediccion.get("disponibilidad") or {}).get("partidos") or {}).get(str(num)) or {}).get(lado)) or {}
    return ficha.get("bajas_seguras") if ficha.get("fuente_bajas") not in (None, "sin_fuente") else None


def construir_registro(signos, prediccion, notas=None, elige8=None, pleno=None, corte=None, ahora=None,
                       cuotas=None, origen="acordado_en_chat", solo_cuotas=None, observaciones=None):
    """notas: {(num, signo): {"motivo", "fuente", "tipo"}} para lo nombrado a mano, este
    dentro o fuera del boleto. solo_cuotas: 14 signos del boleto de referencia con la misma
    estructura (por defecto, el de la tabla publicada). observaciones: las de
    observaciones_partido; se copian todas, pase lo que pase con sus signos."""
    ahora = ahora or datetime.now(timezone.utc)
    signos = rb.normalizar_signos(signos)
    notas = notas or {}
    partidos, consenso = partidos_y_consenso(prediccion)
    if cuotas is None:
        cuotas, fuente = cuotas_reales(prediccion)
    else:
        fuente = "cuotas (dadas por quien llama)"
    vara = cuotas or consenso
    # Sin cuotas de un partido el revisor usa un tercio por signo: aqui eso es 'no hay cuota'.
    con_cuota = [vara[n - 1] if cuotas or (n in partidos and rb.probs_mercado(partidos[n])[1] != "uniforme") else None
                 for n in range(1, 15)]
    vistas = op.relacionar(observaciones or [], signos, con_cuota, UMBRAL_ALTERNATIVA)
    nombrada_web = prediccion.get("sorpresa_nombrada") or {}
    dejados = []
    for n in range(1, 15):
        if n not in partidos or vara[n - 1] is None or len(signos[n - 1]) >= 3:
            continue
        for s in S:
            if s in signos[n - 1] or vara[n - 1][s] < UMBRAL_ALTERNATIVA:
                continue
            nota = notas.get((n, s)) or {}
            de_la_web = nombrada_web.get("num") == n and nombrada_web.get("signo") == s
            cambio = rb.cambio_mismo_precio(signos, partidos, n, s)
            fila = {
                "num": n, "partido": f"{partidos[n].get('local')} - {partidos[n].get('visitante')}",
                "jugado": signos[n - 1], "dejado_fuera": s,
                "cuotas": {k: round(v * 100, 1) for k, v in vara[n - 1].items()},
                "nombrado": bool(nota) or de_la_web,
                "nombrado_por": ("claude" if nota else "") + ("+web" if nota and de_la_web else "web" if de_la_web else ""),
                "bajas_seguras": {"local": _bajas(prediccion, n, "local"), "visitante": _bajas(prediccion, n, "visitante")},
                # Enlace, no nombramiento: 'nombrado' alimenta un criterio escrito el 11/12 y no cambia de significado.
                "observaciones": [o["id"] for o in vistas if o["num"] == n and s in o["signos_sugeridos"]],
            }
            if nota:
                fila["motivo"] = nota.get("motivo")
                fila["fuente_motivo"] = nota.get("fuente")
            if de_la_web:
                fila["senales_web"] = [x.get("texto") for x in nombrada_web.get("senales") or []]
            if cambio:
                fila["cambio_mismo_precio"] = {
                    "entra": s, "donante": cambio["donante"],
                    "partido_donante": f"{partidos[cambio['donante']].get('local')} - {partidos[cambio['donante']].get('visitante')}",
                    "sale": cambio["signo_que_sale"], "signos": cambio["signos"],
                    "p14_antes": round(_p14(signos, vara), 6), "p14_despues": round(_p14(cambio["signos"], vara), 6),
                }
            else:
                fila["cambio_mismo_precio"] = None      # no hay otra casilla del mismo tamano de la que quitar
            dejados.append(fila)
    columnas = 1
    for s in signos:
        columnas *= len(s)
    solo_cuotas = solo_cuotas or boleto_solo_cuotas(prediccion, signos)
    diferencias = []
    if solo_cuotas and all(vara[n - 1] is not None for n in range(1, 15)):
        for n in range(1, 15):
            for s in S:
                dentro, en_cuotas = s in signos[n - 1], s in solo_cuotas[n - 1]
                if dentro == en_cuotas:
                    continue
                nota = notas.get((n, s)) or {}
                diferencias.append({
                    "num": n, "partido": f"{partidos[n].get('local')} - {partidos[n].get('visitante')}", "signo": s,
                    "sentido": "entra" if dentro else "sale", "cuota": round(vara[n - 1][s] * 100, 1),
                    "tipo": nota.get("tipo") or ("sin_motivo_anotado" if dentro else "paga_el_cambio"),
                    "motivo": nota.get("motivo"), "fuente_motivo": nota.get("fuente")})
    return {
        "version": "1.0",
        "jornada": prediccion.get("jornada"),
        "guardado_en": ahora.replace(microsecond=0).isoformat(),
        "corte_utc": corte.isoformat() if corte else None,
        "antes_del_cierre": bool(corte and ahora < corte),
        "origen": origen,
        "prediccion_generada_en": prediccion.get("generado_en"),
        "fuente_probabilidad": fuente,
        "disponibilidad_leida_en": ((prediccion.get("disponibilidad") or {}).get("generado_en")),
        "boleto": {"signos": signos, "columnas": columnas, "coste_eur": round(columnas * rb.PRECIO_APUESTA, 2),
                   "p14": round(_p14(signos, vara), 6), "pleno15": pleno},
        "elige8": ({**ficha_elige8(signos, elige8, vara), "nota": "se evalua aparte; no entra en la comparacion de la Quiniela"}
                   if elige8 and len(elige8) == 8 and all(v is not None for v in vara) else None),
        "criterio": CRITERIO,
        "observaciones": vistas,
        # Todas las notas a mano, tambien las de signos que no llegan al umbral de la lista.
        "notas": [{"num": n, "signo": s, "cuota": round(con_cuota[n - 1][s] * 100, 1) if con_cuota[n - 1] else None,
                   "cubierto": s in signos[n - 1], **nota} for (n, s), nota in sorted(notas.items())],
        "dejados_fuera": dejados,
        "solo_cuotas": ({"signos": solo_cuotas, "p14": round(_p14(solo_cuotas, vara), 6),
                         "que_es": "el boleto que la web hace SOLA: el que mas sube el 14 con la misma estructura y solo las cuotas",
                         "pleno15": (prediccion.get("pleno15") or {}).get("pronostico_marcador"),
                         "elige8": (elige8_de_la_web(solo_cuotas, vara, ficha_elige8(signos, elige8, vara)["apuestas"])
                                    if elige8 and len(elige8) == 8 else None)} if solo_cuotas else None),
        "diferencias_con_solo_cuotas": diferencias,
        "criterio_informacion": CRITERIO_INFORMACION,
    }


def evaluar(registro, oficiales):
    """Que habria hecho cada cambio con el boleto real. oficiales: 14 signos."""
    signos = registro["boleto"]["signos"]
    aciertos = sum(1 for s, o in zip(signos, oficiales) if o in s)
    filas = []
    for d in registro.get("dejados_fuera") or []:
        salio = oficiales[d["num"] - 1] == d["dejado_fuera"]
        fila = {"num": d["num"], "partido": d["partido"], "dejado_fuera": d["dejado_fuera"], "nombrado": d["nombrado"], "salio": salio}
        c = d.get("cambio_mismo_precio")
        if c:
            pierde = oficiales[c["donante"] - 1] == c["sale"]
            con_cambio = sum(1 for s, o in zip(c["signos"], oficiales) if o in s)
            fila.update({"donante": c["donante"], "sale": c["sale"], "gana_un_acierto": salio, "pierde_un_acierto": pierde,
                         "saldo": int(salio) - int(pierde), "aciertos_con_cambio": con_cambio,
                         "habria_dado_14": con_cambio == 14 and aciertos < 14,
                         "habria_quitado_el_14": aciertos == 14 and con_cambio < 14})
        filas.append(fila)
    nombrados = [f for f in filas if f["nombrado"]]
    return {
        "jornada": registro.get("jornada"), "antes_del_cierre": registro.get("antes_del_cierre"),
        "aciertos_del_boleto": aciertos, "oficiales": list(oficiales),
        "nombrados_que_salieron": [f"P{f['num']} {f['dejado_fuera']}" for f in nombrados if f["salio"]],
        "vistas_y_no_pagadas": sum(1 for f in nombrados if f["salio"]),
        "salieron_sin_nombrar": [f"P{f['num']} {f['dejado_fuera']}" for f in filas if f["salio"] and not f["nombrado"]],
        "cambios": filas,
        "frente_a_solo_cuotas": _frente_a_solo_cuotas(registro, oficiales, aciertos),
    }


def _frente_a_solo_cuotas(registro, oficiales, aciertos):
    ref = (registro.get("solo_cuotas") or {}).get("signos")
    if not ref:
        return None
    de_ref = sum(1 for s, o in zip(ref, oficiales) if o in s)
    filas = [{**{k: d[k] for k in ("num", "partido", "signo", "sentido", "cuota", "tipo")}, "salio": oficiales[d["num"] - 1] == d["signo"]}
             for d in registro.get("diferencias_con_solo_cuotas") or []]
    def e8(signos, ficha):
        if not ficha:
            return None
        k = sum(1 for n in ficha["partidos"] if oficiales[n - 1] in signos[n - 1])
        return {"partidos": ficha["partidos"], "coste_eur": ficha.get("coste_eur"), "aciertos": k, "ocho_de_ocho": k == 8}
    return {"aciertos_real": aciertos, "aciertos_solo_cuotas": de_ref, "saldo": aciertos - de_ref,
            "catorce_real": aciertos == 14, "catorce_solo_cuotas": de_ref == 14, "signos": filas,
            "elige8_real": e8(registro["boleto"]["signos"], registro.get("elige8")),
            "elige8_web": e8(ref, (registro.get("solo_cuotas") or {}).get("elige8"))}


def _cuentan(evaluaciones):
    """Registros que valen para decidir: hechos antes del cierre y, si la jornada tiene
    resguardo, con los mismos signos que el boleto sellado."""
    return [e for e in evaluaciones if e.get("antes_del_cierre") and e.get("coincide_con_el_sellado") is not False]


def resumen_informacion(evaluaciones):
    """Lo que mete la informacion frente al boleto de solo cuotas al mismo precio.

    Revision externa del 12/12/2026 (antes de tener ningun dato), reproducida: la etiqueta
    miraba solo si los signos que ENTRAN salen mas de lo previsto, y podia decir
    'candidata' con el boleto real 20 aciertos por debajo del de solo cuotas (lo que se
    quita para pagar tambien cuenta). Ademas contaba el 1 y la X del mismo partido como
    dos pruebas, cuando solo puede salir uno. Ahora:
      - la unidad es el PARTIDO: sus signos entrados se juntan (suma de cuotas; sale o no);
      - 'candidata' exige las dos cosas: z >= 1,64 Y saldo de aciertos a favor del boleto real;
      - se cuenta cuantas veces llega a 14 cada boleto."""
    validas = [e for e in _cuentan(evaluaciones) if e.get("frente_a_solo_cuotas")]
    por_tipo, grupos = {}, []
    for e in validas:
        del_partido = {}
        for s in e["frente_a_solo_cuotas"]["signos"]:
            t = por_tipo.setdefault(f"{s['sentido']}:{s['tipo']}", {"signos": 0, "salieron": 0, "esperados": 0.0})
            t["signos"] += 1
            t["salieron"] += int(s["salio"])
            t["esperados"] = round(t["esperados"] + s["cuota"] / 100, 2)
            if s["sentido"] == "entra" and s["tipo"] != "sin_motivo_anotado":
                g = del_partido.setdefault(s["num"], {"p": 0.0, "salio": False})
                g["p"] = min(g["p"] + s["cuota"] / 100, 0.999)
                g["salio"] = g["salio"] or bool(s["salio"])
        grupos += list(del_partido.values())
    n, k, esp = len(grupos), sum(int(g["salio"]) for g in grupos), sum(g["p"] for g in grupos)
    var = sum(g["p"] * (1 - g["p"]) for g in grupos)
    z = round((k - esp) / var ** 0.5, 2) if var > 0 else None
    real = sum(e["frente_a_solo_cuotas"]["aciertos_real"] for e in validas)
    cuotas = sum(e["frente_a_solo_cuotas"]["aciertos_solo_cuotas"] for e in validas)
    if n < 40:
        estado = "midiendo: %d de 40 partidos con signos entrados por informacion" % n
    elif z is not None and z >= 1.64 and real > cuotas:
        estado = "candidata"
    elif z is not None and z >= 1.64:
        estado = "no_es_regla: lo que entra sale mas de lo previsto, pero el boleto real no gana aciertos al de solo cuotas"
    else:
        estado = "cerrar_como_ruido"
    return {"jornadas": len(validas),
            "aciertos_real": real, "aciertos_solo_cuotas": cuotas, "saldo_de_aciertos": real - cuotas,
            "catorces_real": sum(1 for e in validas if e["frente_a_solo_cuotas"]["catorce_real"]),
            "catorces_solo_cuotas": sum(1 for e in validas if e["frente_a_solo_cuotas"]["catorce_solo_cuotas"]),
            "entrados_por_informacion": {"partidos": n, "salieron": k, "esperados": round(esp, 2), "z": z},
            "por_tipo": por_tipo, "criterio": CRITERIO_INFORMACION, "estado": estado}


def resumen(evaluaciones):
    """Solo cuentan los registros hechos antes del cierre (y que coinciden con el sellado).
    La unidad es el partido: dos signos nombrados del mismo partido son un solo cambio
    (gana si alguno gana; pierde si ninguno gana y alguno cuesta un acierto)."""
    validas = _cuentan(evaluaciones)
    def cuenta(filtro):
        grupos = []
        for e in validas:
            del_partido = {}
            for c in e["cambios"]:
                if "saldo" in c and filtro(c):
                    del_partido.setdefault(c["num"], []).append(c)
            grupos += list(del_partido.values())
        saldos = [1 if any(c["saldo"] > 0 for c in g) else -1 if any(c["saldo"] < 0 for c in g) else 0 for g in grupos]
        return {"cambios": len(grupos), "ganan": saldos.count(1), "pierden": saldos.count(-1), "igual": saldos.count(0),
                "habrian_dado_14": sum(1 for g in grupos if any(c.get("habria_dado_14") for c in g))}
    nombrados = cuenta(lambda c: c["nombrado"])
    decisivos = nombrados["ganan"] + nombrados["pierden"]
    return {
        "jornadas": len(validas),
        "descartadas_por_no_coincidir_con_el_sellado": sum(1 for e in evaluaciones if e.get("coincide_con_el_sellado") is False),
        "vistas_y_no_pagadas": sum(e["vistas_y_no_pagadas"] for e in validas),
        "cambios_nombrados": nombrados,
        "cambios_sin_nombrar": cuenta(lambda c: not c["nombrado"]),
        "informacion_frente_a_cuotas": resumen_informacion(evaluaciones),
        "criterio": CRITERIO,
        "estado": ("midiendo: %d de 30 cambios nombrados que mueven aciertos" % decisivos) if decisivos < 30
                  else ("proponerlo_a_marc" if nombrados["ganan"] >= 20 else "seguir_por_probabilidad"),
    }


def coincide_con_el_sellado(registro, jugada):
    """True si el boleto registrado es el del resguardo; False si no; None si aun no hay
    resguardo. Un registro que no es el boleto sellado no mide nuestras decisiones."""
    if not jugada:
        return None
    try:
        return rb.normalizar_signos(jugada["signos"][:14]) == registro["boleto"]["signos"]
    except Exception:
        return False


def ruta_registro(temporada, jornada):
    return DIR_REGISTROS / str(temporada) / f"jornada_{jornada}.json"


def construir_marcador():
    """Evalua todos los registros cuya jornada este cerrada y sea la misma jornada real."""
    import cronologia_jornadas as cj
    evaluaciones = []
    jugadas = {(j.get("temporada"), j.get("jornada")): j for j in (_json(DATA / "quinielas_jugadas.json", {}) or {}).get("jugadas") or []
               if len(j.get("signos") or []) >= 14}
    for ruta in sorted(DIR_REGISTROS.glob("*/jornada_*.json")):
        reg = _json(ruta, {}) or {}
        jor = _json(DATA / "jornadas" / f"jornada_{reg.get('jornada')}.json", {}) or {}
        partidos = sorted([p for p in jor.get("partidos") or [] if isinstance(p.get("num"), int) and p["num"] <= 14], key=lambda p: p["num"])
        oficiales = [p.get("signo_oficial") for p in partidos]
        if jor.get("estado") != "cerrada" or len(partidos) != 14 or any(o not in S for o in oficiales):
            continue
        # El numero no identifica la jornada: los equipos tienen que ser los del registro.
        nombres = [f"{p.get('local')} - {p.get('visitante')}" for p in partidos]
        propios = {d["num"]: d["partido"] for d in reg.get("dejados_fuera") or []}
        if any(not all(cj.mismo_equipo(a, b) for a, b in zip(propios[n].split(" - "), nombres[n - 1].split(" - "))) for n in propios):
            continue
        evaluaciones.append({**evaluar(reg, oficiales), "temporada": ruta.parent.name, "guardado_en": reg.get("guardado_en"),
                             "coincide_con_el_sellado": coincide_con_el_sellado(reg, jugadas.get((ruta.parent.name, reg.get("jornada"))))})
    return {"version": "1.0", "actualizado_en": datetime.now(timezone.utc).replace(microsecond=0).isoformat(),
            "aviso": "Solo medida: que habria pasado al cubrir lo que el boleto real dejo fuera, al mismo precio.",
            "resumen": resumen(evaluaciones), "jornadas": evaluaciones}


def _parsear_nota(texto):
    num, signo, resto = texto.split(":", 2)
    trozos = [x.strip() for x in resto.split("|")] + ["", ""]
    return (int(num), signo.strip().upper()), {"motivo": trozos[0], "fuente": trozos[1] or None, "tipo": trozos[2] or "lectura_de_futbol"}


def _parsear_notas(textos):
    """Una misma nota puede ir a varios signos del partido: '3:1X:motivo|fuente|rotacion'."""
    notas = {}
    for texto in textos:
        (num, signos), nota = _parsear_nota(texto)
        if not 1 <= num <= 14 or not signos or any(s not in S for s in signos):
            raise ValueError(f"nota mal escrita (partido 1-14 y signos 1, X o 2): {texto[:60]}")
        notas.update({(num, s): dict(nota) for s in signos})
    return notas


def _observar(args):
    import guardar_snapshot_prediccion as gs
    import marcador_meta_14 as mm
    prediccion = _json(PREDICCION, {}) or {}
    n = prediccion.get("jornada")
    snap = _json(FOTOS / f"jornada_{n}.json", {}) or {}
    jornada = _json(DATA / "jornadas" / f"jornada_{n}.json", {}) or {}
    temporada = snap.get("temporada") or prediccion.get("temporada")
    if snap.get("jornada") != n or not temporada:
        print("NO SE GUARDA: no hay foto de esta jornada y no se sabe a que temporada pertenece.")
        return 1
    partidos = {p.get("num"): p for p in jornada.get("partidos") or []}
    partido = partidos.get(args.partido)
    if not partido or not 1 <= args.partido <= 14:
        print(f"NO SE GUARDA: la J{n} no tiene el partido {args.partido}.")
        return 1
    corte, inicio = mm.corte_de(snap, jornada), gs.primer_inicio_jornada({"partidos": [partido]})
    cuotas, fuente = cuotas_reales(prediccion)
    terna = cuotas[args.partido - 1] if cuotas else None
    if terna is None:
        propio = partidos_y_consenso(prediccion)[0].get(args.partido) or {}
        terna, origen = rb.probs_mercado(propio)
        terna, fuente = (None, None) if origen == "uniforme" else (terna, f"consenso ({origen})")
    if args.historica:
        terna, fuente = None, None          # las cuotas de ahora no son las de entonces
    visto = _hora(args.hora) if args.hora else None
    if args.hora and visto is None:
        print("NO SE GUARDA: la hora va en formato 2026-12-20T18:30:00+00:00.")
        return 1
    try:
        obs = op.construir(partido, args.que_se_vio, args.fuente, datetime.now(timezone.utc), corte, inicio, equipo=args.equipo,
                           tipo=args.tipo, rotacion=args.rotacion, signos=args.signos, observado_en=visto, cuotas=terna,
                           fuente_cuotas=fuente, historica=args.historica, evidencia=args.evidencia)
    except ValueError as exc:
        print(f"NO SE GUARDA: {exc}.")
        return 1
    nueva = op.guardar(obs, temporada, n, corte)
    print(f"J{n} {obs['id']} [{obs['momento']}] {obs['partido']}: {obs['que_se_vio']}"
          + (f" | rotacion {obs['rotacion']} ({obs['nombre_equipo'] or obs['equipo']})" if obs["rotacion"] else "")
          + f" | sugiere {' y '.join(obs['signos_sugeridos']) or 'nada'}" + ("" if nueva else " | YA ESTABA: no se repite"))
    return 0


def main(argv=None):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    ap = argparse.ArgumentParser(description="Registro de lo que el boleto deja fuera (antes del cierre) y su medida")
    sub = ap.add_subparsers(dest="orden")
    r = sub.add_parser("registrar")
    r.add_argument("signos")
    r.add_argument("--nota", action="append", default=[],
                   help='lo nombrado a mano, dentro o fuera del boleto: 6:X:"motivo|fuente|tipo" (tipo: baja, rotacion, corazonada, lectura_de_futbol...)')
    r.add_argument("--elige8", default="")
    r.add_argument("--pleno", default=None)
    r.add_argument("--origen", default="acordado_en_chat")
    o = sub.add_parser("observar", help="guarda lo que se ve de un partido, llegue o no al boleto")
    o.add_argument("partido", type=int)
    o.add_argument("que_se_vio")
    o.add_argument("--fuente", required=True)
    o.add_argument("--equipo", choices=op.EQUIPOS, default=None, help="a que equipo afecta")
    o.add_argument("--tipo", default="lectura_de_futbol", help="rotacion, baja, descanso, corazonada, lectura_de_futbol...")
    o.add_argument("--rotacion", choices=op.ROTACIONES, default=None)
    o.add_argument("--signos", default="", help="los que sugiere: 1, X, 2 o varios juntos (1X)")
    o.add_argument("--hora", default=None, help="cuando se publico o se vio, con zona horaria (por defecto, ahora)")
    o.add_argument("--historica", action="store_true", help="reconstruida despues; no mide")
    o.add_argument("--evidencia", default=None, help="obligatoria con --historica")
    sub.add_parser("marcador")
    args = ap.parse_args(argv)
    if args.orden == "observar":
        return _observar(args)
    if args.orden == "registrar":
        import marcador_meta_14 as mm
        prediccion = _json(PREDICCION, {}) or {}
        n = prediccion.get("jornada")
        snap = _json(FOTOS / f"jornada_{n}.json", {}) or {}
        corte = mm.corte_de(snap, _json(DATA / "jornadas" / f"jornada_{n}.json", {}) or {})
        ahora = datetime.now(timezone.utc)
        if not corte or ahora >= corte or snap.get("jornada") != n:
            print("NO SE REGISTRA: la jornada ya ha cerrado o no hay foto de esta jornada. Un registro posterior no mide nada.")
            return 1
        notas = _parsear_notas(args.nota)
        vistas = [x for x in op.cargar(snap.get("temporada"), n) if x["momento"] != "historica"]
        reg = construir_registro(args.signos, prediccion, notas, [int(x) for x in args.elige8.split(",") if x.strip()],
                                 args.pleno, corte, ahora, origen=args.origen, observaciones=vistas)
        ruta = ruta_registro(snap.get("temporada"), n)
        ruta.parent.mkdir(parents=True, exist_ok=True)
        ruta.write_text(json.dumps(reg, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        print(f"Registro J{n} guardado ({reg['guardado_en']}, corte {reg['corte_utc']}): {len(reg['dejados_fuera'])} signos dejados fuera, "
              f"{sum(1 for d in reg['dejados_fuera'] if d['nombrado'])} nombrados. Vara: {reg['fuente_probabilidad']}.")
        print(f"  Observaciones guardadas con el boleto: {len(vistas)}. Notas: {len(reg['notas'])}.")
        for tipo in ("rotacion", "baja"):
            sueltas = sorted({num for (num, _), x in notas.items() if x["tipo"] == tipo} - {x["num"] for x in vistas if x["tipo"] == tipo})
            if sueltas:
                print(f"  AVISO: nota de {tipo} sin observacion en " + ", ".join(f"P{x}" for x in sueltas)
                      + ": guardala con 'observar' (equipo, estado y hora) para poder medirla.")
        if reg.get("solo_cuotas"):
            print(f"  Frente al de solo cuotas ({' '.join(reg['solo_cuotas']['signos'])}; 14: {reg['solo_cuotas']['p14'] * 100:.3f} % vs {reg['boleto']['p14'] * 100:.3f} %):")
            if reg["solo_cuotas"].get("elige8"):
                print(f"    Elige 8 de la web: {reg['solo_cuotas']['elige8']['partidos']} ({reg['solo_cuotas']['elige8']['p_8de8'] * 100:.1f} %) | el nuestro: {reg['elige8']['partidos']} ({reg['elige8']['p_8de8'] * 100:.1f} %) | pleno web {reg['solo_cuotas'].get('pleno15')} / nuestro {reg['boleto'].get('pleno15')}")
            for d in reg["diferencias_con_solo_cuotas"]:
                print(f"    {d['sentido'].upper():5} P{d['num']} {d['signo']} ({d['cuota']} %) [{d['tipo']}]" + (f" {d['motivo']}" if d.get("motivo") else ""))
        for d in reg["dejados_fuera"]:
            c = d.get("cambio_mismo_precio")
            print(f"  P{d['num']} {d['partido']}: fuera {d['dejado_fuera']} ({d['cuotas'][d['dejado_fuera']]} %)"
                  + (" [NOMBRADO]" if d["nombrado"] else "")
                  + (f" | cubrirlo: sale {c['sale']} de P{c['donante']}; 14: {c['p14_antes'] * 100:.3f} % -> {c['p14_despues'] * 100:.3f} %" if c else " | sin cambio posible al mismo precio"))
        return 0
    marcador = construir_marcador()
    MARCADOR.write_text(json.dumps(marcador, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"Marcador de decisiones: {marcador['resumen']['jornadas']} jornadas; {marcador['resumen']['estado']}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
