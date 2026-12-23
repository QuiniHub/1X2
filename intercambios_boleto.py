"""Todos los intercambios al mismo precio de un boleto directo, con lo que se vio de cada partido.

Por que existe (22/12/2026, cierre de la J31, 13 de 14). El registro guardaba UN cambio por
signo dejado fuera. En la J31 el boleto sellado tenia 156 intercambios posibles sin gastar
mas; diez subian la probabilidad de 14 con las cuotas reales; tres de esos diez daban el 14
(todos metian la X de Tenerife-Oviedo, que estaba observada) y el primero de la lista daba 12.
La lista sola no decide: hay que verla entera, con las observaciones del partido que recibe la
cobertura y del que la pierde, y con lo que le pasa al Elige 8.

Un intercambio: una casilla que no es triple recibe un signo, y otra casilla con un signo mas
pierde uno. Las columnas de la Quiniela no cambian. El coste del Elige 8 si puede cambiar.

SOLO LISTA Y MEDIDA. No toca probabilidades ni signos. Las tres estrategias que salen de la
lista se guardan ANTES del cierre con el boleto que recomienda cada una; despues solo se
evalua ese boleto, nunca otro de la lista elegido a la vista del resultado.

PREGUNTA ESCRITA ANTES DE TENER DATOS (22/12/2026): cada estrategia, ¿suma mas aciertos que
el boleto sellado al mismo precio? Se decide con 20 jornadas DECISIVAS (aquellas en que la
recomendacion gana o pierde algun acierto frente al sellado; las iguales se guardan y no
deciden). Con menos, 'datos_insuficientes'. Con 20 o mas: prueba binomial exacta de una cola
sobre las decisivas, con el umbral 0,05 repartido entre las tres estrategias (0,0167: 16 de
20), y ademas saldo de aciertos positivo. Si no, se cierra.

Revisado el 22/12/2026, antes de tener ningun dato (revision externa, reproducida): la primera
version pedia 20 jornadas con recomendacion y el 75 % de las decisivas; con 19 iguales y una
ganada decia 'proponerlo_a_marc'.
"""
from math import comb

S = ("1", "X", "2")
PRECIO_ELIGE8 = 0.5
UMBRAL_FAVORITO_DEBIL = 0.45
MIN_DECISIVAS = 20
ALFA = 0.05
CRITERIO_ESTRATEGIAS = {
    "escrito_el": "2026-12-22",
    "revisado_el": "2026-12-22, antes de tener datos: la unidad que decide es la jornada decisiva y se exige prueba binomial exacta corregida y saldo positivo (revision externa)",
    "pregunta": "Cada estrategia de intercambio, ¿suma mas aciertos que el boleto sellado al mismo precio?",
    "cuando": "con 20 jornadas decisivas (la recomendacion gana o pierde algun acierto frente al sellado); las iguales se guardan y no deciden",
    "decision": {"datos_insuficientes": "menos de 20 jornadas decisivas",
                 "proponerlo_a_marc": "binomial exacta de una cola sobre las decisivas con p <= 0,05 / 3 estrategias (16 de 20) Y saldo de aciertos positivo",
                 "cerrar": "20 decisivas o mas y cualquier otro resultado"},
    "nota": ("La J31 no cuenta: sus intercambios se reconstruyeron despues del resultado. El veredicto es sobre aciertos; "
             "la frecuencia de 13 o mas y de 14 se da aparte y solo describe (son demasiado raras para decidir con ellas)."),
}
ESTRATEGIAS = {
    "mejor_intercambio_matematico": "el intercambio que mas sube el 14 con las cuotas; si ninguno lo sube, no recomienda nada",
    "x_del_ojeador": "el mejor intercambio que mete una X sugerida por una observacion guardada antes del cierre",
    "proteger_favorito_debil": "el mejor intercambio que cubre un fijo cuyo favorito no llega al 45 % en las cuotas",
}


def p_binomial(ganan, decisivas):
    """P(X >= ganan) con X ~ Binomial(decisivas, 1/2): lo probable que es ganar tantas veces por azar."""
    if decisivas <= 0:
        return None
    return sum(comb(decisivas, i) for i in range(ganan, decisivas + 1)) / 2 ** decisivas


def veredicto(ganan, pierden, saldo, comparaciones, favorable, desfavorable):
    """El estado de una estrategia o de un autor. Favorable solo con MIN_DECISIVAS jornadas
    decisivas, binomial exacta por debajo de ALFA repartido entre `comparaciones`, y saldo
    positivo. Las jornadas iguales no acercan ni alejan el veredicto."""
    decisivas = ganan + pierden
    p = p_binomial(ganan, decisivas)
    alfa = ALFA / max(1, comparaciones)
    if decisivas < MIN_DECISIVAS:
        estado = "datos_insuficientes: %d de %d jornadas decisivas" % (decisivas, MIN_DECISIVAS)
    elif p <= alfa and saldo > 0:
        estado = favorable
    else:
        estado = desfavorable
    return {"decisivas": decisivas, "p_binomial": round(p, 4) if p is not None else None,
            "alfa_corregida": round(alfa, 4), "comparaciones": comparaciones, "estado": estado}


def _frecuencia(veces, total):
    return round(veces / total, 3) if total else None


def p13_p14(signos, probs):
    """(P(13 o mas), P(14)) de un boleto directo; partidos independientes."""
    c = [sum(q[s] for s in sig) for sig, q in zip(signos, probs)]
    p14 = 1.0
    for v in c:
        p14 *= v
    p13 = 0.0
    for i, v in enumerate(c):
        resto = 1.0
        for j, w in enumerate(c):
            if j != i:
                resto *= w
        p13 += (1 - v) * resto
    return p13 + p14, p14


def coste_elige8(signos, nums):
    n = 1
    for k in nums:
        n *= len(signos[k - 1])
    return round(PRECIO_ELIGE8 * n, 2)


def _resumen_obs(o):
    return {"id": o.get("id"), "tipo": o.get("tipo"), "signos_sugeridos": list(o.get("signos_sugeridos") or []),
            "que_se_vio": (o.get("que_se_vio") or "")[:200], "fuente": o.get("fuente")}


def todos(signos, probs, elige8=None, observaciones=None):
    """Todos los intercambios al mismo precio, del que mas sube el 14 al que mas lo baja.

    probs: 14 ternas {1, X, 2} en tanto por uno (la MISMA vara para ordenar y para valorar).
    elige8: los 8 partidos del Elige 8, si se juega. observaciones: las guardadas antes del
    cierre (las historicas no entran: se escribieron sabiendo el resultado)."""
    signos = list(signos)
    obs = [o for o in observaciones or [] if o.get("momento") != "historica"]
    base13, base14 = p13_p14(signos, probs)
    e8_antes = coste_elige8(signos, elige8) if elige8 else None
    filas = []
    for k in range(1, 15):
        if len(signos[k - 1]) >= 3:
            continue
        for s in S:
            if s in signos[k - 1]:
                continue
            for d in range(1, 15):
                if d == k or len(signos[d - 1]) != len(signos[k - 1]) + 1:
                    continue
                for f in signos[d - 1]:
                    nuevo = list(signos)
                    nuevo[k - 1] = "".join(x for x in S if x in signos[k - 1] + s)
                    nuevo[d - 1] = signos[d - 1].replace(f, "")
                    p13, p14 = p13_p14(nuevo, probs)
                    mejora = p14 > base14 * (1 + 1e-9)
                    a_favor = [_resumen_obs(o) for o in obs if o.get("num") == k and s in (o.get("signos_sugeridos") or [])]
                    en_contra = [_resumen_obs(o) for o in obs if o.get("num") == d and f in (o.get("signos_sugeridos") or [])]
                    usadas = {o["id"] for o in a_favor + en_contra}
                    fila = {
                        "entra": {"num": k, "signo": s, "cuota": round(probs[k - 1][s] * 100, 1)},
                        "sale": {"num": d, "signo": f, "cuota": round(probs[d - 1][f] * 100, 1)},
                        "signos": nuevo, "p14": round(p14, 6), "p13_mas": round(p13, 6),
                        "mejora_el_14": mejora,
                        "cambio_relativo_del_14": round(p14 / base14 - 1, 4) if base14 > 0 else None,
                        "a_favor": a_favor,          # observaciones que sugerian el signo que entra
                        "en_contra": en_contra,      # observaciones que sugerian el signo que sale
                        "otras_observaciones": [o.get("id") for o in obs if o.get("num") in (k, d) and o.get("id") not in usadas],
                        "candidato_a_revision": mejora and bool(a_favor),
                    }
                    if elige8:
                        despues = coste_elige8(nuevo, elige8)
                        fila["elige8"] = {"coste_antes_eur": e8_antes, "coste_despues_eur": despues,
                                          "diferencia_eur": round(despues - e8_antes, 2),
                                          "cambia_el_coste": abs(despues - e8_antes) > 1e-9}
                    # Siempre presente: None = no se sabe porque no se dio el Elige 8.
                    fila["cambia_el_coste_del_elige8"] = fila["elige8"]["cambia_el_coste"] if elige8 else None
                    filas.append(fila)
    filas.sort(key=lambda x: (-x["p14"], x["entra"]["num"], x["entra"]["signo"], x["sale"]["num"], x["sale"]["signo"]))
    return {"p14_del_boleto": round(base14, 6), "p13_mas_del_boleto": round(base13, 6),
            "total": len(filas), "mejoran_el_14": sum(1 for x in filas if x["mejora_el_14"]),
            "candidatos_a_revision": sum(1 for x in filas if x["candidato_a_revision"]),
            "con_elige8": bool(elige8),
            "cambian_el_coste_del_elige8": sum(1 for x in filas if x["cambia_el_coste_del_elige8"]) if elige8 else None,
            "mejoran_el_14_sin_tocar_el_elige8": (sum(1 for x in filas if x["mejora_el_14"] and not x["cambia_el_coste_del_elige8"])
                                                  if elige8 else None),
            "intercambios": filas}


def recomendaciones(lista, signos, probs):
    """El boleto que recomienda cada estrategia. Se guarda antes del cierre: una estrategia
    sin intercambio que cumpla su condicion no recomienda nada (y esa jornada no le cuenta)."""
    filas = lista["intercambios"]
    def primera(filtro):
        for x in filas:
            if filtro(x):
                return {"signos": x["signos"], "p14": x["p14"], "mejora_el_14": x["mejora_el_14"],
                        "entra": x["entra"], "sale": x["sale"],
                        "cambia_el_coste_del_elige8": x["cambia_el_coste_del_elige8"], "elige8": x.get("elige8"),
                        "observaciones": [o["id"] for o in x["a_favor"]], "en_contra": [o["id"] for o in x["en_contra"]]}
        return None
    def fijo_debil(x):
        k = x["entra"]["num"]
        return len(signos[k - 1]) == 1 and max(probs[k - 1].values()) < UMBRAL_FAVORITO_DEBIL
    return {
        "mejor_intercambio_matematico": primera(lambda x: x["mejora_el_14"]),
        "x_del_ojeador": primera(lambda x: x["entra"]["signo"] == "X" and x["a_favor"]),
        "proteger_favorito_debil": primera(fijo_debil),
    }


def bloque_para_el_registro(signos, probs, elige8=None, observaciones=None, cuantos=10):
    """Lo que se congela con el boleto: los `cuantos` primeros con sus observaciones, la lista
    entera en corto (para contar despues cuantos habrian ganado o perdido) y las recomendaciones."""
    lista = todos(signos, probs, elige8, observaciones)
    return {
        "que_es": "todos los intercambios al mismo precio del boleto, ordenados por la probabilidad de 14",
        "p14_del_boleto": lista["p14_del_boleto"], "p13_mas_del_boleto": lista["p13_mas_del_boleto"],
        "total": lista["total"], "mejoran_el_14": lista["mejoran_el_14"], "candidatos_a_revision": lista["candidatos_a_revision"],
        "con_elige8": lista["con_elige8"], "cambian_el_coste_del_elige8": lista["cambian_el_coste_del_elige8"],
        "mejoran_el_14_sin_tocar_el_elige8": lista["mejoran_el_14_sin_tocar_el_elige8"],
        "primeros": lista["intercambios"][:cuantos],
        # [partido que recibe, signo que entra, partido donante, signo que sale, P(14), EUR que mueve el Elige 8 o None]
        "todos_en_corto": [[x["entra"]["num"], x["entra"]["signo"], x["sale"]["num"], x["sale"]["signo"], x["p14"],
                            (x.get("elige8") or {}).get("diferencia_eur")] for x in lista["intercambios"]],
        "recomendaciones": recomendaciones(lista, list(signos), probs),
        "estrategias": ESTRATEGIAS,
        "criterio": CRITERIO_ESTRATEGIAS,
    }


def _frase(o):
    return {"id": o.get("id"), "tipo": o.get("tipo"), "que_se_vio": (o.get("que_se_vio") or "")[:200], "fuente": o.get("fuente")}


def fijos_expuestos(signos, probs, senales=None, observaciones=None):
    """Cada FIJO del boleto, del mas expuesto al menos, con lo que hace falta para decidir si se
    protege (23/12/2026, auditoria J1-J31: la mayoria de los fallos sellados son fijos; las
    cifras, reproducidas, estan en DECISION_LOG.md).

    Por fijo: probabilidad del signo jugado y de lo que deja fuera, el segundo signo del partido
    y la distancia con el primero, y el riesgo SEPARADO por tipo:
      - 'signo_poco_probable': el signo jugado no llega al 45 % (vale igual para un 1, una X o un 2);
      - 'favorito_fuera': el signo jugado no es el mas probable del partido;
      - 'favorito_debil': el mas probable del partido no llega al 45 % (partido sin dueno).
    El riesgo de empate y el de victoria del contrario van aparte, cada uno con su probabilidad.
    'proteccion': por cada signo que queda fuera, el intercambio al mismo precio que lo cubre
    dejando el 14 mas alto (de que partido sale que signo, y como quedan el 14 y el 13 o mas).

    senales: {num: [senal de contexto_partidos]}. observaciones: las guardadas antes del cierre.
    SOLO INFORMA: no prohibe ningun fijo ni cambia ningun signo."""
    signos = list(signos)
    obs = [o for o in observaciones or [] if o.get("momento") != "historica"]
    base13, base14 = p13_p14(signos, probs)
    lista = todos(signos, probs, None, obs)["intercambios"]          # ya ordenada por el 14
    filas = []
    for k in range(1, 15):
        fijo, q = signos[k - 1], probs[k - 1]
        if len(fijo) != 1:
            continue
        orden = sorted(S, key=lambda s: -q[s])
        fuera = [s for s in orden if s != fijo]
        contrario = {"1": "2", "2": "1"}.get(fijo)
        riesgos = []
        if q[fijo] < UMBRAL_FAVORITO_DEBIL:
            riesgos.append("signo_poco_probable")
        if orden[0] != fijo:
            riesgos.append("favorito_fuera")
        if q[orden[0]] < UMBRAL_FAVORITO_DEBIL:
            riesgos.append("favorito_debil")
        del_partido = [s for s in (senales or {}).get(k) or (senales or {}).get(str(k)) or [] if s.get("a_favor_de")]
        proteccion = []
        for s in fuera:
            x = next((x for x in lista if x["entra"]["num"] == k and x["entra"]["signo"] == s), None)
            if x:
                proteccion.append({"entra": s, "donante": x["sale"]["num"], "sale": x["sale"]["signo"],
                                   "cuota_que_sale": x["sale"]["cuota"], "signos": x["signos"],
                                   "p14_despues": x["p14"], "p13_mas_despues": x["p13_mas"], "mejora_el_14": x["mejora_el_14"],
                                   "cambio_relativo_del_14": x["cambio_relativo_del_14"],
                                   "en_contra": [o["id"] for o in x["en_contra"]]})
        filas.append({
            "num": k, "fijo": fijo, "prob_fijo": round(q[fijo], 4), "prob_descartados": round(1 - q[fijo], 4),
            "favorito": {"signo": orden[0], "prob": round(q[orden[0]], 4)},
            "segundo": {"signo": orden[1], "prob": round(q[orden[1]], 4)},
            "diferencia_primero_segundo": round(q[orden[0]] - q[orden[1]], 4),
            "es_el_favorito": orden[0] == fijo,
            "riesgo_de_empate": round(q["X"], 4) if fijo != "X" else None,
            "riesgo_de_victoria_del_contrario": round(q[contrario], 4) if contrario else None,
            "fuera": {s: round(q[s], 4) for s in fuera},
            "riesgos": riesgos, "expuesto": bool(riesgos),
            "a_favor": [{"texto": s.get("texto"), "equipo": s.get("equipo"), "id": s.get("id")} for s in del_partido if fijo in s["a_favor_de"]],
            "en_contra": [{"texto": s.get("texto"), "equipo": s.get("equipo"), "id": s.get("id"),
                           "apunta_a": [g for g in s["a_favor_de"] if g != fijo]}
                          for s in del_partido if fijo in (s.get("en_contra_de") or [])],
            "observaciones_a_favor": [_frase(o) for o in obs if o.get("num") == k and fijo in (o.get("signos_sugeridos") or [])],
            "observaciones_en_contra": [{**_frase(o), "apunta_a": [g for g in o.get("signos_sugeridos") or [] if g != fijo]}
                                        for o in obs if o.get("num") == k and any(g != fijo for g in o.get("signos_sugeridos") or [])],
            "proteccion": proteccion,
        })
    filas.sort(key=lambda f: (not f["expuesto"], f["prob_fijo"], f["num"]))
    return {"que_es": "los fijos del boleto, del mas expuesto al menos; solo informa, no prohibe ninguno",
            "umbral": UMBRAL_FAVORITO_DEBIL, "p14_del_boleto": round(base14, 6), "p13_mas_del_boleto": round(base13, 6),
            "fijos": len(filas), "expuestos": sum(f["expuesto"] for f in filas),
            "con_favorito_debil": sum("favorito_debil" in f["riesgos"] for f in filas), "lista": filas}


def _primera_frase(texto):
    """Hasta el primer punto seguido de espacio o punto y coma ('20.º' no corta la frase)."""
    import re
    return re.split(r"\.\s|;", str(texto or ""), maxsplit=1)[0].strip()


def texto_fijo(f, partidos=None):
    """Un fijo expuesto en dos o tres lineas para el chat. partidos: {num: 'Local - Visitante'}."""
    pc = lambda v: f"{v * 100:.0f} %"
    que = {"signo_poco_probable": "el signo no llega al 45 %", "favorito_fuera": "el favorito queda fuera",
           "favorito_debil": "partido sin dueño (favorito por debajo del 45 %)"}
    t = (f"P{f['num']} {(partidos or {}).get(f['num']) or ''}: fijo {f['fijo']} al {pc(f['prob_fijo'])}, fuera el {pc(f['prob_descartados'])} | "
         + (f"empate {pc(f['riesgo_de_empate'])}, gana el contrario {pc(f['riesgo_de_victoria_del_contrario'])}" if f["fijo"] != "X"
            else " y ".join(f"el {s} al {pc(v)}" for s, v in f["fuera"].items()))
         + f" | primero y segundo a {f['diferencia_primero_segundo'] * 100:.0f} puntos | " + "; ".join(que[r] for r in f["riesgos"]))
    for x in f["en_contra"][:2]:
        t += f"\n      en contra: {x['texto']}" + (f" (apunta a {' y '.join(x['apunta_a'])})" if x["apunta_a"] else "")
    for x in f["observaciones_en_contra"][:2]:
        t += f"\n      ojeo en contra: {_primera_frase(x['que_se_vio'])} (apunta a {' y '.join(x['apunta_a'])})"
    for x in f["a_favor"][:1] + f["observaciones_a_favor"][:1]:
        t += f"\n      a favor: {_primera_frase(x.get('texto') or x.get('que_se_vio'))}"
    for p in f["proteccion"]:
        t += (f"\n      proteger con el {p['entra']}: sale el {p['sale']} de P{p['donante']} ({(partidos or {}).get(p['donante']) or ''}, "
              f"{p['cuota_que_sale']} %) | 14: {p['p14_despues'] * 100:.4f} % | 13 o mas: {p['p13_mas_despues'] * 100:.2f} %"
              + (" | SUBE el 14" if p["mejora_el_14"] else ""))
    return t


def evaluar_fijos(bloque, oficiales):
    """Que paso con los fijos guardados antes del cierre: acertados, fallados por empate y por el
    otro signo, y lo mismo solo para los expuestos. bloque: la salida de fijos_expuestos."""
    if not bloque or not bloque.get("lista"):
        return None
    def cuenta(filas):
        c = {"fijos": len(filas), "acertados": 0, "fallados": 0, "por_empate": 0, "por_victoria_local": 0, "por_victoria_visitante": 0,
             "esperados": round(sum(f["prob_fijo"] for f in filas), 2)}
        for f in filas:
            o = oficiales[f["num"] - 1]
            if o == f["fijo"]:
                c["acertados"] += 1
            else:
                c["fallados"] += 1
                c[{"X": "por_empate", "1": "por_victoria_local", "2": "por_victoria_visitante"}[o]] += 1
        return c
    filas = bloque["lista"]
    detalle = []
    for f in filas:
        o = oficiales[f["num"] - 1]
        salvan = [p for p in f["proteccion"] if p["entra"] == o]
        detalle.append({"num": f["num"], "fijo": f["fijo"], "prob_fijo": f["prob_fijo"], "riesgos": f["riesgos"], "salio": o,
                        "acertado": o == f["fijo"],
                        # la proteccion guardada antes del cierre para el signo que salio, y lo que costaba
                        "proteccion_que_lo_salvaba": ({"donante": salvan[0]["donante"], "sale": salvan[0]["sale"],
                                                       "costaba_otro_acierto": oficiales[salvan[0]["donante"] - 1] == salvan[0]["sale"],
                                                       "mejoraba_el_14": salvan[0]["mejora_el_14"]} if salvan else None)})
    return {"todos": cuenta(filas), "expuestos": cuenta([f for f in filas if f["expuesto"]]),
            "con_favorito_debil": cuenta([f for f in filas if "favorito_debil" in f["riesgos"]]),
            "sin_exposicion": cuenta([f for f in filas if not f["expuesto"]]),
            "por_riesgo": {r: cuenta([f for f in filas if r in f["riesgos"]]) for r in ("signo_poco_probable", "favorito_fuera", "favorito_debil")},
            "detalle": detalle}


def _aciertos(signos, oficiales):
    return sum(1 for s, o in zip(signos, oficiales) if o in s)


def evaluar(bloque, signos, oficiales):
    """Que habria hecho cada recomendacion y cuantos intercambios de la lista ganaban o perdian."""
    if not bloque:
        return None
    base = _aciertos(signos, oficiales)
    recs = {}
    for nombre, r in (bloque.get("recomendaciones") or {}).items():
        if not r:
            recs[nombre] = None
            continue
        a = _aciertos(r["signos"], oficiales)
        recs[nombre] = {"entra": r["entra"], "sale": r["sale"], "aciertos": a, "saldo": a - base,
                        "catorce": a == 14, "trece_o_mas": a >= 13, "mejoraba_el_14": r.get("mejora_el_14"),
                        "cambia_el_coste_del_elige8": r.get("cambia_el_coste_del_elige8"),
                        "elige8_diferencia_eur": (r.get("elige8") or {}).get("diferencia_eur")}
    cuenta = {"gana": 0, "pierde": 0, "igual": 0, "habrian_dado_14": 0}
    mejoran = dict(cuenta)
    # Un mismo signo que entra se puede pagar quitando de varios partidos: son varias filas de
    # la lista y UNA sola intuicion. Se cuentan tambien asi (23/12/2026: en la J31 los tres
    # intercambios que daban el 14 eran la misma X, pagada de tres sitios).
    entran, entran_mejoran = {}, {}
    for k, s, d, f, p14, *_ in bloque.get("todos_en_corto") or []:
        saldo = int(oficiales[k - 1] == s) - int(oficiales[d - 1] == f)
        for c, grupo, vale in ((cuenta, entran, True), (mejoran, entran_mejoran, p14 > bloque["p14_del_boleto"] * (1 + 1e-9))):
            if vale:
                c["gana" if saldo > 0 else "pierde" if saldo < 0 else "igual"] += 1
                c["habrian_dado_14"] += int(base + saldo == 14 and base < 14)
                g = grupo.setdefault((k, s), {"formas_de_pagarlo": 0, "salio": oficiales[k - 1] == s, "daban_14": 0})
                g["formas_de_pagarlo"] += 1
                g["daban_14"] += int(base + saldo == 14 and base < 14)
    def distintas(grupo):
        return {"signos_que_entran": len(grupo), "salieron": sum(g["salio"] for g in grupo.values()),
                "no_salieron": sum(not g["salio"] for g in grupo.values()),
                "con_alguna_forma_de_dar_14": sum(g["daban_14"] > 0 for g in grupo.values()),
                "detalle": [{"num": k, "signo": s, **g} for (k, s), g in sorted(grupo.items())]}
    return {"aciertos_del_boleto": base, "recomendaciones": recs,
            "de_todos": {"total": bloque.get("total"), **cuenta},
            "de_los_que_mejoraban_el_14": {"total": bloque.get("mejoran_el_14"), **mejoran},
            "intuiciones_distintas": {"que_es": "cada signo que entra cuenta una vez, se pague de donde se pague",
                                      "de_todos": {k: v for k, v in distintas(entran).items() if k != "detalle"},
                                      "de_los_que_mejoraban_el_14": distintas(entran_mejoran)}}


def resumen(evaluaciones):
    """Acumulado por estrategia. evaluaciones: salidas de `evaluar` de registros que cuentan
    (hechos antes del cierre y con los signos del boleto sellado)."""
    filas = {}
    for nombre in ESTRATEGIAS:
        usadas = [e for e in evaluaciones if e and (e.get("recomendaciones") or {}).get(nombre)]
        recs = [e["recomendaciones"][nombre] for e in usadas]
        ganan, pierden = sum(1 for r in recs if r["saldo"] > 0), sum(1 for r in recs if r["saldo"] < 0)
        n, saldo = len(recs), sum(r["saldo"] for r in recs)
        catorces, catorces_sellado = sum(1 for r in recs if r["catorce"]), sum(1 for e in usadas if e["aciertos_del_boleto"] == 14)
        treces, treces_sellado = sum(1 for r in recs if r["trece_o_mas"]), sum(1 for e in usadas if e["aciertos_del_boleto"] >= 13)
        filas[nombre] = {
            "jornadas": n, "ganan": ganan, "pierden": pierden, "igual": n - ganan - pierden,
            "saldo_de_aciertos": saldo,
            # Tres medidas separadas; solo la primera decide.
            "aciertos_medios": round(sum(r["aciertos"] for r in recs) / n, 2) if n else None,
            "aciertos_medios_del_sellado": round(sum(e["aciertos_del_boleto"] for e in usadas) / n, 2) if n else None,
            "diferencia_media_de_aciertos": round(saldo / n, 3) if n else None,
            "treces_o_mas": treces, "treces_o_mas_del_sellado": treces_sellado,
            "frecuencia_de_13_o_mas": _frecuencia(treces, n), "frecuencia_de_13_o_mas_del_sellado": _frecuencia(treces_sellado, n),
            "catorces": catorces, "catorces_del_sellado": catorces_sellado,
            "frecuencia_de_14": _frecuencia(catorces, n), "frecuencia_de_14_del_sellado": _frecuencia(catorces_sellado, n),
            "jornadas_en_que_cambiaba_el_coste_del_elige8": sum(1 for r in recs if r.get("cambia_el_coste_del_elige8")),
            **veredicto(ganan, pierden, saldo, len(ESTRATEGIAS), "proponerlo_a_marc", "cerrar"),
        }
    return {"criterio": CRITERIO_ESTRATEGIAS, "estrategias": filas}


def texto(fila, puesto, partidos=None):
    """Una linea para el chat. partidos: {num: 'Local - Visitante'}."""
    nombre = lambda n: (partidos or {}).get(n) or f"P{n}"
    e, s = fila["entra"], fila["sale"]
    pct = lambda v: f"{v * 100:.4f}".replace(".", ",") + " %"
    t = (f"{puesto:>2}. entra {e['signo']} en P{e['num']} {nombre(e['num'])} ({e['cuota']} %), sale {s['signo']} de P{s['num']} "
         f"{nombre(s['num'])} ({s['cuota']} %) | 14: {pct(fila['p14'])} | 13 o mas: {pct(fila['p13_mas'])}")
    if fila.get("cambia_el_coste_del_elige8"):
        e8 = fila["elige8"]
        t += (f" | CAMBIA EL PRECIO DEL ELIGE 8: {e8['coste_antes_eur']:.2f} -> {e8['coste_despues_eur']:.2f} EUR "
              f"({e8['diferencia_eur']:+.2f}); ya no es al mismo precio total")
    if fila["candidato_a_revision"]:
        t += " | CANDIDATO A REVISION"
    for etiqueta, clave in (("a favor", "a_favor"), ("en contra", "en_contra")):
        for o in fila[clave]:
            t += f"\n      {etiqueta}: [{o['tipo']}] {o['que_se_vio']}"
    return t
