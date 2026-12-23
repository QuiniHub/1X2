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

Que guarda ademas desde el 23/12/2026 (J32): las LECTURAS, es decir, cada signo sugerido por una
observacion, una nota o la sorpresa de la web, vaya o no contra las cuotas y lo cubra o no el
boleto, con el motivo por el que se deja fuera (`--fuera partido:signo:presupuesto` o
`:criterio:explicacion`) y lo que habria que quitar para cubrirlo. Con eso, al cerrar, cada fallo
cae en uno de cuatro tipos escritos antes (CRITERIO_DE_FALLOS): error de prediccion, colocacion
de coberturas, decision condicionada por el presupuesto o resultado sin evidencia previa.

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

import alternativas_boleto as ab
import intercambios_boleto as ib
import observaciones_partido as op
import revisar_boleto as rb

ROOT = Path(__file__).resolve().parent
DATA = ROOT / "data"
DIR_REGISTROS = DATA / "memoria_ia" / "decisiones_boleto"
MARCADOR = DATA / "memoria_ia" / "marcador_decisiones.json"
PREDICCION = DATA / "predicciones" / "ultima_prediccion.json"
FOTOS = DATA / "backtesting" / "pre_cierre"
CAPTURAS = DATA / "memoria_ia" / "capturas_mercado"
ESCRUTINIOS = DATA / "memoria_ia" / "porcentajes_lae"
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


def cuotas_de_captura(temporada, jornada, hasta):
    """(14 ternas, fuente) de la ultima captura fechada de la columna real ANTERIOR a `hasta`,
    o (None, motivo). Para valorar una jornada ya cerrada con lo que se sabia antes de cerrar."""
    datos = _json(CAPTURAS / str(temporada) / f"jornada_{jornada}.json", {}) or {}
    previas = [c for c in datos.get("capturas") or [] if _hora(c.get("capturado_en")) and hasta and _hora(c["capturado_en"]) < hasta]
    if datos.get("jornada") != jornada or not previas:
        return None, "sin captura de cuotas anterior al cierre"
    ultima = max(previas, key=lambda c: _hora(c["capturado_en"]))
    por_num = {p.get("num"): p.get("real") or {} for p in ultima.get("partidos") or []}
    ternas = []
    for n in range(1, 15):
        try:
            v = [float(por_num[n][s]) for s in S]
        except (KeyError, TypeError, ValueError):
            return None, "captura sin las tres cuotas de algun partido"
        if sum(v) <= 0 or min(v) < 0:
            return None, "captura con cuotas no validas"
        ternas.append({s: x / sum(v) for s, x in zip(S, v)})
    return ternas, f"cuotas (columna real de Losilla, captura de {ultima['capturado_en']})"


def _bajas(prediccion, num, lado):
    ficha = ((((prediccion.get("disponibilidad") or {}).get("partidos") or {}).get(str(num)) or {}).get(lado)) or {}
    return ficha.get("bajas_seguras") if ficha.get("fuente_bajas") not in (None, "sin_fuente") else None


def _ternas(vara):
    """Las 14 ternas tal como se usaron, para que el registro conserve sus cuotas originales."""
    return [{s: round(q[s], 4) for s in S} if q else None for q in vara]


def senales_del_contexto(jornada, ruta=None):
    """{num: [senales]} de contexto_partidos.json si es de esa jornada; {} si no."""
    datos = _json(ruta or DATA / "memoria_ia" / "contexto_partidos.json", {}) or {}
    if datos.get("jornada") != jornada:
        return {}
    return {int(n): p.get("senales") or [] for n, p in (datos.get("partidos") or {}).items() if str(n).isdigit()}


# 23/12/2026 (revision de Codex del commit 8fdf2fa7b4), escrito ANTES del cierre de la J32: ninguna
# jornada se ha clasificado todavia con estas definiciones. Cada partido que el boleto registrado
# falla cae en UN tipo, mirado en este orden. Es contabilidad de la jornada, no un veredicto.
MOTIVOS_FUERA = ("presupuesto", "criterio")
CRITERIO_DE_FALLOS = {
    "escrito_el": "2026-12-23",
    "antes_de": "el cierre de la J32: ninguna jornada se habia clasificado con estas definiciones",
    "unidad": "cada partido que el boleto registrado falla; cae en un solo tipo, mirado en este orden",
    "tipos": {
        "colocacion_de_coberturas": ("el boleto de solo cuotas con la misma estructura y el mismo precio cubria el signo que salio, y el nuestro "
                                     "tenia en ese partido menos signos: la cobertura se llevo a otro partido"),
        "error_de_prediccion": ("con la misma cobertura o mas que el de solo cuotas en ese partido elegimos otros signos "
                                "(signo_distinto_al_de_las_cuotas); o el de solo cuotas tampoco lo cubria pero habia una lectura guardada antes del "
                                "cierre a favor del signo que salio y se dejo fuera por criterio (lectura_descartada) o sin declarar el motivo "
                                "(lectura_sin_motivo_declarado); o solo lo apuntaba una senal automatica de contexto que nadie leyo "
                                "(senal_de_contexto_sin_lectura)"),
        "condicionada_por_presupuesto": ("el de solo cuotas tampoco lo cubria, habia una lectura guardada antes del cierre a favor del signo que "
                                         "salio y al registrar se declaro que quedaba fuera por dinero"),
        "sin_evidencia_previa": ("ni el boleto de solo cuotas lo cubria ni habia nada guardado antes del cierre que apuntara a ese signo; se da su "
                                 "cuota y su puesto entre los tres signos, sin umbral de 'improbable'"),
    },
    "lectura": "un signo sugerido por una observacion del ojeo (tambien un pronostico), por una nota a mano o por la sorpresa que nombra la web",
    "que_se_guarda_ademas": ("de cada lectura: su cuota, si va contra el signo mas probable de las cuotas, si el boleto la cubre, por que se deja "
                             "fuera y que habria que quitar para cubrirla al mismo precio"),
    "no_es": ("una regla ni una prueba nueva: las unicas preguntas con decision siguen siendo las de 'criterio' y 'criterio_informacion'. "
              "No fuerza ningun empate ni ninguna sorpresa y no toca probabilidades."),
}


def _puesto(q, signo):
    """1, 2 o 3: el puesto del signo entre los tres segun las cuotas (1 = el mas probable)."""
    return sorted(S, key=lambda s: (-q[s], S.index(s))).index(signo) + 1 if q else None


def _sacrificio(intercambios, con_cuota, num, signo):
    """El cambio al mismo precio que cubriria ese signo bajando lo menos posible el 14: que sale y de donde."""
    for k, s, d, f, p14, _ in (intercambios or {}).get("todos_en_corto") or []:
        if k == num and s == signo:
            return {"sale": {"num": d, "signo": f, "cuota": round(con_cuota[d - 1][f] * 100, 1) if con_cuota[d - 1] else None},
                    "p14_antes": intercambios.get("p14_del_boleto"), "p14_despues": p14}
    return None


def lecturas_del_boleto(signos, nombres, con_cuota, vistas, notas, nombrada_web, senales, solo_cuotas, intercambios, fuera=None):
    """Cada signo con una lectura guardada antes del cierre: que se sabia, que decian las cuotas, que
    hizo el boleto con el y que habria costado cubrirlo. fuera: {(num, signo): {"motivo", "explicacion"}}."""
    filas = {}
    def de(num, signo):
        return filas.setdefault((num, signo), [])
    for o in vistas or []:
        if o.get("momento") == "historica":
            continue
        for s in o.get("signos_sugeridos") or []:
            de(o["num"], s).append({"origen": "observacion", "id": o.get("id"), "tipo": o.get("tipo"), "que": (o.get("que_se_vio") or "")[:200],
                                    "fuente": o.get("fuente"), "hora": o.get("observado_en"),
                                    **({"pronostico": o["pronostico"], "confianza": o.get("confianza")} if o.get("pronostico") else {})})
    for (num, s), nota in (notas or {}).items():
        de(num, s).append({"origen": "nota", "tipo": nota.get("tipo"), "que": nota.get("motivo"), "fuente": nota.get("fuente")})
    if (nombrada_web or {}).get("num") and nombrada_web.get("signo") in S:
        de(nombrada_web["num"], nombrada_web["signo"]).append({
            "origen": "web", "tipo": "sorpresa_nombrada", "que": "; ".join(x.get("texto") or "" for x in nombrada_web.get("senales") or [])[:200]})
    salida = []
    for (num, s) in sorted(filas, key=lambda c: (c[0], S.index(c[1]))):
        if not 1 <= num <= 14:
            continue
        q, cubierto = con_cuota[num - 1], s in signos[num - 1]
        puesto = _puesto(q, s)
        declarado = (fuera or {}).get((num, s)) or {}
        fila = {"num": num, "partido": nombres.get(num), "signo": s, "cuota": round(q[s] * 100, 1) if q else None,
                "puesto_del_signo": puesto, "contra_el_mercado": (puesto != 1) if puesto else None,
                "en_solo_cuotas": (s in solo_cuotas[num - 1]) if solo_cuotas else None,
                "cubierto": cubierto, "evidencias": filas[(num, s)],
                "senales_de_contexto": [{"id": x.get("id"), "texto": x.get("texto")} for x in (senales or {}).get(num) or []
                                        if s in (x.get("a_favor_de") or [])],
                "decision": ("cubierto" if cubierto else
                             {"presupuesto": "fuera_por_presupuesto", "criterio": "fuera_por_criterio"}.get(declarado.get("motivo"), "fuera_sin_declarar"))}
        if not cubierto:
            fila["explicacion"] = declarado.get("explicacion") or None
            fila["sacrificio"] = _sacrificio(intercambios, con_cuota, num, s)
        salida.append(fila)
    return salida


def clasificar_fallos(registro, oficiales):
    """Cada partido fallado, en uno de los cuatro tipos de CRITERIO_DE_FALLOS, con lo que se sabia antes del
    cierre y lo que habria costado cubrirlo. None para los registros anteriores, que no guardaban las lecturas."""
    if "lecturas" not in registro:
        return None
    signos = registro["boleto"]["signos"]
    ref = (registro.get("solo_cuotas") or {}).get("signos")
    ternas = (registro.get("vara") or {}).get("ternas") or [None] * 14
    lecturas = {(l["num"], l["signo"]): l for l in registro.get("lecturas") or []}
    senales = registro.get("senales_por_signo") or {}
    filas = []
    for n in range(1, 15):
        o = oficiales[n - 1]
        if o in signos[n - 1]:
            continue
        q, lectura = ternas[n - 1], lecturas.get((n, o))
        de_contexto = (lectura or {}).get("senales_de_contexto") or [x for x in senales.get(str(n)) or [] if o in (x.get("a_favor_de") or [])]
        en_ref = (o in ref[n - 1]) if ref else None
        if en_ref and len(signos[n - 1]) < len(ref[n - 1]):
            tipo, subtipo = "colocacion_de_coberturas", "cobertura_llevada_a_otro_partido"
        elif en_ref:
            tipo, subtipo = "error_de_prediccion", "signo_distinto_al_de_las_cuotas"
        elif lectura and lectura.get("decision") == "fuera_por_presupuesto":
            tipo, subtipo = "condicionada_por_presupuesto", "lectura_fuera_por_dinero"
        elif lectura:
            tipo, subtipo = "error_de_prediccion", ("lectura_descartada" if lectura.get("decision") == "fuera_por_criterio"
                                                    else "lectura_sin_motivo_declarado")
        elif de_contexto:
            tipo, subtipo = "error_de_prediccion", "senal_de_contexto_sin_lectura"
        else:
            tipo, subtipo = "sin_evidencia_previa", None
        sacrificio = (lectura or {}).get("sacrificio") or _sacrificio(registro.get("intercambios"), ternas, n, o)
        if sacrificio:
            pierde = oficiales[sacrificio["sale"]["num"] - 1] == sacrificio["sale"]["signo"]
            sacrificio = {**sacrificio, "habria_perdido_un_acierto": pierde, "saldo": 1 - int(pierde)}
        filas.append({"num": n, "partido": (registro.get("partidos") or {}).get(str(n)), "jugado": signos[n - 1], "salio": o,
                      "cuota": round(q[o] * 100, 1) if q else None, "puesto_del_signo": _puesto(q, o),
                      "en_solo_cuotas": en_ref, "tipo": tipo, "subtipo": subtipo,
                      "sabiamos": (lectura or {}).get("evidencias") or [], "senales_de_contexto": de_contexto,
                      "explicacion": (lectura or {}).get("explicacion"), "sacrificio": sacrificio})
    return filas


def evaluar_lecturas(registro, oficiales):
    """Cada lectura guardada, con lo que paso: si su signo salio y, si se dejo fuera, que habria hecho cubrirla."""
    if "lecturas" not in registro:
        return None
    filas = []
    for l in registro["lecturas"]:
        fila = {k: l.get(k) for k in ("num", "partido", "signo", "cuota", "puesto_del_signo", "contra_el_mercado", "en_solo_cuotas", "cubierto", "decision")}
        fila["salio"] = oficiales[l["num"] - 1] == l["signo"]
        fila["origenes"] = sorted({e.get("origen") for e in l.get("evidencias") or []})
        if l.get("sacrificio"):
            pierde = oficiales[l["sacrificio"]["sale"]["num"] - 1] == l["sacrificio"]["sale"]["signo"]
            fila["cubrirla_habria"] = {"ganado_un_acierto": fila["salio"], "perdido_un_acierto": pierde, "saldo": int(fila["salio"]) - int(pierde)}
        filas.append(fila)
    return filas


def construir_registro(signos, prediccion, notas=None, elige8=None, pleno=None, corte=None, ahora=None,
                       cuotas=None, origen="acordado_en_chat", solo_cuotas=None, observaciones=None, senales=None, fuera=None):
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
            # Misma vara para elegir el donante y para valorar el cambio (22/12/2026).
            cambio = rb.cambio_mismo_precio(signos, partidos, n, s, probs=vara if all(v is not None for v in vara) else None)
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
    intercambios = (ib.bloque_para_el_registro(signos, vara, elige8 if elige8 and len(elige8) == 8 else None, vistas)
                    if all(v is not None for v in vara) else None)
    nombres = {n: f"{partidos[n].get('local')} - {partidos[n].get('visitante')}" for n in partidos}
    return {
        "version": "1.1",
        "partidos": {str(n): nombres[n] for n in sorted(nombres)},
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
        # 22/12/2026: la lista entera de intercambios al mismo precio, con la misma vara, lo que
        # se vio de cada partido y el boleto que recomienda cada estrategia. Se congela aqui.
        "intercambios": intercambios,
        # 23/12/2026 (revision de Codex): cada signo con una lectura guardada antes del cierre, vaya o no contra las
        # cuotas, lo cubra o no el boleto, con el motivo por el que se deja fuera y lo que habria costado cubrirlo.
        "lecturas": lecturas_del_boleto(signos, nombres, con_cuota, vistas, notas, nombrada_web, senales, solo_cuotas, intercambios, fuera),
        "senales_por_signo": {str(n): [{"id": x.get("id"), "a_favor_de": list(x.get("a_favor_de") or []), "texto": x.get("texto")}
                                       for x in lista if x.get("a_favor_de")] for n, lista in sorted((senales or {}).items())
                              if any(x.get("a_favor_de") for x in lista)},
        "criterio_de_fallos": CRITERIO_DE_FALLOS,
        # 23/12/2026 (auditoria J1-J31): las cuotas con las que se midio todo lo de arriba, tal cual,
        # y los fijos del boleto con su riesgo y su proteccion al mismo precio. Se congelan aqui.
        "vara": {"fuente": fuente, "tomada_en": ahora.replace(microsecond=0).isoformat(), "ternas": _ternas(vara)},
        "fijos": ib.fijos_expuestos(signos, vara, senales, vistas) if all(v is not None for v in vara) else None,
    }


def balance_por_signo(signos, oficiales):
    """De los unos, las X y los doses que salieron, cuantos cubria el boleto y cuantos no, y
    aparte los fijos, los dobles y los triples."""
    por_signo = {s: {"salieron": 0, "acertados": 0, "fallados": 0} for s in S}
    por_casilla = {t: {"partidos": 0, "acertados": 0, "fallados": 0} for t in ("fijos", "dobles", "triples")}
    for sig, o in zip(signos, oficiales):
        bien = o in sig
        por_signo[o]["salieron"] += 1
        por_signo[o]["acertados" if bien else "fallados"] += 1
        c = por_casilla[("fijos", "dobles", "triples")[len(sig) - 1]]
        c["partidos"] += 1
        c["acertados" if bien else "fallados"] += 1
    return {"por_signo": por_signo, "por_casilla": por_casilla}


def evaluar(registro, oficiales, competiciones=None, vara=None, fuente_vara=None):
    """Que habria hecho cada cambio con el boleto real. oficiales: 14 signos. competiciones:
    {num: nombre}. vara: 14 ternas para los registros anteriores al 23/12/2026, que no las
    guardaban (salen de la captura fechada anterior al registro, nunca de despues)."""
    signos = registro["boleto"]["signos"]
    aciertos = sum(1 for s, o in zip(signos, oficiales) if o in s)
    tipos = {(n["num"], n["signo"]): n.get("tipo") for n in registro.get("notas") or []}
    filas = []
    for d in registro.get("dejados_fuera") or []:
        salio = oficiales[d["num"] - 1] == d["dejado_fuera"]
        fila = {"num": d["num"], "partido": d["partido"], "dejado_fuera": d["dejado_fuera"], "nombrado": d["nombrado"], "salio": salio,
                "cuota": (d.get("cuotas") or {}).get(d["dejado_fuera"]),
                "tipo": tipos.get((d["num"], d["dejado_fuera"])) or ("sorpresa_de_la_web" if d["nombrado"] else None),
                "competicion": (competiciones or {}).get(d["num"])}
        c = d.get("cambio_mismo_precio")
        if c:
            pierde = oficiales[c["donante"] - 1] == c["sale"]
            con_cambio = sum(1 for s, o in zip(c["signos"], oficiales) if o in s)
            fila.update({"donante": c["donante"], "sale": c["sale"], "gana_un_acierto": salio, "pierde_un_acierto": pierde,
                         "p14_antes": c.get("p14_antes"), "p14_despues": c.get("p14_despues"),
                         "saldo": int(salio) - int(pierde), "aciertos_con_cambio": con_cambio,
                         "habria_dado_14": con_cambio == 14 and aciertos < 14,
                         "habria_quitado_el_14": aciertos == 14 and con_cambio < 14})
        filas.append(fila)
    nombrados = [f for f in filas if f["nombrado"]]
    fijos, origen_fijos = registro.get("fijos"), "guardados_con_el_registro"
    if not fijos and vara and all(vara):
        fijos, origen_fijos = ib.fijos_expuestos(signos, vara), f"recalculados con {fuente_vara}"
    return {
        "jornada": registro.get("jornada"), "antes_del_cierre": registro.get("antes_del_cierre"),
        "aciertos_del_boleto": aciertos, "oficiales": list(oficiales),
        "balance": balance_por_signo(signos, oficiales),
        "fijos": ({**ib.evaluar_fijos(fijos, oficiales), "origen": origen_fijos} if fijos else None),
        "costes": {"quiniela_eur": registro["boleto"].get("coste_eur"), "elige8_eur": (registro.get("elige8") or {}).get("coste_eur"),
                   "nota": "se miden aparte: el Elige 8 no entra en la comparacion de la Quiniela"},
        "p14_del_boleto": registro["boleto"].get("p14"), "p14_solo_cuotas": (registro.get("solo_cuotas") or {}).get("p14"),
        "nombrados_que_salieron": [f"P{f['num']} {f['dejado_fuera']}" for f in nombrados if f["salio"]],
        "vistas_y_no_pagadas": sum(1 for f in nombrados if f["salio"]),
        "salieron_sin_nombrar": [f"P{f['num']} {f['dejado_fuera']}" for f in filas if f["salio"] and not f["nombrado"]],
        "cambios": filas,
        "frente_a_solo_cuotas": _frente_a_solo_cuotas(registro, oficiales, aciertos),
        "intercambios": ib.evaluar(registro.get("intercambios"), signos, oficiales),
        "fallos": clasificar_fallos(registro, oficiales),
        "lecturas": evaluar_lecturas(registro, oficiales),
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
    # Lo que el boleto real gano y perdio por apartarse de las cuotas, signo a signo: un signo
    # que ENTRA y sale es un acierto ganado; uno que se QUITO para pagarlo y sale, uno perdido.
    por_signo = {s: {"ganados": 0, "perdidos": 0} for s in S}
    for f in filas:
        if f["salio"]:
            por_signo[f["signo"]]["ganados" if f["sentido"] == "entra" else "perdidos"] += 1
    return {"aciertos_real": aciertos, "aciertos_solo_cuotas": de_ref, "saldo": aciertos - de_ref,
            "catorce_real": aciertos == 14, "catorce_solo_cuotas": de_ref == 14, "signos": filas,
            "por_signo": por_signo,
            "coberturas_sacrificadas": [{k: f[k] for k in ("num", "partido", "signo", "cuota", "salio")} for f in filas if f["sentido"] == "sale"],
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


def _z(salieron, probabilidades):
    var = sum(p * (1 - p) for p in probabilidades)
    return round((salieron - sum(probabilidades)) / var ** 0.5, 2) if var > 0 else None


def resumen_nombrados(validas):
    """Lo que nombramos y dejamos fuera, SIGNO A SIGNO (23/12/2026): cuantos salieron y cuantos
    eran falsas alarmas, frente a lo que decian sus cuotas, y que habria pasado al cubrirlos
    al mismo precio. Por tipo de senal y por competicion. Solo descripcion: el veredicto sobre
    los cambios nombrados sigue siendo el de CRITERIO, con la unidad en el partido."""
    def tabla(filas):
        con_cuota = [f for f in filas if f.get("cuota") is not None]
        con_cambio = [f for f in filas if "saldo" in f]
        return {"signos": len(filas), "salieron": sum(f["salio"] for f in filas), "falsas_alarmas": sum(not f["salio"] for f in filas),
                "frecuencia_de_falsas_alarmas": round(sum(not f["salio"] for f in filas) / len(filas), 3) if filas else None,
                "esperados_por_cuotas": round(sum(f["cuota"] for f in con_cuota) / 100, 2),
                "z_frente_a_cuotas": _z(sum(f["salio"] for f in con_cuota), [f["cuota"] / 100 for f in con_cuota]),
                "con_cambio_al_mismo_precio": len(con_cambio),
                "aciertos_recuperables": sum(f["saldo"] > 0 for f in con_cambio),
                "aciertos_que_se_habrian_sacrificado": sum(f["saldo"] < 0 for f in con_cambio),
                "sin_efecto": sum(f["saldo"] == 0 for f in con_cambio),
                "saldo_neto": sum(f["saldo"] for f in con_cambio)}
    filas = [{**c, "jornada": e.get("jornada")} for e in validas for c in e["cambios"] if c["nombrado"]]
    def por(campo):
        claves = sorted({str(f.get(campo) or "sin_dato") for f in filas})
        return {k: tabla([f for f in filas if str(f.get(campo) or "sin_dato") == k]) for k in claves}
    return {**tabla(filas), "por_tipo": por("tipo"), "por_competicion": por("competicion"),
            "evolucion": [{"jornada": e.get("jornada"), **{k: v for k, v in tabla([c for c in e["cambios"] if c["nombrado"]]).items()
                                                            if k in ("signos", "salieron", "falsas_alarmas", "esperados_por_cuotas", "saldo_neto")}}
                          for e in validas],
            "nota": ("Signo a signo: dos signos nombrados del mismo partido son dos filas (el veredicto de 'cambios_nombrados' los junta). "
                     "Un cambio por signo: el que el registro guardo antes del cierre.")}


def resumen_fijos(validas):
    """Los fijos de los boletos registrados: cuantos cayeron, y cuantos de los expuestos."""
    claves = ("todos", "expuestos", "con_favorito_debil", "sin_exposicion")
    total = {k: {} for k in claves}
    usadas = [e for e in validas if e.get("fijos")]
    for e in usadas:
        for k in claves:
            for campo, v in e["fijos"][k].items():
                total[k][campo] = round(total[k].get(campo, 0) + v, 2)
    return {"jornadas": len(usadas), **total,
            "nota": "expuesto = el signo jugado no llega al 45 %, no es el favorito o el favorito no llega al 45 %. Solo descripcion."}


def resumen_por_signo(validas):
    usadas = [e for e in validas if e.get("frente_a_solo_cuotas")]
    tabla = {s: {"ganados": 0, "perdidos": 0, "neto": 0} for s in S}
    for e in usadas:
        for s, v in (e["frente_a_solo_cuotas"].get("por_signo") or {}).items():
            tabla[s]["ganados"] += v["ganados"]
            tabla[s]["perdidos"] += v["perdidos"]
            tabla[s]["neto"] += v["ganados"] - v["perdidos"]
    return {"jornadas": len(usadas), "por_signo": tabla,
            "aciertos_netos": sum(v["neto"] for v in tabla.values()),
            "coberturas_sacrificadas": sum(len(e["frente_a_solo_cuotas"].get("coberturas_sacrificadas") or []) for e in usadas),
            "sacrificadas_que_salieron": sum(sum(c["salio"] for c in e["frente_a_solo_cuotas"].get("coberturas_sacrificadas") or []) for e in usadas),
            "nota": "frente al boleto de solo cuotas con la misma estructura: signo que entra y sale = ganado; signo quitado que sale = perdido"}


def resumen_fallos(validas):
    """Cuantos fallos de cada tipo, solo con los registros que ya guardaban las lecturas (desde la J32)."""
    con = [e for e in validas if e.get("fallos") is not None]
    tipos = {t: 0 for t in CRITERIO_DE_FALLOS["tipos"]}
    subtipos = {}
    cubrirlo = {"fallos_con_cambio_posible": 0, "habria_ganado_un_acierto_neto": 0, "habria_costado_otro_acierto": 0}
    for e in con:
        for f in e["fallos"]:
            tipos[f["tipo"]] += 1
            if f["subtipo"]:
                subtipos[f["subtipo"]] = subtipos.get(f["subtipo"], 0) + 1
            if f.get("sacrificio"):
                cubrirlo["fallos_con_cambio_posible"] += 1
                cubrirlo["habria_costado_otro_acierto" if f["sacrificio"]["habria_perdido_un_acierto"] else "habria_ganado_un_acierto_neto"] += 1
    return {"jornadas": len(con), "fallos": sum(tipos.values()), "por_tipo": tipos, "por_subtipo": subtipos,
            "cubrirlo_al_mismo_precio": cubrirlo, "criterio": CRITERIO_DE_FALLOS}


def resumen_lecturas(validas):
    """Las lecturas guardadas antes del cierre frente a sus cuotas: cuantas salieron y cuantas se esperaban.
    Descripcion: dos signos del mismo partido no son independientes y aqui no hay ningun veredicto."""
    con = [e for e in validas if e.get("lecturas") is not None]
    def cuenta(filtro):
        filas = [l for e in con for l in e["lecturas"] if l.get("cuota") is not None and filtro(l)]
        return {"lecturas": len(filas), "salieron": sum(int(l["salio"]) for l in filas), "esperadas_por_las_cuotas": round(sum(l["cuota"] for l in filas) / 100, 2)}
    grupos = {"todas": cuenta(lambda l: True), "contra_el_mercado": cuenta(lambda l: l["contra_el_mercado"]),
              "con_el_mercado": cuenta(lambda l: l["contra_el_mercado"] is False)}
    for d in ("cubierto", "fuera_por_presupuesto", "fuera_por_criterio", "fuera_sin_declarar"):
        grupos[d] = cuenta(lambda l, d=d: l["decision"] == d)
    fuera = [l for e in con for l in e["lecturas"] if l.get("cubrirla_habria")]
    return {"jornadas": len(con), **grupos,
            "cubrir_las_dejadas_fuera": {"lecturas": len(fuera), "habria_ganado": sum(1 for l in fuera if l["cubrirla_habria"]["saldo"] > 0),
                                         "habria_perdido": sum(1 for l in fuera if l["cubrirla_habria"]["saldo"] < 0),
                                         "igual": sum(1 for l in fuera if l["cubrirla_habria"]["saldo"] == 0)},
            "aviso": "descripcion sin veredicto: no decide nada ni cambia el boleto"}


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
        "nombrados_fuera": resumen_nombrados(validas),
        "fijos": resumen_fijos(validas),
        "balance_frente_a_solo_cuotas": resumen_por_signo(validas),
        "descartadas_por_no_coincidir_con_el_sellado": sum(1 for e in evaluaciones if e.get("coincide_con_el_sellado") is False),
        "vistas_y_no_pagadas": sum(e["vistas_y_no_pagadas"] for e in validas),
        "cambios_nombrados": nombrados,
        "cambios_sin_nombrar": cuenta(lambda c: not c["nombrado"]),
        "informacion_frente_a_cuotas": resumen_informacion(evaluaciones),
        "estrategias_de_intercambio": ib.resumen([e.get("intercambios") for e in validas]),
        "fallos_por_tipo": resumen_fallos(validas),
        "lecturas": resumen_lecturas(validas),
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


def lo_sellado(registro, jugada, oficiales):
    """Signos cubiertos frente a aciertos reales. En un boleto directo coinciden; en una
    reducida no: se juegan menos columnas de las que dan los signos, y lo que cuenta es la
    mejor columna que de verdad se jugo (se apunta al cierre en quinielas_jugadas.json)."""
    if not jugada:
        return None
    import re
    try:
        signos = rb.normalizar_signos(jugada["signos"][:14])
    except Exception:
        return None
    columnas = 1
    for s in signos:
        columnas *= len(s)
    m = re.search(r"(\d+)_apuestas", str(jugada.get("modalidad") or ""))
    apuestas = int(m.group(1)) if m else None
    mejor = jugada.get("aciertos_mejor_columna")
    return {"modalidad": jugada.get("modalidad"), "columnas_de_los_signos": columnas, "apuestas_jugadas": apuestas,
            "es_reducida": None if apuestas is None else apuestas < columnas,
            "signos_cubiertos": sum(1 for s, o in zip(signos, oficiales) if o in s),
            "mejor_columna_jugada": mejor if isinstance(mejor, int) else None,
            "mejor_columna_estado": "apuntada_al_cierre" if isinstance(mejor, int) else "sin_apuntar",
            "premio_eur": jugada.get("premio_eur"), "importe_total_eur": jugada.get("importe_total"),
            "elige8_aciertos": jugada.get("elige8_aciertos"), "elige8_premio_eur": jugada.get("elige8_premio_eur")}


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
        vara, fuente_vara = None, None
        if not reg.get("fijos"):
            vara, fuente_vara = cuotas_de_captura(ruta.parent.name, reg.get("jornada"), _hora(reg.get("guardado_en")))
        jugada = jugadas.get((ruta.parent.name, reg.get("jornada")))
        competiciones = {p["num"]: (p.get("torneo") or {}).get("competicion") or p.get("competicion_resuelta") for p in partidos}
        evaluaciones.append({**evaluar(reg, oficiales, competiciones, vara, fuente_vara), "temporada": ruta.parent.name,
                             "guardado_en": reg.get("guardado_en"),
                             "sellado": lo_sellado(reg, jugada, oficiales),
                             "coincide_con_el_sellado": coincide_con_el_sellado(reg, jugada)})
    return {"version": "1.1", "actualizado_en": datetime.now(timezone.utc).replace(microsecond=0).isoformat(),
            "aviso": "Solo medida: que habria pasado al cubrir lo que el boleto real dejo fuera, al mismo precio.",
            "resumen": resumen(evaluaciones), "jornadas": evaluaciones,
            "alternativas": marcador_de_alternativas(jugadas)}


def _oficiales_de(jornada, nombres=None):
    """Los 14 signos oficiales si el fichero de esa jornada esta cerrado y sus equipos son los
    de `nombres` (el numero no identifica la jornada). None en otro caso."""
    import cronologia_jornadas as cj
    jor = _json(DATA / "jornadas" / f"jornada_{jornada}.json", {}) or {}
    partidos = sorted([p for p in jor.get("partidos") or [] if isinstance(p.get("num"), int) and p["num"] <= 14], key=lambda p: p["num"])
    oficiales = [p.get("signo_oficial") for p in partidos]
    if jor.get("estado") != "cerrada" or len(partidos) != 14 or any(o not in S for o in oficiales):
        return None
    if nombres is not None:
        if len(nombres) != 14:
            return None
        for propio, p in zip(nombres, partidos):
            trozos = str(propio).split(" - ")
            if len(trozos) != 2 or not (cj.mismo_equipo(trozos[0], p.get("local")) and cj.mismo_equipo(trozos[1], p.get("visitante"))):
                return None
    return oficiales


def _categorias(temporada, jornada):
    datos = _json(ESCRUTINIOS / str(temporada) / f"jornada_{jornada}.json", {}) or {}
    if datos.get("jornada") != jornada or str(datos.get("temporada")) != str(temporada):
        return None
    return ((datos.get("escrutinio") or {}).get("categorias")) or None


def marcador_de_alternativas(jugadas=None, directorio=None):
    """Todas las propuestas guardadas de jornadas ya cerradas, frente al resultado y al escrutinio."""
    evaluaciones = []
    for ruta in sorted(Path(directorio or ab.DIR_ALTERNATIVAS).glob("*/jornada_*.json")):
        datos = _json(ruta, {}) or {}
        oficiales = _oficiales_de(datos.get("jornada"), datos.get("partidos"))
        if not oficiales:
            continue
        jugada = (jugadas or {}).get((ruta.parent.name, datos.get("jornada")))
        try:
            sellado = rb.normalizar_signos(jugada["signos"][:14]) if jugada else None
        except Exception:
            sellado = None
        comun, fuente_comun = cuotas_de_captura(ruta.parent.name, datos.get("jornada"), _hora(datos.get("corte_utc")))
        evaluaciones.append(ab.evaluar(datos, oficiales, _categorias(ruta.parent.name, datos.get("jornada")), sellado,
                                       probs_comunes=comun, fuente_comun=fuente_comun))
    return {"aviso": "Solo cuenta en el historico la recomendada de cada autor guardada antes del cierre. Premios sin el pleno.",
            "resumen": ab.resumen(evaluaciones), "jornadas": evaluaciones}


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


def _parsear_fuera(textos):
    """'6:X:presupuesto' o '6:X:criterio:lo descarte porque...': por que una lectura queda fuera del boleto."""
    salida = {}
    for texto in textos or []:
        trozos = [x.strip() for x in texto.split(":", 3)] + [""]
        if len(trozos) < 4 or not trozos[0].isdigit() or not 1 <= int(trozos[0]) <= 14 or not trozos[1] \
                or any(s not in S for s in trozos[1].upper()) or trozos[2] not in MOTIVOS_FUERA:
            raise ValueError(f"--fuera mal escrito (partido:signos:presupuesto|criterio[:explicacion]): {texto[:60]}")
        salida.update({(int(trozos[0]), s): {"motivo": trozos[2], "explicacion": trozos[3] or None} for s in trozos[1].upper()})
    return salida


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
                           fuente_cuotas=fuente, historica=args.historica, evidencia=args.evidencia,
                           pronostico=args.pronostico, confianza=args.confianza, disponibles=args.disponible)
    except ValueError as exc:
        print(f"NO SE GUARDA: {exc}.")
        return 1
    nueva = op.guardar(obs, temporada, n, corte)
    print(f"J{n} {obs['id']} [{obs['momento']}] {obs['partido']}: {obs['que_se_vio']}"
          + (f" | rotacion {obs['rotacion']} ({obs['nombre_equipo'] or obs['equipo']})" if obs["rotacion"] else "")
          + f" | sugiere {' y '.join(obs['signos_sugeridos']) or 'nada'}"
          + (f" | PRONOSTICO {obs['pronostico']} (confianza {obs['confianza']})" if obs.get("pronostico") else "")
          + ("" if nueva else " | YA ESTABA: no se repite"))
    return 0


def _contexto_actual():
    """(prediccion, jornada, foto, corte, vara, fuente) de la jornada publicada ahora."""
    import marcador_meta_14 as mm
    prediccion = _json(PREDICCION, {}) or {}
    n = prediccion.get("jornada")
    snap = _json(FOTOS / f"jornada_{n}.json", {}) or {}
    corte = mm.corte_de(snap, _json(DATA / "jornadas" / f"jornada_{n}.json", {}) or {}) if snap.get("jornada") == n else None
    cuotas, fuente = cuotas_reales(prediccion)
    return prediccion, n, snap, corte, cuotas or partidos_y_consenso(prediccion)[1], fuente


def _nombres(partidos):
    return {n: f"{p.get('local')} - {p.get('visitante')}" for n, p in partidos.items()}


def _intercambios(args):
    prediccion, n, snap, _, vara, fuente = _contexto_actual()
    try:
        signos = rb.normalizar_signos(args.signos)
    except ValueError as exc:
        print(f"NO SE CALCULA: {exc}.")
        return 1
    if any(v is None for v in vara):
        print("NO SE CALCULA: falta la probabilidad de algun partido.")
        return 1
    elige8 = [int(x) for x in args.elige8.replace(",", " ").split()] or None
    vistas = [x for x in op.cargar(snap.get("temporada"), n) if x["momento"] != "historica"] if snap.get("jornada") == n else []
    lista = ib.todos(signos, vara, elige8, vistas)
    nombres = _nombres(partidos_y_consenso(prediccion)[0])
    print(f"Intercambios al mismo precio J{n}: {' '.join(signos)}")
    print(f"  Vara: {fuente}. 14 del boleto: {lista['p14_del_boleto'] * 100:.4f} % | 13 o mas: {lista['p13_mas_del_boleto'] * 100:.2f} %")
    print(f"  {lista['total']} posibles; {lista['mejoran_el_14']} suben el 14; {lista['candidatos_a_revision']} de esos tienen una "
          f"observacion a favor del signo que entra (candidatos a revision). Observaciones leidas: {len(vistas)}.")
    print(f"  Elige 8: {lista['cambian_el_coste_del_elige8']} intercambios mueven su precio (van marcados); "
          f"{lista['mejoran_el_14_sin_tocar_el_elige8']} suben el 14 sin tocarlo." if elige8
          else "  Elige 8: no se ha dado (--elige8), asi que no se sabe que intercambios mueven su precio.")
    filas = [x for x in lista["intercambios"] if x["mejora_el_14"] or not args.solo_mejoran][:args.n]
    for i, fila in enumerate(filas, 1):
        print(ib.texto(fila, i, nombres))
    recs = ib.recomendaciones(lista, signos, vara)
    print("  Lo que recomendaria cada estrategia (se congela al registrar el boleto):")
    for nombre, r in recs.items():
        print(f"    {nombre}: " + (f"entra {r['entra']['signo']} en P{r['entra']['num']}, sale {r['sale']['signo']} de P{r['sale']['num']} "
                                   f"-> {' '.join(r['signos'])}" if r else "nada"))
    return 0


def _alternativa(args):
    import cronologia_jornadas as cj
    import marcador_meta_14 as mm
    ahora = datetime.now(timezone.utc)
    try:
        signos = rb.normalizar_signos(args.signos)
    except ValueError as exc:
        print(f"NO SE GUARDA: {exc}.")
        return 1
    if args.historica:
        if not args.jornada:
            print("NO SE GUARDA: una alternativa historica necesita --jornada.")
            return 1
        n = args.jornada
        snap = cj.snapshot_del_cierre(n) or {}
        prediccion = snap.get("prediccion") or {}
        corte = mm.corte_de(snap, _json(DATA / "jornadas" / f"jornada_{n}.json", {}) or {}) if snap else None
        vara, fuente = cuotas_de_captura(snap.get("temporada"), n, corte)
    else:
        prediccion, n, snap, corte, vara, fuente = _contexto_actual()
        if args.jornada and args.jornada != n:
            print(f"NO SE GUARDA: la jornada publicada es la J{n}, no la J{args.jornada}.")
            return 1
    temporada = snap.get("temporada")
    partidos = partidos_y_consenso(prediccion)[0]
    if snap.get("jornada") != n or not temporada or len(partidos) != 14:
        print("NO SE GUARDA: no hay foto de esa jornada con sus 14 partidos.")
        return 1
    if vara is None:
        vara, fuente = partidos_y_consenso(prediccion)[1], "consenso (mercado de la foto)"
    try:
        alt = ab.construir(signos, args.autor, vara, ahora, corte, motivo=args.motivo, recomendada=args.recomendada,
                           estrategia=args.estrategia, referencia=boleto_solo_cuotas(prediccion, signos),
                           fuente_probabilidad=fuente, pleno=args.pleno, historica=args.historica, evidencia=args.evidencia)
        datos = ab.anadir(ab.cargar(temporada, n), alt, temporada, n, corte, [_nombres(partidos)[k] for k in range(1, 15)])
    except ValueError as exc:
        print(f"NO SE GUARDA: {exc}.")
        return 1
    ruta = ab.ruta(temporada, n)
    ruta.parent.mkdir(parents=True, exist_ok=True)
    ruta.write_text(json.dumps(datos, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    ref = alt.get("referencia_cuotas") or {}
    print(f"J{n} {alt['id']} [{alt['momento']}] {alt['autor']}{' (RECOMENDADA)' if alt['recomendada'] else ''}: {' '.join(signos)} | "
          f"{alt['columnas']} columnas, {alt['coste_eur']:.2f} EUR | 14: "
          + (f"{alt['p14'] * 100:.4f} %" if alt["p14"] is not None else "sin probabilidad")
          + (f" | solo cuotas con esa estructura: {ref['p14'] * 100:.4f} %" if ref.get("p14") is not None else " | sin referencia de cuotas para esa estructura")
          + f" | guardadas en la jornada: {len(datos['alternativas'])}")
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
    r.add_argument("--fuera", action="append", default=[],
                   help="por que una lectura guardada queda fuera del boleto: 'partido:signos:presupuesto' o 'partido:signos:criterio:explicacion'")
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
    o.add_argument("--pronostico", choices=op.PRONOSTICOS, default=None,
                   help="la seleccion del ojeador para el pronostico de sorpresas: x (hasta 3), sorpresa (hasta 3), favorito_dudoso, x_fija o profunda")
    o.add_argument("--confianza", choices=op.CONFIANZAS, default=None, help="obligatoria con --pronostico")
    o.add_argument("--disponible", action="append", default=[],
                   help="jugador que la fuente confirma disponible (una vez por jugador; con --equipo): corrige una ausencia vista antes")
    i = sub.add_parser("intercambios", help="todos los intercambios al mismo precio de un boleto, con lo que se vio de cada partido")
    i.add_argument("signos")
    i.add_argument("--elige8", default="", help="los 8 partidos del Elige 8, para avisar si el cambio mueve su coste")
    i.add_argument("--n", type=int, default=10, help="cuantos se ensenan (por defecto, 10)")
    i.add_argument("--solo-mejoran", action="store_true", help="solo los que suben el 14")
    a = sub.add_parser("alternativa", help="guarda una propuesta de boleto antes del cierre, con su autor y su motivo")
    a.add_argument("signos")
    a.add_argument("--autor", required=True, help="marc, fable, codex, web, revisor...")
    a.add_argument("--motivo", default=None)
    a.add_argument("--estrategia", default=None, help="etiqueta libre: seis_dobles, tres_triples...")
    a.add_argument("--recomendada", action="store_true", help="la que este autor recomienda; solo esa cuenta en su historico")
    a.add_argument("--pleno", default=None)
    a.add_argument("--jornada", type=int, default=None)
    a.add_argument("--historica", action="store_true", help="reconstruida despues del cierre; no mide")
    a.add_argument("--evidencia", default=None, help="obligatoria con --historica")
    sub.add_parser("marcador")
    args = ap.parse_args(argv)
    if args.orden == "observar":
        return _observar(args)
    if args.orden == "intercambios":
        return _intercambios(args)
    if args.orden == "alternativa":
        return _alternativa(args)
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
        try:
            fuera = _parsear_fuera(args.fuera)
        except ValueError as exc:
            print(f"NO SE REGISTRA: {exc}.")
            return 1
        vistas = [x for x in op.cargar(snap.get("temporada"), n) if x["momento"] != "historica"]
        reg = construir_registro(args.signos, prediccion, notas, [int(x) for x in args.elige8.split(",") if x.strip()],
                                 args.pleno, corte, ahora, origen=args.origen, observaciones=vistas, senales=senales_del_contexto(n), fuera=fuera)
        ruta = ruta_registro(snap.get("temporada"), n)
        ruta.parent.mkdir(parents=True, exist_ok=True)
        ruta.write_text(json.dumps(reg, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        print(f"Registro J{n} guardado ({reg['guardado_en']}, corte {reg['corte_utc']}): {len(reg['dejados_fuera'])} signos dejados fuera, "
              f"{sum(1 for d in reg['dejados_fuera'] if d['nombrado'])} nombrados. Vara: {reg['fuente_probabilidad']}.")
        print(f"  Observaciones guardadas con el boleto: {len(vistas)}. Notas: {len(reg['notas'])}.")
        lect = reg["lecturas"]
        print(f"  Lecturas guardadas: {len(lect)} ({sum(1 for l in lect if l['contra_el_mercado'])} contra el signo mas probable de las cuotas); "
              f"cubiertas {sum(1 for l in lect if l['cubierto'])}, fuera por presupuesto {sum(1 for l in lect if l['decision'] == 'fuera_por_presupuesto')}, "
              f"fuera por criterio {sum(1 for l in lect if l['decision'] == 'fuera_por_criterio')}.")
        sin_declarar = [l for l in lect if l["decision"] == "fuera_sin_declarar"]
        if sin_declarar:
            print("  FALTA DECLARAR por que quedan fuera (repetir con --fuera 'partido:signo:presupuesto' o ':criterio:motivo'): "
                  + ", ".join(f"P{l['num']} {l['signo']} ({l['cuota']} %)" for l in sin_declarar))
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
    alt = marcador["alternativas"]
    print(f"  Alternativas: {alt['resumen']['jornadas_con_alternativas']} jornadas cerradas con propuestas guardadas; "
          f"autores con recomendada que mide: {', '.join(sorted(alt['resumen']['por_autor'])) or 'ninguno todavia'}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
