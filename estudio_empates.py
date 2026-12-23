"""Estudio de empates en Primera y Segunda: lo que NO estaba ya investigado (23/12/2026).

Peticion de Codex (revision del commit 02c059838c): antes de estudiar nada, inventariar lo
que ya se habia mirado sobre la X; estudiar solo lo nuevo; y decir si existe una mejora
demostrable al elegir entre 1X, X2 y 12, y cuando una X fija es defendible.

Es un estudio, no un modulo del motor: no cambia ninguna probabilidad ni ningun boleto.

Orden obligatorio:
    python estudio_empates.py registrar            escribe el prerregistro (sin mirar resultados)
    python estudio_empates.py ejecutar [--csv D]   solo si el prerregistro existe y es de esta version

Usa los mismos datos, las mismas cuotas sin margen y las mismas medidas que
estudio_comportamientos.py (validacion cronologica, permutacion, Holm). El objetivo de TODAS
las pruebas es el empate, y la referencia es siempre la X de las cuotas.

Despues del estudio (23/12/2026): `congelar` escribe una sola vez lo que queda en observacion
(parametros de hoy, partidos posteriores, una unica mirada) y `seguimiento` lo cuenta sin mirar
antes de tiempo. No hay mas estudios retrospectivos sobre los partidos ya usados.

AVISO escrito en el prerregistro: estas temporadas ya se han usado en otros estudios (pocos
goles, abajo contra arriba, colocacion de dobles, comportamientos). La correccion de Holm solo
cubre las pruebas de este estudio; cualquier hallazgo necesita confirmarse con partidos que
aun no se han jugado.
"""
from __future__ import annotations

import argparse
import json
import math
import sys
from collections import defaultdict
from datetime import datetime, timezone
from pathlib import Path

import cronicas_espana as ce
import estudio_comportamientos as ec

ROOT = Path(__file__).resolve().parent
PRERREGISTRO = ec.DIRECTORIO / "empates_prerregistro.json"
RESULTADOS = ec.DIRECTORIO / "empates_resultados.json"
VERSION = "2026-12-23.1"
S = ("1", "X", "2")

YA_INVESTIGADO = {
    "predicen_directamente_la_X": [
        {"que": "La X por franja del favorito (calibracion_x.py, 26/11/2026)", "resultado": "su backtest dice DESPLEGAR, pero solo se publica en la traza (sombra) y no manda en el signo; la recalibracion del 09/12 (estudio_recalibracion.py, que incluye una variante con la X multiplicada) dio NO_DESPLEGAR"},
        {"que": "La X cuando las cuotas apuntan a pocos goles (estudio_x_pocos_goles.py, 11/12/2026)", "resultado": "NO CONFIRMADA (z 1,35; el Brier mejora en la cuarta cifra decimal)"},
        {"que": "La X cuando juega uno de abajo contra uno de arriba (estudio_x_abajo_contra_arriba.py, 12/12/2026)", "resultado": "NO CONFIRMADA (salio menos X de la prevista: 22,1 % frente a 24,3 %)"},
        {"que": "La X en partidos sin dueno y que doble acierta mas en ellos (estudio_colocacion_dobles.py, 11/12/2026)", "resultado": "RUIDO en el historico (30,1 % prevista y 30,1 % salida); los dos signos mas probables aciertan mas que favorito mas X y que 1 y 2"},
        {"que": "Porcentaje de empates de cada equipo, casa y fuera (estudio_equipos_x_y_fiabilidad.py, 05/10/2026)", "resultado": "solo descripcion: sin comparar con las cuotas y sin validacion fuera de muestra"},
        {"que": "Numero de X por jornada frente al azar (estudio_distribucion_signos.py, 01/10/2026)", "resultado": "descripcion por jornada, no por partido"},
        {"que": "Especialistas en 0-0 (estudio_comportamientos.py, H6, 23/12/2026)", "resultado": "no demostrada: empeora a las cuotas en Primera y en Segunda"},
        {"que": "Senales prospectivas 'empata mucho en su campo' y 'empata mucho en liga' (contexto_partidos.py, desde la J32)", "resultado": "en observacion; umbrales sobre el porcentaje bruto de empates, sin comparar con las cuotas"},
        {"que": "Segunda familia prospectiva que apunta a la X: el favorito marca poco, el rival encaja poco, el favorito sin su goleador (contexto_partidos.py, desde la J32)", "resultado": "en observacion; se compara con la X de las cuotas sin condicionar"},
        {"que": "Pronostico prospectivo 'x' y 'x_fija' por cuotas, motor, contexto y ojeador (desde la J32)", "resultado": "en observacion"},
        {"que": "X fijas de nuestros boletos (auditoria J1-J31)", "resultado": "12 jugadas, 3 acertadas, 3,4 esperadas: sin riesgo propio medible"},
        {"que": "La X en Copa a partido unico (prorroga)", "resultado": "vale 0,39 veces la de las cuotas a 90 minutos (418 partidos de ESPN)"},
    ],
    "solo_predicen_que_el_favorito_no_gana_o_un_signo_que_no_es_la_X": [
        "estudio_ver_sorpresas.py (17/10): 'no gana el favorito'",
        "estudio_terceros_espana.py (21/10): gana el signo menos jugado",
        "estudio_sobrerreaccion_rachas.py (07/12): puntos frente a los esperados tras una racha",
        "estudio_fijos_y_reducida.py (08/12) y auditoria de Codex del 11/12: favoritos que ganan mas o menos de lo previsto",
        "estudio_comportamientos.py (23/12): H1, H3, H5 y H8 (no gana), H2 y H7 (no pierde), H4 (gana)",
        "primera familia de contexto_partidos.py: de sus 18 senales, diez van 'contra' el equipo, una 'a favor', una 'no pierde' y cuatro sin direccion (las otras dos son las de empate, arriba)",
        "segunda familia: cinco senales que apuntan a la victoria del rival",
    ],
    "prediccion_en_dos_etapas": {
        "que_falle_el_favorito": "implementada en observacion: primera familia de contexto_partidos.py, comparada con 1 menos la probabilidad del favorito en las cuotas",
        "empate_si_falla": "a medias: la segunda familia apunta a la X y cuenta cuantos favoritos caen por empate, pero compara con la X de las cuotas sin condicionar; nadie calculaba la X condicionada al fallo, X / (1 - favorito)",
        "victoria_del_rival_si_falla": "a medias, igual que la anterior",
        "que_anade_este_estudio": "la medida D1: el reparto del fallo del favorito frente al reparto implicito de las cuotas sin margen",
    },
}

HIPOTESIS = [
    {"id": "E1", "nombre": "Equipos que empatan por encima de lo esperado por sus cuotas", "sedes": ["casa", "fuera"],
     "sujeto": "el equipo que juega en esa sede",
     "rasgo": "en sus partidos previos en esa sede: (empates - suma de la X de las cuotas de esos partidos) / partidos"},
    {"id": "E2", "nombre": "Favoritos que pierden ventajas y terminan especificamente empatando", "sedes": ["favorito"],
     "sujeto": "el favorito de las cuotas (45 % o mas y el mayor de 1 y 2), juegue en casa o fuera",
     "rasgo": "de sus partidos previos en esa sede en los que fue por delante en algun momento, la parte que acabo en empate (minimo 3 por delante)",
     "por_que_una_sola_sede": "con el favorito fuera hay demasiado pocos partidos para evaluar por separado (visto en el recuento de filas del estudio anterior, no en sus resultados)"},
    {"id": "E3", "nombre": "Equipos que comienzan perdiendo y terminan especificamente empatando", "sedes": ["casa", "fuera"],
     "sujeto": "el equipo que juega en esa sede",
     "rasgo": "de sus partidos previos en esa sede en los que el primer gol fue del rival, la parte que acabo en empate (minimo 3)"},
    {"id": "E4", "nombre": "Enfrentamiento entre equipos que desperdician ventajas y equipos que rescatan empates", "sedes": ["partido"],
     "sujeto": "el partido",
     "rasgo": ("producto de [parte de los partidos por delante de un equipo que no gano] por [parte de los partidos por detras del otro que acabo en "
               "empate], cada una en su sede y con 3 casos como minimo; media de las dos direcciones (local desperdicia y visitante rescata, y al reves) "
               "cuando se pueden calcular las dos, o la unica disponible")},
]


def pruebas_previstas():
    return [f"{h['id']}|{sede}|{codigo}" for h in HIPOTESIS for sede in h["sedes"] for codigo in ec.COMPETICIONES]


def prerregistro():
    return {
        "version": VERSION,
        "que_es": "Definiciones escritas ANTES de ejecutar el estudio. Ninguna hipotesis es una regla ni toca el motor.",
        "inventario_previo": YA_INVESTIGADO,
        "objetivo_de_todas": "el partido acaba en empate (X); referencia: la X de las cuotas sin margen",
        "direccion_esperada": "en las cuatro, cuanto mayor es el rasgo mas X de la que dicen las cuotas (coeficiente positivo)",
        "hipotesis": HIPOTESIS,
        "datos_y_metodo": ("los de estudio_comportamientos.py version " + ec.VERSION + ": liga de Primera y Segunda 2023/24 a hoy, cuotas medias de football-data "
                           "sin margen, rasgos solo con partidos anteriores de la misma temporada y sede (minimo " + str(ec.MIN_SEDE) + " partidos y "
                           + str(ec.MIN_CASOS) + " casos), regresion logistica sobre el logit de la X de las cuotas mas el rasgo, cada temporada predicha "
                           "con las anteriores, permutacion de signos y Holm"),
        "pruebas_previstas": pruebas_previstas(),
        "correccion": f"Holm sobre las {len(pruebas_previstas())} pruebas de este estudio, se puedan evaluar o no",
        "criterio_de_exito": [
            "el coeficiente del rasgo es positivo en todos los pliegues evaluados",
            f"el log-loss fuera de muestra mejora a la X de las cuotas recalibrada con p de Holm menor que {ec.ALFA}",
            "el Brier fuera de muestra tambien mejora",
            "la mejora de log-loss aparece por separado en al menos dos pliegues",
        ],
        "medidas_de_decision_por_prueba": {
            "que_son": "secundarias: se publican siempre, pero no convierten en exito una prueba que no cumpla el criterio de arriba",
            "probabilidad_ajustada": "la X pasa a ser la del modelo y el 1 y el 2 se reparten el resto en la proporcion de las cuotas",
            "eleccion_del_doble": ("en cada partido de prueba, el doble de las cuotas (sus dos signos mas probables) frente al doble del modelo (los dos mas "
                                   "probables con la probabilidad ajustada); se cuentan los partidos en que difieren y cuantos acierta cada uno; prueba "
                                   "binomial unilateral sobre los discordantes"),
            "x_fija": "partidos de prueba en los que, con la probabilidad ajustada, la X es el signo mas probable: cuantos son y cuantas X salieron",
        },
        "medidas_descriptivas_sin_veredicto": {
            "aviso": "se calculan con todos los partidos, que ya se han usado en otros estudios: son descripcion, no prueba",
            "D1_dos_etapas": ("partidos con favorito (45 % o mas), por competicion y segun juegue en casa o fuera: (1) cuantas veces falla frente a la suma de "
                              "1 - favorito; (2) entre los que fallan, cuantos acaban en X frente a la suma de X / (1 - favorito), el reparto implicito de las cuotas"),
            "D2_dobles_con_las_cuotas": ("en todos los partidos, por competicion: que doble eligen las cuotas (1X, X2 o 12), cuanto acierta cada tipo frente a lo "
                                         "previsto, y cuanto habria acertado cada uno de los otros dos en esos mismos partidos"),
            "D3_x_fija_con_las_cuotas": ("en cuantos partidos la X es el signo mas probable de las cuotas; y por quintos de la X de las cuotas, X prevista frente "
                                         "a X salida y cuanto se deja de acertar por fijar la X en vez del signo mas probable"),
        },
        "que_pasa_si_se_cumple": "indicio a confirmar con partidos que aun no se han jugado; no es una regla ni cambia el motor",
        "que_pasa_si_no": "se publica como resultado negativo y no se repropone con otra definicion sin registrarla antes",
        "datos_ya_usados": ("estas temporadas ya se han mirado en estudio_x_pocos_goles, estudio_x_abajo_contra_arriba, estudio_colocacion_dobles y "
                            "estudio_comportamientos; Holm no corrige esas miradas anteriores"),
    }


# ---------------------------------------------------------------------------
# Rasgos de empate: solo con lo anterior a cada partido
# ---------------------------------------------------------------------------
def rasgos_de(entradas):
    n = len(entradas)
    if n < ec.MIN_SEDE:
        return None
    cuenta = lambda cond: sum(1 for e in entradas if cond(e))
    delante, detras, encajo = cuenta(lambda e: e["por_delante"]), cuenta(lambda e: e["por_detras"]), cuenta(lambda e: e["encajo_primero"])
    parte = lambda num, den: num / den if den >= ec.MIN_CASOS else None
    return {
        "n": n,
        "empata_de_mas": (cuenta(lambda e: e["resultado"] == "e") - sum(e["qx"] for e in entradas)) / n,
        "ventaja_en_empate": parte(cuenta(lambda e: e["por_delante"] and e["resultado"] == "e"), delante),
        "encaja_primero_y_empata": parte(cuenta(lambda e: e["encajo_primero"] and e["resultado"] == "e"), encajo),
        "desperdicia": parte(cuenta(lambda e: e["por_delante"] and e["resultado"] != "g"), delante),
        "rescata_empate": parte(cuenta(lambda e: e["por_detras"] and e["resultado"] == "e"), detras),
    }


def filas_de_estudio(partidos):
    """Filas de cada prueba de una temporada de una competicion, recorrida por fechas: los
    partidos de un mismo dia se describen con lo anterior a ese dia y solo despues entran en el
    historial. Tambien devuelve todos los partidos con cuotas y resultado (para las medidas D)."""
    filas, todos = defaultdict(list), []
    historial = defaultdict(lambda: {"casa": [], "fuera": []})
    por_dia = defaultdict(list)
    for p in partidos:
        por_dia[p["fecha"]].append(p)
    for dia in sorted(por_dia):
        for p in por_dia[dia]:
            q = p["q"]
            if not q or not p["final"]:
                continue
            gl, gv = p["final"]
            signo = "1" if gl > gv else "X" if gl == gv else "2"
            base = {"temporada": p["temporada"], "codigo": p["codigo"], "fecha": p["fecha"], "partido": f"{p['l']} - {p['v']}",
                    "q": q, "signo": signo, "p0": q["X"], "y": int(signo == "X")}
            todos.append(base)
            casa, fuera = rasgos_de(historial[p["li"]]["casa"]), rasgos_de(historial[p["vi"]]["fuera"])

            def anade(clave, x):
                if x is not None:
                    filas[clave].append({**base, "x": x})

            for sede, r in (("casa", casa), ("fuera", fuera)):
                if r:
                    anade(f"E1|{sede}", r["empata_de_mas"])
                    anade(f"E3|{sede}", r["encaja_primero_y_empata"])
            favorito = "casa" if q["1"] >= q["2"] else "fuera"
            del_favorito = casa if favorito == "casa" else fuera
            if q["1" if favorito == "casa" else "2"] >= ec.UMBRAL_FAVORITO and del_favorito:
                anade("E2|favorito", del_favorito["ventaja_en_empate"])
            if casa and fuera:
                productos = [a["desperdicia"] * b["rescata_empate"] for a, b in ((casa, fuera), (fuera, casa))
                             if a["desperdicia"] is not None and b["rescata_empate"] is not None]
                anade("E4|partido", sum(productos) / len(productos) if productos else None)
        for p in por_dia[dia]:
            if p["final"] and p["con_guion"] and p["q"]:
                historial[p["li"]]["casa"].append({**p["guion"]["local"], "qx": p["q"]["X"]})
                historial[p["vi"]]["fuera"].append({**p["guion"]["visitante"], "qx": p["q"]["X"]})
    return filas, todos


# ---------------------------------------------------------------------------
# Medidas de decision: el doble y la X fija
# ---------------------------------------------------------------------------
def ajustada(q, p_x):
    """La X pasa a ser p_x; el 1 y el 2 se reparten el resto en la proporcion de las cuotas."""
    resto = q["1"] + q["2"]
    return {"1": (1 - p_x) * q["1"] / resto, "X": p_x, "2": (1 - p_x) * q["2"] / resto}


def doble_de(probs):
    """Los dos signos mas probables, en el orden 1 X 2 ('1X', 'X2' o '12')."""
    fuera = min(S, key=lambda s: (probs[s], S.index(s)))
    return "".join(s for s in S if s != fuera)


def p_binomial_unilateral(exitos, total):
    """P de sacar 'exitos' o mas en 'total' lanzamientos de una moneda."""
    if total == 0:
        return None
    return sum(math.comb(total, k) for k in range(exitos, total + 1)) / 2 ** total


def decisiones(predicciones):
    """Con las predicciones fuera de muestra de una prueba: eleccion del doble y X fija."""
    distintos = solo_modelo = solo_cuotas = aciertos_modelo = aciertos_cuotas = 0
    fijas = {"partidos": 0, "x_salieron": 0, "x_previstas_por_el_modelo": 0.0, "x_previstas_por_las_cuotas": 0.0}
    for d in predicciones:
        f = d["fila"]
        adj = ajustada(f["q"], d["p_modelo"])
        doble_cuotas, doble_modelo = doble_de(f["q"]), doble_de(adj)
        acierta_cuotas, acierta_modelo = f["signo"] in doble_cuotas, f["signo"] in doble_modelo
        aciertos_cuotas, aciertos_modelo = aciertos_cuotas + acierta_cuotas, aciertos_modelo + acierta_modelo
        if doble_cuotas != doble_modelo:
            distintos += 1
            solo_modelo += acierta_modelo and not acierta_cuotas
            solo_cuotas += acierta_cuotas and not acierta_modelo
        if adj["X"] >= max(adj["1"], adj["2"]):
            fijas["partidos"] += 1
            fijas["x_salieron"] += f["signo"] == "X"
            fijas["x_previstas_por_el_modelo"] += adj["X"]
            fijas["x_previstas_por_las_cuotas"] += f["q"]["X"]
    fijas = {k: round(v, 2) if isinstance(v, float) else v for k, v in fijas.items()}
    # Anadido el 23/12/2026 DESPUES de ver los resultados (no esta en el prerregistro): el doble que sale de
    # recalibrar la X de las cuotas SIN el rasgo, para separar lo que pone el rasgo de lo que pone la recalibracion.
    base = {"aciertos": 0, "partidos_en_que_difiere_de_las_cuotas": 0, "solo_acierta_el_recalibrado": 0, "solo_aciertan_las_cuotas": 0,
            "el_rasgo_cambia_el_doble_del_recalibrado": 0, "ahi_solo_acierta_el_del_rasgo": 0, "ahi_solo_acierta_el_recalibrado": 0}
    for d in predicciones:
        f = d["fila"]
        de_cuotas, de_base, de_modelo = doble_de(f["q"]), doble_de(ajustada(f["q"], d["p_base"])), doble_de(ajustada(f["q"], d["p_modelo"]))
        ac, ab, am = f["signo"] in de_cuotas, f["signo"] in de_base, f["signo"] in de_modelo
        base["aciertos"] += ab
        if de_base != de_cuotas:
            base["partidos_en_que_difiere_de_las_cuotas"] += 1
            base["solo_acierta_el_recalibrado"] += ab and not ac
            base["solo_aciertan_las_cuotas"] += ac and not ab
        if de_modelo != de_base:
            base["el_rasgo_cambia_el_doble_del_recalibrado"] += 1
            base["ahi_solo_acierta_el_del_rasgo"] += am and not ab
            base["ahi_solo_acierta_el_recalibrado"] += ab and not am
    return {"partidos": len(predicciones),
            "doble": {"aciertos_con_las_cuotas": aciertos_cuotas, "aciertos_con_el_modelo": aciertos_modelo, "partidos_en_que_difieren": distintos,
                      "solo_acierta_el_modelo": solo_modelo, "solo_aciertan_las_cuotas": solo_cuotas,
                      "p_binomial_unilateral": p_binomial_unilateral(solo_modelo, solo_modelo + solo_cuotas)},
            "x_fija_segun_el_modelo": fijas,
            "no_registrado_anadido_despues_de_ver_los_resultados": {"doble_de_las_cuotas_recalibradas_sin_el_rasgo": base}}


# ---------------------------------------------------------------------------
# Medidas descriptivas (sin veredicto)
# ---------------------------------------------------------------------------
def _z(observado, esperado, varianza):
    return round((observado - esperado) / math.sqrt(varianza), 2) if varianza > 0 else None


def dos_etapas(partidos):
    """D1: fallo del favorito y reparto del fallo frente al implicito de las cuotas."""
    salida = {}
    for nombre, es_casa in (("favorito_en_casa", True), ("favorito_fuera", False)):
        fav = [p for p in partidos if (p["q"]["1"] >= p["q"]["2"]) == es_casa and max(p["q"]["1"], p["q"]["2"]) >= ec.UMBRAL_FAVORITO]
        signo = "1" if es_casa else "2"
        falla = [p for p in fav if p["signo"] != signo]
        pf = [1 - p["q"][signo] for p in fav]
        cond = [p["q"]["X"] / (1 - p["q"][signo]) for p in falla]
        empates = sum(p["signo"] == "X" for p in falla)
        salida[nombre] = {
            "partidos": len(fav),
            "etapa_1_falla": {"observado": len(falla), "previsto_por_las_cuotas": round(sum(pf), 1), "z": _z(len(falla), sum(pf), sum(x * (1 - x) for x in pf))},
            "etapa_2_entre_los_que_fallan": {"fallos": len(falla), "por_empate": empates, "por_victoria_del_rival": len(falla) - empates,
                                             "empates_previstos_por_el_reparto_de_las_cuotas": round(sum(cond), 1),
                                             "z": _z(empates, sum(cond), sum(x * (1 - x) for x in cond)),
                                             "parte_de_empate_observada": round(empates / len(falla), 4) if falla else None,
                                             "parte_de_empate_implicita": round(sum(cond) / len(falla), 4) if falla else None}}
    return salida


def dobles_con_las_cuotas(partidos):
    """D2: el doble que eligen las cuotas y lo que habrian acertado los otros dos."""
    salida = {}
    for tipo in ("1X", "X2", "12"):
        grupo = [p for p in partidos if doble_de(p["q"]) == tipo]
        previsto = [sum(p["q"][s] for s in tipo) for p in grupo]
        aciertos = sum(p["signo"] in tipo for p in grupo)
        salida[tipo] = {"partidos_en_que_lo_eligen_las_cuotas": len(grupo), "aciertos": aciertos, "previstos": round(sum(previsto), 1),
                        "z": _z(aciertos, sum(previsto), sum(x * (1 - x) for x in previsto)),
                        "habria_acertado_cada_doble": {otro: sum(p["signo"] in otro for p in grupo) for otro in ("1X", "X2", "12")}}
    salida["siempre_el_de_las_cuotas"] = {"partidos": len(partidos), "aciertos": sum(p["signo"] in doble_de(p["q"]) for p in partidos)}
    return salida


def x_fija_con_las_cuotas(partidos):
    """D3: cuando es la X el signo mas probable, y la X por quintos de su probabilidad."""
    arriba = [p for p in partidos if p["q"]["X"] >= max(p["q"]["1"], p["q"]["2"])]
    orden = sorted(partidos, key=lambda p: p["q"]["X"])
    quintos = []
    for i in range(5):
        tramo = orden[i * len(orden) // 5:(i + 1) * len(orden) // 5]
        if not tramo:
            continue
        px = [p["q"]["X"] for p in tramo]
        salieron = sum(p["signo"] == "X" for p in tramo)
        quintos.append({"partidos": len(tramo), "x_de_las_cuotas_entre": [round(px[0], 3), round(px[-1], 3)],
                        "x_prevista": round(sum(px) / len(tramo), 4), "x_salio": round(salieron / len(tramo), 4),
                        "z": _z(salieron, sum(px), sum(x * (1 - x) for x in px)),
                        "signo_mas_probable_previsto": round(sum(max(p["q"].values()) for p in tramo) / len(tramo), 4),
                        "signo_mas_probable_salio": round(sum(p["signo"] == max(S, key=lambda s: p["q"][s]) for p in tramo) / len(tramo), 4)})
    return {"partidos": len(partidos), "x_es_el_signo_mas_probable_de_las_cuotas": {"partidos": len(arriba), "x_salieron": sum(p["signo"] == "X" for p in arriba)},
            "x_maxima_de_las_cuotas": round(max(p["q"]["X"] for p in partidos), 4) if partidos else None, "por_quintos_de_la_x": quintos}


# ---------------------------------------------------------------------------
# Seguimiento prospectivo (23/12/2026, revision de Codex del commit 8fdf2fa7b4)
# ---------------------------------------------------------------------------
# Lo que queda EN OBSERVACION se mide solo con partidos posteriores al corte, con el modelo
# congelado hoy, y se mira una sola vez. No hay mas estudios retrospectivos sobre los partidos
# jugados hasta el corte. Nada de esto entra en el motor ni en el boleto.
SEGUIMIENTO = ec.DIRECTORIO / "seguimiento_prospectivo.json"
SEGUIMIENTO_RESULTADOS = ec.DIRECTORIO / "seguimiento_prospectivo_resultados.json"
CORTE_PROSPECTIVO = "2026-12-23"            # los partidos de este dia o anteriores ya se han usado
TEMPORADA_PROSPECTIVA = "2026_2027"
PARTIDOS_DE_LIGA_DE_SEGUNDA = 462           # 22 equipos, liga regular: cuando esten todos, la unica mirada
EN_OBSERVACION = ("E3|casa|esp.2", "E3|fuera|esp.2")


def congelar_modelo(filas):
    """Ajusta, con las filas dadas, la X de las cuotas recalibrada y el modelo con el rasgo, y
    devuelve los parametros para aplicarlos despues tal cual. No mide ningun acierto."""
    media = sum(f["x"] for f in filas) / len(filas)
    desviacion = math.sqrt(sum((f["x"] - media) ** 2 for f in filas) / len(filas))
    if desviacion < 1e-9:
        raise ValueError("el rasgo no varia: no hay modelo que congelar")
    y = [f["y"] for f in filas]
    base = ec.ajustar_logistica([[1.0, ec._logit(f["p0"])] for f in filas], y)
    completo = ec.ajustar_logistica([[1.0, ec._logit(f["p0"]), (f["x"] - media) / desviacion] for f in filas], y)
    return {"partidos_de_ajuste": len(filas), "media_del_rasgo": media, "desviacion_del_rasgo": desviacion,
            "cuotas_recalibradas": list(base), "con_el_rasgo": list(completo)}


def evaluar_congelado(modelo, filas):
    """Aplica un modelo congelado a partidos que no intervinieron en su ajuste."""
    b, c = modelo["cuotas_recalibradas"], modelo["con_el_rasgo"]
    filas_p = []
    for f in filas:
        z = (f["x"] - modelo["media_del_rasgo"]) / modelo["desviacion_del_rasgo"]
        filas_p.append((f["y"], f["p0"], ec._sigmoide(b[0] + b[1] * ec._logit(f["p0"])),
                        ec._sigmoide(c[0] + c[1] * ec._logit(f["p0"]) + c[2] * z)))
    n = len(filas_p)
    diferencias = [ec._perdida(pb, y) - ec._perdida(pm, y) for y, _, pb, pm in filas_p]
    media_de = lambda g: round(sum(g(*r) for r in filas_p) / n, 5)
    return {"partidos": n, "x_salio": media_de(lambda y, p0, pb, pm: y), "x_de_las_cuotas": media_de(lambda y, p0, pb, pm: p0),
            "log_loss": {"cuotas_sin_recalibrar": media_de(lambda y, p0, pb, pm: ec._perdida(p0, y)),
                         "cuotas_recalibradas": media_de(lambda y, p0, pb, pm: ec._perdida(pb, y)),
                         "con_el_rasgo": media_de(lambda y, p0, pb, pm: ec._perdida(pm, y))},
            "brier": {"cuotas_recalibradas": media_de(lambda y, p0, pb, pm: (pb - y) ** 2), "con_el_rasgo": media_de(lambda y, p0, pb, pm: (pm - y) ** 2)},
            "mejora_de_log_loss": round(sum(diferencias) / n, 5), "p_sin_corregir": ec.p_de_permutacion(diferencias)}


def _filas_de(codigo, directorio_csv, temporadas=None):
    filas, cuentas = defaultdict(list), {}
    for temporada in temporadas or ec.TEMPORADAS:
        partidos = ce.cargar(temporada, codigo)["partidos"]
        if not partidos:
            continue
        lista, cuenta = ec.partidos_con_cuotas(partidos, ec._csv(temporada, codigo, directorio_csv), temporada, codigo)
        cuentas[temporada] = cuenta
        for clave, lote in filas_de_estudio(lista)[0].items():
            filas[f"{clave}|{codigo}"] += lote
    return filas, cuentas


def registro_de_seguimiento(modelos, ahora):
    return {
        "version": VERSION, "escrito_en": ahora, "corte": CORTE_PROSPECTIVO,
        "que_es": ("Lo que queda en observacion tras el estudio de empates. Se mide SOLO con partidos posteriores al corte, con los "
                   "parametros congelados aqui, y no cambia ninguna probabilidad ni ningun boleto."),
        "en_observacion": [{
            "prueba": clave,
            "que": ("Locales" if "casa" in clave else "Visitantes") + " de Segunda que, cuando encajan primero, acaban empatando (rasgo E3 del prerregistro "
                   "de empates, misma definicion)",
            "en_el_estudio_retrospectivo": ("signo esperado y mejora en los tres pliegues, sin distinguirse del azar (p 0,10)" if "casa" in clave
                                            else "mejora con el signo CONTRARIO al esperado (p 0,07 sin corregir): por eso no se le fija direccion"),
            "modelo_congelado": modelos[clave],
        } for clave in EN_OBSERVACION],
        "como_se_mide": {
            "partidos": f"liga de Segunda {TEMPORADA_PROSPECTIVA.replace('_', '/')} con fecha posterior al {CORTE_PROSPECTIVO}, con cuotas y con el rasgo calculable",
            "una_sola_mirada": f"cuando esten jugados los {PARTIDOS_DE_LIGA_DE_SEGUNDA} partidos de la liga regular; antes, `seguimiento` solo cuenta partidos",
            "criterio": [f"el log-loss mejora a la X de las cuotas recalibrada (congelada) con p de Holm menor que {ec.ALFA} sobre las dos pruebas",
                         "el Brier tambien mejora"],
            "si_se_cumple": "indicio confirmado fuera de muestra: se propone a Marc y a Codex que hacer con el; no entra solo en el motor",
            "si_no": "se cierra como ruido y no se repropone con otra definicion",
        },
        "exploratorias_sin_estudio_registrado": [{
            "que": "Recalibrar la X de las cuotas de Primera con las temporadas anteriores para elegir el doble",
            "de_donde_sale": ("comprobacion anadida DESPUES de ver los resultados del estudio de empates: 34 decisiones ganadas y 22 perdidas en el "
                              "conjunto mayor (p 0,07 sin corregir); en Segunda no aparece"),
            "estado": "exploratoria: no es un hallazgo y no se usa",
            "si_se_estudia": f"se registra antes el metodo y se usan solo partidos posteriores al {CORTE_PROSPECTIVO}, que hoy no se conocen",
        }],
        "veda": {
            "que": (f"No se hacen mas investigaciones retrospectivas sobre los partidos de liga de Primera y Segunda de 2023/24 al {CORTE_PROSPECTIVO} "
                    "(2.907 con cuotas). Ya se han usado en al menos cinco estudios y cada prueba nueva sobre ellos aumenta la probabilidad de "
                    "encontrar un patron por casualidad."),
            "decidido_por": "Codex y Marc, 23/12/2026",
            "que_si_se_puede": "medir con partidos nuevos lo que este registrado antes, y describir (sin veredicto) lo que se archiva antes de cada cierre",
        },
        "x_fija": ("La X fue el signo individual mas probable de las cuotas en 11 de 2.907 partidos. Una X fija se valora como cualquier otro fijo, "
                   "por su probabilidad: no hay ninguna penalizacion por ser una X ni ninguna cuota minima de empates."),
    }


def congelar(directorio_csv=None):
    if SEGUIMIENTO.exists():
        raise SystemExit("NO SE CONGELA: el seguimiento ya esta escrito y sus parametros no se vuelven a ajustar.")
    filas, _ = _filas_de("esp.2", directorio_csv)
    modelos = {}
    for clave in EN_OBSERVACION:
        previas = [f for f in filas[clave] if f["fecha"] <= CORTE_PROSPECTIVO]
        modelos[clave] = {**congelar_modelo(previas), "ajustado_con": f"partidos hasta el {CORTE_PROSPECTIVO} inclusive"}
    registro = registro_de_seguimiento(modelos, datetime.now(timezone.utc).isoformat(timespec="seconds"))
    SEGUIMIENTO.write_text(json.dumps(registro, ensure_ascii=False, indent=1) + "\n", encoding="utf-8", newline="\n")
    return registro


def estado_del_seguimiento(registro, filas, jugados):
    """Antes de la unica mirada solo cuenta partidos; con la liga completa, aplica los modelos congelados."""
    nuevas = {o["prueba"]: [f for f in filas.get(o["prueba"], []) if f["fecha"] > registro["corte"] and f["temporada"] == TEMPORADA_PROSPECTIVA]
              for o in registro["en_observacion"]}
    salida = {"corte": registro["corte"], "partidos_de_liga_jugados": jugados, "partidos_nuevos_por_prueba": {k: len(v) for k, v in nuevas.items()}}
    if jugados < PARTIDOS_DE_LIGA_DE_SEGUNDA:
        return {**salida, "estado": f"midiendo: faltan {PARTIDOS_DE_LIGA_DE_SEGUNDA - jugados} partidos de liga para la unica mirada; no se calcula nada antes"}
    pruebas = {o["prueba"]: evaluar_congelado(o["modelo_congelado"], nuevas[o["prueba"]]) for o in registro["en_observacion"] if nuevas[o["prueba"]]}
    ajustadas = ec.holm({k: p["p_sin_corregir"] for k, p in pruebas.items()}, len(registro["en_observacion"]))
    for k, p in pruebas.items():
        p["p_de_holm"] = round(ajustadas[k], 4)
        p["cumple"] = p["mejora_de_log_loss"] > 0 and ajustadas[k] < ec.ALFA and p["brier"]["con_el_rasgo"] < p["brier"]["cuotas_recalibradas"]
    return {**salida, "estado": "mirada unica hecha", "pruebas": pruebas}


def seguimiento(directorio_csv=None):
    registro = json.loads(SEGUIMIENTO.read_text(encoding="utf-8"))
    filas, cuentas = _filas_de("esp.2", directorio_csv, [TEMPORADA_PROSPECTIVA])
    estado = estado_del_seguimiento(registro, filas, (cuentas.get(TEMPORADA_PROSPECTIVA) or {}).get("de_liga", 0))
    if "pruebas" in estado:
        SEGUIMIENTO_RESULTADOS.write_text(json.dumps({**estado, "mirado_en": datetime.now(timezone.utc).isoformat(timespec="seconds")},
                                                     ensure_ascii=False, indent=1) + "\n", encoding="utf-8", newline="\n")
    return estado


def ejecutar(directorio_csv=None):
    registro = json.loads(PRERREGISTRO.read_text(encoding="utf-8"))
    if registro.get("contenido", {}).get("version") != VERSION or registro.get("sha256") != ec._huella(prerregistro()):
        raise SystemExit("NO SE EJECUTA: el prerregistro guardado no es el de esta version del estudio. Registrar antes.")
    filas, todos, datos = defaultdict(list), defaultdict(list), {}
    for codigo in ec.COMPETICIONES:
        for temporada in ec.TEMPORADAS:
            partidos = ce.cargar(temporada, codigo)["partidos"]
            if not partidos:
                continue
            lista, cuenta = ec.partidos_con_cuotas(partidos, ec._csv(temporada, codigo, directorio_csv), temporada, codigo)
            datos[f"{codigo}|{temporada}"] = cuenta
            nuevas, completos = filas_de_estudio(lista)
            todos[codigo] += completos
            for clave, lote in nuevas.items():
                filas[f"{clave}|{codigo}"] += lote
    pruebas = {clave: ec.evaluar(filas.get(clave, []), con_predicciones=True) for clave in pruebas_previstas()}
    for p in pruebas.values():
        predicciones = p.pop("_predicciones", None)
        if predicciones:
            p["decisiones"] = decisiones(predicciones)
    pruebas = ec.veredictos(pruebas, total=len(pruebas_previstas()))
    cumplen = [c for c, p in pruebas.items() if p.get("veredicto", "").startswith("cumple")]
    salida = {"version": VERSION, "ejecutado_en": datetime.now(timezone.utc).isoformat(timespec="seconds"),
              "prerregistro": {"sha256": registro["sha256"], "registrado_en": registro["registrado_en"]},
              "aviso": ("'observado' o 'salio' es lo que paso; 'previsto' es una probabilidad estimada antes del partido. Estas temporadas ya se "
                        "habian usado en otros estudios: un hallazgo de aqui necesita confirmacion prospectiva. Nada cambia el motor ni el boleto."),
              "datos": datos, "pruebas": pruebas, "cumplen_el_criterio": cumplen,
              "descriptivas": {codigo: {"D1_dos_etapas": dos_etapas(lista), "D2_dobles_con_las_cuotas": dobles_con_las_cuotas(lista),
                                        "D3_x_fija_con_las_cuotas": x_fija_con_las_cuotas(lista)} for codigo, lista in todos.items()}}
    RESULTADOS.write_text(json.dumps(salida, ensure_ascii=False, indent=1) + "\n", encoding="utf-8", newline="\n")
    return salida


def main(argv=None):
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    sub = ap.add_subparsers(dest="orden", required=True)
    sub.add_parser("registrar", help="escribe el prerregistro; se niega si ya hay resultados de esta version")
    e = sub.add_parser("ejecutar", help="ejecuta el estudio registrado")
    e.add_argument("--csv", default=None, help="carpeta con los CSV de football-data ya descargados; sin ella usa la red")
    c = sub.add_parser("congelar", help="escribe UNA vez el seguimiento prospectivo con los parametros de hoy; no mide nada")
    c.add_argument("--csv", default=None)
    s = sub.add_parser("seguimiento", help="cuenta los partidos nuevos; solo calcula cuando la liga de Segunda ha terminado")
    s.add_argument("--csv", default=None)
    args = ap.parse_args(argv)
    if args.orden == "congelar":
        registro = congelar(args.csv)
        for o in registro["en_observacion"]:
            print(f"{o['prueba']}: congelado con {o['modelo_congelado']['partidos_de_ajuste']} partidos hasta el {registro['corte']}")
        return 0
    if args.orden == "seguimiento":
        estado = seguimiento(args.csv)
        print(f"Seguimiento desde el {estado['corte']}: {estado['partidos_nuevos_por_prueba']} | {estado['estado']}")
        for clave, p in (estado.get("pruebas") or {}).items():
            print(f"  {clave}: n={p['partidos']} mejora de log-loss {p['mejora_de_log_loss']:+.5f} p {p['p_sin_corregir']:.3f} Holm {p['p_de_holm']:.3f} cumple={p['cumple']}")
        return 0
    if args.orden == "registrar":
        if RESULTADOS.exists():
            try:
                if json.loads(RESULTADOS.read_text(encoding="utf-8")).get("version") == VERSION:
                    print("NO SE REGISTRA: ya hay resultados de esta version. Una definicion nueva necesita una version nueva.")
                    return 1
            except ValueError:
                pass
        contenido = prerregistro()
        ec.DIRECTORIO.mkdir(parents=True, exist_ok=True)
        PRERREGISTRO.write_text(json.dumps({"registrado_en": datetime.now(timezone.utc).isoformat(timespec="seconds"),
                                            "sha256": ec._huella(contenido), "contenido": contenido}, ensure_ascii=False, indent=1) + "\n",
                                encoding="utf-8", newline="\n")
        print(f"Prerregistro {VERSION} escrito: {len(HIPOTESIS)} hipotesis, {len(pruebas_previstas())} pruebas previstas.")
        return 0
    salida = ejecutar(args.csv)
    for clave, p in salida["pruebas"].items():
        if not p.get("evaluable"):
            print(f"{clave}: {p['veredicto']} ({p['filas']} filas)")
            continue
        d = p["decisiones"]["doble"]
        print(f"{clave}: n={p['fuera_de_muestra']} X salio {p['observado']:.3f} cuotas {p['previsto_por_el_mercado']:.3f} | log-loss "
              f"{p['log_loss']['mercado_recalibrado']:.4f} -> {p['log_loss']['con_el_rasgo']:.4f} ({p['mejora_de_log_loss']:+.5f}) | p {p['p_sin_corregir']:.3f} "
              f"Holm {p['p_de_holm']:.3f} | doble: difieren {d['partidos_en_que_difieren']}, modelo {d['solo_acierta_el_modelo']} cuotas {d['solo_aciertan_las_cuotas']} | "
              f"X fija del modelo: {p['decisiones']['x_fija_segun_el_modelo']['partidos']} | {p['veredicto']}")
    print(f"Cumplen el criterio: {salida['cumplen_el_criterio'] or 'ninguna'}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
