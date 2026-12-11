# -*- coding: utf-8 -*-
"""Estudio: la X sin cubrir y la colocacion de los dobles (11/12/2026).

Pregunta de Marc (11/12/2026): "muchas veces hemos fallado por no meter la X
... fallamos siempre en los dobles porque los colocamos mal ... con todos los
boletos que llevamos ya deberia saber leerlo".

NO forma parte del pipeline. Solo lee datos y escribe
reports/estudio_colocacion_dobles.json.

PRERREGISTRO (escrito antes de ejecutar las partes A y C; la parte B repite
lo que ya se habia mirado el mismo dia y por eso NO cuenta como prueba):

  Datos A (independientes): data/memoria_ia/historico_ligas_espana.json,
    1a y 2a, 2023/24-2025/26, cuotas Bet365 sin margen (normalizacion
    proporcional). Nunca se han mirado para esta pregunta.
  Datos B (ya mirados): fotos pre-cierre 26/27 (mercado_losilla) de las
    jornadas del marcador, sin J9/J15/J21.
  Datos C: boletos sellados de data/memoria_ia/marcador_meta_14.json.

  "Sin dueño" = favorito por debajo del 45 %.

  H1 (principal, una cola): en partidos sin dueño la X sale MAS de lo que
     dicen las cuotas. z = (obs - esp) / sqrt(sum p(1-p)). Se da A sola y
     por liga; B solo como descripcion.
  H1b: lo mismo cuando la X es el signo MENOS probable de los tres.
  H2: en partidos sin dueño, acierto de tres dobles: los dos signos mas
     probables / favorito + X / 1 y 2.
  H3 (control): con favorito >= 55 % la X esta bien medida.
  Decision escrita antes: si A da z >= 1,64 en H1 -> la regla pasa a sombra
     con marcador prospectivo (candidata). Si A da z < 1,64 -> lo visto en
     26/27 se trata como ruido: se mide en sombra igualmente, pero NO se
     cambia ningun boleto por ello.

  Parte C (colocacion, descriptiva, sin contraste):
    C1 fallos del sellado segun donde cayeron: fijo, doble o triple.
    C2 "doble que salvo": dobles en los que salio el segundo signo (el que
       añade el doble). Nuestros dobles frente a la misma cantidad de dobles
       colocada por mercado (partidos con el favorito mas bajo, dos signos
       mas probables), misma estructura T/D de cada jornada.
    C3 aciertos del boleto por mercado con la misma estructura frente al
       sellado, y su variante "favorito + X en los dobles sin dueño".
"""
import json
import math
from pathlib import Path

RAIZ = Path(__file__).resolve().parent
SIGNOS = ("1", "X", "2")
SIN_DUENO = 0.45
CONTAMINADAS = {9, 15, 21}


def cargar_historico():
    d = json.load(open(RAIZ / "data/memoria_ia/historico_ligas_espana.json", encoding="utf-8"))
    filas = []
    for liga, v in d["ligas"].items():
        for temp, tv in v["temporadas"].items():
            for p in tv["partidos"]:
                c = [p.get("cuota_1"), p.get("cuota_x"), p.get("cuota_2")]
                if not all(isinstance(x, (int, float)) and x > 1 for x in c) or p.get("signo") not in SIGNOS:
                    continue
                inv = [1 / x for x in c]
                s = sum(inv)
                filas.append({"grupo": liga, "temp": temp, "p": dict(zip(SIGNOS, (x / s for x in inv))),
                              "signo": p["signo"]})
    return filas


def cargar_2627():
    m = json.load(open(RAIZ / "data/memoria_ia/marcador_meta_14.json", encoding="utf-8"))
    filas, jornadas = [], []
    for j in m["jornadas"]:
        n = j["jornada"]
        if n in CONTAMINADAS or not j.get("oficiales"):
            continue
        ruta = RAIZ / f"data/backtesting/pre_cierre/jornada_{n}.json"
        if not ruta.exists():
            continue
        pred = (json.load(open(ruta, encoding="utf-8")).get("prediccion") or {})
        ps = sorted((p for p in pred.get("partidos", []) if (p.get("num") or 99) <= 14), key=lambda x: x["num"])
        if len(ps) != 14:
            continue
        probs = []
        for p, o in zip(ps, j["oficiales"]):
            ml = p.get("mercado_losilla") or {}
            if not ml or o not in SIGNOS:
                probs = None
                break
            t = sum(ml.values())
            q = {k: ml[k] / t for k in SIGNOS}
            probs.append(q)
            filas.append({"grupo": "26/27", "temp": "2026/2027", "p": q, "signo": o})
        if probs:
            jornadas.append({"jornada": n, "probs": probs, "oficiales": j["oficiales"], "sellado": j.get("sellado")})
    return filas, jornadas


def contraste_x(filas):
    n = len(filas)
    if not n:
        return {"n": 0}
    esp = sum(f["p"]["X"] for f in filas)
    obs = sum(f["signo"] == "X" for f in filas)
    var = sum(f["p"]["X"] * (1 - f["p"]["X"]) for f in filas)
    z = (obs - esp) / math.sqrt(var) if var > 0 else 0.0
    p_una = 0.5 * math.erfc(z / math.sqrt(2))
    return {"n": n, "x_prevista_pct": round(esp / n * 100, 1), "x_salio_pct": round(obs / n * 100, 1),
            "x_esperadas": round(esp, 1), "x_observadas": obs, "z": round(z, 2), "p_una_cola": round(p_una, 4)}


def orden(q):
    return sorted(SIGNOS, key=lambda s: (-q[s], SIGNOS.index(s)))


def dobles_sin_dueno(filas):
    g = [f for f in filas if max(f["p"].values()) < SIN_DUENO]
    n = len(g)
    if not n:
        return {"n": 0}
    mas = sum(f["signo"] in orden(f["p"])[:2] for f in g)
    fx = sum(f["signo"] in (orden(f["p"])[0], "X") for f in g)
    d12 = sum(f["signo"] in ("1", "2") for f in g)
    return {"n": n, "dos_mas_probables_pct": round(mas / n * 100, 1), "favorito_mas_x_pct": round(fx / n * 100, 1),
            "uno_y_dos_pct": round(d12 / n * 100, 1),
            "esperado_dos_mas_probables_pct": round(sum(sum(sorted(f["p"].values())[1:]) for f in g) / n * 100, 1)}


def bloque(filas):
    sin = [f for f in filas if max(f["p"].values()) < SIN_DUENO]
    return {
        "todos": contraste_x(filas),
        "H1_sin_dueno": contraste_x(sin),
        "H1b_sin_dueno_x_menos_probable": contraste_x([f for f in sin if orden(f["p"])[2] == "X"]),
        "sin_dueno_x_no_es_la_menos_probable": contraste_x([f for f in sin if orden(f["p"])[2] != "X"]),
        "H3_favorito_55_o_mas": contraste_x([f for f in filas if max(f["p"].values()) >= 0.55]),
        "favorito_45_a_55": contraste_x([f for f in filas if 0.45 <= max(f["p"].values()) < 0.55]),
        "H2_dobles_sin_dueno": dobles_sin_dueno(filas),
    }


# ------------------------------------------------------------------ parte C
def boleto_mercado(probs, t, d, con_x=False):
    """Misma estructura T/D, colocada por mercado: maximiza P(14) cogiendo
    los signos mas probables. con_x: en los dobles sin dueño, favorito + X."""
    ords = [orden(q) for q in probs]
    gan_t = [1 / q[o[0]] for q, o in zip(probs, ords)]
    gan_d = [(q[o[0]] + q[o[1]]) / q[o[0]] for q, o in zip(probs, ords)]
    mejor = None
    # Las 14 casillas son candidatas. Antes se recortaba a las t+d+4 de favorito mas bajo y
    # eso podia saltarse el maximo (un 44/43/13 rinde mas de doble que un 40/30/30). La
    # auditoria externa del 11/12/2026 comprobo que en las 23 jornadas no cambiaba nada.
    idx = list(range(14))
    from itertools import combinations
    for T in combinations(idx, t):
        resto = [i for i in idx if i not in T]
        D = sorted(resto, key=lambda i: -gan_d[i])[:d]
        v = math.prod(gan_t[i] for i in T) * math.prod(gan_d[i] for i in D)
        if mejor is None or v > mejor[0]:
            mejor = (v, set(T), set(D))
    _, T, D = mejor
    signos = []
    for i, (q, o) in enumerate(zip(probs, ords)):
        if i in T:
            signos.append("1X2")
        elif i in D:
            if con_x and q[o[0]] < SIN_DUENO and o[0] != "X":
                par = {o[0], "X"}
            else:
                par = set(o[:2])
            signos.append("".join(s for s in SIGNOS if s in par))
        else:
            signos.append(o[0])
    return signos


def desglose_de_aciertos(sellado, mercado, oficiales):
    """Separa la diferencia de aciertos en dos partes (auditoria externa 11/12/2026): los
    partidos que son FIJO en los dos boletos (ahi la diferencia es haber elegido otro signo,
    no la colocacion) y los partidos donde alguno de los dos lleva doble o triple (eso si
    es colocar la cobertura)."""
    fijos = [i for i in range(14) if len(sellado[i]) == 1 and len(mercado[i]) == 1]
    cob = [i for i in range(14) if i not in fijos]
    ac = lambda bol, idx: sum(oficiales[i] in bol[i] for i in idx)
    return {"fijos_en_ambos": {"partidos": len(fijos), "sellado": ac(sellado, fijos), "mercado": ac(mercado, fijos)},
            "con_cobertura_en_alguno": {"partidos": len(cob), "sellado": ac(sellado, cob), "mercado": ac(mercado, cob)}}


def dobles_que_salvan(boleto, probs, oficiales):
    """(dobles, cuantos salvaron un acierto, cuantos estaban en partido sin dueño).
    Un doble "salva" cuando sale el signo que añade: uno de los dos jugados que no es
    el favorito del mercado."""
    n = salvan = sin = 0
    for s, o, q in zip(boleto, oficiales, probs):
        if len(s) != 2:
            continue
        fav = orden(q)[0]
        n += 1
        salvan += int(o in s and o != fav)
        sin += int(q[fav] < SIN_DUENO)
    return n, salvan, sin


def medir_colocacion(sellado, probs, oficiales):
    """Para el marcador: el boleto sellado frente al mismo numero de triples y dobles
    colocados por mercado."""
    t = sum(len(s) == 3 for s in sellado)
    d = sum(len(s) == 2 for s in sellado)
    mercado = boleto_mercado(probs, t, d)
    ds, ss, ns = dobles_que_salvan(sellado, probs, oficiales)
    dm, sm, nm = dobles_que_salvan(mercado, probs, oficiales)
    return {"estructura": f"{t}T+{d}D", "mercado_misma_estructura": mercado,
            "aciertos_sellado": sum(o in s for s, o in zip(sellado, oficiales)),
            "aciertos_mercado": sum(o in s for s, o in zip(mercado, oficiales)),
            "desglose": desglose_de_aciertos(sellado, mercado, oficiales),
            "dobles": ds, "dobles_sellado_salvaron": ss, "dobles_mercado_salvaron": sm,
            "dobles_sellado_sin_dueno": ns, "dobles_mercado_sin_dueno": nm}


def medir_x_sin_dueno(probs, oficiales):
    g = [(q, o) for q, o in zip(probs, oficiales) if max(q.values()) < SIN_DUENO]
    return {"partidos": len(g), "x_previstas": round(sum(q["X"] for q, _ in g), 3),
            "varianza": round(sum(q["X"] * (1 - q["X"]) for q, _ in g), 4),
            "x_salieron": sum(o == "X" for _, o in g)}


def parte_c(jornadas):
    caidas = {"fijo": 0, "doble": 0, "triple": 0}
    jugados = {"fijo": 0, "doble": 0, "triple": 0}
    signo_fallo_doble = {"1": 0, "X": 0, "2": 0}
    signo_fallo_fijo = {"1": 0, "X": 0, "2": 0}
    salvo = {"sellado": [0, 0], "mercado": [0, 0], "mercado_con_x": [0, 0]}
    aciertos = {"sellado": 0, "mercado": 0, "mercado_con_x": 0}
    en_sin_dueno = {"sellado": [0, 0], "mercado": [0, 0]}
    fav_medio = {"sellado": [], "mercado": []}
    desglose = {"fijos_en_ambos": {"partidos": 0, "sellado": 0, "mercado": 0},
                "con_cobertura_en_alguno": {"partidos": 0, "sellado": 0, "mercado": 0}}
    detalle, n = [], 0
    for j in jornadas:
        sel = j.get("sellado")
        if not sel or len(sel) != 14:
            continue
        n += 1
        probs, ofi = j["probs"], j["oficiales"]
        t = sum(len(s) == 3 for s in sel)
        d = sum(len(s) == 2 for s in sel)
        mer = boleto_mercado(probs, t, d)
        mex = boleto_mercado(probs, t, d, con_x=True)
        fila = {"jornada": j["jornada"], "estructura": f"{t}T+{d}D"}
        for parte, v in desglose_de_aciertos(sel, mer, ofi).items():
            for k in v:
                desglose[parte][k] += v[k]
        for nombre, bol in (("sellado", sel), ("mercado", mer), ("mercado_con_x", mex)):
            ac = sum(o in s for s, o in zip(bol, ofi))
            aciertos[nombre] += ac
            fila[nombre] = ac
            for s, o, q in zip(bol, ofi, probs):
                if len(s) != 2:
                    continue
                fav = orden(q)[0]
                segundo = [x for x in s if x != fav]
                salvo[nombre][0] += 1
                # el doble "salva" si sale el signo que añade (el que no es el favorito del mercado)
                salvo[nombre][1] += int(o in s and (o != fav))
                if nombre in en_sin_dueno:
                    en_sin_dueno[nombre][0] += 1
                    en_sin_dueno[nombre][1] += int(q[fav] < SIN_DUENO)
                    fav_medio[nombre].append(q[fav])
        for s, o in zip(sel, ofi):
            tipo = {1: "fijo", 2: "doble", 3: "triple"}[len(s)]
            jugados[tipo] += 1
            if o not in s:
                caidas[tipo] += 1
                (signo_fallo_doble if tipo == "doble" else signo_fallo_fijo)[o] += 1
        detalle.append(fila)

    def pct(a, b):
        return round(a / b * 100, 1) if b else None

    return {
        "jornadas": n,
        "C1_fallos_del_sellado": {
            "jugados": jugados, "caidos": caidas,
            "pct_caido": {k: pct(caidas[k], jugados[k]) for k in jugados},
            "signo_que_salio_al_fallar_un_fijo": signo_fallo_fijo,
            "signo_que_salio_al_fallar_un_doble": signo_fallo_doble,
        },
        "C2_dobles_que_salvaron": {k: {"dobles": v[0], "salvaron": v[1], "pct": pct(v[1], v[0])} for k, v in salvo.items()},
        "C2_donde_se_pusieron_los_dobles": {
            k: {"dobles": v[0], "en_partidos_sin_dueno": v[1], "pct": pct(v[1], v[0]),
                "favorito_medio_pct": round(sum(fav_medio[k]) / len(fav_medio[k]) * 100, 1) if fav_medio[k] else None}
            for k, v in en_sin_dueno.items()},
        "C3_aciertos_misma_estructura": {k: {"total": v, "media": round(v / n, 2) if n else None} for k, v in aciertos.items()},
        "C3_desglose_sellado_frente_a_mercado": {
            **desglose,
            "lectura": ("La diferencia total mezcla dos cosas. 'fijos_en_ambos': partidos que los dos boletos llevan de "
                        "fijo; la diferencia es de signo elegido, no de colocacion. 'con_cobertura_en_alguno': lo que "
                        "de verdad mide donde van dobles y triples. Las jugadas reducidas cuentan por su combinacion "
                        "base, y las fotos de estas jornadas no llevan hora de cierre de ventas: es descripcion, no prueba.")},
        "C3_por_jornada": detalle,
    }


def main():
    hist = cargar_historico()
    f2627, jornadas = cargar_2627()
    rep = {
        "generado": "2026-12-11",
        "pregunta": "X sin cubrir y colocacion de los dobles (Marc, 11/12/2026)",
        "A_historico_independiente": {
            "todo": bloque(hist),
            "primera": bloque([f for f in hist if f["grupo"] == "primera"]),
            "segunda": bloque([f for f in hist if f["grupo"] == "segunda"]),
            "por_temporada_H1": {t: contraste_x([f for f in hist if f["temp"] == t and max(f["p"].values()) < SIN_DUENO])
                                 for t in sorted({f["temp"] for f in hist})},
        },
        "B_2627_ya_mirado": bloque(f2627),
        "C_colocacion_de_nuestros_dobles": parte_c(jornadas),
    }
    z = rep["A_historico_independiente"]["todo"]["H1_sin_dueno"].get("z", 0)
    rep["decision_prerregistrada"] = ("CANDIDATA: pasa a sombra con marcador prospectivo" if z >= 1.64 else
                                      "RUIDO: lo visto en 26/27 no se confirma en el historico; se mide en sombra, no cambia boletos")
    destino = RAIZ / "reports/estudio_colocacion_dobles.json"
    json.dump(rep, open(destino, "w", encoding="utf-8"), ensure_ascii=False, indent=2)
    print(json.dumps(rep, ensure_ascii=False, indent=1))


if __name__ == "__main__":
    main()
