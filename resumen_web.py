"""Resumen que lee la web (pestanas Resultados y Aprendizaje). SOLO LEE Y CUENTA.

Auditoria funcional de Codex (23/12/2026). Tres cosas que la web ensenaba mal o no ensenaba:

1. BALANCE. El historial mezclaba temporadas, no decia cuanto se habia invertido y pintaba como
   0,00 EUR tanto un premio de cero como uno que no se conoce. Aqui cada jornada jugada lleva su
   coste, lo cobrado y DE DONDE sale el premio: 'confirmado' (lo declaro Marc), 'calculado' (la
   tabla oficial de premios aplicada a las columnas del boleto: sin confirmar),
   'sin_premio_por_aciertos' (menos de 10 aciertos y Elige 8 fallado: cero seguro) o 'desconocido'.
   Lo recuperado solo se compara con lo invertido en las jornadas que tienen las DOS cifras.
   Una jornada que no se jugo (la J22 de la 26/27, paron de selecciones) se dice y no cuenta.

2. MOTOR FRENTE A CUOTAS EN LOS MISMOS PARTIDOS. La web comparaba el RPS del motor (una ventana
   movil de 250 revisiones) con un "mercado de referencia" generico de 0,207 escrito a mano, y
   parecia que el motor ganaba. Aqui las dos probabilidades salen de la MISMA foto pre-cierre de
   cada partido y se miden con el mismo resultado (estudio_recalibracion.cargar: jornadas cerradas
   de la temporada, sin las fotos que llevan el mercado de otra jornada). Ojo: la probabilidad
   publicada del motor ya lleva mezcladas las cuotas, asi que no son dos fuentes independientes.

3. EMPATES Y COBERTURAS del boleto sellado, partido a partido, y un indice de lo aprendido que
   copia las cifras de los marcadores y estudios que ya existen (cada una con su fichero).

No calcula probabilidades nuevas, no toca el motor ni ningun boleto registrado, y no es un estudio:
no hay hipotesis ni veredicto, solo recuentos de lo ya archivado.

Uso: python resumen_web.py   ->  data/memoria_ia/resumen_web.json
"""
import json
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent
SALIDA = ROOT / "data/memoria_ia/resumen_web.json"
VERSION = "2026-12-23.1"
S = ("1", "X", "2")

# Jornadas cerradas que no se jugaron y su motivo (el de la J22 esta anotado en jornada_objetivo_quiniela.py).
NO_JUGADAS = {
    ("2026_2027", 22): "No se jugó: parón de selecciones, por decisión de Marc.",
}
ORIGENES = {
    "confirmado": "Premio declarado por Marc",
    "calculado": "Calculado con la tabla oficial de premios y las columnas del boleto; sin confirmar",
    "sin_premio_por_aciertos": "Menos de 10 aciertos y Elige 8 no acertado: sin premio",
    "desconocido": "Premio sin anotar",
}


def _leer(ruta, defecto=None):
    try:
        return json.loads((ROOT / ruta).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return defecto


def _num(v):
    return float(v) if isinstance(v, (int, float)) and not isinstance(v, bool) else None


# ---------------------------------------------------------------------------- balance
def premio_de(jugada, fila):
    """(premio, origen) de una jornada jugada. premio es None si no se conoce: nunca un cero inventado."""
    v = _num((jugada or {}).get("premio_eur"))
    if v is not None:
        return v, "confirmado"
    fila = fila or {}
    fuente, v = str(fila.get("fuente_premio") or ""), _num(fila.get("premio_eur"))
    if fuente == "confirmado_usuario" and v is not None:
        return v, "confirmado"
    if fuente in ("multicolumna_loteriaanta", "escrutinio_versionado") and v is not None:
        return v, "calculado"
    aciertos = fila.get("aciertos")
    if isinstance(aciertos, int) and aciertos <= 9 and fila.get("elige8_acertado") is not True and fila.get("aciertos_confirmados") is True:
        return 0.0, "sin_premio_por_aciertos"
    return None, "desconocido"


def _es_del_boleto_jugado(fila):
    return str((fila or {}).get("fuente_aciertos") or "") == "quinielas_jugadas" or \
        str((fila or {}).get("origen_prediccion") or "") == "data/quinielas_jugadas.json"


def balance_por_temporada(jugadas, historial, no_jugadas=None):
    """Una entrada por temporada con sus jornadas jugadas y las cuentas. Las filas del historial de
    premios que NO son de un boleto jugado (el boleto del motor de una jornada no jugada) no entran."""
    no_jugadas = NO_JUGADAS if no_jugadas is None else no_jugadas
    por_clave = {(str(h.get("temporada")), int(h.get("jornada"))): h for h in historial
                 if h.get("temporada") and h.get("jornada") is not None and _es_del_boleto_jugado(h)}
    temporadas = {}
    for j in jugadas:
        t, n = str(j.get("temporada") or ""), j.get("jornada")
        if not t or not isinstance(n, int):
            continue
        h = por_clave.get((t, n))
        premio, origen = premio_de(j, h)
        e8 = _num(j.get("elige8_premio_eur"))
        cobrado = None if premio is None else round(premio + (e8 or 0.0), 2)
        coste = _num(j.get("importe_total"))
        temporadas.setdefault(t, []).append({
            "jornada": n, "jugada": True, "aciertos": (h or {}).get("aciertos", j.get("aciertos_mejor_columna")),
            "coste_eur": coste, "premio_eur": premio, "elige8_premio_eur": e8, "cobrado_eur": cobrado,
            "premio_origen": origen, "neto_eur": None if coste is None or cobrado is None else round(cobrado - coste, 2),
        })
    salida = {}
    for t, filas in temporadas.items():
        filas.sort(key=lambda f: f["jornada"])
        nums = {f["jornada"] for f in filas}
        huecos = [{"jornada": n, "jugada": False, "motivo": no_jugadas.get((t, n), "No hay boleto registrado de esta jornada.")}
                  for n in range(min(nums), max(nums) + 1) if n not in nums]
        medibles = [f for f in filas if f["coste_eur"] is not None and f["cobrado_eur"] is not None]
        invertido, recuperado = sum(f["coste_eur"] for f in medibles), sum(f["cobrado_eur"] for f in medibles)
        con_coste = [f for f in filas if f["coste_eur"] is not None]
        con_premio = [f for f in filas if f["cobrado_eur"] is not None]
        por_origen = {}
        for f in medibles:
            por_origen[f["premio_origen"]] = round(por_origen.get(f["premio_origen"], 0.0) + f["cobrado_eur"], 2)
        salida[t] = {
            "jornadas_jugadas": len(filas),
            "no_jugadas": huecos,
            "medible": {
                "jornadas": len(medibles),
                "invertido_eur": round(invertido, 2) if medibles else None,
                "recuperado_eur": round(recuperado, 2) if medibles else None,
                "neto_eur": round(recuperado - invertido, 2) if medibles else None,
                "recuperacion": round(recuperado / invertido, 4) if medibles and invertido > 0 else None,
                "recuperado_por_origen": por_origen,
                "con_premio": sum(1 for f in medibles if f["cobrado_eur"] > 0),
            },
            "coste_anotado": {"jornadas": len(con_coste), "total_eur": round(sum(f["coste_eur"] for f in con_coste), 2) if con_coste else None},
            "premio_conocido": {"jornadas": len(con_premio), "total_eur": round(sum(f["cobrado_eur"] for f in con_premio), 2) if con_premio else None},
            "sin_coste": [f["jornada"] for f in filas if f["coste_eur"] is None],
            "sin_premio": [f["jornada"] for f in filas if f["cobrado_eur"] is None],
            "mejor_resultado": max((f["aciertos"] for f in filas if isinstance(f["aciertos"], int)), default=None),
            "jornadas": sorted(filas + huecos, key=lambda f: f["jornada"]),
        }
    return dict(sorted(salida.items(), reverse=True))


# ---------------------------------------------------------------------------- motor frente a cuotas
def rps(p, y):
    """Ranked probability score de un partido: 0 es perfecto. Orden 1, X, 2."""
    a, b = p["1"], p["1"] + p["X"]
    oa, ob = (1.0 if y == "1" else 0.0), (1.0 if y in ("1", "X") else 0.0)
    return ((a - oa) ** 2 + (b - ob) ** 2) / 2.0


def _mejor(p):
    return max(S, key=lambda s: p[s])


def comparar_motor_y_cuotas(filas):
    """filas: [{j, A: probabilidades publicadas, B: cuotas de la misma foto, y: signo oficial}].
    Las dos se miden en los mismos partidos; por jornada, en el orden en que llegan."""
    if not filas:
        return {"partidos": 0, "jornadas": 0, "por_jornada": []}
    orden, por = [], {}
    for r in filas:
        if r["j"] not in por:
            por[r["j"]] = []
            orden.append(r["j"])
        por[r["j"]].append(r)

    def cuenta(grupo, clave):
        return {"aciertos": sum(1 for r in grupo if _mejor(r[clave]) == r["y"]),
                "rps": round(sum(rps(r[clave], r["y"]) for r in grupo) / len(grupo), 4)}
    motor, cuotas = cuenta(filas, "A"), cuenta(filas, "B")
    por_jornada = [{"jornada": j, "partidos": len(por[j]), "motor": cuenta(por[j], "A"), "cuotas": cuenta(por[j], "B")} for j in orden]
    tramos, paso = [], max(1, -(-len(orden) // 3))
    for i in range(0, len(orden), paso):
        grupo = [r for j in orden[i:i + paso] for r in por[j]]
        tramos.append({"desde": orden[i], "hasta": orden[min(i + paso, len(orden)) - 1], "jornadas": len(orden[i:i + paso]),
                       "partidos": len(grupo), "motor": cuenta(grupo, "A"), "cuotas": cuenta(grupo, "B")})
    return {
        "partidos": len(filas), "jornadas": len(orden), "jornadas_incluidas": orden,
        "motor": motor, "cuotas": cuotas,
        "jornadas_gana_el_motor": sum(1 for f in por_jornada if f["motor"]["aciertos"] > f["cuotas"]["aciertos"]),
        "jornadas_ganan_las_cuotas": sum(1 for f in por_jornada if f["motor"]["aciertos"] < f["cuotas"]["aciertos"]),
        "jornadas_empatan": sum(1 for f in por_jornada if f["motor"]["aciertos"] == f["cuotas"]["aciertos"]),
        "tramos": tramos, "por_jornada": por_jornada,
        "x_previstas_por_cuotas": round(sum(r["B"]["X"] for r in filas), 1),
        "x_salieron": sum(1 for r in filas if r["y"] == "X"),
    }


# ---------------------------------------------------------------------------- empates y coberturas del sellado
def empates_y_coberturas(historial, jugadas, temporada):
    """Recuento partido a partido de los boletos JUGADOS de una temporada (historial de premios)."""
    jugadas_t = {int(j["jornada"]) for j in jugadas if str(j.get("temporada")) == temporada and isinstance(j.get("jornada"), int)}
    r = {"jornadas": 0, "partidos": 0, "x_salieron": 0, "x_cubiertas": 0, "x_sin_cubrir": 0, "signos_con_x_jugados": 0,
         "x_jugadas_que_salieron": 0, "x_fijas": 0, "x_fijas_acertadas": 0, "fallos": 0, "fallos_que_fueron_x": 0,
         "por_tipo": {t: {"partidos": 0, "acertados": 0} for t in ("FIJO", "DOBLE", "TRIPLE")}}
    for h in historial:
        if str(h.get("temporada")) != temporada or h.get("jornada") not in jugadas_t or not _es_del_boleto_jugado(h):
            continue
        partidos = [p for p in h.get("detalle_partidos") or [] if p.get("signo_oficial") in S and p.get("signo_nuestro")]
        if not partidos:
            continue
        r["jornadas"] += 1
        for p in partidos:
            nuestro, oficial = str(p["signo_nuestro"]).upper(), p["signo_oficial"]
            acierto = oficial in nuestro
            r["partidos"] += 1
            tipo = {1: "FIJO", 2: "DOBLE", 3: "TRIPLE"}.get(len(nuestro))
            if tipo:
                r["por_tipo"][tipo]["partidos"] += 1
                r["por_tipo"][tipo]["acertados"] += acierto
            if "X" in nuestro:
                r["signos_con_x_jugados"] += 1
                r["x_jugadas_que_salieron"] += oficial == "X"
            if nuestro == "X":
                r["x_fijas"] += 1
                r["x_fijas_acertadas"] += acierto
            if oficial == "X":
                r["x_salieron"] += 1
                r["x_cubiertas" if acierto else "x_sin_cubrir"] += 1
            if not acierto:
                r["fallos"] += 1
                r["fallos_que_fueron_x"] += oficial == "X"
    return r


# ---------------------------------------------------------------------------- indice de lo aprendido
def lo_aprendido():
    """Copia las cifras de los marcadores y estudios que ya existen; cada bloque dice su fichero."""
    m14 = ((_leer("data/memoria_ia/marcador_meta_14.json", {}) or {}).get("resumen") or {})
    md = _leer("data/memoria_ia/marcador_decisiones.json", {}) or {}
    mdr = md.get("resumen") or {}
    sn = ((_leer("data/memoria_ia/marcador_sorpresa_nombrada.json", {}) or {}).get("resumen") or {})
    ac = _leer("data/memoria_ia/aprendizaje_contexto.json", {}) or {}
    reglas = (_leer("data/memoria_ia/reglas_boleto.json", {}) or {}).get("reglas") or []
    seg = _leer("data/memoria_ia/estudios/seguimiento_prospectivo.json", {}) or {}
    estudios = []
    for nombre, titulo in (("empates", "Empates: cuatro hipótesis nuevas (23/12/2026)"), ("comportamientos", "Comportamientos de los equipos: ocho hipótesis (23/12/2026)")):
        e = _leer(f"data/memoria_ia/estudios/{nombre}_resultados.json")
        if e:
            estudios.append({"titulo": titulo, "pruebas": len(e.get("pruebas") or []), "cumplen_el_criterio": len(e.get("cumplen_el_criterio") or []),
                             "fuente": f"data/memoria_ia/estudios/{nombre}_resultados.json"})
    dobles = ((m14.get("colocacion_dobles") or {}).get("todas") or {})
    nf = mdr.get("nombrados_fuera") or {}
    autores = ((md.get("alternativas") or {}).get("resumen") or {}).get("por_autor") or {}
    return {
        "dobles": {"fuente": "data/memoria_ia/marcador_meta_14.json", **{k: dobles.get(k) for k in (
            "jornadas", "aciertos_sellado", "aciertos_mercado_misma_estructura", "jornadas_gana_mercado", "jornadas_gana_sellado",
            "dobles", "dobles_sellado_salvaron", "dobles_mercado_salvaron")}},
        "sorpresas": {
            "nombradas_fuera_del_boleto": {"fuente": "data/memoria_ia/marcador_decisiones.json", "jornadas": mdr.get("jornadas"),
                                           **{k: nf.get(k) for k in ("signos", "salieron", "falsas_alarmas", "esperados_por_cuotas")}},
            "sorpresa_nombrada_por_la_web": {"fuente": "data/memoria_ia/marcador_sorpresa_nombrada.json",
                                             **{k: sn.get(k) for k in ("jornadas_evaluadas", "aciertos", "esperados", "cubiertas_por_boleto", "veredicto")}},
            "contexto_antes_del_cierre": {"fuente": "data/memoria_ia/aprendizaje_contexto.json", "jornadas_evaluadas": ac.get("jornadas_evaluadas"),
                                          "jornadas_sin_cerrar": ac.get("jornadas_con_contexto_sin_cerrar")},
        },
        "autores": {"fuente": "data/memoria_ia/marcador_decisiones.json", "por_autor": {
            a: {k: v.get(k) for k in ("jornadas", "ganan", "pierden", "igual", "saldo_frente_a_cuotas", "estado")} for a, v in autores.items()}},
        "reglas": {"fuente": "data/memoria_ia/reglas_boleto.json", "activas": sum(1 for x in reglas if x.get("activa")), "total": len(reglas)},
        "estudios": estudios,
        "en_observacion": {"fuente": "data/memoria_ia/estudios/seguimiento_prospectivo.json",
                           "hipotesis": len(seg.get("en_observacion") or []), "veda": bool(seg.get("veda"))},
    }


# ---------------------------------------------------------------------------- todo junto
def construir(ahora=None):
    import estudio_recalibracion as er
    jugadas = (_leer("data/quinielas_jugadas.json", {}) or {}).get("jugadas") or []
    historial = (_leer("data/premios/historial_premios.json", {}) or {}).get("jornadas") or []
    balance = balance_por_temporada(jugadas, historial)
    actual = next(iter(balance), None)
    return {
        "version": VERSION,
        "generado_en": (ahora or datetime.now(timezone.utc)).isoformat(timespec="seconds"),
        "que_es": "Recuentos de lo ya archivado para las pestañas Resultados y Aprendizaje. No es un estudio y no cambia ninguna probabilidad.",
        "temporada_actual": actual,
        "origenes_de_premio": ORIGENES,
        "balance": balance,
        "motor_frente_a_cuotas": {
            "que_se_compara": "La probabilidad publicada del motor y las cuotas de Losilla (columna real) de la MISMA foto pre-cierre, "
                              "partido a partido y con el mismo resultado oficial.",
            "avisos": ["La probabilidad publicada ya lleva mezcladas las cuotas: no son dos fuentes independientes.",
                       "Se excluyen las fotos que llevan el mercado de otra jornada (J9, J15 y J21) y las jornadas sin foto.",
                       "Menor RPS es mejor. Sin intervalo de confianza: es un recuento, no un veredicto."],
            "fuente": "data/backtesting/pre_cierre y data/jornadas (estudio_recalibracion.cargar)",
            **comparar_motor_y_cuotas(er.cargar()),
        },
        "empates_y_coberturas": {"temporada": actual, "fuente": "data/premios/historial_premios.json (boletos jugados)",
                                 **(empates_y_coberturas(historial, jugadas, actual) if actual else {})},
        "aprendido": lo_aprendido(),
    }


def main():
    datos = construir()
    SALIDA.parent.mkdir(parents=True, exist_ok=True)
    SALIDA.write_text(json.dumps(datos, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    b = (datos["balance"].get(datos["temporada_actual"]) or {}).get("medible") or {}
    m = datos["motor_frente_a_cuotas"]
    print(f"Resumen web: balance {datos['temporada_actual']} sobre {b.get('jornadas')} jornadas con coste y premio "
          f"({b.get('invertido_eur')} EUR invertidos, {b.get('recuperado_eur')} recuperados); "
          f"motor {(m.get('motor') or {}).get('aciertos')} y cuotas {(m.get('cuotas') or {}).get('aciertos')} aciertos en {m.get('partidos')} partidos.")


if __name__ == "__main__":
    main()
