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


def referencia_de_foto(snap):
    """(signos, origen, fuente). Prospectiva si la foto trae meta_14; si no, retroactiva."""
    pred = snap.get("prediccion") or {}
    meta = (pred.get("optimizador_boleto") or {}).get("meta_14") or {}
    if len(meta.get("signos") or []) == 14:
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
        if er.mercado_de_otra_jornada(n, (snap.get("prediccion") or {}).get("partidos") or [], historico):
            continue
        referencia, origen, fuente = referencia_de_foto(snap)
        if not referencia:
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
        filas.append(fila)
    filas.sort(key=lambda f: f["fecha"])
    con = [f for f in filas if "sellado" in f]
    resumen = {
        "jornadas": len(filas), "jornadas_con_boleto_sellado": len(con),
        "jornadas_prospectivas": sum(f["origen_referencia"] == "prospectiva" for f in filas),
        "referencia_14": sum(f["aciertos_referencia"] == 14 for f in filas),
        "referencia_13_o_mas": sum(f["aciertos_referencia"] >= 13 for f in filas),
        "referencia_media_aciertos": round(sum(f["aciertos_referencia"] for f in filas) / len(filas), 2) if filas else None,
        "sellado_14": sum(f["aciertos_sellado"] == 14 for f in con),
        "sellado_13_o_mas": sum(f["aciertos_sellado"] >= 13 for f in con),
        "cambios_que_ganaron_acierto": sum(len(f["cambios_que_ganaron"]) for f in con),
        "cambios_que_perdieron_acierto": sum(len(f["cambios_que_perdieron"]) for f in con),
        "fijos_referencia_caidos_media": round(sum(len(f["fijos_referencia_caidos"]) for f in filas) / len(filas), 2) if filas else None,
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
