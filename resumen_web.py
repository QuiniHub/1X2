"""Resumen que lee la web (pestanas Resultados y Aprendizaje). SOLO LEE Y CUENTA.

Auditoria funcional de Codex (23/12/2026). Tres cosas que la web ensenaba mal o no ensenaba:

1. BALANCE. El historial mezclaba temporadas, no decia cuanto se habia invertido y pintaba como
   0,00 EUR tanto un premio de cero como uno que no se conoce. Aqui cada jornada jugada lleva su
   coste, lo cobrado y DE DONDE sale el premio: 'confirmado' (lo declaro Marc), 'calculado' (la
   tabla oficial de premios aplicada a las columnas del boleto: sin confirmar),
   'sin_premio_por_aciertos' (menos de 10 aciertos y Elige 8 fallado: cero seguro) o 'desconocido'.
   Lo recuperado solo se compara con lo invertido en las jornadas que tienen las DOS cifras.
   Una jornada que no se jugo (la J22 de la 26/27, paron de selecciones) se dice y no cuenta.

2. MOTOR FRENTE AL MERCADO EN LOS MISMOS PARTIDOS. La web comparaba el RPS del motor (una ventana
   movil de 250 revisiones) con un "mercado de referencia" generico de 0,207 escrito a mano, y
   parecia que el motor ganaba. Aqui todas las probabilidades son del mismo partido y se miden con
   el mismo resultado (jornadas cerradas de la temporada, sin las fotos que llevan el mercado de
   otra jornada; mismo filtro que estudio_recalibracion.cargar). Son TRES referencias distintas y
   no se pueden llamar igual (revision de Codex del 23/12/2026: la primera version llamaba
   "cuotas reales" al consenso):
   - motor: la probabilidad publicada en la foto pre-cierre. Ya lleva mezclado el consenso.
   - consenso: 'mercado_losilla' de la misma foto, que es la MEDIA de las cuatro columnas de
     Losilla (cuotas reales, apostantes LAE, quinielista y tecnicos).
   - cuotas reales: solo la columna 'real', de la ultima captura fechada anterior al corte
     (capturas_mercado). Solo existen desde la J28 de la 26/27.
   - mixta: consenso donde no hay cuotas reales archivadas y cuotas reales donde las hay.
   De cada jornada con cuotas reales se guarda la hora de la prediccion, la del corte y la de la
   captura usada, para que se vea si las dos miraban la misma informacion.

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
VERSION = "2026-12-23.2"
S = ("1", "X", "2")

# Jornadas cerradas que no se jugaron y su motivo (el de la J22 esta anotado en jornada_objetivo_quiniela.py).
NO_JUGADAS = {
    ("2026_2027", 22): "No se jugó: parón de selecciones, por decisión de Marc.",
}
ORIGENES = {
    "confirmado": "Premio declarado por Marc",
    "calculado": "Calculado con la tabla oficial de premios y las columnas del boleto; sin confirmar",
    "sin_premio_por_aciertos": "Menos de 10 aciertos y Elige 8 no acertado: sin premio",
    "pendiente_de_confirmar": "Pendiente de confirmar: lo anotado no es del boleto registrado como jugado",
    "desconocido": "Premio sin anotar",
}
# Que tan firme es cada origen. Solo 'confirmado' y el cero seguro por aciertos son dinero verificado.
FIRMEZA = {"confirmado": "confirmado", "sin_premio_por_aciertos": "confirmado", "calculado": "calculado",
           "pendiente_de_confirmar": "pendiente", "desconocido": "pendiente"}
# Con menos partidos que estos no se dice quien va por delante (orientativo: es el mismo listón de
# 150 partidos que usa el marcador de las X sin dueño; no es una prueba estadistica).
MINIMO_PARA_DECIR_QUIEN_VA_DELANTE = 150


def _leer(ruta, defecto=None):
    try:
        return json.loads((ROOT / ruta).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return defecto


def _num(v):
    return float(v) if isinstance(v, (int, float)) and not isinstance(v, bool) else None


# ---------------------------------------------------------------------------- balance
def aciertos_del_boleto_jugado(jugada, dir_jornadas=None):
    """(aciertos, elige8_acertado) del boleto registrado como jugado, contados contra los signos
    oficiales de data/jornadas. None si el fichero de esa jornada no es de la temporada de la jugada
    (los numeros se repiten cada temporada), si no esta cerrada o si faltan signos."""
    import cronologia_jornadas as cj
    try:
        n = int(jugada.get("jornada"))
    except (TypeError, ValueError):
        return None
    datos = _leer(f"data/jornadas/jornada_{n}.json") if dir_jornadas is None else _leer_de(Path(dir_jornadas) / f"jornada_{n}.json")
    signos = [str(s).upper() for s in (jugada.get("signos") or [])][:14]
    if not datos or len(signos) < 14:
        return None
    fecha = cj.fecha_real_jornada(datos)
    if not fecha or cj.temporada_de_fecha(fecha, n) != str(jugada.get("temporada")):
        return None
    oficial = {}
    for p in datos.get("partidos") or []:
        try:
            oficial[int(p.get("num"))] = p.get("signo_oficial")
        except (TypeError, ValueError):
            continue
    if any(oficial.get(i) not in S for i in range(1, 15)):
        return None
    ocho = [int(x) for x in (jugada.get("elige8") or []) if str(x).isdigit()]
    return (sum(1 for i in range(1, 15) if oficial[i] in signos[i - 1]),
            len(ocho) == 8 and all(1 <= i <= 14 and oficial[i] in signos[i - 1] for i in ocho))


def _leer_de(ruta):
    try:
        return json.loads(Path(ruta).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None


def premio_de(jugada, fila, fila_ajena=None, recuento=None):
    """(premio, origen, nota) de una jornada jugada. premio es None si no se conoce: nunca un cero inventado.

    fila: la del historial de premios SI es del boleto jugado. fila_ajena: la del historial cuando es de
    otro boleto (el del motor); no da el premio del jugado, pero si trae un importe confirmado a mano hay
    una contradiccion que solo Marc puede resolver. recuento: (aciertos, elige8_acertado) del boleto jugado."""
    v = _num((jugada or {}).get("premio_eur"))
    if v is not None:
        return v, "confirmado", None
    if not fila and (fila_ajena or recuento):
        ajeno = _num((fila_ajena or {}).get("premio_eur")) if str((fila_ajena or {}).get("fuente_premio") or "") == "confirmado_usuario" else None
        if ajeno:
            importe = f"{ajeno:.2f}".replace(".", ",")
            return None, "pendiente_de_confirmar", (
                f"El historial de premios anota {importe} € como confirmados, pero sobre otro boleto "
                f"({(fila_ajena or {}).get('aciertos')} aciertos; origen: {(fila_ajena or {}).get('origen_prediccion')}). "
                + (f"El boleto registrado como jugado tiene {recuento[0]} aciertos. " if recuento else "")
                + "Falta que Marc confirme qué se cobró.")
        if recuento and recuento[0] <= 9 and not recuento[1]:
            return 0.0, "sin_premio_por_aciertos", None
        return None, "desconocido", None
    fila = fila or {}
    fuente, v = str(fila.get("fuente_premio") or ""), _num(fila.get("premio_eur"))
    if fuente == "confirmado_usuario" and v is not None:
        return v, "confirmado", None
    if fuente in ("multicolumna_loteriaanta", "escrutinio_versionado") and v is not None:
        return v, "calculado", None
    aciertos = fila.get("aciertos")
    if isinstance(aciertos, int) and aciertos <= 9 and fila.get("elige8_acertado") is not True and fila.get("aciertos_confirmados") is True:
        return 0.0, "sin_premio_por_aciertos", None
    return None, "desconocido", None


def _es_del_boleto_jugado(fila):
    return str((fila or {}).get("fuente_aciertos") or "") == "quinielas_jugadas" or \
        str((fila or {}).get("origen_prediccion") or "") == "data/quinielas_jugadas.json"


def balance_por_temporada(jugadas, historial, no_jugadas=None, recontar=None):
    """Una entrada por temporada con sus jornadas jugadas y las cuentas. Las filas del historial de
    premios que NO son de un boleto jugado (el boleto del motor) no dan ni aciertos ni premio: en esas
    jornadas los aciertos se recuentan con el boleto jugado ('recontar(jugada)')."""
    no_jugadas = NO_JUGADAS if no_jugadas is None else no_jugadas
    recontar = aciertos_del_boleto_jugado if recontar is None else recontar
    todas = {(str(h.get("temporada")), int(h.get("jornada"))): h for h in historial
             if h.get("temporada") and h.get("jornada") is not None}
    por_clave = {k: h for k, h in todas.items() if _es_del_boleto_jugado(h)}
    temporadas = {}
    for j in jugadas:
        t, n = str(j.get("temporada") or ""), j.get("jornada")
        if not t or not isinstance(n, int):
            continue
        h = por_clave.get((t, n))
        ajena = None if h else todas.get((t, n))
        recuento = None if h else recontar(j)
        premio, origen, nota = premio_de(j, h, ajena, recuento)
        e8 = _num(j.get("elige8_premio_eur"))
        cobrado = None if premio is None else round(premio + (e8 or 0.0), 2)
        coste = _num(j.get("importe_total"))
        fila = {
            "jornada": n, "jugada": True,
            "aciertos": h.get("aciertos") if h else (recuento[0] if recuento else j.get("aciertos_mejor_columna")),
            "coste_eur": coste, "premio_eur": premio, "elige8_premio_eur": e8, "cobrado_eur": cobrado,
            "premio_origen": origen, "firmeza": FIRMEZA[origen],
            "neto_eur": None if coste is None or cobrado is None else round(cobrado - coste, 2),
        }
        if nota:
            fila["nota"] = nota
        temporadas.setdefault(t, []).append(fila)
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
        confirmado = round(sum(f["cobrado_eur"] for f in medibles if f["firmeza"] == "confirmado"), 2)
        calculado = round(sum(f["cobrado_eur"] for f in medibles if f["firmeza"] == "calculado"), 2)
        sin_confirmar = [f["jornada"] for f in medibles if f["firmeza"] == "calculado" and f["cobrado_eur"] > 0]
        pendientes = [f["jornada"] for f in filas if f["firmeza"] == "pendiente"]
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
                # Dinero verificado frente a dinero calculado: mientras haya algo sin verificar, el neto es una ESTIMACION.
                "confirmado_eur": confirmado if medibles else None,
                "calculado_sin_confirmar_eur": calculado if medibles else None,
                "jornadas_con_premio_sin_confirmar": sin_confirmar,
                "estimado": bool(medibles) and (calculado > 0 or bool(pendientes)),
            },
            "pendientes_de_confirmar": pendientes,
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


def filas_de_mercado():
    """Una fila por partido medible de la temporada, con el mismo filtro que estudio_recalibracion.cargar()
    (jornadas cerradas de la 26/27 y fotos que no llevan el mercado de otra jornada), mas el numero del
    partido y las cuotas reales de la ultima captura fechada anterior al corte, cuando existen.
    Devuelve (filas, sincronizacion): A motor, B consenso, R cuotas reales o None."""
    import capturas_mercado as cm
    import cronologia_jornadas as cj
    import estudio_recalibracion as er
    import marcador_meta_14 as mm
    historico = (_leer("data/memoria_ia/fuente_losilla.json", {}) or {}).get("historico_probabilidades") or {}
    filas, sincronizacion = [], []
    for f in sorted((ROOT / "data/backtesting/pre_cierre").glob("jornada_*.json")):
        snap = _leer_de(f) or {}
        creado = str(snap.get("creado_en") or "")
        if creado < "2026-08-01":
            continue
        n = int(f.stem.split("_")[1])
        jor = _leer(f"data/jornadas/jornada_{n}.json") or {}
        fechas = [str(p.get("fecha") or "") for p in jor.get("partidos") or [] if p.get("fecha")]
        if jor.get("estado") != "cerrada" or not fechas or min(fechas) < er.INICIO_TEMPORADA:
            continue
        partidos = (snap.get("prediccion") or {}).get("partidos") or []
        if er.mercado_de_otra_jornada(n, partidos, historico):
            continue
        nombres = {p["num"]: (p.get("local"), p.get("visitante")) for p in partidos}
        # La captura vale si en esa casilla esta el mismo partido (al menos un equipo en comun).
        validar = lambda num, local, visitante: num in nombres and (
            cj.mismo_equipo(local, nombres[num][0]) or cj.mismo_equipo(visitante, nombres[num][1]))
        corte = mm.corte_de(snap, jor)
        temporada = str(snap.get("temporada") or (cm.temporada_de(corte) if corte else ""))
        ternas = cm.ternas_al_corte(temporada, n, corte, "real", validar=validar) if corte and temporada else {}
        oficial = {p["num"]: p.get("signo_oficial") for p in jor["partidos"]}
        usadas = []
        for p in partidos:
            m = p.get("mercado_losilla") or {}
            if p["num"] > 14 or oficial.get(p["num"]) not in S or sum(float(m.get(s) or 0) for s in S) <= 0:
                continue
            real = ternas.get(p["num"])
            if real:
                usadas.append(real["capturado_en"])
            filas.append({"j": n, "num": p["num"], "t": creado, "A": er.norm(p["probabilidades"]), "B": er.norm(m),
                          "R": er.norm(real["terna"]) if real else None, "y": oficial[p["num"]]})
        if usadas:
            generada = (snap.get("prediccion") or {}).get("generado_en")
            hora = lambda x: datetime.fromisoformat(str(x).replace("Z", "+00:00")) if x else None
            g, c = hora(generada), hora(max(usadas))
            sincronizacion.append({
                "jornada": n, "prediccion_generada_en": generada, "corte": corte.isoformat(timespec="seconds"),
                "captura_mas_antigua": min(usadas), "captura_mas_reciente": max(usadas), "partidos_con_cuotas_reales": len(usadas),
                # positivo: la captura es anterior a la prediccion (el motor no tenia menos informacion que ella)
                "minutos_de_la_captura_a_la_prediccion": round((g - c).total_seconds() / 60, 1) if g and c else None,
                "captura_posterior_a_la_prediccion": bool(g and c and c > g),
            })
    return sorted(filas, key=lambda r: (r["t"], r["j"])), sorted(sincronizacion, key=lambda x: x["jornada"])


def _cuenta(grupo, clave):
    return {"aciertos": sum(1 for r in grupo if _mejor(r[clave]) == r["y"]),
            "rps": round(sum(rps(r[clave], r["y"]) for r in grupo) / len(grupo), 4)}


def comparar_series(filas, series):
    """filas: una por partido; series: {nombre: clave de la fila}. Todas las series se miden en LOS MISMOS
    partidos (los de 'filas'), por jornada en el orden en que llegan y en tres tramos."""
    if not filas:
        return {"partidos": 0, "jornadas": 0, "series": {}, "por_jornada": [], "tramos": []}
    orden, por = [], {}
    for r in filas:
        if r["j"] not in por:
            por[r["j"]] = []
            orden.append(r["j"])
        por[r["j"]].append(r)
    todas = lambda grupo: {nombre: _cuenta(grupo, clave) for nombre, clave in series.items()}
    tramos, paso = [], max(1, -(-len(orden) // 3))
    for i in range(0, len(orden), paso):
        grupo = [r for j in orden[i:i + paso] for r in por[j]]
        tramos.append({"desde": orden[i], "hasta": orden[min(i + paso, len(orden)) - 1], "jornadas": len(orden[i:i + paso]),
                       "partidos": len(grupo), "series": todas(grupo)})
    return {"partidos": len(filas), "jornadas": len(orden), "jornadas_incluidas": orden, "series": todas(filas),
            "tramos": tramos, "por_jornada": [{"jornada": j, "partidos": len(por[j]), "series": todas(por[j])} for j in orden]}


def motor_frente_al_mercado(filas, sincronizacion=None):
    """Dos comparaciones, cada una sobre sus mismos partidos: todos (motor, consenso y serie mixta) y solo
    los que tienen cuotas reales archivadas (motor, consenso y cuotas reales)."""
    con_real = [r for r in filas if r.get("R")]
    todas = comparar_series([dict(r, M=r.get("R") or r["B"]) for r in filas], {"motor": "A", "consenso": "B", "mixta": "M"})
    if filas:
        pj = todas["por_jornada"]
        dif = lambda f: f["series"]["motor"]["aciertos"] - f["series"]["consenso"]["aciertos"]
        todas.update({
            "jornadas_gana_el_motor": sum(1 for f in pj if dif(f) > 0), "jornadas_gana_el_consenso": sum(1 for f in pj if dif(f) < 0),
            "jornadas_empatan": sum(1 for f in pj if dif(f) == 0),
            "mixta_con_cuotas_reales_desde": min((r["j"] for r in con_real), default=None),
            "partidos_de_la_mixta_con_cuotas_reales": len(con_real),
            "x_previstas_por_el_consenso": round(sum(r["B"]["X"] for r in filas), 1),
            "x_salieron": sum(1 for r in filas if r["y"] == "X"),
        })
    reales = comparar_series(con_real, {"motor": "A", "consenso": "B", "cuotas_reales": "R"})
    reales.pop("tramos", None)
    reales.update({
        "sincronizacion": sincronizacion or [],
        "muestra_pequena": len(con_real) < MINIMO_PARA_DECIR_QUIEN_VA_DELANTE,
        "minimo_para_decir_quien_va_delante": MINIMO_PARA_DECIR_QUIEN_VA_DELANTE,
    })
    return {"todas": todas, "con_cuotas_reales": reales}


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
        "motor_frente_al_mercado": {
            "que_se_compara": "Tres referencias del mismo partido, medidas con el mismo resultado oficial.",
            "referencias": {
                "motor": "Probabilidad publicada en la foto pre-cierre. Ya lleva mezclado el consenso.",
                "consenso": "Media de las cuatro columnas de Losilla (cuotas reales, apostantes LAE, quinielista y técnicos), de la misma foto.",
                "cuotas_reales": "Solo la columna de cuotas reales de Losilla, de la última captura fechada anterior al corte. Archivadas desde la J28.",
                "mixta": "Consenso donde no hay cuotas reales archivadas y cuotas reales donde las hay.",
            },
            "avisos": ["El motor ya lleva mezclado el consenso, y el consenso incluye las cuotas reales: no son fuentes independientes.",
                       "Se excluyen las fotos que llevan el mercado de otra jornada (J9, J15 y J21) y las jornadas sin foto.",
                       "Menor RPS es mejor. Sin intervalo de confianza: es un recuento, no un veredicto."],
            "fuente": "data/backtesting/pre_cierre, data/jornadas y data/memoria_ia/capturas_mercado",
            **motor_frente_al_mercado(*filas_de_mercado()),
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
    m, r = datos["motor_frente_al_mercado"]["todas"], datos["motor_frente_al_mercado"]["con_cuotas_reales"]
    print(f"Resumen web: balance {datos['temporada_actual']} sobre {b.get('jornadas')} jornadas con coste y premio "
          f"({b.get('invertido_eur')} EUR invertidos, {b.get('recuperado_eur')} recuperados, de ellos {b.get('confirmado_eur')} confirmados); "
          f"{m.get('partidos')} partidos: " + ", ".join(f"{k} {v['aciertos']} ({v['rps']})" for k, v in (m.get("series") or {}).items())
          + f"; con cuotas reales {r.get('partidos')} partidos: " + ", ".join(f"{k} {v['aciertos']} ({v['rps']})" for k, v in (r.get("series") or {}).items()) + ".")


if __name__ == "__main__":
    main()
