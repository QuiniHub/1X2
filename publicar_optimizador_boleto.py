"""Publica el bloque "optimizador_boleto" en ultima_prediccion.json (26/11/2026).

Punto 3 del informe "Algoritmos contra nuestros fallos 1X2": reparto exacto de
un presupuesto en columnas entre fijos, dobles y triples (knapsack en
logaritmos + busqueda local de Clair-Letscher), con la P(14) y P(>=13) exactas
y el premio esperado del modelo de reparto. Backtest prerregistrado en
data/memoria_ia/backtest_optimizador_boleto.json: el objetivo P13plus cumple los
dos criterios (premio y >=13) frente a nuestros boletos reales de la 26/27; el
objetivo premio_esperado NO cumple C2 (0 treces en 22 jornadas) y se publica
solo como lectura "contra la masa".

Solo lectura del motor: el bloque es una ESTRUCTURA SUGERIDA; jugar dinero
real lo decide siempre Marc.
"""
import json
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

import optimizador_boleto as ob

ROOT = Path(__file__).resolve().parent
DATA = ROOT / "data"
PREDICCION = DATA / "predicciones" / "ultima_prediccion.json"
PREDICCIONES_DIR = DATA / "predicciones"
BACKTEST = DATA / "memoria_ia" / "backtest_optimizador_boleto.json"

PRESUPUESTO_PRINCIPAL = 18          # la base semanal de Marc (13,50 EUR)
PRESUPUESTOS_ALTERNATIVOS = (9, 16, 24, 32, 48)
# P13plus se eligio DESPUES de ver las 6 variantes del backtest (paso C1 y
# C2). La variante PRERREGISTRADA era premio_esperado sin contra_masa y NO
# supero el backtest: el bloque lo dice con claridad (auditoria 26/11/2026).
OBJETIVO_PUBLICADO = "P13plus"
COLUMNAS_META_14 = 24               # 18 EUR al directo: la meta de Marc (09/12/2026)
VARIANTE_PRERREGISTRADA = "premio_esperado"

AVISO = ("Estructura sugerida por el optimizador (modo sombra: se mide contra lo jugado). "
         "P(14) y P(>=13) son exactas dadas las probabilidades; el premio esperado depende "
         "del modelo de reparto y orienta, no decide. Jugar dinero real lo decide siempre Marc.")


def cargar_json(ruta, defecto=None):
    try:
        return json.loads(Path(ruta).read_text(encoding="utf-8"))
    except Exception:
        return defecto


def guardar_json(ruta, datos):
    Path(ruta).write_text(json.dumps(datos, ensure_ascii=False, indent=2), encoding="utf-8")


def resumen_backtest():
    bt = cargar_json(BACKTEST, {}) or {}
    variantes = bt.get("variantes") or {}
    nuestro = bt.get("nuestro") or {}
    principal = variantes.get(OBJETIVO_PUBLICADO) or {}
    prerregistrada = variantes.get(VARIANTE_PRERREGISTRADA) or {}
    veredicto_bruto = principal.get("veredicto")
    veredicto_prerregistrada = prerregistrada.get("veredicto")
    if veredicto_prerregistrada is None and bt.get("variante_principal") == VARIANTE_PRERREGISTRADA:
        veredicto_prerregistrada = bt.get("veredicto_principal")
    n_variantes = len(variantes) or 6
    # Tres casos: supero / NO supero / no se midio (backtest con --rapido, que
    # no calcula premio_esperado): no se afirma un "no supero" sin medirlo.
    if veredicto_prerregistrada == "supera":
        frase_aviso, frase_veredicto = "supero el backtest", "supero el backtest"
    elif veredicto_prerregistrada:
        frase_aviso, frase_veredicto = "NO supero el backtest", "no supero el backtest"
    else:
        frase_aviso = frase_veredicto = "no se calculo en este backtest (ejecucion --rapido)"
    aviso_seleccion = (
        f"La variante prerregistrada ({VARIANTE_PRERREGISTRADA} sin contra_masa) "
        f"{frase_aviso}"
        + (f" ({prerregistrada.get('premio_total_simulado_eur_jornadas_comparables')} EUR, "
           f"{prerregistrada.get('jornadas_con_13_o_mas')} jornadas con 13 o mas)" if prerregistrada else "")
        + f". {OBJETIVO_PUBLICADO} se eligio a posteriori entre las {n_variantes} variantes medidas en las "
        f"mismas {bt.get('jornadas_evaluadas', '?')} jornadas: su resultado es exploratorio, no el veredicto "
        "prerregistrado."
    )
    return {
        "jornadas": bt.get("jornadas_evaluadas"),
        "nuestro_premio_eur": nuestro.get("premio_total_real_eur_jornadas_comparables"),
        "nuestro_trece_o_mas": nuestro.get("jornadas_con_13_o_mas"),
        "nuestro_media_aciertos": nuestro.get("media_aciertos_senales"),
        "variante_publicada": OBJETIVO_PUBLICADO,
        "variante_premio_eur": principal.get("premio_total_simulado_eur_jornadas_comparables"),
        "variante_trece_o_mas": principal.get("jornadas_con_13_o_mas"),
        "variante_media_aciertos": principal.get("media_aciertos_mejor_columna"),
        "variante_mas_que_nosotros": principal.get("jornadas_mas_aciertos_que_nosotros"),
        "variante_menos_que_nosotros": principal.get("jornadas_menos_aciertos_que_nosotros"),
        # La web pinta este campo tal cual tras "Veredicto:": debe llevar el
        # contexto de la seleccion, no un "supera" a secas.
        "veredicto_variante_publicada": (
            f"{veredicto_bruto} en el backtest, pero {OBJETIVO_PUBLICADO} es una variante elegida a posteriori; "
            f"la variante prerregistrada ({VARIANTE_PRERREGISTRADA}) "
            f"{frase_veredicto}"
        ) if veredicto_bruto else None,
        "veredicto_variante_publicada_bruto": veredicto_bruto,
        "variante_prerregistrada": VARIANTE_PRERREGISTRADA,
        "veredicto_variante_prerregistrada": veredicto_prerregistrada,
        "veredicto_premio_esperado": veredicto_prerregistrada,
        "variante_publicada_elegida_a_posteriori": True,
        "aviso_seleccion": aviso_seleccion,
        "jornada_con_premio_estimado": bt.get("jornadas_con_premio_estimado_por_modelo"),
        "aviso": bt.get("aviso"),
    }


def _res_compacto(res):
    return {k: res.get(k) for k in ("signos", "columnas", "coste_eur", "triples", "dobles",
                                     "P14", "P13plus", "P12plus", "premio_esperado", "segundos")}


def _mismo_equipo(a, b):
    """Mismo equipo segun el comparador del proyecto o, si no, segun los alias europeos
    (PSG = Paris Saint-Germain, Napoli = Napoles)."""
    import cronologia_jornadas as cj
    if cj.mismo_equipo(a, b):
        return True
    try:
        import ficha_europea as fe
        ka, kb = fe.clave_europea(a), fe.clave_europea(b)
        return bool(ka) and ka == kb
    except Exception:
        return False


def corte_de_referencia(jornada, ahora, directorio=None, ruta_cierres=None):
    """La hora mas temprana entre 'ahora' y el momento en que ya no se puede jugar: el
    cierre de ventas si se conoce y, si no, el primer partido (calendario del repo)."""
    try:
        import cierre_ventas
        import guardar_snapshot_prediccion as gs
        ruta = Path(directorio or Path(__file__).resolve().parent / "data" / "jornadas") / f"jornada_{jornada}.json"
        inicio = gs.primer_inicio_jornada(json.loads(ruta.read_text(encoding="utf-8")))
        limite = cierre_ventas.corte(jornada, inicio, ruta_cierres) if inicio else None
    except Exception:
        limite = None
    # un segundo antes: una captura fechada en el instante exacto del cierre ya no cuenta
    return min(ahora, limite - timedelta(seconds=1)) if limite else ahora


def intercambio_x_de_referencia(signos, probs):
    """El cambio de X al MISMO precio sobre el boleto de referencia, para guardarlo en la
    foto antes del cierre y medirlo despues (auditoria externa 11/12/2026): entra la X con
    mas probabilidad de las que estan fuera y sale el signo menos probable de otra casilla
    con una cobertura mas. Usa las mismas probabilidades que la referencia. None si no
    hay ningun cambio posible."""
    S = ("1", "X", "2")
    cub = [sum(q[s] for s in sig) for sig, q in zip(signos, probs)]
    if len(signos) != 14 or any(c <= 0 for c in cub):
        return None
    antes = 1.0
    for c in cub:
        antes *= c
    fuera = sorted((i for i in range(14) if "X" not in signos[i] and len(signos[i]) < 3),
                   key=lambda i: -probs[i]["X"])
    for k in fuera:
        mejor = None
        for d in range(14):
            if d == k or len(signos[d]) != len(signos[k]) + 1:
                continue
            sale = min(signos[d], key=lambda s: probs[d][s])
            factor = ((cub[k] + probs[k]["X"]) / cub[k]) * ((cub[d] - probs[d][sale]) / cub[d])
            if mejor is None or factor > mejor[0]:
                mejor = (factor, d, sale)
        if mejor is None:
            continue
        factor, d, sale = mejor
        nuevo = list(signos)
        nuevo[k] = "".join(s for s in S if s in signos[k] + "X")
        nuevo[d] = signos[d].replace(sale, "")
        return {"entra_x_en": k + 1, "prob_x": round(probs[k]["X"] * 100, 1),
                "donante": d + 1, "signo_que_sale": sale, "prob_signo_que_sale": round(probs[d][sale] * 100, 1),
                "p14_antes": round(antes, 6), "p14_despues": round(antes * factor, 6),
                "mejora_el_14": factor > 1.0, "signos": nuevo}
    return None


def boletos_por_estructura(probs, desempate=None, max_triples=7, max_dobles=10):
    """Para cada numero de triples y dobles, el boleto DIRECTO con mas probabilidad de 14
    (Marc, 11/12/2026: 'siempre vamos a por 14'). La pagina lo usa para que 'Generar
    quiniela' coloque las coberturas con el mismo criterio que la tarjeta 'A por 14',
    sea cual sea la estructura que se elija, en vez del reparto por prioridades del motor.
    Busqueda exacta: todas las combinaciones de triples y, para cada una, los dobles que
    mas multiplican. Triple = 1X2; doble = los dos signos mas probables; fijo = el mas
    probable; los empates exactos los decide `desempate` (consenso Losilla).
    Devuelve {"1T+3D": {"signos": "1X2 1 2 ...", "P14": 0.0037}, ...}."""
    import math
    from itertools import combinations
    import optimizador_boleto as ob
    S = ("1", "X", "2")
    if len(probs) != 14:
        return {}
    ords = []
    for i, q in enumerate(probs):
        d = [float(desempate[i][s]) for s in S] if desempate else None
        ords.append([S[j] for j in ob.orden_signos([float(q[s]) for s in S], desempate_i=d)])
    base = [float(q[o[0]]) for q, o in zip(probs, ords)]
    if min(base) <= 0:
        return {}
    gan_t = [1.0 / b for b in base]
    gan_d = [(float(q[o[0]]) + float(q[o[1]])) / b for q, o, b in zip(probs, ords, base)]
    p_fijos = math.prod(base)
    salida = {}
    for t in range(max_triples + 1):
        mejores = {}
        for T in combinations(range(14), t):
            v = math.prod(gan_t[i] for i in T)
            resto = sorted((i for i in range(14) if i not in T), key=lambda i: (-gan_d[i], i))
            for d in range(min(max_dobles, len(resto)) + 1):
                if d:
                    v *= gan_d[resto[d - 1]]
                if d not in mejores or v > mejores[d][0] * (1 + 1e-12):
                    mejores[d] = (v, set(T), set(resto[:d]))
        for d, (v, T, D) in sorted(mejores.items()):
            signos = ["1X2" if i in T else "".join(s for s in S if s in ords[i][:2]) if i in D else ords[i][0]
                      for i in range(14)]
            salida[f"{t}T+{d}D"] = {"signos": " ".join(signos), "P14": round(p_fijos * v, 6)}
    return salida


def consenso_para_desempate(partidos):
    """Las cuotas de Losilla vienen en enteros y dos signos empatan a menudo (J29 P6:
    28/28/44). El optimizador desempataba por orden (1 antes que X, X antes que 2): un
    motivo que no es futbol. Esto devuelve el consenso Losilla de cada casilla para que el
    optimizador lo use como SEGUNDA clave, solo entre signos con la misma probabilidad
    exacta (Marc, 11/12/2026). Las probabilidades no se tocan. Casilla sin consenso
    completo: sin preferencia (decide el orden de siempre)."""
    salida = []
    for p in partidos:
        m = p.get("mercado_losilla") or {}
        try:
            v = [float(m[s]) for s in ("1", "X", "2")]
        except (KeyError, TypeError, ValueError):
            v = []
        t = sum(v)
        salida.append({s: (v[i] / t if len(v) == 3 and t > 0 and min(v) >= 0 else 1 / 3)
                       for i, s in enumerate(("1", "X", "2"))})
    return salida


def probabilidades_de_referencia(datos, ahora=None, directorio_capturas=None, directorio_jornadas=None):
    """Probabilidades para el boleto de la meta (14 con 18 EUR), por orden de preferencia:
    1) cuotas puras (columna 'real' de Losilla): por casilla, la ultima terna fechada antes
       del corte cuyo partido tiene los DOS equipos de esa casilla; hacen falta las 14;
    2) consenso Losilla de la prediccion; 3) las del optimizador (motor + mercado).
    Devuelve (lista de 14, fuente). Si faltan cuotas, la fuente dice en que casillas.

    Historia (auditorias de Codex del 10/12/2026): el corte era la hora de ejecucion;
    bastaba un equipo por casilla; despues "los dos en 10 de 14", que seguia dejando
    pasar hasta cuatro rivales distintos y una lectura parcial con otro rival pisaba la
    buena. Ahora los dos equipos en las 14. Para no tirar cuotas buenas por un nombre
    escrito distinto se prueba tambien el nombre del calendario (J28 P12: la prediccion
    decia 'Olympique', el calendario 'Marseille' y Losilla 'OL. MARSELLA')."""
    partidos = datos["partidos"]
    faltan = []
    try:
        import capturas_mercado as cm
        import ficha_europea as fe
        ahora = ahora or datetime.now(timezone.utc)
        corte = corte_de_referencia(datos["jornada"], ahora, directorio_jornadas)
        calendario = fe.nombres_de_calendario(datos["jornada"], directorio_jornadas)
        parejas = {}
        for p in partidos:
            parejas[p["num"]] = [(p.get("local"), p.get("visitante"))]
            alt = calendario.get(p["num"])
            # el calendario solo vale como alternativa si es ese mismo partido (un equipo comun)
            if alt and (_mismo_equipo(alt[0], p.get("local")) or _mismo_equipo(alt[1], p.get("visitante"))):
                parejas[p["num"]].append(alt)

        def validar(num, local, visitante):
            return any(_mismo_equipo(local, l) and _mismo_equipo(visitante, v) for l, v in parejas.get(num, []))

        ternas = cm.ternas_al_corte(cm.temporada_de(ahora), datos["jornada"], corte, "real", directorio_capturas, validar)
        faltan = [p["num"] for p in partidos if p["num"] not in ternas]
        if not faltan:
            total = lambda t: sum(float(t[s]) for s in ("1", "X", "2"))
            return ([{s: float(ternas[p["num"]]["terna"][s]) / total(ternas[p["num"]]["terna"]) for s in ("1", "X", "2")}
                     for p in partidos],
                    # la hora de la captura MAS ANTIGUA de las 14: ninguna terna es anterior a esa (Codex, 23/12/2026)
                    "cuotas (columna real de Losilla, captura fechada"
                    + (lambda horas: f"; ternas tomadas entre {horas[0][:16]} y {horas[-1][:16]} UTC" if horas and horas[0][:16] != horas[-1][:16]
                       else (f"; tomadas a las {horas[0][:16]} UTC" if horas else ""))(sorted(str(ternas[p["num"]].get("capturado_en") or "") for p in partidos if ternas[p["num"]].get("capturado_en")))
                    + ")")
    except Exception:
        faltan = []
    sin = (" Sin cuotas validas en " + ", ".join(f"P{n}" for n in faltan[:14]) + ".") if faltan else ""
    consenso = []
    for p in partidos:
        m = p.get("mercado_losilla") or {}
        try:
            t = sum(float(m.get(s) or 0) for s in ("1", "X", "2"))
        except (TypeError, ValueError):
            t = 0
        if t <= 0:
            return datos["probs"], "motor + mercado (sin cuotas ni consenso completo)"
        consenso.append({s: float(m[s]) / t for s in ("1", "X", "2")})
    return consenso, "consenso Losilla (respaldo: no hay captura de cuotas para los 14)." + sin


def ultima_hora_de(prediccion, ruta=None):
    """{num: [titulares]} del fichero de ultima hora, solo si es de ESTA jornada."""
    try:
        ruta = ruta or Path(__file__).resolve().parent / "data" / "memoria_ia" / "ultima_hora.json"
        datos = json.loads(Path(ruta).read_text(encoding="utf-8"))
    except Exception:
        return {}, None
    if datos.get("jornada") != prediccion.get("jornada"):
        return {}, None
    campos = ("titulo", "url", "fuente", "fecha", "temas")
    return ({int(k): [{c: f.get(c) for c in campos} for f in v] for k, v in (datos.get("partidos") or {}).items()},
            datos.get("generado_en"))


def fichas_por_partido(prediccion, partidos, signos):
    """Para los 14 partidos: como llegan los dos equipos en Europa (si es partido europeo)
    y los titulares de ultima hora. Marc, 10/12/2026 (tras la J28): que al revisar un signo
    se vea junto lo que hizo ese equipo en Europa y lo que ha cambiado desde ayer."""
    import revisar_boleto as rb
    try:
        fechas, europea = rb.contexto_jornada(prediccion)
    except Exception:
        fechas, europea = {}, False
    try:
        import ficha_europea as fe
        europa = fe.cargar_europa() if europea and fechas else {}
        calendario = fe.nombres_de_calendario(prediccion.get("jornada")) if europa else {}
    except Exception:
        fe, europa, calendario = None, {}, {}
    titulares, generado = ultima_hora_de(prediccion)
    filas = []
    for i, p in enumerate(partidos):
        k, texto = p["num"], None
        if europa:
            try:
                texto = fe.ficha_con_alternativa([(p.get("local"), p.get("visitante")), calendario.get(k, (None, None))],
                                                 min(fechas.values()), "", europa)[0]
            except Exception:
                texto = None
        if texto or titulares.get(k):
            filas.append({"num": k, "local": p.get("local"), "visitante": p.get("visitante"), "signo": signos[i],
                          "europa": texto, "ultima_hora": (titulares.get(k) or [])[:4]})
    return {"generado_en": generado, "partidos": filas,
            "nota": ("Europa: puesto y puntos antes del primer partido de la jornada, con todos los resultados de la fase liga. "
                     "Ultima hora: titulares de AS y Mundo Deportivo de las ultimas 72 horas que nombran a un equipo; "
                     "emparejado por nombre, puede colarse alguno ajeno. Nada de esto pesa en la probabilidad.")}


def revision_de_fijos(prediccion, partidos, signos, probs_ref):
    """Para cada FIJO del boleto de la meta: que senales ya calculadas dicen que puede
    fallar, que signo habria que cubrir y que costaria cubrirlo sin gastar mas (que signo
    sale de que doble y como cambia la probabilidad de 14). No decide nada: lo ensena.
    Marc, 09/12/2026: "la idea es que la web sepa ver todo eso"."""
    import revisar_boleto as rb
    S = ("1", "X", "2")
    falsos = {p["num"]: {"num": p["num"], "mercado_losilla": probs_ref[i]} for i, p in enumerate(partidos)}
    nombrada = prediccion.get("sorpresa_nombrada") or {}
    ranker = (prediccion.get("favoritos_en_riesgo") or {}).get("nombrado") or {}
    radar = {z.get("num"): z for z in (prediccion.get("radar_tormenta") or {}).get("zona") or [] if isinstance(z, dict)}
    try:
        fechas, europea = rb.contexto_jornada(prediccion)
        from sorpresa_nombrada import cargar_calendarios
        calendario = cargar_calendarios()
    except Exception:
        fechas, calendario, europea = {}, None, False
    try:
        import ficha_europea as fe
        europa = fe.cargar_europa() if europea else {}
        # OJO: 'calendario' es el historial de Liga para las rachas. El 10/12 se reutilizo ese
        # nombre para los nombres de la jornada y las rachas de los fijos salieron vacias en
        # la J29 (lo encontro la auditoria de Codex del 11/12). Nombre propio.
        nombres_jornada = fe.nombres_de_calendario(prediccion.get("jornada")) if europa else {}
    except Exception:
        fe, europa, nombres_jornada = None, {}, {}
    titulares = ultima_hora_de(prediccion)[0]
    salida = []
    for i, p in enumerate(partidos):
        k, fijo = p["num"], signos[i]
        if len(fijo) != 1:
            continue
        q = probs_ref[i]
        senales, cubrir = [], None
        # Racha en casa del local y fuera del visitante (solo Primera y Segunda: hay calendario).
        # Es informacion, no cuenta como senal: medido el 26/11, la mala racha no anade sobre las cuotas;
        # la buena racha en casa de un favorito local si (R04).
        forma = None
        if calendario and fechas.get(k):
            try:
                pc, nc = rb.forma_casa_fuera(p.get("local", ""), "casa", fechas[k], 5, calendario)
                pf, nf = rb.forma_casa_fuera(p.get("visitante", ""), "fuera", fechas[k], 5, calendario)
                if nc >= 3 and nf >= 3:
                    forma = (f"Local en casa: {pc:.1f} puntos por partido (ultimos {nc}). "
                             f"Visitante fuera: {pf:.1f} (ultimos {nf}).").replace(".", ",", 0)
                    if fijo == "1" and q["1"] >= 0.55 and pc >= 2.2:
                        forma += " Fijo de casa fuerte: es el tipo de fijo que mas cumple."
            except Exception:
                forma = None
        senales_r15 = []
        if forma is None and fechas.get(k) and europa:
            try:
                forma, senales_r15 = fe.ficha_con_alternativa(
                    [(p.get("local"), p.get("visitante")), nombres_jornada.get(k, (None, None))], min(fechas.values()), fijo, europa)
                senales.extend(senales_r15)
            except Exception:
                forma = None
        if nombrada.get("estado") == "ok" and nombrada.get("num") == k and nombrada.get("signo") not in (None, fijo):
            cubrir = nombrada["signo"]
            senales.append("Sorpresa nombrada (" + nombrada["signo"] + "): "
                           + "; ".join(str(s.get("texto") or s.get("tipo") or "") for s in nombrada.get("senales") or [])[:220])
        if ranker.get("num") == k and ranker.get("favorito") == fijo:
            cubrir = cubrir or ranker.get("signo_si_cae")
            senales.append(f"Favorito con mas riesgo de la jornada segun el ranker (si cae: {ranker.get('signo_si_cae')})")
        if k in radar:
            cubrir = cubrir or (radar[k].get("signo_rayo") if radar[k].get("signo_rayo") != fijo else None)
            senales.append("Zona de tormenta: " + "; ".join(str(m) for m in radar[k].get("motivos") or [])[:200])
        for lectura in (p.get("ajuste_lesiones_laliga") or {}).get("lecturas") or []:
            txt = str(lectura).lower()
            if (fijo == "1" and "favorece ligeramente al visitante" in txt) or (fijo == "2" and "favorece ligeramente al local" in txt):
                senales.append("Bajas: " + str(lectura).split(". Se")[0][:200])
        if (p.get("ajuste_revulsivo") or {}).get("activo"):
            senales.append("Entrenador nuevo: " + "; ".join((p["ajuste_revulsivo"].get("lecturas") or [])[:1])[:200])
        for a in (p.get("alertas_motivacion") or [])[:2]:
            senales.append("Motivacion: " + str(a if not isinstance(a, dict) else a.get("lectura") or a.get("texto") or a)[:200])
        for m in p.get("motivos_sorpresa") or []:
            if "sin senales fuertes" not in str(m).lower():
                senales.append(str(m)[:200])
        if q[fijo] < 0.5:
            senales.append(f"El fijo no llega al 50 % ({q[fijo] * 100:.0f} %)")
        if cubrir not in S or cubrir == fijo:
            cubrir = max((s for s in S if s != fijo), key=lambda s: q[s])
        cambio = rb.cambio_mismo_precio(list(signos), falsos, k, cubrir)
        fila = {"num": k, "local": p.get("local"), "visitante": p.get("visitante"), "fijo": fijo,
                "prob_fijo": round(q[fijo] * 100, 1), "senales": senales, "forma": forma, "signo_a_cubrir": cubrir,
                "prob_signo_a_cubrir": round(q[cubrir] * 100, 1)}
        if senales_r15:
            fila["senales_r15"] = senales_r15  # el marcador identifica R15 por este campo, no por el texto
        con_tema = [t for t in titulares.get(k) or [] if t.get("temas")]
        if con_tema:
            fila["ultima_hora"] = con_tema[:3]
        if cambio:
            fila["cambio"] = {"donante": cambio["donante"], "signo_que_sale": cambio["signo_que_sale"],
                              "prob_signo_que_sale": cambio["p_signo_que_sale"],
                              "p14_antes": round(cambio["p14_antes"], 6), "p14_despues": round(cambio["p14_despues"], 6),
                              "mejora_el_14": cambio["p14_despues"] > cambio["p14_antes"], "signos": cambio["signos"]}
        salida.append(fila)
    # 23/12/2026 (auditoria J1-J31): cada fijo lleva ademas su riesgo separado por tipo y la
    # proteccion al mismo precio para CADA signo que deja fuera (no solo el de 'signo_a_cubrir'),
    # con el 14 y el 13 o mas. Las cuentas son las de intercambios_boleto.fijos_expuestos.
    try:
        import intercambios_boleto as ib
        por_num = {f["num"]: f for f in ib.fijos_expuestos([str(s) for s in signos], probs_ref)["lista"]}
        campos = ("prob_descartados", "favorito", "segundo", "diferencia_primero_segundo", "es_el_favorito", "riesgo_de_empate",
                  "riesgo_de_victoria_del_contrario", "riesgos", "expuesto")
        for fila in salida:
            f = por_num.get(fila["num"])
            if f:
                fila.update({c: f[c] for c in campos})
                fila["proteccion"] = [{k: p[k] for k in ("entra", "donante", "sale", "cuota_que_sale", "p14_despues", "p13_mas_despues", "mejora_el_14")}
                                      for p in f["proteccion"]]
    except Exception:
        pass
    salida.sort(key=lambda r: (not r.get("expuesto"), -len(r["senales"]), r["prob_fijo"]))
    return salida


def construir_bloque():
    datos = ob.datos_jornada_actual()
    ahora = datetime.now(timezone.utc).isoformat()
    backtest = resumen_backtest()
    base = {"modo": "sombra", "generado_en": ahora, "aviso": AVISO + " " + backtest["aviso_seleccion"],
            "objetivo_publicado": OBJETIVO_PUBLICADO,
            "variante_prerregistrada": VARIANTE_PRERREGISTRADA,
            "variante_publicada_elegida_a_posteriori": True,
            "backtest": backtest}
    if not datos:
        return {**base, "estado": "no_disponible", "motivo": "prediccion sin 14 partidos"}
    kw = dict(recaudacion=datos["recaudacion"], factor_acertantes=datos["factor_acertantes"])
    masa = datos["masa"] or None
    principal = ob.optimizar(datos["probs"], masa, PRESUPUESTO_PRINCIPAL, objetivo=OBJETIVO_PUBLICADO, **kw)
    bloque = {**base, "estado": "ok", "jornada": datos["jornada"], "presupuesto_columnas": PRESUPUESTO_PRINCIPAL,
              "fuente_masa": datos["fuente_masa"], "recaudacion_estimada": datos["recaudacion"],
              # Desde la J25 el motor ya integra el mercado (peso 0,85) y la
              # mezcla 50/50 con Losilla lo deja en ~0,925 (hallazgo 150).
              # Quitar esa segunda mezcla es decision de Marc (interruptor
              # optimizador_ev_premio.EVITAR_SEGUNDA_MEZCLA, apagado): aqui
              # solo se informa de que fuente se ha usado.
              "fuente_probabilidad": datos.get("fuente_probabilidad") or "mezcla motor+Losilla 50/50",
              "partidos_con_mercado_ya_integrado": datos.get("partidos_con_mercado_ya_integrado") or 0,
              "partidos_sin_segunda_mezcla": datos.get("partidos_sin_segunda_mezcla") or 0,
              "partidos_con_traza_mercado_sin_peso": datos.get("partidos_con_traza_mercado_sin_peso") or 0,
              "nota_fuente_probabilidad": (
                  "El backtest del optimizador uso la mezcla motor+Losilla 50/50 de los snapshots pre-cierre, "
                  "la misma formula que se publica. Desde que el motor integra el mercado (peso 0,85) esa "
                  "mezcla equivale a ~0,925 de mercado: pendiente de que Marc decida si se quita la segunda mezcla."
              ),
              **_res_compacto(principal),
              "detalle_partidos": principal.get("detalle_partidos"),
              "comparaciones": {k: _res_compacto(v) for k, v in (principal.get("comparaciones") or {}).items()
                                if isinstance(v, dict) and "signos" in v},
              "alternativas_por_presupuesto": {}}
    for presupuesto in PRESUPUESTOS_ALTERNATIVOS:
        res = ob.optimizar(datos["probs"], masa, presupuesto, objetivo=OBJETIVO_PUBLICADO, **kw)
        bloque["alternativas_por_presupuesto"][str(presupuesto)] = _res_compacto(res)
    # Meta de Marc (09/12/2026): los 14 con un boleto directo de 18 EUR (24 columnas).
    # Se optimiza P(14), no P(13+): las coberturas pueden caer en partidos distintos.
    try:
        probs_ref, fuente_ref = probabilidades_de_referencia(datos)
        meta = ob.optimizar(probs_ref, masa, COLUMNAS_META_14, objetivo="P14",
                            desempate=consenso_para_desempate(datos["partidos"]), **kw)
        bloque["meta_14"] = {**_res_compacto(meta), "objetivo": "P14", "fuente_probabilidad": fuente_ref,
                             "nota": "Boleto directo de 18 EUR (1 triple, 3 dobles, 10 fijos) con mas probabilidad de 14. "
                                     "Es la REFERENCIA: el ojeo tiene que mejorarla."}
        try:
            bloque["meta_14"]["intercambio_x"] = intercambio_x_de_referencia([str(s) for s in meta["signos"]], probs_ref)
        except Exception:
            bloque["meta_14"]["intercambio_x"] = None
        # 'Siempre vamos a por 14' (Marc, 11/12/2026): el boleto con mas probabilidad de 14
        # para cada estructura, con las mismas probabilidades que la referencia. La de la
        # propia referencia se copia tal cual para que tarjeta y generador digan lo mismo.
        try:
            tabla = boletos_por_estructura(probs_ref, consenso_para_desempate(datos["partidos"]))
            if tabla:
                tabla[f"{meta['triples']}T+{meta['dobles']}D"] = {"signos": " ".join(str(s) for s in meta["signos"]),
                                                                  "P14": bloque["meta_14"].get("P14")}
            bloque["meta_14"]["por_estructura"] = tabla
        except Exception:
            bloque["meta_14"]["por_estructura"] = {}
        try:
            marcador = json.loads((Path(__file__).resolve().parent / "data" / "memoria_ia" / "marcador_meta_14.json").read_text(encoding="utf-8"))
            bloque["meta_14"]["marcador"] = marcador.get("resumen")
        except Exception:
            pass
        try:
            prediccion = json.loads(Path(ob.PREDICCION).read_text(encoding="utf-8"))
            bloque["meta_14"]["fijos"] = revision_de_fijos(prediccion, datos["partidos"], meta["signos"], probs_ref)
            bloque["meta_14"]["nota_fijos"] = ("Las senales son las de los modulos en sombra: en su backtest no separan "
                                               "(salio el 24 % de las candidatas con senal y el 23 % sin senal). "
                                               "No hay fuente de alineaciones: la rotacion no se ve hasta que la mire el ojeador.")
            bloque["meta_14"]["fichas"] = fichas_por_partido(prediccion, datos["partidos"], meta["signos"])
        except Exception as exc:  # pragma: no cover
            bloque["meta_14"]["fijos_error"] = f"{type(exc).__name__}: {exc}"[:160]
    except Exception as exc:  # pragma: no cover
        bloque["meta_14"] = {"error": str(exc)[:120]}
    if masa:
        try:
            cola = ob.optimizar(datos["probs"], masa, PRESUPUESTO_PRINCIPAL, objetivo="premio_esperado",
                                contra_masa=True, **kw)
            bloque["lectura_contra_masa"] = {**_res_compacto(cola),
                                             "nota": "objetivo premio_esperado contra la masa: 0 treces en 22 jornadas "
                                                     "de backtest, NO cumple el criterio; solo lectura de cola."}
        except Exception as exc:  # pragma: no cover
            bloque["lectura_contra_masa"] = {"error": str(exc)[:120]}
    return bloque


def main():
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    prediccion = cargar_json(PREDICCION, {})
    if not prediccion or not prediccion.get("partidos"):
        print("Sin ultima_prediccion.json; nada que publicar.")
        return
    if not prediccion.get("prediccion_disponible") or not prediccion.get("prediccion_permitida"):
        if prediccion.pop("optimizador_boleto", None) is not None:
            guardar_json(PREDICCION, prediccion)
        print("Prediccion bloqueada o no disponible; bloque optimizador_boleto retirado.")
        return
    bloque = construir_bloque()
    prediccion["optimizador_boleto"] = bloque
    guardar_json(PREDICCION, prediccion)
    jornada = prediccion.get("jornada")
    espejo = PREDICCIONES_DIR / f"jornada_{jornada}.json"
    if isinstance(jornada, int) and espejo.exists():
        datos = cargar_json(espejo, {})
        if datos.get("jornada") == jornada:
            datos["optimizador_boleto"] = bloque
            guardar_json(espejo, datos)
    if bloque.get("estado") == "ok":
        print(f"Optimizador de boleto J{jornada} ({OBJETIVO_PUBLICADO}, {PRESUPUESTO_PRINCIPAL} col): "
              f"{' '.join(bloque['signos'])} | P14 {bloque['P14']:.5f} P13+ {bloque['P13plus']:.4f} "
              f"EV {bloque.get('premio_esperado') or 0:.2f} EUR")
    else:
        print(f"Optimizador de boleto: {bloque.get('estado')} - {bloque.get('motivo')}")


if __name__ == "__main__":
    main()
