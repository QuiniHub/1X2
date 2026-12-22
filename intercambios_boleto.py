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
el boleto sellado al mismo precio? Se mira con 20 jornadas con recomendacion distinta del
sellado. Hasta entonces es descripcion. Con 20: si una gana aciertos en al menos 15 de las
jornadas en que mueve alguno (binomial p = 0,021 con 20 decisivas; con menos decisivas se
exige la misma proporcion y se dice el numero), se propone a Marc; si no, se cierra.
"""
S = ("1", "X", "2")
PRECIO_ELIGE8 = 0.5
UMBRAL_FAVORITO_DEBIL = 0.45
CRITERIO_ESTRATEGIAS = {
    "escrito_el": "2026-12-22",
    "pregunta": "Cada estrategia de intercambio, ¿suma mas aciertos que el boleto sellado al mismo precio?",
    "cuando": "con 20 jornadas en que la estrategia recomienda un boleto distinto del sellado",
    "decision": {"proponerlo_a_marc": "gana aciertos en al menos el 75 % de las jornadas en que mueve alguno (15 de 20: binomial p = 0,021)",
                 "cerrar": "cualquier otro resultado"},
    "nota": "La J31 no cuenta: sus intercambios se reconstruyeron despues del resultado.",
}
ESTRATEGIAS = {
    "mejor_intercambio_matematico": "el intercambio que mas sube el 14 con las cuotas; si ninguno lo sube, no recomienda nada",
    "x_del_ojeador": "el mejor intercambio que mete una X sugerida por una observacion guardada antes del cierre",
    "proteger_favorito_debil": "el mejor intercambio que cubre un fijo cuyo favorito no llega al 45 % en las cuotas",
}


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
                                          "cambia_el_coste": abs(despues - e8_antes) > 1e-9}
                    filas.append(fila)
    filas.sort(key=lambda x: (-x["p14"], x["entra"]["num"], x["entra"]["signo"], x["sale"]["num"], x["sale"]["signo"]))
    return {"p14_del_boleto": round(base14, 6), "p13_mas_del_boleto": round(base13, 6),
            "total": len(filas), "mejoran_el_14": sum(1 for x in filas if x["mejora_el_14"]),
            "candidatos_a_revision": sum(1 for x in filas if x["candidato_a_revision"]),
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
        "primeros": lista["intercambios"][:cuantos],
        "todos_en_corto": [[x["entra"]["num"], x["entra"]["signo"], x["sale"]["num"], x["sale"]["signo"], x["p14"]]
                           for x in lista["intercambios"]],
        "recomendaciones": recomendaciones(lista, list(signos), probs),
        "estrategias": ESTRATEGIAS,
        "criterio": CRITERIO_ESTRATEGIAS,
    }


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
                        "catorce": a == 14, "trece_o_mas": a >= 13, "mejoraba_el_14": r.get("mejora_el_14")}
    cuenta = {"gana": 0, "pierde": 0, "igual": 0, "habrian_dado_14": 0}
    mejoran = dict(cuenta)
    for k, s, d, f, p14 in bloque.get("todos_en_corto") or []:
        saldo = int(oficiales[k - 1] == s) - int(oficiales[d - 1] == f)
        for c, vale in ((cuenta, True), (mejoran, p14 > bloque["p14_del_boleto"] * (1 + 1e-9))):
            if vale:
                c["gana" if saldo > 0 else "pierde" if saldo < 0 else "igual"] += 1
                c["habrian_dado_14"] += int(base + saldo == 14 and base < 14)
    return {"aciertos_del_boleto": base, "recomendaciones": recs,
            "de_todos": {"total": bloque.get("total"), **cuenta},
            "de_los_que_mejoraban_el_14": {"total": bloque.get("mejoran_el_14"), **mejoran}}


def resumen(evaluaciones):
    """Acumulado por estrategia. evaluaciones: salidas de `evaluar` de registros que cuentan
    (hechos antes del cierre y con los signos del boleto sellado)."""
    filas = {}
    for nombre in ESTRATEGIAS:
        usadas = [e for e in evaluaciones if e and (e.get("recomendaciones") or {}).get(nombre)]
        recs = [e["recomendaciones"][nombre] for e in usadas]
        ganan, pierden = sum(1 for r in recs if r["saldo"] > 0), sum(1 for r in recs if r["saldo"] < 0)
        decisivas = ganan + pierden
        if len(recs) < 20:
            estado = "midiendo: %d de 20 jornadas con recomendacion" % len(recs)
        elif decisivas and ganan / decisivas >= 0.75:
            estado = "proponerlo_a_marc"
        else:
            estado = "cerrar"
        filas[nombre] = {"jornadas": len(recs), "ganan": ganan, "pierden": pierden, "igual": len(recs) - decisivas,
                         "saldo_de_aciertos": sum(r["saldo"] for r in recs),
                         "catorces": sum(1 for r in recs if r["catorce"]),
                         "catorces_del_sellado": sum(1 for e in usadas if e["aciertos_del_boleto"] == 14),
                         "treces_o_mas": sum(1 for r in recs if r["trece_o_mas"]),
                         "treces_o_mas_del_sellado": sum(1 for e in usadas if e["aciertos_del_boleto"] >= 13),
                         "estado": estado}
    return {"criterio": CRITERIO_ESTRATEGIAS, "estrategias": filas}


def texto(fila, puesto, partidos=None):
    """Una linea para el chat. partidos: {num: 'Local - Visitante'}."""
    nombre = lambda n: (partidos or {}).get(n) or f"P{n}"
    e, s = fila["entra"], fila["sale"]
    pct = lambda v: f"{v * 100:.4f}".replace(".", ",") + " %"
    t = (f"{puesto:>2}. entra {e['signo']} en P{e['num']} {nombre(e['num'])} ({e['cuota']} %), sale {s['signo']} de P{s['num']} "
         f"{nombre(s['num'])} ({s['cuota']} %) | 14: {pct(fila['p14'])} | 13 o mas: {pct(fila['p13_mas'])}")
    if fila.get("elige8", {}).get("cambia_el_coste"):
        t += f" | OJO Elige 8: {fila['elige8']['coste_antes_eur']:.2f} -> {fila['elige8']['coste_despues_eur']:.2f} EUR"
    if fila["candidato_a_revision"]:
        t += " | CANDIDATO A REVISION"
    for etiqueta, clave in (("a favor", "a_favor"), ("en contra", "en_contra")):
        for o in fila[clave]:
            t += f"\n      {etiqueta}: [{o['tipo']}] {o['que_se_vio']}"
    return t
