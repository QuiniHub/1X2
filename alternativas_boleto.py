"""Todas las propuestas de boleto que se manejan antes de sellar, y su comparacion al cierre.

Por que existe (22/12/2026, J31). Entre el jueves y el sabado se manejaron 18 boletos; solo
se guardaron el sellado y el de solo cuotas. Dos de los descartados daban el 14 y hubo que
reconstruirlos del chat. Aqui se guarda CADA propuesta antes del cierre con su autor, su
hora, su precio, sus probabilidades y su motivo; al cerrar la jornada se comparan todas con
el resultado y el escrutinio.

Reglas para no enganarse:
  - Cada autor (marc, fable, codex, web, revisor...) marca UNA como recomendada antes del
    cierre. Solo esa cuenta en su historico. Las demas se listan, pero no se le apuntan:
    quien propone cinco boletos no acierta por tener uno bueno entre los cinco.
  - Lo guardado despues del cierre es 'historica' y no mide.
  - La comparacion es con el boleto de solo cuotas de la MISMA estructura (mismo precio),
    tomado de la tabla publicada en el momento de guardar.

SOLO ARCHIVO Y MEDIDA. No toca probabilidades ni signos.

PREGUNTA ESCRITA ANTES DE TENER DATOS (22/12/2026): el boleto recomendado por cada autor,
¿suma mas aciertos que el de solo cuotas con la misma estructura? Se decide con 20 jornadas
DECISIVAS por autor (gana o pierde aciertos frente a las cuotas; las iguales se guardan y no
deciden). Con menos, 'datos_insuficientes'. Con 20 o mas: binomial exacta de una cola sobre
las decisivas, con el 0,05 repartido entre los autores que se miden, y saldo positivo.

Revisado el 22/12/2026, antes de tener ningun dato (revision externa, reproducida): la primera
version decia 'aporta' con 19 jornadas iguales y una ganada, y sumaba como 0 EUR el premio de
una jornada sin escrutinio.
"""
import hashlib
import json
from pathlib import Path

import intercambios_boleto as ib

ROOT = Path(__file__).resolve().parent
DIR_ALTERNATIVAS = ROOT / "data" / "memoria_ia" / "alternativas_boleto"
S = ("1", "X", "2")
PRECIO_APUESTA = 0.75
CRITERIO = {
    "escrito_el": "2026-12-22",
    "revisado_el": "2026-12-22, antes de tener datos: deciden las jornadas decisivas, con binomial exacta corregida y saldo positivo (revision externa)",
    "pregunta": "El boleto recomendado por cada autor antes del cierre, ¿suma mas aciertos que el de solo cuotas con la misma estructura?",
    "cuando": "con 20 jornadas decisivas por autor (gana o pierde aciertos frente a las cuotas); las iguales se guardan y no deciden",
    "decision": {"datos_insuficientes": "menos de 20 jornadas decisivas",
                 "aporta": "binomial exacta de una cola sobre las decisivas con p <= 0,05 / numero de autores que se miden Y saldo de aciertos positivo",
                 "no_aporta": "20 decisivas o mas y cualquier otro resultado"},
    "nota": ("Solo cuenta la recomendada de cada autor y solo si se guardo antes del cierre. El veredicto es sobre aciertos; "
             "13 o mas y 14 se dan aparte y solo describen. Un premio sin escrutinio es desconocido, no cero."),
}


def ruta(temporada, jornada, directorio=None):
    return Path(directorio or DIR_ALTERNATIVAS) / str(temporada) / f"jornada_{jornada}.json"


def cargar(temporada, jornada, directorio=None):
    try:
        return json.loads(ruta(temporada, jornada, directorio).read_text(encoding="utf-8"))
    except Exception:
        return None


def construir(signos, autor, probs, ahora, corte, motivo=None, recomendada=False, estrategia=None, referencia=None,
              fuente_probabilidad=None, pleno=None, historica=False, evidencia=None):
    """signos: 14 casillas ya normalizadas. probs: 14 ternas o None. referencia: los 14 signos
    del boleto de solo cuotas con la misma estructura, o None si la tabla no lo trae."""
    autor = (autor or "").strip().lower()
    if not autor:
        raise ValueError("falta el autor")
    if historica and not (evidencia or "").strip():
        raise ValueError("una alternativa historica necesita --evidencia (de donde sale)")
    if not historica and not (corte and ahora < corte):
        raise ValueError("la jornada ya ha cerrado; solo se puede guardar como --historica, y no mide")
    columnas = 1
    for s in signos:
        columnas *= len(s)
    con_probs = bool(probs) and all(q for q in probs)
    p13, p14 = ib.p13_p14(signos, probs) if con_probs else (None, None)
    ref = None
    if referencia:
        ref = {"signos": list(referencia), "p14": round(ib.p13_p14(referencia, probs)[1], 6) if con_probs else None,
               "que_es": "el boleto que mas sube el 14 con la misma estructura y solo las cuotas"}
    return {
        "id": "A-" + hashlib.sha1((autor + "|" + " ".join(signos)).encode("utf-8")).hexdigest()[:8],
        "autor": autor, "estrategia": estrategia or None, "recomendada": bool(recomendada),
        "guardado_en": ahora.replace(microsecond=0).isoformat(),
        "momento": "historica" if historica else "antes_del_cierre",
        "signos": list(signos), "columnas": columnas, "coste_eur": round(columnas * PRECIO_APUESTA, 2),
        "triples": sum(1 for s in signos if len(s) == 3), "dobles": sum(1 for s in signos if len(s) == 2),
        "p14": round(p14, 6) if p14 is not None else None, "p13_mas": round(p13, 6) if p13 is not None else None,
        "fuente_probabilidad": fuente_probabilidad, "pleno15": pleno,
        # Las cuotas con las que se valoro al guardarla, tal cual (23/12/2026): la hora y las
        # cuotas originales no se pierden aunque despues se revalore con otra captura.
        "cuotas": [{s: round(q[s], 4) for s in S} for q in probs] if con_probs else None,
        "motivo": (motivo or "").strip() or None, "evidencia": (evidencia or "").strip() or None,
        "referencia_cuotas": ref,
    }


def anadir(datos, alt, temporada, jornada, corte, partidos):
    """Devuelve el fichero con la alternativa dentro. Repetir autor y signos actualiza la que
    habia (conserva su primera hora). Marcar una recomendada desmarca las otras del autor: las
    desmarcadas guardan cuando dejaron de serlo, para que no se le apunten despues."""
    datos = datos or {"version": "1.0", "temporada": str(temporada), "jornada": jornada,
                      "corte_utc": corte.isoformat() if corte else None,
                      "aviso": "Propuestas guardadas antes del cierre. Solo la recomendada de cada autor cuenta en su historico.",
                      "criterio": CRITERIO, "partidos": partidos, "alternativas": []}
    lista = datos["alternativas"]
    previa = next((a for a in lista if a["id"] == alt["id"]), None)
    if previa:
        if previa["momento"] == "antes_del_cierre" and alt["momento"] == "historica":
            raise ValueError("esa propuesta ya estaba guardada antes del cierre; despues no se toca")
        alt = {**alt, "guardado_en": previa["guardado_en"], "actualizado_en": alt["guardado_en"]}
        lista[lista.index(previa)] = alt
    else:
        lista.append(alt)
    if alt["recomendada"]:
        alt.setdefault("recomendada_en", alt.get("actualizado_en") or alt["guardado_en"])
        for a in lista:
            if a is not alt and a["autor"] == alt["autor"] and a.get("recomendada"):
                a["recomendada"] = False
                a["dejo_de_ser_recomendada_en"] = alt.get("actualizado_en") or alt["guardado_en"]
    return datos


def columnas_por_aciertos(signos, oficiales):
    """{aciertos: numero de columnas del boleto con esos aciertos}."""
    gen = [1]
    for s, o in zip(signos, oficiales):
        bien = 1 if o in s else 0
        mal = len(s) - bien
        nuevo = [0] * (len(gen) + 1)
        for k, v in enumerate(gen):
            nuevo[k] += v * mal
            nuevo[k + 1] += v * bien
        gen = nuevo
    return {k: v for k, v in enumerate(gen) if v}


def premio(columnas, categorias):
    """Premio de la Quiniela sin el pleno (no se sabe con que columna iria): categorias 14 a 10."""
    if not categorias:
        return None
    total = 0.0
    for k in (14, 13, 12, 11, 10):
        fila = categorias.get(str(k)) or {}
        if columnas.get(k) and fila.get("premio_eur") is None:
            return None
        total += columnas.get(k, 0) * float(fila.get("premio_eur") or 0)
    return round(total, 2)


def evaluar(datos, oficiales, categorias=None, sellado=None, probs_comunes=None, fuente_comun=None):
    """Cada alternativa frente al resultado. sellado: los 14 signos del resguardo, si lo hay.
    probs_comunes: 14 ternas de UNA misma captura (la ultima anterior al cierre) para volver a
    valorar todas con la misma vara: propuestas guardadas a horas distintas se midieron con
    cuotas distintas y sus probabilidades de 14 no se pueden comparar entre si."""
    comunes = bool(probs_comunes) and all(probs_comunes)
    filas = []
    for a in datos.get("alternativas") or []:
        col = columnas_por_aciertos(a["signos"], oficiales)
        aciertos = max(col)
        cobra = premio(col, categorias)
        ref = (a.get("referencia_cuotas") or {}).get("signos")
        de_ref = max(columnas_por_aciertos(ref, oficiales)) if ref else None
        filas.append({
            "id": a["id"], "autor": a["autor"], "estrategia": a.get("estrategia"), "recomendada": bool(a.get("recomendada")),
            "momento": a["momento"], "mide": a["momento"] == "antes_del_cierre" and bool(a.get("recomendada")),
            "guardado_en": a["guardado_en"], "signos": a["signos"], "coste_eur": a["coste_eur"], "p14": a.get("p14"),
            "p14_misma_captura": round(ib.p13_p14(a["signos"], probs_comunes)[1], 6) if comunes else None,
            "p13_mas_misma_captura": round(ib.p13_p14(a["signos"], probs_comunes)[0], 6) if comunes else None,
            "aciertos": aciertos, "columnas_de_14": col.get(14, 0), "columnas_de_13": col.get(13, 0), "columnas_de_12": col.get(12, 0),
            # None = todavia no hay escrutinio (desconocido); 0.0 = escrutinio leido y no cobra.
            "premio_eur": cobra, "premio_estado": "confirmado" if cobra is not None else "desconocido",
            "neto_eur": round(cobra - a["coste_eur"], 2) if cobra is not None else None,
            "aciertos_solo_cuotas": de_ref, "saldo_frente_a_cuotas": aciertos - de_ref if de_ref is not None else None,
            "es_el_sellado": bool(sellado) and list(sellado) == a["signos"],
        })
    filas.sort(key=lambda f: (-f["aciertos"], f["coste_eur"], f["guardado_en"]))
    return {"temporada": datos.get("temporada"), "jornada": datos.get("jornada"), "oficiales": list(oficiales),
            "premios_sin_pleno": bool(categorias),
            "misma_captura": fuente_comun if comunes else None,
            "nota_p14": ("'p14' es la del momento de guardar cada propuesta (cuotas de esa hora); 'p14_misma_captura' las valora todas "
                         "con la ultima captura anterior al cierre y es la unica comparable entre propuestas."),
            "alternativas": filas}


def resumen(evaluaciones):
    """Historico por autor: solo su recomendada de cada jornada, guardada antes del cierre."""
    autores = {}
    for e in evaluaciones:
        for f in e["alternativas"]:
            if not f["mide"]:
                continue
            a = autores.setdefault(f["autor"], {"jornadas": 0, "aciertos": 0, "con_referencia": 0, "aciertos_con_referencia": 0,
                                                "aciertos_solo_cuotas": 0, "saldo_frente_a_cuotas": 0, "ganan": 0, "pierden": 0, "igual": 0,
                                                "catorces": 0, "treces_o_mas": 0, "catorces_solo_cuotas": 0, "treces_o_mas_solo_cuotas": 0,
                                                "coste_eur": 0.0, "jornadas_con_premio_confirmado": 0, "jornadas_con_premio_desconocido": 0,
                                                "coste_con_premio_confirmado_eur": 0.0, "premio_confirmado_eur": 0.0})
            a["jornadas"] += 1
            a["aciertos"] += f["aciertos"]
            a["catorces"] += int(f["aciertos"] == 14)
            a["treces_o_mas"] += int(f["aciertos"] >= 13)
            a["coste_eur"] = round(a["coste_eur"] + f["coste_eur"], 2)
            if f["premio_eur"] is None:
                a["jornadas_con_premio_desconocido"] += 1
            else:
                a["jornadas_con_premio_confirmado"] += 1
                a["coste_con_premio_confirmado_eur"] = round(a["coste_con_premio_confirmado_eur"] + f["coste_eur"], 2)
                a["premio_confirmado_eur"] = round(a["premio_confirmado_eur"] + f["premio_eur"], 2)
            if f["saldo_frente_a_cuotas"] is not None:
                a["con_referencia"] += 1
                a["aciertos_con_referencia"] += f["aciertos"]
                a["aciertos_solo_cuotas"] += f["aciertos_solo_cuotas"]
                a["catorces_solo_cuotas"] += int(f["aciertos_solo_cuotas"] == 14)
                a["treces_o_mas_solo_cuotas"] += int(f["aciertos_solo_cuotas"] >= 13)
                a["saldo_frente_a_cuotas"] += f["saldo_frente_a_cuotas"]
                a["ganan" if f["saldo_frente_a_cuotas"] > 0 else "pierden" if f["saldo_frente_a_cuotas"] < 0 else "igual"] += 1
    for a in autores.values():
        n, ref = a["jornadas"], a["con_referencia"]
        # Tres medidas separadas; solo los aciertos deciden.
        a["aciertos_medios"] = round(a["aciertos"] / n, 2) if n else None
        a["diferencia_media_de_aciertos_frente_a_cuotas"] = round(a["saldo_frente_a_cuotas"] / ref, 3) if ref else None
        a["frecuencia_de_13_o_mas"] = round(a["treces_o_mas"] / n, 3) if n else None
        a["frecuencia_de_13_o_mas_solo_cuotas"] = round(a["treces_o_mas_solo_cuotas"] / ref, 3) if ref else None
        a["frecuencia_de_14"] = round(a["catorces"] / n, 3) if n else None
        a["frecuencia_de_14_solo_cuotas"] = round(a["catorces_solo_cuotas"] / ref, 3) if ref else None
        # El neto solo existe sobre las jornadas con escrutinio leido.
        a["neto_confirmado_eur"] = (round(a["premio_confirmado_eur"] - a["coste_con_premio_confirmado_eur"], 2)
                                    if a["jornadas_con_premio_confirmado"] else None)
        a.update(ib.veredicto(a["ganan"], a["pierden"], a["saldo_frente_a_cuotas"], len(autores), "aporta", "no_aporta"))
    return {"criterio": CRITERIO, "por_autor": autores,
            "jornadas_con_alternativas": len(evaluaciones),
            "historicas_que_no_miden": sum(1 for e in evaluaciones for f in e["alternativas"] if f["momento"] == "historica")}
