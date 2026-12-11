"""Marcador de la meta "14 con 18 EUR al directo" (Marc, 09/12/2026).

Por cada jornada cerrada de la 26/27 compara, con lo que se sabia ANTES del cierre:
  - REFERENCIA: el boleto directo de 24 columnas que maximiza P(14) solo con probabilidades.
      * prospectiva: el bloque optimizador_boleto.meta_14 congelado en la foto pre-cierre.
      * retroactiva: si la foto es anterior a ese bloque, se recalcula con el consenso
        Losilla de la foto (se marca; sirve de historia, no de prueba).
  - SELLADO: el boleto que Marc jugo de verdad (data/quinielas_jugadas.json), con su ojeo.
Cuenta, casilla a casilla, que cambios del sellado respecto a la referencia GANARON un
acierto y cuales lo PERDIERON, cuantos fijos de la referencia cayeron y quien llego a 13/14.
No decide nada. Se excluyen las fotos con el mercado de otra jornada (J9, J15, J21).
"""
import json
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent
DATA = ROOT / "data"
SALIDA = DATA / "memoria_ia" / "marcador_meta_14.json"
S = ("1", "X", "2")
INICIO_TEMPORADA = "2026-08-10"
TEMPORADA = "2026_2027"


def _json(ruta, defecto=None):
    try:
        return json.loads(Path(ruta).read_text(encoding="utf-8"))
    except Exception:
        return defecto


def _hora(texto):
    try:
        h = datetime.fromisoformat(str(texto).replace("Z", "+00:00"))
        return h if h.tzinfo else h.replace(tzinfo=timezone.utc)
    except (TypeError, ValueError):
        return None


def minutos_antes_del_inicio(snap, jornada=None):
    """Minutos entre la ultima vez que se rehizo la foto y el corte. None si no se puede
    acreditar. El corte es lo MAS TEMPRANO entre el cierre de ventas (si se conoce) y el
    primer partido, tanto los que guardo la foto como los del calendario actual."""
    s = segundos_antes_del_corte(snap, jornada)
    return None if s is None else round(s / 60, 1)


def segundos_antes_del_corte(snap, jornada=None):
    """Lo mismo, exacto: es lo que se usa para CLASIFICAR. El redondeo a decimas de minuto
    dejaba como retroactiva una foto hecha 2 segundos antes del corte (auditoria externa
    11/12/2026); el redondeo es solo para ensenar."""
    hecha, corte = _hora(snap.get("refrescado_en") or snap.get("creado_en")), corte_de(snap, jornada)
    if not hecha or not corte:
        return None
    return (corte - hecha).total_seconds()


def horas_internas_coherentes(snap, jornada=None):
    """False si la prediccion o el bloque del optimizador dicen haberse calculado en el
    corte o despues, o despues de la hora de la propia foto (auditoria externa 11/12/2026:
    una foto de las 11:59 con el bloque fechado a las 12:05 contaba como prospectiva).
    Un bloque sin hora no se puede contrastar y se deja a la hora exterior de la foto."""
    hecha, corte = _hora(snap.get("refrescado_en") or snap.get("creado_en")), corte_de(snap, jornada)
    pred = snap.get("prediccion") or {}
    for texto in (pred.get("generado_en"), (pred.get("optimizador_boleto") or {}).get("generado_en")):
        h = _hora(texto) if texto else None
        if h is None:
            continue
        if (corte and h >= corte) or (hecha and (h - hecha).total_seconds() > 60):
            return False
    return True


def corte_de(snap, jornada=None):
    """Lo mas temprano entre cierre de ventas y primer partido (foto y calendario actual)."""
    inicios = [_hora(snap.get("primer_partido_utc")), _hora(snap.get("cierre_ventas_utc"))]
    if jornada:
        try:
            import cierre_ventas
            import guardar_snapshot_prediccion as gs
            inicio = gs.primer_inicio_jornada(jornada)
            inicios.extend([inicio, cierre_ventas.cierre_de(snap.get("jornada"), inicio)])
        except Exception:
            pass
    inicios = [i for i in inicios if i]
    return min(inicios) if inicios else None


def sellado_antes_del_corte(jugada, snap, jornada=None):
    """True si la jugada consta validada ('validado_en', la hora del resguardo) antes del
    corte; False si es posterior; None si no se puede saber."""
    hecha, corte = _hora(jugada.get("validado_en")), corte_de(snap, jornada)
    if not hecha or not corte:
        return None
    return hecha <= corte


def referencia_de_foto(snap, jornada=None):
    """(signos, origen, fuente). Prospectiva SOLO si la foto trae meta_14, se puede acreditar
    que se hizo antes del primer partido y no se rehizo a mano despues de congelarse
    (auditoria de Codex 10/12/2026: antes bastaba con que meta_14 tuviera 14 signos).
    El corte es el cierre de ventas de Losilla cuando se conoce (cierre_ventas.py, desde la
    J29) y, si no, el primer partido. Cada fila guarda los minutos de margen."""
    if snap.get("sobrescrito_tras_congelar"):
        return None, None, None  # rehecha a mano tras el cierre: ni prospectiva ni historia
    pred = snap.get("prediccion") or {}
    meta = (pred.get("optimizador_boleto") or {}).get("meta_14") or {}
    margen = segundos_antes_del_corte(snap, jornada)
    if (len(meta.get("signos") or []) == 14 and margen is not None and margen > 0
            and horas_internas_coherentes(snap, jornada)
            and not snap.get("sobrescrito_tras_congelar")):
        return [str(s) for s in meta["signos"]], "prospectiva", meta.get("fuente_probabilidad") or ""
    partidos = sorted([p for p in pred.get("partidos") or [] if isinstance(p.get("num"), int) and p["num"] <= 14],
                      key=lambda p: p["num"])
    probs = []
    for p in partidos:
        m = p.get("mercado_losilla") or {}
        try:
            t = sum(float(m.get(s) or 0) for s in S)
        except (TypeError, ValueError):
            t = 0
        if t <= 0:
            return None, None, None
        probs.append({s: float(m[s]) / t for s in S})
    if len(probs) != 14:
        return None, None, None
    import optimizador_boleto as ob
    return [str(s) for s in ob.optimizar(probs, None, 24, objetivo="P14")["signos"]], "retroactiva", "consenso Losilla de la foto"


def comparar(referencia, sellado, oficiales, nombres):
    """Aciertos de cada boleto y balance de los cambios del sellado frente a la referencia."""
    ganados, perdidos = [], []
    for i in range(14):
        ok_ref, ok_sel = oficiales[i] in referencia[i], oficiales[i] in sellado[i]
        if set(referencia[i]) != set(sellado[i]) and ok_ref != ok_sel:
            (ganados if ok_sel else perdidos).append(
                {"num": i + 1, "partido": nombres[i], "referencia": referencia[i], "sellado": sellado[i], "salio": oficiales[i]})
    return {
        "aciertos_referencia": sum(oficiales[i] in referencia[i] for i in range(14)),
        "aciertos_sellado": sum(oficiales[i] in sellado[i] for i in range(14)),
        "fijos_referencia_caidos": [i + 1 for i in range(14) if len(referencia[i]) == 1 and oficiales[i] != referencia[i]],
        "cambios": sum(set(referencia[i]) != set(sellado[i]) for i in range(14)),
        "cambios_que_ganaron": ganados, "cambios_que_perdieron": perdidos,
    }


def fijos_avisados(snap, oficiales):
    """Que paso con los fijos de la referencia que la tarjeta aviso ANTES del cierre
    (10/12/2026, pregunta abierta tras la J28: ¿cubrir un fijo avisado salva mas aciertos
    de los que cuesta retirar el signo de otro partido?). Solo hay datos si la foto
    pre-cierre guardo meta_14.fijos. Cada cambio se mira por separado contra la referencia:
    'salva' si salio el signo que se proponia cubrir; 'cuesta' si salio el signo retirado
    del doble donante."""
    meta = ((snap.get("prediccion") or {}).get("optimizador_boleto") or {}).get("meta_14") or {}
    filas = []
    for f in meta.get("fijos") or []:
        k, fijo = f.get("num"), str(f.get("fijo") or "")
        if not isinstance(k, int) or not 1 <= k <= 14 or fijo not in S:
            continue
        senales, c = [str(s) for s in f.get("senales") or []], f.get("cambio") or {}
        fila = {"num": k, "fijo": fijo, "salio": oficiales[k - 1], "avisado": bool(senales),
                "aviso_europeo": bool(f.get("senales_r15")),  # campo propio de R15, no busqueda en el texto
                "cayo": oficiales[k - 1] != fijo}
        d = c.get("donante")
        if senales and isinstance(d, int) and 1 <= d <= 14 and f.get("signo_a_cubrir") in S:
            fila.update({"signo_a_cubrir": f["signo_a_cubrir"], "donante": d, "signo_que_sale": c.get("signo_que_sale"),
                         "p14_despues": c.get("p14_despues"),
                         "salva": oficiales[k - 1] == f["signo_a_cubrir"],
                         "cuesta": oficiales[d - 1] == c.get("signo_que_sale")})
        filas.append(fila)
    return filas


CRITERIO_R15 = {
    "escrito_el": "2026-12-10",
    "unidad": ("Un solo cambio por jornada: entre los fijos con aviso R15 y cambio posible, el de mayor P(14) tras el "
               "cambio guardada en la foto (en empate, el partido de numero mas bajo). Gana si salio el signo cubierto "
               "y no el retirado; pierde al reves; lo demas es empate y no cuenta."),
    "decision_con_100_jornadas_que_ganan_o_pierden": {"subir_R15": "61 o mas ganadas", "dejarla_en_aviso_medio": "40 a 60",
                                                      "retirarla_como_guia": "39 o menos"},
    "calculo": ("Binomial exacta bilateral con jornadas independientes: 61 de 100 da p = 0,035 y 60 de 100 da p = 0,057. "
                "Con una tasa real del 65 % la potencia es del 83 %. Propuesto por la auditoria de Codex; cifras recalculadas."),
    "limite": ("Mide aciertos de un cambio al mismo precio, no la frecuencia de 14. Antes de 100 jornadas no se decide nada: "
               "R15 sigue como aviso medio."),
}


def cambio_elegido(fijos, solo_r15):
    """El unico cambio que cuenta en una jornada (ver CRITERIO_R15) y su resultado, o None.
    Auditoria de Codex 10/12/2026: contar cada aviso por separado triplicaba una perdida
    cuando tres avisos retiraban la misma X del mismo doble."""
    candidatos = [f for f in fijos or [] if "salva" in f and (f["aviso_europeo"] if solo_r15 else f["avisado"])]
    if not candidatos:
        return None
    f = min(candidatos, key=lambda x: (-(x.get("p14_despues") or 0), x["num"]))
    resultado = "gana" if f["salva"] and not f["cuesta"] else "pierde" if f["cuesta"] and not f["salva"] else "empate"
    return {"num": f["num"], "signo_a_cubrir": f["signo_a_cubrir"], "donante": f["donante"],
            "signo_que_sale": f["signo_que_sale"], "resultado": resultado}


def _saldo(elegidos):
    elegidos = [e for e in elegidos if e]
    return {"jornadas": len(elegidos), **{r: sum(e["resultado"] == r for e in elegidos) for r in ("gana", "pierde", "empate")}}


def resumen_avisados(filas_jornadas):
    todos = [f for fila in filas_jornadas for f in fila.get("fijos_avisados") or []]
    def cuenta(grupo):
        con_cambio = [f for f in grupo if "salva" in f]
        return {"fijos": len(grupo), "cayeron": sum(f["cayo"] for f in grupo), "con_cambio_posible": len(con_cambio),
                "cambio_salva": sum(f["salva"] for f in con_cambio), "cambio_cuesta": sum(f["cuesta"] for f in con_cambio)}
    return {"un_cambio_por_jornada": _saldo([fila.get("cambio_elegido") for fila in filas_jornadas]),
            "un_cambio_por_jornada_r15": _saldo([fila.get("cambio_elegido_r15") for fila in filas_jornadas]),
            "criterio_r15": CRITERIO_R15,
            "jornadas_con_dato": sum(bool(fila.get("fijos_avisados")) for fila in filas_jornadas),
            "avisados": cuenta([f for f in todos if f["avisado"]]),
            "avisados_por_europa": cuenta([f for f in todos if f["aviso_europeo"]]),
            "sin_aviso": cuenta([f for f in todos if not f["avisado"]])}


def mercado_de_la_foto(snap):
    """Las 14 probabilidades (0-1) del mercado Losilla guardado en la foto, o None."""
    partidos = sorted([p for p in ((snap.get("prediccion") or {}).get("partidos") or [])
                       if isinstance(p.get("num"), int) and p["num"] <= 14], key=lambda p: p["num"])
    if len(partidos) != 14:
        return None
    salida = []
    for p in partidos:
        m = p.get("mercado_losilla") or {}
        try:
            t = sum(float(m.get(s) or 0) for s in S)
        except (TypeError, ValueError):
            t = 0
        if t <= 0:
            return None
        salida.append({s: float(m.get(s) or 0) / t for s in S})
    return salida


def intercambio_guardado_valido(g, referencia):
    """(entra_x_en, donante, signo_que_sale) si el cambio guardado en la foto se puede
    REHACER sobre la referencia y da los mismos signos que declara; None si falta un campo
    o no cuadra (auditoria externa 11/12/2026: se puntuaba un cambio incompatible con la
    referencia y uno sin 'donante' rompia el marcador)."""
    try:
        k, d, sale = int(g["entra_x_en"]), int(g["donante"]), str(g["signo_que_sale"])
    except (KeyError, TypeError, ValueError):
        return None
    if not (1 <= k <= 14 and 1 <= d <= 14) or k == d or sale not in S or len(referencia) != 14:
        return None
    a, b = referencia[k - 1], referencia[d - 1]
    if "X" in a or len(a) >= 3 or sale not in b or len(b) != len(a) + 1:
        return None
    nuevo = list(referencia)
    nuevo[k - 1] = "".join(s for s in S if s in a + "X")
    nuevo[d - 1] = b.replace(sale, "")
    if g.get("signos") is not None and [str(s) for s in g["signos"]] != nuevo:
        return None
    return k, d, sale


def intercambio_x(referencia, snap, oficiales, prospectiva=True, recalcular=True):
    """El cambio que ensena el revisor (R09) sobre la referencia: entra la X con mas
    opciones de las que estan fuera y sale el signo menos probable de otra casilla del
    mismo tamano. Se anota si habria ganado o perdido un acierto (auditoria externa
    11/12/2026: 'por cada cambio, cuantos aciertos salvo la X que entro y cuantos costo
    el signo que salio')."""
    import revisar_boleto as rb
    # Si la foto ya trae el cambio guardado antes del cierre (desde la J29) y es de ESTA
    # referencia, se usa ese: es el unico que cuenta como medida limpia.
    meta = ((snap.get("prediccion") or {}).get("optimizador_boleto") or {}).get("meta_14") or {}
    g = meta.get("intercambio_x")
    valido = intercambio_guardado_valido(g, list(referencia)) if isinstance(g, dict) else None
    if prospectiva and valido and [str(s) for s in meta.get("signos") or []] == list(referencia):
        k, d, sale = valido
        gana = oficiales[k - 1] == "X"
        pierde = oficiales[d - 1] == sale
        return {"entra_x_en": k, "donante": d, "signo_que_sale": sale,
                "mejoraba_el_14": bool(g.get("mejora_el_14")), "guardado_antes_del_cierre": True,
                "resultado": "gana" if gana and not pierde else "pierde" if pierde and not gana else "igual"}
    if not recalcular:
        return None
    partidos = {p["num"]: p for p in ((snap.get("prediccion") or {}).get("partidos") or [])
                if isinstance(p.get("num"), int) and p["num"] <= 14}
    if len(partidos) != 14:
        return None
    fuera = sorted((k for k in partidos if "X" not in referencia[k - 1] and len(referencia[k - 1]) < 3),
                   key=lambda k: rb.probs_mercado(partidos[k])[0]["X"], reverse=True)
    for k in fuera:
        c = rb.cambio_mismo_precio(referencia, partidos, k, "X")
        if not c:
            continue
        gana = oficiales[k - 1] == "X"
        pierde = oficiales[c["donante"] - 1] == c["signo_que_sale"]
        return {"entra_x_en": k, "donante": c["donante"], "signo_que_sale": c["signo_que_sale"],
                "mejoraba_el_14": c["p14_despues"] > c["p14_antes"],
                "resultado": "gana" if gana and not pierde else "pierde" if pierde and not gana else "igual"}
    return None


def resumen_intercambio_x(filas):
    def suma(lista):
        x = [f["intercambio_x"] for f in lista if f.get("intercambio_x")]
        buenos = [v for v in x if v["mejoraba_el_14"]]
        cuenta = lambda grupo: {r: sum(v["resultado"] == r for v in grupo) for r in ("gana", "pierde", "igual")}
        return {"jornadas": len(x), **cuenta(x), "solo_los_que_mejoraban_el_14": {"jornadas": len(buenos), **cuenta(buenos)}}
    return {"todas": suma(filas),
            "prospectivas": suma([f for f in filas if f.get("origen_referencia") == "prospectiva"
                                  and (f.get("intercambio_x") or {}).get("guardado_antes_del_cierre")]),
            "criterio": {"escrito_el": "2026-12-11",
                         "unidad": ("Un cambio por jornada sobre la referencia: la X fuera con mas probabilidad que tenga "
                                    "donante del mismo tamano. Gana si salio esa X y no el signo retirado; pierde al reves."),
                         "decision_con_30_jornadas_prospectivas_que_ganan_o_pierden": {
                             "proponerlo_a_marc": ("gana al menos 20 de 30 (con moneda al aire eso pasa el 5 % de las veces; "
                                                   "18 de 30, el 18 %: no bastaba, auditoria externa 11/12/2026)"),
                             "dejarlo_en_aviso": "cualquier otro resultado"},
                         "nota": ("'solo_los_que_mejoraban_el_14' estara casi siempre vacio: la referencia ya maximiza el 14 "
                                  "con sus propias cuotas, asi que el cambio forzado empata o empeora por construccion.")}}


CRITERIO_COLOCACION = {
    "escrito_el": "2026-12-11",
    "unidad": ("Por jornada con boleto sellado: aciertos del sellado frente a los del boleto con los mismos triples y "
               "dobles colocados por mercado (partidos con el favorito mas bajo, los dos signos mas probables). "
               "Solo cuentan las prospectivas con sellado registrado antes del corte. La decision se toma con "
               "'solo_donde_hay_cobertura' (partidos donde alguno de los dos boletos lleva doble o triple): los partidos "
               "que son fijo en los dos miden el signo elegido, no la colocacion. Las reducidas cuentan por su combinacion base."),
    "decision_con_20_jornadas_prospectivas": {
        "colocar_por_mercado": ("en solo_donde_hay_cobertura el mercado suma 10 aciertos o mas que el sellado: mover un "
                                "doble de sitio exige señal nombrada"),
        "retirar_R16": "en solo_donde_hay_cobertura el sellado iguala o supera al mercado",
        "seguir_midiendo": "cualquier otro resultado",
    },
    "revisado_el": ("2026-12-11, antes de tener ninguna jornada prospectiva, tras la auditoria externa: de la ventaja de "
                    "14 aciertos del mercado en las retroactivas, 4 venian de partidos que eran fijo en los dos boletos."),
    "nota": ("Las retroactivas (26/27 hasta la J28) son las que motivaron la regla R16: 230 aciertos sellados frente a "
             "244 por mercado en 23 jornadas. Sirven de historia, no de prueba."),
}

CRITERIO_X_SIN_DUENO = {
    "escrito_el": "2026-12-11",
    "unidad": "Partidos con favorito por debajo del 45 % en el mercado de la foto: empates previstos frente a empates que salen.",
    "decision_con_150_partidos_prospectivos": {
        "candidata": "z >= 1,64 (sale mas X de la prevista): proponer a Marc cubrir la X en los dobles sin dueño",
        "cerrar_como_ruido": "z < 1,64",
    },
    "nota": ("Visto en 26/27 hasta la J28: 32 empates en 87 partidos sin dueño cuando se esperaban 25,3 (z 1,57). "
             "En el historico independiente 2023-26 (1.149 partidos) NO aparece: prevista 30,1 %, salio 30,1 %. "
             "Hasta que el marcador prospectivo diga otra cosa, no cambia ningun boleto."),
}


def _suma_colocacion(filas):
    c = [f["colocacion"] for f in filas if f.get("colocacion")]
    return {
        "jornadas": len(c),
        "aciertos_sellado": sum(x["aciertos_sellado"] for x in c),
        "aciertos_mercado_misma_estructura": sum(x["aciertos_mercado"] for x in c),
        "solo_donde_hay_cobertura": {
            "aciertos_sellado": sum((x.get("desglose") or {}).get("con_cobertura_en_alguno", {}).get("sellado", 0) for x in c),
            "aciertos_mercado": sum((x.get("desglose") or {}).get("con_cobertura_en_alguno", {}).get("mercado", 0) for x in c)},
        "solo_fijos_en_ambos": {
            "aciertos_sellado": sum((x.get("desglose") or {}).get("fijos_en_ambos", {}).get("sellado", 0) for x in c),
            "aciertos_mercado": sum((x.get("desglose") or {}).get("fijos_en_ambos", {}).get("mercado", 0) for x in c)},
        "jornadas_gana_mercado": sum(x["aciertos_mercado"] > x["aciertos_sellado"] for x in c),
        "jornadas_gana_sellado": sum(x["aciertos_mercado"] < x["aciertos_sellado"] for x in c),
        "dobles": sum(x["dobles"] for x in c),
        "dobles_sellado_salvaron": sum(x["dobles_sellado_salvaron"] for x in c),
        "dobles_mercado_salvaron": sum(x["dobles_mercado_salvaron"] for x in c),
        "dobles_sellado_sin_dueno": sum(x["dobles_sellado_sin_dueno"] for x in c),
        "dobles_mercado_sin_dueno": sum(x["dobles_mercado_sin_dueno"] for x in c),
    }


def resumen_colocacion(filas):
    limpias = [f for f in filas if f.get("origen_referencia") == "prospectiva" and f.get("sellado_antes_del_corte") is True]
    return {"todas": _suma_colocacion(filas), "prospectivas": _suma_colocacion(limpias), "criterio": CRITERIO_COLOCACION}


def _suma_x(filas):
    x = [f["x_sin_dueno"] for f in filas if f.get("x_sin_dueno")]
    n = sum(v["partidos"] for v in x)
    esperadas = sum(v["x_previstas"] for v in x)
    salieron = sum(v["x_salieron"] for v in x)
    varianza = sum(v["varianza"] for v in x)
    return {"partidos": n, "x_previstas": round(esperadas, 1), "x_salieron": salieron,
            "z": round((salieron - esperadas) / varianza ** 0.5, 2) if varianza > 0 else None}


def resumen_x_sin_dueno(filas):
    return {"todas": _suma_x(filas), "prospectivas": _suma_x([f for f in filas if f.get("origen_referencia") == "prospectiva"]),
            "criterio": CRITERIO_X_SIN_DUENO}


def construir():
    import estudio_recalibracion as er
    historico = (_json(DATA / "memoria_ia" / "fuente_losilla.json", {}) or {}).get("historico_probabilidades") or {}
    jugadas = {j["jornada"]: j for j in (_json(DATA / "quinielas_jugadas.json", {}) or {}).get("jugadas") or []
               if j.get("temporada") == TEMPORADA and len(j.get("signos") or []) >= 14}
    filas = []
    for ruta in sorted((DATA / "backtesting" / "pre_cierre").glob("jornada_*.json")):
        snap = _json(ruta, {}) or {}
        n = snap.get("jornada")
        jor = _json(DATA / "jornadas" / f"jornada_{n}.json", {}) or {}
        fechas = [str(p.get("fecha") or "") for p in jor.get("partidos") or [] if p.get("fecha")]
        if jor.get("estado") != "cerrada" or not fechas or min(fechas) < INICIO_TEMPORADA:
            continue
        partidos = sorted([p for p in jor["partidos"] if isinstance(p.get("num"), int) and p["num"] <= 14], key=lambda p: p["num"])
        oficiales = [p.get("signo_oficial") for p in partidos]
        if len(partidos) != 14 or any(o not in S for o in oficiales):
            continue
        referencia, origen, fuente = referencia_de_foto(snap, jor)
        if not referencia:
            continue
        # El filtro de foto contaminada compara el mercado de la foto con el historico de
        # Losilla. Una referencia prospectiva hecha con cuotas fechadas y validadas por
        # equipos no usa ese mercado: no depende del filtro (auditoria de Codex 11/12/2026:
        # tocar el historico despues hacia desaparecer la fila prospectiva).
        con_cuotas_fechadas = origen == "prospectiva" and str(fuente).startswith("cuotas")
        consenso_ajeno = er.mercado_de_otra_jornada(n, (snap.get("prediccion") or {}).get("partidos") or [], historico)
        if consenso_ajeno and not con_cuotas_fechadas:
            continue
        fila = {"jornada": n, "fecha": min(fechas), "referencia": referencia, "origen_referencia": origen,
                "fuente_referencia": fuente, "oficiales": oficiales}
        nombres = [f"{p.get('local')} - {p.get('visitante')}" for p in partidos]
        if n in jugadas:
            import revisar_boleto as rb
            sellado = rb.normalizar_signos(jugadas[n]["signos"][:14])
            fila.update({"sellado": sellado, "modalidad_sellado": jugadas[n].get("modalidad"),
                         "importe_sellado": jugadas[n].get("importe_total"), **comparar(referencia, sellado, oficiales, nombres)})
        else:
            fila["aciertos_referencia"] = sum(oficiales[i] in referencia[i] for i in range(14))
            fila["fijos_referencia_caidos"] = [i + 1 for i in range(14) if len(referencia[i]) == 1 and oficiales[i] != referencia[i]]
        # Colocacion de dobles y X en partidos sin dueño (Marc, 11/12/2026): se mide con el
        # mercado Losilla de la foto. Sin las 14 probabilidades no se mide.
        # El filtro va POR CONTADOR (auditoria externa 11/12/2026): si el consenso de la foto
        # es de otra jornada, no se mide con el colocacion ni calibracion aunque la referencia
        # (hecha con cuotas fechadas) si valga; y el cambio de X guardado con esa referencia
        # vale aunque falte el consenso.
        probs_foto = None if consenso_ajeno else mercado_de_la_foto(snap)
        if consenso_ajeno:
            fila["consenso_de_otra_jornada"] = True
        if probs_foto:
            import estudio_colocacion_dobles as ecd
            fila["x_sin_dueno"] = ecd.medir_x_sin_dueno(probs_foto, oficiales)
            if "sellado" in fila:
                fila["colocacion"] = ecd.medir_colocacion(fila["sellado"], probs_foto, oficiales)
        fila["intercambio_x"] = intercambio_x(referencia, snap, oficiales, prospectiva=origen == "prospectiva",
                                              recalcular=bool(probs_foto))
        if origen == "prospectiva":
            # El sellado solo cuenta como medida limpia si consta registrado antes del corte
            # (auditoria de Codex 11/12/2026: un sellado editado despues seguia contando).
            if "sellado" in fila:
                fila["sellado_antes_del_corte"] = sellado_antes_del_corte(jugadas[n], snap, jor)
            fila["minutos_antes_del_corte"] = minutos_antes_del_inicio(snap, jor)
            fila["fijos_avisados"] = fijos_avisados(snap, oficiales)
            fila["cambio_elegido"] = cambio_elegido(fila["fijos_avisados"], solo_r15=False)
            fila["cambio_elegido_r15"] = cambio_elegido(fila["fijos_avisados"], solo_r15=True)
        filas.append(fila)
    filas.sort(key=lambda f: f["fecha"])
    con = [f for f in filas if "sellado" in f]
    resumen = {
        "jornadas": len(filas), "jornadas_con_boleto_sellado": len(con),
        "jornadas_prospectivas": sum(f["origen_referencia"] == "prospectiva" for f in filas),
        "prospectivas_con_sellado_antes_del_corte": sum(f.get("sellado_antes_del_corte") is True for f in filas),
        "prospectivas_cambios_ganaron": sum(len(f["cambios_que_ganaron"]) for f in con if f.get("sellado_antes_del_corte") is True),
        "prospectivas_cambios_perdieron": sum(len(f["cambios_que_perdieron"]) for f in con if f.get("sellado_antes_del_corte") is True),
        "referencia_14": sum(f["aciertos_referencia"] == 14 for f in filas),
        "referencia_13_o_mas": sum(f["aciertos_referencia"] >= 13 for f in filas),
        "referencia_media_aciertos": round(sum(f["aciertos_referencia"] for f in filas) / len(filas), 2) if filas else None,
        "sellado_14": sum(f["aciertos_sellado"] == 14 for f in con),
        "sellado_13_o_mas": sum(f["aciertos_sellado"] >= 13 for f in con),
        "cambios_que_ganaron_acierto": sum(len(f["cambios_que_ganaron"]) for f in con),
        "cambios_que_perdieron_acierto": sum(len(f["cambios_que_perdieron"]) for f in con),
        "fijos_referencia_caidos_media": round(sum(len(f["fijos_referencia_caidos"]) for f in filas) / len(filas), 2) if filas else None,
        "fijos_avisados": resumen_avisados(filas),
        "colocacion_dobles": resumen_colocacion(filas),
        "x_sin_dueno": resumen_x_sin_dueno(filas),
        "intercambio_x": resumen_intercambio_x(filas),
    }
    return {"version": 1, "actualizado_en": datetime.now(timezone.utc).isoformat(),
            "meta": "Acertar 14 con un boleto directo de 18 EUR (24 columnas). Marc, 09/12/2026.",
            "aviso": ("Las jornadas 'retroactivas' recalculan la referencia con el consenso Losilla de la foto y el boleto "
                      "sellado no siempre costaba 18 EUR ni era directo: sirven de historia, no de prueba. La medicion "
                      "valida empieza en las 'prospectivas' (referencia congelada antes del cierre)."),
            "resumen": resumen, "jornadas": filas}


def main():
    datos = construir()
    SALIDA.write_text(json.dumps(datos, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    r = datos["resumen"]
    print(f"Marcador meta 14: {r['jornadas']} jornadas ({r['jornadas_prospectivas']} prospectivas); referencia 14: {r['referencia_14']}, "
          f"13+: {r['referencia_13_o_mas']}; cambios del sellado: +{r['cambios_que_ganaron_acierto']} / -{r['cambios_que_perdieron_acierto']}")


if __name__ == "__main__":
    main()
