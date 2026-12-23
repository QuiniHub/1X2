"""Revisor de boleto: aplica las reglas aprendidas a CUALQUIER boleto (27/11/2026).

Marc, 27/11/2026: "llevo 6 meses diciendo que se debe aprender... y resulta
que se anota y no se aplica". Las reglas vivian como texto (memoria de
Claude, cuaderno, memoria del chat) y solo se aplicaban si alguien se
acordaba. Desde hoy viven en data/memoria_ia/reglas_boleto.json y este
modulo las comprueba:

- en el pipeline, sobre el boleto del motor (bloque "revision_boleto" en
  ultima_prediccion.json, tarjeta "Revisor de boleto" en la web);
- a mano, sobre el boleto que proponga Claude o el que vaya a sellar Marc:

    python revisar_boleto.py "1 2 2 1 1X 2 1X2 12 1 1X2 1X 1 1X2 1" --apuestas 24 --presupuesto 18 --bote 1100000

Los avisos no cambian el boleto: dicen que regla se incumple, con su dato,
y que cambio la cumpliria. Decidir sigue siendo de Marc.
"""
import argparse
import json
import sys
from datetime import date, datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent
DATA = ROOT / "data"
PREDICCION = DATA / "predicciones" / "ultima_prediccion.json"
PREDICCIONES_DIR = DATA / "predicciones"
REGLAS = DATA / "memoria_ia" / "reglas_boleto.json"
SIGNOS = ("1", "X", "2")
DIAS = ("lunes", "martes", "miercoles", "jueves", "viernes", "sabado", "domingo")
PRECIO_APUESTA = 0.75


def cargar_json(ruta, defecto=None):
    try:
        return json.loads(Path(ruta).read_text(encoding="utf-8"))
    except Exception:
        return defecto


def guardar_json(ruta, datos):
    Path(ruta).write_text(json.dumps(datos, ensure_ascii=False, indent=2), encoding="utf-8")


def cargar_reglas(ruta=None):
    datos = cargar_json(ruta or REGLAS, {}) or {}
    return {r["id"]: r for r in datos.get("reglas", []) if r.get("activa", True)}


def normalizar_signos(texto_o_lista):
    """'1 2 1X2 X2 ...' o lista -> lista de 14 cadenas ordenadas como 1X2."""
    partes = texto_o_lista.replace(",", " ").split() if isinstance(texto_o_lista, str) else list(texto_o_lista)
    salida = []
    for p in partes:
        p = str(p).upper().replace("0", "X")
        sig = "".join(s for s in SIGNOS if s in p)
        if not sig:
            raise ValueError(f"signo no valido: {p!r}")
        salida.append(sig)
    if len(salida) != 14:
        raise ValueError(f"hacen falta 14 signos y hay {len(salida)}")
    return salida


def probs_mercado(partido):
    """Probabilidades (0-1) del mercado Losilla del partido; si no hay, las publicadas."""
    for clave in ("mercado_losilla", "probabilidades"):
        m = partido.get(clave) or {}
        # Hacen falta los TRES signos: una terna a medias (50/20/-) es una lectura parcial,
        # no un 0 % (auditoria externa 11/12/2026: la web la descartaba y esto la aceptaba).
        try:
            v = [float(m[s]) for s in SIGNOS]
        except (KeyError, TypeError, ValueError):
            continue
        if sum(v) > 0 and min(v) >= 0:
            return {s: x / sum(v) for s, x in zip(SIGNOS, v)}, clave
    return {s: 1 / 3 for s in SIGNOS}, "uniforme"


def prob_13_o_mas(signos, partidos, probs=None):
    """P(13 o mas) y P(14) de un boleto DIRECTO con las probabilidades del mercado
    (partidos independientes). None si alguna casilla no tiene probabilidad.
    probs: 14 ternas {1, X, 2} que sustituyen a las del mercado de la prediccion (22/12/2026:
    quien valora con las cuotas reales tiene que poder elegir con ellas)."""
    c = []
    for k in range(1, 15):
        if probs is not None:
            p = probs[k - 1]
            if not p:
                return None
        else:
            p, origen = probs_mercado(partidos.get(k) or {})
            if origen == "uniforme":
                return None
        c.append(sum(p[s] for s in signos[k - 1]))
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
    return {"p13_mas": p13 + p14, "p14": p14}


def cambio_mismo_precio(signos, partidos, k, signo, probs=None):
    """Que cuesta cubrir `signo` en el partido k SIN gastar mas: se quita el signo menos
    probable de otra casilla del mismo tamano de cobertura (doble por doble, triple por
    triple). Devuelve el mejor intercambio por P(14), o None si no hay ninguno posible.
    Idea de la revision externa del 09/12/2026: ver una sorpresa solo mejora el boleto
    si cubrirla compensa lo que se deja fuera.
    probs: 14 ternas con las que ELEGIR el donante y VALORAR el cambio. Sin ellas se usa el
    mercado de la prediccion. Revision externa del 22/12/2026 (J31, reproducida): el registro
    elegia el donante con el mercado de la prediccion y lo valoraba con las cuotas reales;
    con una vara donaba Ceuta y con la otra Sabadell."""
    signos = list(signos)
    vara = (lambda n: probs[n - 1]) if probs is not None else (lambda n: probs_mercado(partidos[n])[0])
    antes = prob_13_o_mas(signos, partidos, probs)
    if antes is None or signo in signos[k - 1] or len(signos[k - 1]) >= 3:
        return None
    tam_donante = len(signos[k - 1]) + 1
    mejor = None
    for d in range(1, 15):
        if d == k or len(signos[d - 1]) != tam_donante:
            continue
        p = vara(d)
        fuera = min(signos[d - 1], key=lambda s: p[s])
        nuevo = list(signos)
        nuevo[k - 1] = "".join(s for s in SIGNOS if s in signos[k - 1] + signo)
        nuevo[d - 1] = signos[d - 1].replace(fuera, "")
        despues = prob_13_o_mas(nuevo, partidos, probs)
        if mejor is None or despues["p14"] > mejor["p14_despues"]:  # la meta es el 14 (Marc, 09/12/2026)
            mejor = {"partido": k, "signo": signo, "donante": d, "signo_que_sale": fuera,
                     "p_signo_que_entra": round(vara(k)[signo] * 100, 1),
                     "p_signo_que_sale": round(p[fuera] * 100, 1),
                     "p13_mas_antes": antes["p13_mas"], "p13_mas_despues": despues["p13_mas"],
                     "p14_antes": antes["p14"], "p14_despues": despues["p14"],
                     "signos_antes": list(signos), "signos": nuevo}
    return mejor


def primer_cambio_de_x(signos, partidos, candidatos):
    """El primer cambio de X posible recorriendo los candidatos en orden (mas P(X) primero).
    Antes se miraba solo el primero: si esa casilla ya era doble y no habia triple del que
    quitar, se decia 'no hay cambio' aunque el siguiente si lo tuviera (auditoria externa
    11/12/2026). Mismo criterio que guarda la foto (publicar_optimizador_boleto)."""
    for k in candidatos:
        c = cambio_mismo_precio(signos, partidos, k, "X")
        if c:
            return c
    return None


def _texto_cambio(c, elige8=None):
    """elige8: los 8 partidos del Elige 8 si se juega. El cambio mantiene las columnas de la
    Quiniela, pero mover una cobertura dentro o fuera de esos 8 cambia el coste del Elige 8."""
    if not c:
        return "no hay otra cobertura del mismo tamano que mover"
    pct = lambda v: f"{v * 100:.2f}".replace(".", ",") + " %"
    a, b = pct(c["p14_antes"]), pct(c["p14_despues"])
    veredicto = "deja igual" if a == b else "mejora" if c["p14_despues"] > c["p14_antes"] else "EMPEORA"
    texto = (f"cubrir {c['signo']} en P{c['partido']} ({c['p_signo_que_entra']} %) quitando el {c['signo_que_sale']} de P{c['donante']} "
             f"({c['p_signo_que_sale']} %) {veredicto} el 14: {a} -> {b} "
             f"(13 o mas: {pct(c['p13_mas_antes'])} -> {pct(c['p13_mas_despues'])})")
    if elige8:
        def coste(sig):
            n = 1
            for k in elige8:
                n *= len(sig[k - 1])
            return 0.5 * n
        antes, despues = coste(c["signos_antes"]), coste(c["signos"])
        if abs(antes - despues) > 1e-9:
            texto += f". OJO: el Elige 8 pasa de {antes:.2f} a {despues:.2f} EUR"
    return texto


def _fecha(valor):
    try:
        return date.fromisoformat(str(valor)[:10])
    except (TypeError, ValueError):
        return None


def contexto_jornada(prediccion):
    """Fechas por partido (de data/jornadas) y si la jornada es europea."""
    jornada = prediccion.get("jornada")
    fechas, europea = {}, False
    try:
        import cronologia_jornadas as cj
        datos = cj.cargar_jornada(jornada) if isinstance(jornada, int) else None
    except Exception:
        datos = None
    datos = datos or cargar_json(DATA / "jornadas" / f"jornada_{jornada}.json", {}) or {}
    for p in datos.get("partidos") or []:
        f = _fecha(p.get("fecha"))
        if isinstance(p.get("num"), int) and f:
            fechas[p["num"]] = f
    try:
        from columna_valiente import es_jornada_europea
        europea = bool(es_jornada_europea([p for p in prediccion.get("partidos", []) if (p.get("num") or 99) <= 14])[0])
    except Exception:
        europea = False
    return fechas, europea


def detalle_jornada(prediccion):
    """Hora y competicion por partido (data/jornadas), para R11 y R12."""
    jornada = prediccion.get("jornada")
    try:
        import cronologia_jornadas as cj
        datos = cj.cargar_jornada(jornada) if isinstance(jornada, int) else None
    except Exception:
        datos = None
    datos = datos or cargar_json(DATA / "jornadas" / f"jornada_{jornada}.json", {}) or {}
    horas, comps = {}, {}
    for p in datos.get("partidos") or []:
        if isinstance(p.get("num"), int):
            horas[p["num"]] = str(p.get("hora") or "")
            # el torneo que se jugaba: un Castellon-Albacete de Copa no es 'Segunda en sabado' (23/12/2026)
            comps[p["num"]] = (p.get("torneo") or {}).get("competicion") or p.get("competicion_resuelta") or ""
    return horas, comps


def forma_casa_fuera(equipo, lado, hasta, n=5, partidos=None):
    """Puntos por partido de los ultimos n partidos EN CASA (lado='casa') o
    FUERA (lado='fuera') antes de la fecha 'hasta', esta temporada."""
    try:
        from sorpresa_nombrada import cargar_calendarios
        from modelo_dixon_coles import clave_equipo
    except Exception:
        return None, 0
    partidos = partidos if partidos is not None else cargar_calendarios()
    clave = clave_equipo(equipo)
    inicio = date(hasta.year if hasta.month >= 8 else hasta.year - 1, 8, 1)
    sel = [p for p in partidos if inicio <= p["fecha"] < hasta
           and ((lado == "casa" and p["kl"] == clave) or (lado == "fuera" and p["kv"] == clave))][-n:]
    if not sel:
        return None, 0
    pts = 0
    for p in sel:
        g_propio, g_rival = (p["gl"], p["gv"]) if lado == "casa" else (p["gv"], p["gl"])
        pts += 3 if g_propio > g_rival else 1 if g_propio == g_rival else 0
    return pts / len(sel), len(sel)


def aviso(regla, severidad, mensaje, sugerencia="", partido=None):
    return {"regla": regla["id"], "titulo": regla["titulo"], "severidad": severidad,
            "partido": partido, "mensaje": mensaje, "sugerencia": sugerencia, "dato": regla.get("dato", "")}


def revisar(signos, prediccion, reglas=None, apuestas=None, presupuesto=None, bote=None,
            elige8=False, sorpresas_extra=None, fechas=None, europea=None, calendario=None,
            horas=None, competiciones=None, elige8_partidos=None, probs=None, fuente_probs=None):
    """probs: 14 ternas (0-1) con las que se mide TODO el boleto: cada regla, el 14, el 13 o mas
    y los intercambios. Sin ellas, el mercado de la prediccion. Revision de Codex del 23/12/2026
    (J32, reproducida): R13 leia el consenso (Tottenham 52 %) y la lista de fijos las cuotas
    reales (43 %); la lista lo daba por expuesto y la regla callaba. Una sola vara por boleto."""
    reglas = reglas if reglas is not None else cargar_reglas()
    signos = normalizar_signos(signos)
    partidos = {p["num"]: p for p in prediccion.get("partidos", []) if isinstance(p.get("num"), int) and p["num"] <= 14}
    vara = "mercado de la prediccion (consenso de Losilla)"
    if probs is not None and len(probs) == 14 and all(q and all(isinstance(q.get(s), (int, float)) for s in SIGNOS) for q in probs):
        # la terna de referencia ocupa el sitio del mercado: asi no queda ninguna regla con otra vara
        partidos = {k: {**p, "mercado_losilla": {s: probs[k - 1][s] * 100 for s in SIGNOS}} for k, p in partidos.items()}
        vara = fuente_probs or "probabilidades de referencia"
    if fechas is None or europea is None:
        f2, e2 = contexto_jornada(prediccion)
        fechas = f2 if fechas is None else fechas
        europea = e2 if europea is None else europea
    avisos = []
    nombre = lambda k: f"P{k} {partidos.get(k, {}).get('local', '?')} - {partidos.get(k, {}).get('visitante', '?')}"

    dobles_1x = []
    for k in range(1, 15):
        sig = signos[k - 1]
        p = partidos.get(k)
        if not p:
            continue
        q, fuente_q = probs_mercado(p)
        fav = max(SIGNOS, key=q.get)

        # R02 favorito del mercado fuera
        r = reglas.get("R02_favorito_mercado_fuera")
        if r and len(sig) < 3 and fav not in sig and fuente_q == "mercado_losilla":
            segundo = sorted(q.values(), reverse=True)[1]
            if (q[fav] - segundo) * 100 >= r["parametros"].get("margen_minimo_pts", 3):
                avisos.append(aviso(r, r["severidad"],
                                    f"{nombre(k)}: juegas {sig} y el favorito del mercado es el {fav} ({q[fav]*100:.0f}%).",
                                    f"incluir el {fav} (por ejemplo {''.join(s for s in SIGNOS if s in sig + fav)})", k))

        # R01 doble 1X por costumbre
        r = reglas.get("R01_doble_1x_por_costumbre")
        if r and sig == "1X":
            dobles_1x.append(k)
            f = r["parametros"].get("factor_2", 1.35)
            q2 = dict(q)
            q2["2"] *= f
            t = sum(q2.values())
            q2 = {s: v / t for s, v in q2.items()}
            if q2["1"] + q2["2"] > q2["1"] + q2["X"]:
                avisos.append(aviso(r, r["severidad"],
                                    f"{nombre(k)}: 1X cubre {(q2['1']+q2['X'])*100:.0f}% y 12 cubre {(q2['1']+q2['2'])*100:.0f}% con el 2 corregido.",
                                    "jugar 12", k))

        # R06 dobles 1X del sabado
        r = reglas.get("R06_dobles_del_sabado")
        if r and sig == "1X" and fechas.get(k) and fechas[k].weekday() == 5:
            avisos.append(aviso(r, r["severidad"],
                                f"{nombre(k)}: doble 1X en sabado; el 2 del visitante esta al {q['2']*100:.0f}% en el mercado.",
                                "comprobar si el compañero correcto es el 2", k))

        # R04 favorito local en racha en casa cubierto de mas / R05 racha fuera
        hasta = fechas.get(k)
        if hasta:
            r = reglas.get("R04_fijo_local_racha_casa")
            if r and len(sig) > 1 and fav == "1" and q["1"] * 100 >= r["parametros"].get("prob_minima", 55):
                ppp, n = forma_casa_fuera(p.get("local", ""), "casa", hasta, r["parametros"].get("ultimos", 5), calendario)
                if ppp is not None and n >= 3 and ppp >= r["parametros"].get("puntos_casa_minimos", 2.2):
                    avisos.append(aviso(r, r["severidad"],
                                        f"{nombre(k)}: el local es favorito ({q['1']*100:.0f}%) y suma {ppp:.1f} puntos por partido en sus ultimos {n} en casa; llevas {sig}.",
                                        "fijo 1 y usar esa cobertura en otro partido", k))
            r = reglas.get("R05_racha_fuera_no_es_senal")
            if r and "2" in sig and fav != "2" and len(sig) < 3:
                ppp, n = forma_casa_fuera(p.get("visitante", ""), "fuera", hasta, 5, calendario)
                if ppp is not None and n >= 3 and ppp >= r["parametros"].get("puntos_fuera", 2.2):
                    avisos.append(aviso(r, r["severidad"],
                                        f"{nombre(k)}: juegas el 2 de un visitante que no es favorito ({q['2']*100:.0f}%) y viene de {ppp:.1f} puntos fuera; esa racha no es señal.",
                                        "justificarlo con otra señal o quitar el 2", k))

    # R11 primer partido de Primera del sabado / R12 Segunda del sabado (28/11/2026)
    if horas is None or competiciones is None:
        h2, c2 = detalle_jornada(prediccion)
        horas = h2 if horas is None else horas
        competiciones = c2 if competiciones is None else competiciones
    sabado = lambda k: bool(fechas.get(k)) and fechas[k].weekday() == 5
    domingo = lambda k: bool(fechas.get(k)) and fechas[k].weekday() == 6
    r = reglas.get("R11_primer_partido_primera_sabado")
    if r:
        sab_1a = [k for k in partidos if sabado(k) and competiciones.get(k) == "primera_division"]
        if sab_1a:
            primero = min(sab_1a, key=lambda k: (horas.get(k) or "99", k))
            sig = signos[primero - 1]
            if len(sig) < 3:
                q = probs_mercado(partidos[primero])[0]
                donantes = [f"P{k} ({signos[k-1]})" for k in sorted(partidos)
                            if domingo(k) and competiciones.get(k) == "primera_division" and len(signos[k - 1]) > 1]
                # Decision de Marc (09/12/2026): ya no obliga al triple. Se revisa el partido y,
                # si se piensa en cubrirlo, se mira que signo saldria del otro y que vale mas.
                falta = max((s for s in SIGNOS if s not in sig), key=lambda s: q[s])
                n_col = 1
                for s_ in signos:
                    n_col *= len(s_)
                cambio = cambio_mismo_precio(signos, partidos, primero, falta) if apuestas in (None, n_col) else None
                avisos.append(aviso(r, r["severidad"],
                                    f"{nombre(primero)} abre el sabado en Primera ({horas.get(primero) or '?'}) y llevas {sig} "
                                    f"(mercado 1 {q['1']*100:.0f} / X {q['X']*100:.0f} / 2 {q['2']*100:.0f}).",
                                    "revisarlo; si piensas en ampliarle la cobertura, mira que signo dejarias fuera en el otro partido y decide cual vale mas"
                                    + (f". Coberturas en Primera del domingo: {', '.join(donantes)}" if donantes else "")
                                    + (f". Con las mismas columnas: {_texto_cambio(cambio)}" if cambio else ""), primero))
    r = reglas.get("R12_segunda_sabado")
    if r:
        umbral = r["parametros"].get("prob_maxima_fijo", 55) / 100
        for k in sorted(partidos):
            if sabado(k) and competiciones.get(k) == "segunda_division" and len(signos[k - 1]) == 1:
                q = probs_mercado(partidos[k])[0]
                fav = max(SIGNOS, key=q.get)
                if q[fav] < umbral:
                    avisos.append(aviso(r, r["severidad"],
                                        f"{nombre(k)}: fijo {signos[k-1]} en Segunda en sabado con el favorito al {q[fav]*100:.0f}%.",
                                        "doble o triple si hay cobertura disponible", k))

    # R01 general: todos los dobles 1X
    r = reglas.get("R01_doble_1x_por_costumbre")
    dobles = [k for k in range(1, 15) if len(signos[k - 1]) == 2]
    if r and len(dobles) >= 2 and len(dobles_1x) == len(dobles):
        avisos.append(aviso(r, r["severidad"], f"Todos los dobles son 1X ({len(dobles)}): revisar al menos uno.",
                            "comprobar el 2 en cada doble"))

    # R03 cubrir lo que se nombra
    r = reglas.get("R03_cubrir_lo_que_se_nombra")
    if r:
        nombradas = []
        sn = prediccion.get("sorpresa_nombrada") or {}
        if sn.get("estado") == "ok" and isinstance(sn.get("num"), int):
            nombradas.append((sn["num"], sn.get("signo"), "Sorpresa Nombrada del motor"))
        for k, s in (sorpresas_extra or []):
            nombradas.append((k, s, "sorpresa nombrada en el analisis"))
        for k, s, origen in nombradas:
            if 1 <= k <= 14 and s and s not in signos[k - 1]:
                avisos.append(aviso(r, r["severidad"], f"{nombre(k)}: {origen} = {s} y el boleto no la cubre.",
                                    f"añadir el {s} en ese partido o decir en voz alta que se deja fuera por dinero", k))

    # R07 presupuesto y bote
    r = reglas.get("R07_presupuesto_y_bote")
    columnas = 1
    for s in signos:
        columnas *= len(s)
    if apuestas is not None and apuestas < 0:
        raise ValueError(f"numero de apuestas no valido: {apuestas}")
    apuestas = apuestas or columnas
    # Elige 8: cada doble o triple DENTRO de los ocho elegidos multiplica su coste (auditoria 09/12/2026)
    apuestas_e8 = 0
    nums_e8 = sorted(set(int(k) for k in elige8_partidos)) if elige8_partidos else []
    if elige8_partidos:
        elige8 = True
        nums = sorted(set(int(k) for k in elige8_partidos))
        if len(nums) != 8 or not all(1 <= k <= 14 for k in nums):
            raise ValueError(f"el Elige 8 necesita 8 partidos distintos entre 1 y 14: {nums}")
        apuestas_e8 = 1
        for k in nums:
            apuestas_e8 *= len(signos[k - 1])
    elif elige8:
        apuestas_e8 = 1
    coste = apuestas * PRECIO_APUESTA + 0.5 * apuestas_e8
    if r:
        pr = r["parametros"]
        if presupuesto is not None and coste > presupuesto + 1e-9:
            avisos.append(aviso(r, r["severidad"], f"Coste {coste:.2f} EUR por encima del presupuesto de {presupuesto:.2f} EUR.",
                                "reducir coberturas o usar una reducida a medida"))
        elif presupuesto is None and coste > pr.get("base_max_eur", 40) and (bote is None or bote < pr.get("bote_escalon_1", 2000000)):
            avisos.append(aviso(r, r["severidad"], f"Coste {coste:.2f} EUR por encima de la base ({pr.get('base_max_eur', 40)} EUR) sin bote de 2 M.",
                                "volver a la base o reservar el extra para semanas de bote"))

    # R08 Elige 8 en Europa
    r = reglas.get("R08_elige8_europa")
    if r and elige8 and europea:
        avisos.append(aviso(r, r["severidad"], "Elige 8 en jornada europea.", "no jugarlo esta semana"))

    # R09 X esperadas frente a cubiertas
    r = reglas.get("R09_x_cubiertas")
    if r:
        # Empates esperados que el boleto deja FUERA: suma de P(X) de las casillas sin X.
        # (Antes se restaba el numero de casillas con X al total esperado: unidades distintas;
        # no aviso en ninguno de los 25 boletos sellados de 26/27. Auditoria externa 09/12/2026.)
        # Solo casillas con probabilidad de verdad: sin dato no se inventa un 33 % (auditoria 09/12).
        px = {k: probs_mercado(partidos[k])[0]["X"] for k in partidos if probs_mercado(partidos[k])[1] != "uniforme"}
        esperadas = sum(px.values())
        fuera = sum(v for k, v in px.items() if "X" not in signos[k - 1])
        if len(px) < 14:
            if px or partidos:
                avisos.append(aviso(r, "baja", f"Solo {len(px)} de 14 partidos tienen probabilidad: no se puede medir la exposicion al empate.",
                                    "repetir la revision cuando haya mercado para los 14"))
        elif fuera > r["parametros"].get("x_sin_cubrir_maxima", 2.25):
            sin_x = sorted((k for k in px if "X" not in signos[k - 1]),
                           key=lambda k: probs_mercado(partidos[k])[0]["X"], reverse=True)
            avisos.append(aviso(r, r["severidad"],
                                f"De {esperadas:.1f} empates esperados, {fuera:.1f} quedan fuera del boleto (lo habitual en nuestros boletos: 1,9).",
                                "la X con mas opciones sin cubrir esta en " + ", ".join(f"P{k}" for k in sin_x[:3])
                                + ". Con las mismas columnas: " + (_texto_cambio(primer_cambio_de_x(signos, partidos, sin_x), nums_e8)
                                                                   if apuestas == columnas else "boleto reducido, no se calcula el intercambio")))

    # R16 dobles mal colocados (11/12/2026): un doble en un partido con favorito claro
    # mientras un partido sin dueño va de fijo.
    r = reglas.get("R16_colocacion_de_dobles")
    if r:
        limite = r["parametros"].get("sin_dueno", 0.45)
        margen = r["parametros"].get("margen", 0.10)
        fav = {}
        for k, p in partidos.items():
            q, fuente_q = probs_mercado(p)
            if fuente_q != "uniforme":
                fav[k] = (max(q.values()), q)
        dobles = sorted((k for k in fav if len(signos[k - 1]) == 2), key=lambda k: -fav[k][0])
        fijos_sin_dueno = sorted((k for k in fav if len(signos[k - 1]) == 1 and fav[k][0] < limite), key=lambda k: fav[k][0])
        # Auditoria externa 11/12/2026: el margen del favorito es una PISTA, no la prueba. En
        # un boleto directo con las 14 probabilidades decide la cuenta: se avisa solo si mover
        # el doble sube el 14 al menos `mejora_minima_relativa`, y se nombra el doble del que
        # sale el signo (antes se avisaba aunque el cambio empeorase, se callaba un cambio
        # bueno con menos de 10 puntos de margen y el doble nombrado no era el del calculo).
        # El margen queda para las reducidas y para cuando falta alguna probabilidad.
        mejora_minima = r["parametros"].get("mejora_minima_relativa", 0.10)
        se_puede_calcular = apuestas == columnas and prob_13_o_mas(signos, partidos) is not None
        for k in fijos_sin_dueno:
            q = fav[k][1]
            entra = max((s for s in SIGNOS if s not in signos[k - 1]), key=lambda s: q[s])
            if se_puede_calcular:
                c = cambio_mismo_precio(signos, partidos, k, entra)
                if not c or c["p14_despues"] < c["p14_antes"] * (1 + mejora_minima):
                    continue
                d = c["donante"]
                avisos.append(aviso(r, r["severidad"],
                                    f"{nombre(k)} va de fijo con el favorito al {fav[k][0] * 100:.0f} % y hay doble en "
                                    f"P{d} (favorito {fav[d][0] * 100:.0f} %).",
                                    "el doble rinde mas aqui. Con las mismas columnas: " + _texto_cambio(c, nums_e8), k))
                continue
            peores = [d for d in dobles if fav[d][0] >= fav[k][0] + margen - 1e-9]
            if not peores:
                continue
            avisos.append(aviso(r, r["severidad"],
                                f"{nombre(k)} va de fijo con el favorito al {fav[k][0] * 100:.0f} % y hay doble en "
                                + ", ".join(f"P{d} (favorito {fav[d][0] * 100:.0f} %)" for d in peores[:3]) + ".",
                                "revisar donde va cada doble: "
                                + ("boleto reducido, no se calcula el intercambio" if apuestas != columnas
                                   else "faltan probabilidades para calcular el intercambio"), k))

    # R15 fijo en partido europeo con mal balance en Europa (10/12/2026, tras la J28)
    r = reglas.get("R15_fijo_europeo")
    if r and europea:
        try:
            import ficha_europea as fe
            europa = fe.cargar_europa()
            nombres_jornada = fe.nombres_de_calendario(prediccion.get("jornada"))
        except Exception:
            europa, nombres_jornada = {}, {}
        for k in sorted(partidos):
            if not europa or len(signos[k - 1]) != 1 or signos[k - 1] == "X" or not fechas.get(k):
                continue
            texto, senales_eu = fe.ficha_con_alternativa(
                [(partidos[k].get("local"), partidos[k].get("visitante")), nombres_jornada.get(k, (None, None))],
                min(fechas.values()), signos[k - 1], europa)
            if senales_eu:
                avisos.append(aviso(r, r["severidad"], f"{nombre(k)}: fijo {signos[k - 1]}. " + "; ".join(senales_eu) + ".",
                                    "revisar el fijo; " + (texto or ""), k))

    # R13 fijo a un signo poco probable (08/12/2026 como 'X fija'; 23/12/2026: el mismo aviso
    # para un 1, una X o un 2 con la misma probabilidad. Medido en los 220 fijos sellados: las
    # X fijas entraron lo que decian sus cuotas; el riesgo es la probabilidad baja del signo,
    # no que sea un empate. El favorito dejado fuera lo avisa R02; aqui no se repite).
    r = reglas.get("R13_fijo_poco_probable")
    if r:
        limite = r["parametros"].get("probabilidad_minima", 0.45)
        for k in range(1, 15):
            sig, p = signos[k - 1], partidos.get(k)
            if len(sig) != 1 or not p:
                continue
            q, fuente_q = probs_mercado(p)
            if fuente_q == "uniforme" or q[sig] >= limite:
                continue
            fuera = sorted((s for s in SIGNOS if s != sig), key=lambda s: -q[s])
            avisos.append(aviso(r, r["severidad"],
                                f"{nombre(k)}: fijo al {sig} con el {q[sig] * 100:.0f} %. Deja fuera el {(1 - q[sig]) * 100:.0f} % "
                                f"(el {fuera[0]} al {q[fuera[0]] * 100:.0f} % y el {fuera[1]} al {q[fuera[1]] * 100:.0f} %).",
                                "acompañarlo con otro signo o asumir en voz alta que es la apuesta de la jornada; "
                                "la protección al mismo precio está en la lista de fijos expuestos", k))

    # R14 reducida con bote (08/12/2026)
    r = reglas.get("R14_reducida_con_bote")
    if r and bote is not None and bote >= r["parametros"].get("bote_minimo", 1000000) and apuestas < columnas:
        avisos.append(aviso(r, r["severidad"], f"Hay bote ({bote:,.0f} EUR) y el boleto es una reducida ({apuestas} de {columnas} columnas).",
                            "comparar con una directa del mismo dinero: en el unico par medido la directa tenia mas opciones al 14"))

    orden = {"alta": 0, "media": 1, "baja": 2}
    avisos.sort(key=lambda a: (orden.get(a["severidad"], 9), a.get("partido") or 0))
    return {
        "estado": "ok", "signos": signos, "apuestas": apuestas, "coste_eur": round(coste, 2), "vara": vara,
        "elige8_apuestas": apuestas_e8, "elige8_coste_exacto": bool(elige8_partidos) or not elige8,
        "avisos": avisos,
        "prob_13_o_mas": (lambda q: round(q["p13_mas"] * 100, 2) if q else None)(prob_13_o_mas(signos, partidos) if apuestas == columnas and len(partidos) == 14 else None),
        "prob_14": (lambda q: round(q["p14"] * 100, 3) if q else None)(prob_13_o_mas(signos, partidos) if apuestas == columnas and len(partidos) == 14 else None),
        "resumen": {s: sum(1 for a in avisos if a["severidad"] == s) for s in ("alta", "media", "baja")},
        "reglas_aplicadas": sorted(reglas.keys()),
        "recordatorios": [reglas[k]["titulo"] + ": " + reglas[k]["dato"] for k in ("R10_reducidas_losilla_a_medida",) if k in reglas],
    }


def _imprimir_intercambios(signos, prediccion, cuantos, elige8=None):
    """Los intercambios al mismo precio que suben el 14, con lo que se vio de cada partido
    (22/12/2026, J31: el que daba el 14 estaba en la lista y no se miro). Usa las cuotas
    reales si estan; si no, el mercado de la prediccion. Nunca rompe la revision."""
    try:
        import decisiones_boleto as db
        import intercambios_boleto as ib
        import observaciones_partido as op
        cuotas, fuente = db.cuotas_reales(prediccion)
        partidos, consenso = db.partidos_y_consenso(prediccion)
        vara = cuotas or consenso
        if any(v is None for v in vara):
            return
        n = prediccion.get("jornada")
        snap = cargar_json(ROOT / "data" / "backtesting" / "pre_cierre" / f"jornada_{n}.json", {}) or {}
        vistas = [x for x in op.cargar(snap.get("temporada"), n) if x["momento"] != "historica"] if snap.get("jornada") == n else []
        lista = ib.todos(signos, vara, elige8, vistas)
        mejoran = [x for x in lista["intercambios"] if x["mejora_el_14"]]
        print(f"  Intercambios al mismo precio ({fuente}): {lista['total']} posibles, {len(mejoran)} suben el 14"
              + (f", {lista['candidatos_a_revision']} con una observacion a favor." if mejoran else "."))
        nombres = {k: f"{p.get('local')} - {p.get('visitante')}" for k, p in partidos.items()}
        for i, fila in enumerate(mejoran[:cuantos], 1):
            print("  " + ib.texto(fila, i, nombres).replace("\n", "\n  "))
    except Exception as exc:
        print(f"  (Sin lista de intercambios: {type(exc).__name__})")


def _imprimir_fijos(signos, prediccion):
    """Los fijos expuestos del boleto, con su riesgo separado y la proteccion al mismo precio
    (23/12/2026). Misma vara que los intercambios. Nunca rompe la revision."""
    try:
        import decisiones_boleto as db
        import intercambios_boleto as ib
        import observaciones_partido as op
        cuotas, fuente = db.cuotas_reales(prediccion)
        partidos, consenso = db.partidos_y_consenso(prediccion)
        vara = cuotas or consenso
        if any(v is None for v in vara):
            return
        n = prediccion.get("jornada")
        snap = cargar_json(ROOT / "data" / "backtesting" / "pre_cierre" / f"jornada_{n}.json", {}) or {}
        vistas = [x for x in op.cargar(snap.get("temporada"), n) if x["momento"] != "historica"] if snap.get("jornada") == n else []
        bloque = ib.fijos_expuestos(signos, vara, db.senales_del_contexto(n), vistas)
        print(f"  Fijos ({fuente}): {bloque['fijos']}, de ellos {bloque['expuestos']} expuestos"
              + (f" ({bloque['con_favorito_debil']} con el favorito por debajo del 45 %)." if bloque["expuestos"] else "."))
        for f in bloque["lista"]:
            if f["expuesto"]:
                print("  " + ib.texto_fijo(f, {k: f"{p.get('local')} - {p.get('visitante')}" for k, p in partidos.items()}).replace("\n", "\n  "))
    except Exception as exc:
        print(f"  (Sin lista de fijos expuestos: {type(exc).__name__})")


def boleto_del_motor(prediccion):
    return [str((p.get("signo_final") or "")).upper() for p in sorted(
        [p for p in prediccion.get("partidos", []) if isinstance(p.get("num"), int) and p["num"] <= 14], key=lambda p: p["num"])]


def main(argv=None):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    ap = argparse.ArgumentParser(description="Revisa un boleto contra las reglas aprendidas")
    ap.add_argument("signos", nargs="?", help="14 signos separados por espacios; sin el, revisa el boleto del motor y lo publica")
    ap.add_argument("--apuestas", type=int)
    ap.add_argument("--presupuesto", type=float)
    ap.add_argument("--bote", type=float, help="un unico acertante puede ganar (EUR)")
    ap.add_argument("--elige8", action="store_true")
    ap.add_argument("--elige8-partidos", help="los 8 partidos del Elige 8, formato 1,2,3,4,5,9,13,14 (coste exacto)")
    ap.add_argument("--sorpresa", action="append", default=[], help="sorpresa nombrada a mano, formato 8:2")
    ap.add_argument("--cubrir", action="append", default=[], help="que cuesta cubrir un signo al mismo precio, formato 7:X")
    ap.add_argument("--intercambios", type=int, default=5, help="cuantos intercambios que suben el 14 se ensenan al revisar a mano (0 = ninguno)")
    args = ap.parse_args(argv)
    prediccion = cargar_json(PREDICCION, {}) or {}
    if not prediccion.get("partidos"):
        print("Sin ultima_prediccion.json; nada que revisar.")
        return
    extra = []
    for s in args.sorpresa:
        num, sig = s.split(":")
        extra.append((int(num), sig.strip().upper()))
    publicar = args.signos is None
    if publicar and (not prediccion.get("prediccion_disponible") or not prediccion.get("prediccion_permitida")):
        if prediccion.pop("revision_boleto", None) is not None:
            guardar_json(PREDICCION, prediccion)
        print("Prediccion bloqueada; bloque revision_boleto retirado.")
        return
    signos = args.signos or boleto_del_motor(prediccion)
    apuestas = args.apuestas or ((prediccion.get("coste") or {}).get("apuestas") if publicar else None)
    try:        # la misma vara que la tarjeta 'A por 14', los intercambios y los fijos: las cuotas reales
        import decisiones_boleto as db
        cuotas, fuente_cuotas = db.cuotas_reales(prediccion)
    except Exception as exc:
        cuotas, fuente_cuotas = None, f"consenso (sin cuotas reales: {type(exc).__name__})"
    res = revisar(signos, prediccion, probs=cuotas, fuente_probs=fuente_cuotas, apuestas=apuestas, presupuesto=args.presupuesto, bote=args.bote,
                  elige8=args.elige8 or (publicar and bool((prediccion.get("configuracion") or {}).get("elige8"))),
                  sorpresas_extra=extra,
                  elige8_partidos=([int(x) for x in args.elige8_partidos.replace(",", " ").split()]
                                   if args.elige8_partidos else None))
    res["jornada"] = prediccion.get("jornada")
    res["origen"] = "boleto del motor" if publicar else "boleto revisado a mano"
    res["generado_en"] = datetime.now(timezone.utc).isoformat()
    print(f"Revisor de boleto J{res['jornada']} ({res['origen']}): {' '.join(res['signos'])} | {res['apuestas']} apuestas, {res['coste_eur']:.2f} EUR")
    print(f"  Probabilidades de todo el boleto: {res['vara']}" + ("" if cuotas else f" [{fuente_cuotas}]"))
    try:        # la columna de cuotas de Losilla salta a veces de serie (23/12/2026): se avisa, no se corrige
        import capturas_mercado as cm
        inestable = cm.aviso_de_estabilidad(cm.temporada_de(datetime.now(timezone.utc)), prediccion.get("jornada"))
        if inestable:
            res["cuotas_inestables"] = inestable
            print(f"  {inestable['texto']}")
    except Exception:
        pass
    if not res["avisos"]:
        print("  Sin avisos: el boleto cumple las reglas aprendidas.")
    for a in res["avisos"]:
        print(f"  [{a['severidad'].upper()}] {a['regla']}: {a['mensaje']}" + (f" -> {a['sugerencia']}" if a["sugerencia"] else ""))
    if res.get("prob_13_o_mas") is not None:
        print(f"  14: {res['prob_14']:.3f} %  |  13 o mas: {res['prob_13_o_mas']:.2f} %")
    partidos_cli = {p["num"]: p for p in prediccion.get("partidos", []) if isinstance(p.get("num"), int) and p["num"] <= 14}
    for c in args.cubrir:
        num, sig = c.split(":")
        print("  Intercambio: " + _texto_cambio(cambio_mismo_precio(res["signos"], partidos_cli, int(num), sig.strip().upper(), cuotas)))
    if not publicar and res.get("prob_14") is not None:
        _imprimir_fijos(res["signos"], prediccion)
    if not publicar and args.intercambios > 0 and res.get("prob_14") is not None:
        _imprimir_intercambios(res["signos"], prediccion, args.intercambios,
                               [int(x) for x in args.elige8_partidos.replace(",", " ").split()] if args.elige8_partidos else None)
    for r in res["recordatorios"]:
        print(f"  Recordatorio: {r}")
    if publicar:
        prediccion["revision_boleto"] = res
        guardar_json(PREDICCION, prediccion)
        jornada = prediccion.get("jornada")
        espejo = PREDICCIONES_DIR / f"jornada_{jornada}.json"
        if isinstance(jornada, int) and espejo.exists():
            datos = cargar_json(espejo, {}) or {}
            if datos.get("jornada") == jornada:
                datos["revision_boleto"] = res
                guardar_json(espejo, datos)


if __name__ == "__main__":
    main()
