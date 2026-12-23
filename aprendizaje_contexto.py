"""Lo que se aprende de cada jornada cerrada con el contexto guardado ANTES del cierre
(22/12/2026, a propuesta de Codex).

Lee data/memoria_ia/contexto_pre_cierre/<temporada>/jornada_N.json (lo escribe
contexto_partidos.py y no se toca despues del cierre) y los resultados oficiales, y contesta:

- Que favoritos fallaron, y si fue por empate o por derrota.
- Que senales tenia cada uno antes del cierre.
- Cuantas veces ha aparecido cada senal y que hizo el favorito: tambien cuando gano. Una senal
  que aparece en diez favoritos y ganan los diez es una falsa alarma, y eso tambien se aprende.
- Que habrian hecho, con la misma estructura, el boleto de solo cuotas, el experimental y el
  sellado: aciertos y sorpresas cubiertas.

Lo que NO repite: los intercambios al mismo precio ya los mide decisiones_boleto.py
(marcador_decisiones.json); aqui solo se copia, por jornada, cuantos habrian mejorado el boleto
registrado y cuantos lo habrian empeorado.

REGISTRADO frente a RETROSPECTIVO: solo cuenta lo que estaba guardado antes del cierre. Un
contexto rehecho despues, sabiendo el resultado, no entra en 'acumulado'; si algun dia se
reconstruyen jornadas pasadas iran en 'retrospectivo', aparte.

CRITERIO, escrito antes de ver un solo resultado (22/12/2026, con las cautelas de Codex):
1. Con menos de MINIMO_APARICIONES apariciones de una senal no se dice nada de ella. Llegar a ese
   minimo solo permite EMPEZAR a mirarla: nunca es una aprobacion.
2. Hay 14 hipotesis con direccion mirandose a la vez, y mirar cada semana hasta que algo salga
   bien tambien fabrica aciertos falsos. Por eso cada hipotesis se mira SOLO tres veces, fijadas
   de antemano (al llegar a 30, 60 y 120 apariciones), y la exigencia del 5 % se reparte entre las
   14 hipotesis y las tres miradas.
3. La que pase eso es solo un INDICIO. Se confirma con UNA prueba: las apariciones de las jornadas
   POSTERIORES al indicio, hasta llegar a 30. Ese veredicto se calcula una vez y queda fijado; lo
   que venga despues es seguimiento y no lo cambia (Codex, 22/12/2026: recalcularlo cada jornada
   hacia que una misma senal pasara de no confirmada a confirmada y vuelta).
4. Varias senales del mismo hecho son una sola causa: la tabla 'causas' cuenta cada causa de cada
   equipo una vez por partido.
5. Una ausencia en el ultimo partido y una baja confirmada son senales distintas y se miden aparte.
6. Aunque algo llegue a 'confirmado fuera de muestra', este fichero SOLO INFORMA: no cambia ninguna
   probabilidad del motor ni ninguna regla. Eso lo decide Marc.
"""
import json
import sys
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent
DATA = ROOT / "data"
FOTOS = DATA / "memoria_ia" / "contexto_pre_cierre"
JORNADAS = DATA / "jornadas"
JUGADAS = DATA / "quinielas_jugadas.json"
SALIDA = DATA / "memoria_ia" / "aprendizaje_contexto.json"
S = ("1", "X", "2")
MINIMO_APARICIONES = 30
ALFA = 0.05
MIRADAS = (MINIMO_APARICIONES, 60, 120)     # apariciones a las que se mira cada hipotesis; no hay mas miradas
APARICIONES_DE_CONFIRMACION = 30
ALFA_DE_CONFIRMACION = 0.05                 # una sola prueba, sobre algo que ya paso la deteccion
SEGUIMIENTO = DATA / "memoria_ia" / "seguimiento_ausencias"
DIAS_DE_ESPERA = 7                          # si en una semana la fuente no da la alineacion, se deja como 'sin_datos'
CRITERIO = (f"Prerregistrado el 22/12/2026: una senal no se mira con menos de {MINIMO_APARICIONES} apariciones registradas antes del "
            "cierre, y llegar a ese minimo no aprueba nada. Cada hipotesis se mira solo tres veces, fijadas de antemano (al llegar a 30, "
            f"60 y 120 apariciones), repartiendo la exigencia del {round(ALFA * 100)} % entre todas las hipotesis con direccion y las tres "
            "miradas. Lo que pase es un indicio que tiene que repetirse en UNA prueba con las apariciones de las jornadas posteriores "
            f"(hasta llegar a {MINIMO_APARICIONES}); ese veredicto queda fijado y lo que venga despues es solo seguimiento. El boleto experimental se compara "
            "con el de solo cuotas a igual estructura. Nada de esto cambia el motor ni el boleto: no se toca el motor hasta demostrar "
            "mejoras fuera de muestra frente a las cuotas, y aun entonces decide Marc.")


def _json(ruta, defecto=None):
    try:
        return json.loads(Path(ruta).read_text(encoding="utf-8"))
    except Exception:
        return defecto


def papel_de(senal, favorito):
    """Que le dice la senal al favorito del partido."""
    if not senal.get("a_favor_de"):
        return "sin_direccion"
    if favorito in senal.get("en_contra_de") or []:
        return "contra_el_favorito"
    return "a_favor_del_favorito" if favorito in senal["a_favor_de"] else "sin_direccion"


def evaluar_partido(num, c, oficial):
    """Fila de un partido con cuotas y resultado, o None."""
    q, fav = c.get("cuotas"), (c.get("favorito") or {}).get("signo")
    if not q or fav not in ("1", "2") or oficial not in S:
        return None
    import contexto_partidos as cp
    senales = [{"id": s["id"], "lado": s.get("lado"), "causa": s.get("causa") or cp.CAUSA_DE.get(s["id"], s["id"]),
                "certeza": s.get("certeza") or cp.CERTEZA_DE.get(s["id"], cp.HECHO), "papel": papel_de(s, fav),
                **({"salio_lo_que_apuntaba": oficial in s["a_favor_de"], "esperado": round(sum(q[g] for g in s["a_favor_de"]), 4)}
                   if s.get("a_favor_de") else {})} for s in c.get("senales") or []]
    return {"num": num, "partido": c.get("partido"), "favorito": fav, "p_favorito": q[fav], "resultado": oficial,
            "favorito_gano": oficial == fav, "fallo_por": None if oficial == fav else ("empate" if oficial == "X" else "derrota"),
            "senales": senales, "avisos_contra_el_favorito": sum(s["papel"] == "contra_el_favorito" for s in senales),
            "causas_contra_el_favorito": len({(s["lado"], s["causa"]) for s in senales if s["papel"] == "contra_el_favorito"}),
            "desconocido": len(c.get("desconocido") or []),
            # segunda familia (23/12/2026): a que signo apuntaba la caida del favorito
            "tipos": [{"id": t["id"], "apunta_a": t["apunta_a"], "certeza": t.get("certeza"), "salio": oficial == t["apunta_a"],
                       "esperado": q[t["apunta_a"]]} for t in c.get("tipo_de_sorpresa") or [] if t.get("apunta_a") in S],
            "tipos_mirables": list(c.get("tipos_que_se_pudieron_mirar") or [])}


def _boleto(signos, oficiales, caidos, cuotas=None):
    if not signos or len(signos) != 14:
        return None
    p14 = None
    if cuotas and len(cuotas) == 14 and all(cuotas):
        p14 = 1.0
        for s, q in zip(signos, cuotas):
            p14 *= sum(q[g] for g in s)
    return {"signos": signos, "aciertos": sum(o in s for s, o in zip(signos, oficiales)), "catorce": all(o in s for s, o in zip(signos, oficiales)),
            "p14_antes_del_cierre": None if p14 is None else round(p14, 6),
            "sorpresas_cubiertas": sum(oficiales[n - 1] in signos[n - 1] for n in caidos), "sorpresas": len(caidos)}


def intercambios_de(marcador, temporada, jornada):
    """Los cambios al mismo precio que ya midio decisiones_boleto.py para el boleto registrado
    antes del cierre: cuantos lo habrian mejorado y cuantos empeorado. None si no hay registro."""
    for j in (marcador or {}).get("jornadas") or []:
        if j.get("jornada") == jornada and j.get("temporada") == temporada and j.get("antes_del_cierre") and isinstance(j.get("cambios"), list):
            c = j["cambios"]
            return {"probados": len(c), "habrian_mejorado": sum((x.get("saldo") or 0) > 0 for x in c),
                    "habrian_empeorado": sum((x.get("saldo") or 0) < 0 for x in c), "sin_efecto": sum((x.get("saldo") or 0) == 0 for x in c),
                    "habrian_dado_el_14": sum(bool(x.get("habria_dado_14")) for x in c),
                    "detalle": [{k: x.get(k) for k in ("num", "partido", "dejado_fuera", "nombrado", "donante", "sale", "saldo")} for x in c],
                    "fuente": "marcador_decisiones.json (decisiones_boleto.py)"}
    return None


def _conjunto_evaluado(conjunto, boleto, oficiales):
    """Aciertos del boleto de referencia y del boleto que cubria a la vez las selecciones de un metodo."""
    if not conjunto or not boleto or len(boleto) != 14 or len(conjunto.get("signos") or []) != 14:
        return None
    aciertos = lambda signos: sum(o in s for o, s in zip(oficiales, signos))
    return {"signos": conjunto["signos"], "estructura": conjunto.get("estructura"), "columnas": conjunto.get("columnas"), "coste_eur": conjunto.get("coste_eur"),
            "mismo_coste_que_el_boleto": conjunto.get("mismo_coste_que_el_boleto"),
            "cambios_aplicados": len(conjunto.get("aplicados") or []), "no_cabian": len(conjunto.get("no_caben") or []),
            "p14_antes": conjunto.get("p14_del_boleto"), "p14_despues": conjunto.get("p14"),
            "aciertos_del_boleto": aciertos(boleto), "aciertos_del_conjunto": aciertos(conjunto["signos"]),
            "diferencia": aciertos(conjunto["signos"]) - aciertos(boleto)}


def evaluar_pronostico(pronostico, oficiales):
    """Lo que acerto cada metodo del pronostico de sorpresas guardado antes del cierre. Una
    seleccion que no acierta es una falsa alarma. Cada metodo se compara con las cuotas con el
    MISMO numero de selecciones (las primeras k de las cuotas, que van ordenadas), y con lo que
    las cuotas esperaban de sus propias selecciones. Sin veredicto: solo cuenta."""
    if not pronostico or not pronostico.get("categorias"):
        return None
    categorias = {}
    for categoria, d in pronostico["categorias"].items():
        metodos = {}
        for metodo, filas in (d.get("metodos") or {}).items():
            detalle = []
            for f in filas:
                oficial = oficiales[f["num"] - 1]
                acerto = (oficial == f["signo"]) if f.get("acierta_si") != "no_sale_el_signo" else (oficial != f["signo"])
                fila = {k: f.get(k) for k in ("num", "partido", "signo", "acierta_si", "p_de_acertar", "confianza", "fuente", "hora", "cubierto_en_el_boleto")}
                fila.update(resultado=oficial, acerto=acerto)
                cambio = f.get("signo_sacrificado")
                if cambio:        # lo que habria pasado cubriendola al mismo precio
                    gana, pierde = oficial == cambio["entraria"], oficiales[cambio["num"] - 1] == cambio["signo"]
                    fila["con_el_cambio"] = {"entraba": cambio["entraria"], "salia": f"{cambio['signo']} del partido {cambio['num']}", "aciertos": int(gana) - int(pierde),
                                             "lo_usa_tambien_otra_seleccion": bool(cambio.get("lo_usa_tambien_otra_seleccion"))}
                detalle.append(fila)
            metodos[metodo] = {"selecciones": len(detalle), "aciertos": sum(x["acerto"] for x in detalle),
                               "falsas_alarmas": sum(not x["acerto"] for x in detalle),
                               "esperados_por_cuotas": round(sum(x["p_de_acertar"] or 0 for x in detalle), 4),
                               "cubiertas_en_el_boleto": sum(bool(x["cubierto_en_el_boleto"]) for x in detalle),
                               "aciertos_fuera_del_boleto": sum(x["acerto"] and x["cubierto_en_el_boleto"] is False for x in detalle),
                               # uno a uno, cada cambio por separado: se cuentan, NO se suman (pueden pedir el mismo signo)
                               "cambios_uno_a_uno": {"ganaban": sum(x["con_el_cambio"]["aciertos"] > 0 for x in detalle if x.get("con_el_cambio")),
                                                     "perdian": sum(x["con_el_cambio"]["aciertos"] < 0 for x in detalle if x.get("con_el_cambio")),
                                                     "igual": sum(x["con_el_cambio"]["aciertos"] == 0 for x in detalle if x.get("con_el_cambio")),
                                                     "nota": "hipoteticos y no sumables"},
                               # todas a la vez sobre el boleto, al mismo precio: lo unico que se podia jugar
                               "conjunto": _conjunto_evaluado((d.get("conjuntos") or {}).get(metodo), pronostico.get("boleto"), oficiales),
                               "detalle": detalle}
        base = (metodos.get("cuotas") or {}).get("detalle") or []
        for metodo, v in metodos.items():
            k = v["selecciones"]
            if metodo != "cuotas" and k:
                v["las_cuotas_con_las_mismas_selecciones"] = ({"selecciones": k, "aciertos": sum(x["acerto"] for x in base[:k])}
                                                              if len(base) >= k else None)
        categorias[categoria] = {"metodos": metodos, "abstenciones": sorted(m for m, v in metodos.items() if not v["selecciones"])}
    return {"version": pronostico.get("version"), "guardado_en": pronostico.get("guardado_en"),
            "boleto_de_referencia": pronostico.get("boleto_de_referencia"), "categorias": categorias}


def acumular_pronosticos(jornadas):
    """La cuenta de todas las jornadas, por pregunta y por metodo. Descriptiva."""
    tabla, con = {}, 0
    for j in jornadas:
        p = j.get("pronostico")
        if not p:
            continue
        con += 1
        for categoria, d in p["categorias"].items():
            for metodo, v in d["metodos"].items():
                t = tabla.setdefault(categoria, {}).setdefault(metodo, {
                    "jornadas_con_seleccion": 0, "abstenciones": 0, "selecciones": 0, "aciertos": 0, "falsas_alarmas": 0, "esperados_por_cuotas": 0.0,
                    "cubiertas_en_el_boleto": 0, "aciertos_fuera_del_boleto": 0,
                    "cambios_uno_a_uno": {"ganaban": 0, "perdian": 0, "igual": 0, "nota": "hipoteticos y no sumables"},
                    "conjuntos": {"jornadas": 0, "ganaban": 0, "perdian": 0, "igual": 0, "saldo_de_aciertos": 0,
                                  "nota": "un boleto conjunto por jornada, al mismo precio: este saldo si es realizable"},
                    "frente_a_las_cuotas_con_las_mismas": {"selecciones": 0, "aciertos": 0, "aciertos_de_las_cuotas": 0}})
                if not v["selecciones"]:
                    t["abstenciones"] += 1
                    continue
                t["jornadas_con_seleccion"] += 1
                for k in ("selecciones", "aciertos", "falsas_alarmas", "cubiertas_en_el_boleto", "aciertos_fuera_del_boleto"):
                    t[k] += v[k]
                for k in ("ganaban", "perdian", "igual"):
                    t["cambios_uno_a_uno"][k] += (v.get("cambios_uno_a_uno") or {}).get(k, 0)
                if v.get("conjunto"):
                    dif, c = v["conjunto"]["diferencia"], t["conjuntos"]
                    c["jornadas"] += 1
                    c["ganaban" if dif > 0 else "perdian" if dif < 0 else "igual"] += 1
                    c["saldo_de_aciertos"] += dif
                t["esperados_por_cuotas"] = round(t["esperados_por_cuotas"] + v["esperados_por_cuotas"], 4)
                par = v.get("las_cuotas_con_las_mismas_selecciones")
                if par:
                    c = t["frente_a_las_cuotas_con_las_mismas"]
                    c["selecciones"] += par["selecciones"]
                    c["aciertos"] += v["aciertos"]
                    c["aciertos_de_las_cuotas"] += par["aciertos"]
    return {"que_es": ("Aciertos y falsas alarmas del pronostico de sorpresas guardado antes de cada cierre, por pregunta y por metodo. "
                       "Solo cuenta lo guardado antes del cierre; nada reconstruido despues entra aqui."),
            "aviso": ("Tres selecciones por jornada son muy pocas: harian falta decenas de jornadas para distinguir un metodo de otro. "
                      "Esto se mira, no da veredictos ni cambia el boleto."),
            "jornadas_con_pronostico": con, "por_pregunta": tabla}


def evaluar_tipos(jornadas):
    """La segunda familia (como cae un favorito), con las mismas miradas fijadas y la exigencia
    repartida solo entre SUS hipotesis: no toca el umbral ni los veredictos de la primera."""
    import contexto_partidos as cp
    ids = sorted(cp.HIPOTESIS_DE_TIPO)
    con_datos = [j for j in jornadas if any("tipos_mirables" in f and f["tipos_mirables"] for f in j["partidos"])]
    tabla = {}
    for ident in ids:
        por_jornada = [[(bool(t["salio"]), t["esperado"]) for f in j["partidos"] for t in f.get("tipos") or [] if t["id"] == ident] for j in con_datos]
        fila = veredicto_de(por_jornada, con_datos, len(ids))
        con = [f for j in con_datos for f in j["partidos"] if any(t["id"] == ident for t in f.get("tipos") or [])]
        sin = [f for j in con_datos for f in j["partidos"] if ident in (f.get("tipos_mirables") or []) and f not in con]
        reparto = lambda filas: {"partidos": len(filas), "favorito_gano": sum(f["favorito_gano"] for f in filas),
                                 "favorito_empato": sum(f["fallo_por"] == "empate" for f in filas),
                                 "favorito_perdio": sum(f["fallo_por"] == "derrota" for f in filas),
                                 "esperado_que_ganara": round(sum(f["p_favorito"] for f in filas), 2)}
        fila.update(apunta_a=cp.HIPOTESIS_DE_TIPO[ident][0], que=cp.HIPOTESIS_DE_TIPO[ident][1],
                    con_la_senal=reparto(con), sin_la_senal_pudiendose_mirar=reparto(sin))
        tabla[ident] = fila
    caidos = [f for j in con_datos for f in j["partidos"] if not f["favorito_gano"]]
    return {"version": cp.VERSION_TIPOS, "escrito_el": "2026-12-23", "hipotesis": len(ids), "alfa": ALFA, "miradas_fijadas": list(MIRADAS),
            "umbral_de_cada_mirada": round(ALFA / (len(ids) * len(MIRADAS)), 5),
            "que_es": "Si el favorito cae, ¿por empate o por victoria del rival? Cada hipotesis apunta a UN signo y se compara con lo que le daban las cuotas a ese signo.",
            "familia_aparte": ("Estas hipotesis reparten su propio 5 % entre ellas y sus tres miradas; el umbral y los veredictos de la primera familia no "
                               "cambian. Entre las dos familias el riesgo de algun indicio falso es de hasta el 10 %: por eso un indicio sigue "
                               "necesitando confirmarse con jornadas posteriores."),
            "jornadas_con_estos_datos": len(con_datos),
            "favoritos_caidos": {"total": len(caidos), "por_empate": sum(f["fallo_por"] == "empate" for f in caidos),
                                 "por_derrota": sum(f["fallo_por"] == "derrota" for f in caidos),
                                 "sin_ninguna_senal_de_esta_familia": sum(not f.get("tipos") for f in caidos),
                                 "sin_ninguna_senal_de_ninguna_familia": sum(not f.get("tipos") and f["avisos_contra_el_favorito"] == 0 for f in caidos)},
            "no_se_puede_mirar": cp.NO_SE_PUEDE_MIRAR, "por_hipotesis": tabla}


def evaluar_jornada(contexto, oficiales, sellado=None, intercambios=None):
    """Lo que paso en una jornada cerrada, visto con el contexto guardado antes del cierre."""
    filas = [f for f in (evaluar_partido(n, (contexto.get("partidos") or {}).get(str(n)) or {}, oficiales[n - 1]) for n in range(1, 15)) if f]
    caidos = [f for f in filas if not f["favorito_gano"]]
    nums = [f["num"] for f in caidos]
    import contexto_partidos as cp
    cuotas = [((contexto.get("partidos") or {}).get(str(n)) or {}).get("cuotas") for n in range(1, 15)]
    boletos = {}
    for estructura, par in (((contexto.get("boletos") or {}).get("por_estructura")) or {}).items():
        boletos[estructura] = {"solo_cuotas": _boleto(par["solo_cuotas"]["signos"], oficiales, nums, cuotas),
                               "experimental": _boleto(par["experimental"]["signos"], oficiales, nums, cuotas),
                               "se_apartan_en": par.get("se_apartan_en")}
        if sellado and len(sellado) == 14 and cp.estructura_de(sellado) == estructura:
            boletos[estructura]["sellado"] = _boleto(sellado, oficiales, nums, cuotas)
    return {
        "jornada": contexto.get("jornada"), "contexto_guardado_en": contexto.get("foto_tomada_en"), "cierre": contexto.get("cierre"),
        "origen": "registrado_antes_del_cierre", "hipotesis_version": contexto.get("hipotesis_version"),
        "favoritos": len(filas), "favoritos_que_fallaron": len(caidos),
        "por_empate": sum(f["fallo_por"] == "empate" for f in caidos), "por_derrota": sum(f["fallo_por"] == "derrota" for f in caidos),
        "esperado_que_fallaran": round(sum(1 - f["p_favorito"] for f in filas), 2),
        "caidos_sin_ningun_aviso": sum(f["avisos_contra_el_favorito"] == 0 for f in caidos),
        "avisados_que_ganaron": sum(f["favorito_gano"] and f["avisos_contra_el_favorito"] > 0 for f in filas),
        "partidos": filas, "boletos": boletos,
        "sellado": {"signos": sellado, "estructura": cp.estructura_de(sellado),
                    **{k: v for k, v in (_boleto(sellado, oficiales, nums, cuotas) or {}).items() if k != "signos"}}
                   if sellado and len(sellado) == 14 else None,
        "intercambios_al_mismo_precio": intercambios,
        "pronostico": evaluar_pronostico(contexto.get("pronostico_de_sorpresas"), oficiales),
    }


def _fila_vacia():
    return {"apariciones": 0, "favorito_gano": 0, "favorito_empato": 0, "favorito_perdio": 0, "esperado_que_ganara": 0.0}


def _sumar(fila, f):
    fila["apariciones"] += 1
    fila["favorito_gano" if f["favorito_gano"] else ("favorito_empato" if f["fallo_por"] == "empate" else "favorito_perdio")] += 1
    fila["esperado_que_ganara"] = round(fila["esperado_que_ganara"] + f["p_favorito"], 4)


def cola_superior(probabilidades, observado):
    """P(salir 'observado' veces o mas) si cada aparicion saliera con la probabilidad que le daban
    las cuotas. Cuenta exacta (cada aparicion con su probabilidad), sin aproximaciones."""
    dist = [1.0]
    for p in probabilidades:
        nueva = [0.0] * (len(dist) + 1)
        for k, v in enumerate(dist):
            nueva[k] += v * (1 - p)
            nueva[k + 1] += v * p
        dist = nueva
    return min(1.0, sum(dist[observado:]))


def _por_jornada(jornadas, ident):
    """Por jornada, las apariciones de una senal: [(salio lo que apuntaba, probabilidad de las cuotas)]."""
    return [[(bool(s["salio_lo_que_apuntaba"]), s["esperado"]) for f in j["partidos"] for s in f["senales"]
             if s["id"] == ident and "esperado" in s] for j in jornadas]


def _cuenta(muestra):
    return {"apariciones": len(muestra), "salio_lo_que_apuntaba": sum(o for o, _ in muestra), "esperado_por_cuotas": round(sum(q for _, q in muestra), 2)}


def _donde(jornada):
    return {"temporada": jornada.get("temporada"), "jornada": jornada.get("jornada")}


def veredicto_de(por_jornada, jornadas, total):
    """Estado de UNA hipotesis. Todo se decide en momentos fijados de antemano, asi que anadir
    jornadas nuevas no puede cambiar nada de lo ya decidido:
    - Se mira solo al cerrar la jornada en que sus apariciones llegan a 30, a 60 y a 120 (MIRADAS).
      Cada mirada usa la exigencia repartida entre todas las hipotesis y las tres miradas.
    - La primera mirada que pasa deja un INDICIO con su fecha. Ya no hay mas miradas.
    - La confirmacion es UNA prueba: las apariciones de las jornadas posteriores al indicio, hasta
      la jornada en que llegan a 30. Se calcula una vez y el veredicto queda fijado.
    - Lo que venga despues es 'seguimiento': se cuenta, pero no toca el veredicto."""
    umbral = ALFA / (total * len(MIRADAS))
    acumulado, miradas, pendientes, detectado = [], [], list(MIRADAS), None
    for k, nuevas in enumerate(por_jornada):
        acumulado = acumulado + nuevas
        tocan = [m for m in pendientes if len(acumulado) >= m]
        if not tocan:
            continue
        pendientes = [m for m in pendientes if m not in tocan]
        p = cola_superior([q for _, q in acumulado], sum(o for o, _ in acumulado))
        miradas.append({"mirada_a": tocan[-1], "al_cerrar": _donde(jornadas[k]), **_cuenta(acumulado),
                        "p_valor": round(p, 5), "umbral": round(umbral, 5), "pasa": p <= umbral})
        if p <= umbral:
            detectado = k
            break
    todas = [x for nuevas in por_jornada for x in nuevas]
    fila = {**_cuenta(todas), "nota_de_la_cuenta": "descriptiva: el total acumulado no da ningun veredicto",
            "llega_al_minimo_para_mirarla": len(todas) >= MIRADAS[0], "miradas": miradas}
    if detectado is None:
        fila["estado"] = "pocos_datos" if not miradas else ("sin_indicio" if pendientes else "sin_indicio_tras_todas_las_miradas")
        fila["proxima_mirada_a"] = pendientes[0] if pendientes else None
        return fila
    muestra, fin = [], None
    for k in range(detectado + 1, len(por_jornada)):
        muestra = muestra + por_jornada[k]
        if len(muestra) >= APARICIONES_DE_CONFIRMACION:
            fin = k
            break
    fila["indicio"] = {"detectado_al_cerrar": _donde(jornadas[detectado]), **{k: miradas[-1][k] for k in ("mirada_a", "p_valor", "umbral")}}
    if fin is None:
        fila["estado"] = "indicio_pendiente_de_confirmar"
        fila["confirmacion"] = {"veredicto": None, "apariciones_hasta_ahora": len(muestra), "hacen_falta": APARICIONES_DE_CONFIRMACION,
                                "nota": "sin veredicto hasta completar la muestra; no se adelanta ninguna cuenta"}
        return fila
    p = cola_superior([q for _, q in muestra], sum(o for o, _ in muestra))
    fila["estado"] = "confirmado_fuera_de_muestra" if p <= ALFA_DE_CONFIRMACION else "no_confirmado"
    fila["confirmacion"] = {"veredicto": fila["estado"], "fijado_al_cerrar": _donde(jornadas[fin]),
                            "muestra": {"desde": _donde(jornadas[detectado + 1]), "hasta": _donde(jornadas[fin])},
                            **_cuenta(muestra), "p_valor": round(p, 5), "umbral": ALFA_DE_CONFIRMACION,
                            "nota": "veredicto original: no se recalcula con jornadas posteriores"}
    despues = [x for nuevas in por_jornada[fin + 1:] for x in nuevas]
    fila["seguimiento_posterior"] = {**_cuenta(despues), "nota": "descriptivo: no cambia el veredicto de la confirmacion"}
    return fila


def evaluar_hipotesis(jornadas, direccionales):
    """Estado de cada hipotesis con direccion. 'jornadas' en orden cronologico.
    Ningun estado cambia nada por si solo."""
    total = len(direccionales)
    return {"hipotesis_con_direccion": total, "alfa": ALFA, "miradas_fijadas": list(MIRADAS),
            "umbral_de_cada_mirada": round(ALFA / (total * len(MIRADAS)), 5),
            "apariciones_de_confirmacion": APARICIONES_DE_CONFIRMACION, "umbral_de_confirmacion": ALFA_DE_CONFIRMACION,
            "metodo": "miradas fijadas de antemano (al llegar a 30, 60 y 120 apariciones) con la exigencia repartida entre todas las "
                      "hipotesis y las tres miradas (Bonferroni); una cola (que salga lo que apunta MAS de lo que dicen las cuotas); "
                      "cuenta exacta con la probabilidad de cada aparicion; confirmacion en una sola prueba con jornadas posteriores",
            "aviso": "Llegar al minimo no aprueba nada. Un indicio tiene que repetirse en jornadas posteriores. Aun confirmado, decide Marc.",
            "limite": "Las apariciones de una misma jornada no son del todo independientes y las cuotas ya son muy buenas: lo esperable es 'sin_indicio'.",
            "por_hipotesis": {ident: veredicto_de(_por_jornada(jornadas, ident), jornadas, total) for ident in direccionales}}


# --- Que hicieron despues los jugadores cuya ausencia se habia detectado --------------------------

def ausentes_de(contexto):
    """Los jugadores senalados antes del cierre: habituales que no jugaron el ultimo partido de
    liga y expulsados en el. [{num, lado, equipo, id, jugador, tipo}]"""
    filas = []
    for num, p in sorted((contexto.get("partidos") or {}).items(), key=lambda x: int(x[0])):
        for lado in ("local", "visitante"):
            au = ((((p.get("equipos") or {}).get(lado) or {}).get("rotacion") or {}).get("ausencias")) or {}
            base = {"num": int(num), "lado": lado, "equipo": p.get(lado)}
            filas += [{**base, "id": h.get("id"), "jugador": h.get("n"), "tipo": "habitual_ausente"} for h in au.get("habituales") or []]
            ids = au.get("expulsados_id") or []
            filas += [{**base, "id": ids[i] if i < len(ids) else None, "jugador": n, "tipo": "expulsado"} for i, n in enumerate(au.get("expulsados") or [])]
    return filas


def que_paso(ausente, convocatoria):
    """titular | suplente_que_jugo | suplente_sin_jugar | fuera_de_la_convocatoria |
    no_jugo_sin_dato_de_banquillo (ESPN no lista el banquillo de ese partido)."""
    papeles, nombres = convocatoria["jugadores"], convocatoria.get("nombres") or {}
    ident = ausente.get("id") if ausente.get("id") in papeles else next((i for i, n in nombres.items() if n and n == ausente.get("jugador")), None)
    if ident:
        return papeles[ident]
    return "fuera_de_la_convocatoria" if convocatoria.get("fiable") else "no_jugo_sin_dato_de_banquillo"


def seguir_ausencias(contexto, anterior=None, ahora=None, pedir=None, pausa=0.0):
    """Mira, cuando el partido ya se ha jugado, que hizo cada jugador senalado. Lo comprobado no
    se vuelve a pedir. Devuelve el seguimiento de la jornada, o None si no habia nadie senalado o
    si la jornada aun no ha cerrado (hasta el cierre la lista de senalados puede cambiar)."""
    import time
    from datetime import date
    import actualizar_europa as ae
    import alineaciones_equipos as al
    ausentes = ausentes_de(contexto)
    ahora = ahora or datetime.now(timezone.utc)
    try:
        cerrada = ahora >= datetime.fromisoformat(str(contexto.get("cierre")))
    except ValueError:
        cerrada = False
    if not ausentes or not cerrada:
        return None
    hoy = ahora.date()
    seg = {"jornada": contexto.get("jornada"), "contexto_guardado_en": contexto.get("foto_tomada_en"), "fuente": al.FUENTE,
           "que_es": "Que hicieron en el partido de la jornada los jugadores cuya ausencia se habia visto antes del cierre.",
           "partidos": dict((anterior or {}).get("partidos") or {})}
    for num in sorted({a["num"] for a in ausentes}):
        ya = seg["partidos"].get(str(num)) or {}
        if ya.get("estado") in ("comprobado", "sin_datos"):
            continue
        p = contexto["partidos"][str(num)]
        local = (p.get("equipos") or {}).get("local") or {}
        visitante = (p.get("equipos") or {}).get("visitante") or {}
        ficha, casa = (local, True) if local.get("codigo") and local.get("nombre_espn") else (visitante, False)
        try:
            dia = date.fromisoformat(str(p.get("fecha"))[:10])
        except ValueError:
            dia = None
        fila = {"partido": p.get("partido"), "fecha": p.get("fecha"), "estado": "pendiente"}
        if dia is None or not ficha.get("codigo") or not ficha.get("nombre_espn"):
            fila.update(estado="sin_datos", motivo="el contexto no guardo el dia o el nombre del equipo en la fuente")
        elif hoy > dia and pedir:
            busca = {"fecha": dia.isoformat(), "codigo": ficha["codigo"], "casa": casa, "equipo": ficha["nombre_espn"]}
            marcadores, evento = {}, None
            try:
                for d in al._dias_cerca(busca["fecha"]):
                    datos = pedir(f"{ae.BASE}/site/v2/sports/soccer/{busca['codigo']}/scoreboard", {"dates": d.replace("-", "")})
                    marcadores.setdefault(busca["codigo"], {})[d] = al.eventos_de_marcador(datos)
                    time.sleep(pausa)
                    evento = al.buscar_evento(marcadores, busca, d)
                    if evento:
                        break
                conv = al.convocatoria_de(pedir(f"{ae.BASE}/site/v2/sports/soccer/{busca['codigo']}/summary", {"event": evento})) if evento else None
            except Exception as e:
                conv, fila["motivo"] = None, f"fallo de la fuente: {e}"
            if conv and conv["terminado"]:
                equipos = {}
                for lado, f in (("local", local), ("visitante", visitante)):
                    suyos = [a for a in ausentes if a["num"] == num and a["lado"] == lado]
                    c = conv["equipos"].get(f.get("nombre_espn"))
                    if suyos:
                        equipos[lado] = {"equipo": p.get(lado), "convocatoria_fiable": bool(c and c["fiable"]),
                                         "jugadores": [{"jugador": a["jugador"], "tipo": a["tipo"], "que_paso": que_paso(a, c) if c else "sin_datos"} for a in suyos]}
                fila.update(estado="comprobado", evento=evento, comprobado_en=hoy.isoformat(), equipos=equipos)
                fila.pop("motivo", None)
            elif (hoy - dia).days > DIAS_DE_ESPERA:
                fila.update(estado="sin_datos", motivo=fila.get("motivo") or "la fuente no dio la alineacion del partido en una semana")
        seg["partidos"][str(num)] = fila
    return seg


def resumen_de_seguimientos(seguimientos):
    """De todos los jugadores senalados y ya comprobados, que hicieron. Por tipo de aviso."""
    tabla, jornadas = {}, []
    for (temporada, jornada), seg in sorted((seguimientos or {}).items(), key=lambda x: (x[0][0], str((x[1] or {}).get("contexto_guardado_en") or ""))):
        estados = [p.get("estado") for p in (seg.get("partidos") or {}).values()]
        jornadas.append({"temporada": temporada, "jornada": jornada, "partidos_con_ausentes": len(estados),
                         "comprobados": estados.count("comprobado"), "pendientes": estados.count("pendiente"), "sin_datos": estados.count("sin_datos")})
        for p in (seg.get("partidos") or {}).values():
            for e in (p.get("equipos") or {}).values():
                for j in e.get("jugadores") or []:
                    fila = tabla.setdefault(j["tipo"], {"senalados": 0})
                    fila["senalados"] += 1
                    fila[j["que_paso"]] = fila.get(j["que_paso"], 0) + 1
    return {"que_es": "Lo que hicieron en el partido siguiente los jugadores senalados antes del cierre. Mide cuanto vale 'no jugo el ultimo "
                      "partido' como aviso de baja.",
            "categorias": ["titular", "suplente_que_jugo", "suplente_sin_jugar", "fuera_de_la_convocatoria", "no_jugo_sin_dato_de_banquillo", "sin_datos"],
            "fiabilidad": "'fuera_de_la_convocatoria' solo se dice cuando la fuente lista el banquillo de ese partido; si no, 'no_jugo_sin_dato_de_banquillo'.",
            "por_tipo": tabla, "jornadas": jornadas}


def acumular(jornadas):
    """Tabla por senal y papel, con dos filas de referencia: todos los favoritos y los que no
    tenian ningun aviso en contra. Otra por CAUSA (cada causa de cada equipo, una vez por
    partido). Y la cuenta de los boletos por estructura."""
    senales = {"todos_los_favoritos": _fila_vacia(), "sin_ningun_aviso_contra_el_favorito": _fila_vacia()}
    boletos, causas = {}, {}
    for j in jornadas:
        for f in j["partidos"]:
            _sumar(senales["todos_los_favoritos"], f)
            if f["avisos_contra_el_favorito"] == 0:
                _sumar(senales["sin_ningun_aviso_contra_el_favorito"], f)
            for s in f["senales"]:
                fila = senales.setdefault(f"{s['id']}|{s['papel']}", {**_fila_vacia(), "salio_lo_que_apuntaba": 0, "esperado_que_saliera": 0.0})
                _sumar(fila, f)
                if "esperado" in s:
                    fila["salio_lo_que_apuntaba"] += s["salio_lo_que_apuntaba"]
                    fila["esperado_que_saliera"] = round(fila["esperado_que_saliera"] + s["esperado"], 4)
            for causa, _lado, papel in sorted({(s["causa"], s["lado"] or "", s["papel"]) for s in f["senales"]}):
                _sumar(causas.setdefault(f"{causa}|{papel}", _fila_vacia()), f)      # una vez por equipo y causa
        for estructura, b in j["boletos"].items():
            t = boletos.setdefault(estructura, {"jornadas": 0, "aciertos_solo_cuotas": 0, "aciertos_experimental": 0,
                                                "sorpresas": 0, "sorpresas_cubiertas_solo_cuotas": 0, "sorpresas_cubiertas_experimental": 0,
                                                "p14_solo_cuotas": 0.0, "p14_experimental": 0.0, "catorces_solo_cuotas": 0, "catorces_experimental": 0,
                                                "jornadas_con_sellado": 0, "aciertos_sellado": 0, "sorpresas_cubiertas_sellado": 0,
                                                "p14_sellado": 0.0, "catorces_sellado": 0})
            if not b.get("solo_cuotas") or not b.get("experimental"):
                continue
            t["jornadas"] += 1
            t["sorpresas"] += b["solo_cuotas"]["sorpresas"]
            if b.get("sellado"):
                t["jornadas_con_sellado"] += 1
            for quien in ("solo_cuotas", "experimental") + (("sellado",) if b.get("sellado") else ()):
                t[f"aciertos_{quien}"] += b[quien]["aciertos"]
                t[f"sorpresas_cubiertas_{quien}"] += b[quien]["sorpresas_cubiertas"]
                t[f"catorces_{quien}"] += bool(b[quien]["catorce"])
                t[f"p14_{quien}"] = round(t[f"p14_{quien}"] + (b[quien]["p14_antes_del_cierre"] or 0.0), 6)
    for fila in list(senales.values()) + list(causas.values()):
        fila["llega_al_minimo_para_mirarla"] = fila["apariciones"] >= MINIMO_APARICIONES
    return {"senales": senales, "causas": causas, "boletos": boletos}


def oficiales_de(jornada, contexto, directorio=None):
    """Los 14 signos oficiales si esa jornada esta cerrada y sus equipos son los del contexto."""
    import cronologia_jornadas as cj
    datos = _json(Path(directorio or JORNADAS) / f"jornada_{jornada}.json", {}) or {}
    partidos = sorted((p for p in datos.get("partidos") or [] if isinstance(p.get("num"), int) and p["num"] <= 14), key=lambda p: p["num"])
    oficiales = [p.get("signo_oficial") for p in partidos]
    if datos.get("estado") != "cerrada" or len(partidos) != 14 or any(o not in S for o in oficiales):
        return None
    for p in partidos:
        c = (contexto.get("partidos") or {}).get(str(p["num"])) or {}
        if not (cj.mismo_equipo(c.get("local"), p.get("local")) and cj.mismo_equipo(c.get("visitante"), p.get("visitante"))):
            return None      # el mismo numero de otra temporada
    return oficiales


def sellado_de(jugadas, temporada, jornada):
    for j in reversed((jugadas or {}).get("jugadas") or []):
        if j.get("jornada") == jornada and j.get("temporada") == temporada and len(j.get("signos") or []) == 14:
            return list(j["signos"])
    return None


def construir(directorio_fotos=None, directorio_jornadas=None, jugadas=None, ahora=None, marcador=None, seguimientos=None):
    ahora = ahora or datetime.now(timezone.utc)
    evaluadas, pendientes = [], []
    for ruta in sorted(Path(directorio_fotos or FOTOS).glob("*/jornada_*.json")):
        contexto = _json(ruta, {}) or {}
        if not contexto.get("foto_tomada_en") or not contexto.get("partidos"):
            continue
        temporada = ruta.parent.name
        oficiales = oficiales_de(contexto.get("jornada"), contexto, directorio_jornadas)
        if not oficiales:
            pendientes.append({"temporada": temporada, "jornada": contexto.get("jornada")})
            continue
        evaluadas.append({"temporada": temporada, **evaluar_jornada(contexto, oficiales, sellado_de(jugadas, temporada, contexto.get("jornada")),
                                                                      intercambios_de(marcador, temporada, contexto.get("jornada")))})
    evaluadas.sort(key=lambda j: (j["temporada"], str(j.get("cierre") or "")))
    import contexto_partidos as cp
    direccionales = sorted(i for i, (efecto, _) in cp.HIPOTESIS.items() if efecto != "sin_direccion")
    return {
        "version": 1, "actualizado_en": ahora.replace(microsecond=0).isoformat(),
        "que_es": "Lo aprendido de las jornadas cerradas con el contexto guardado antes del cierre. SOLO INFORMA.",
        "criterio": CRITERIO, "minimo_de_apariciones": MINIMO_APARICIONES,
        "jornadas_evaluadas": len(evaluadas), "jornadas_con_contexto_sin_cerrar": pendientes,
        "acumulado": acumular(evaluadas), "hipotesis": evaluar_hipotesis(evaluadas, direccionales),
        "tipos_de_sorpresa": evaluar_tipos(evaluadas), "pronostico_de_sorpresas": acumular_pronosticos(evaluadas),
        "ausencias_despues": resumen_de_seguimientos(seguimientos), "jornadas": evaluadas,
        "retrospectivo": {"jornadas": [], "nota": "Vacio. Aqui irian, aparte, los analisis hechos con datos reconstruidos despues del cierre."},
        "intercambios": "Los intercambios al mismo precio los mide decisiones_boleto.py (marcador_decisiones.json); aqui se copia su saldo por jornada.",
    }


def actualizar_seguimientos(directorio_fotos=None, directorio=None, ahora=None, pedir=None, pausa=0.25):
    """Pone al dia el seguimiento de cada jornada con contexto guardado. Devuelve {(temporada, jornada): seguimiento}."""
    salida = {}
    for ruta in sorted(Path(directorio_fotos or FOTOS).glob("*/jornada_*.json")):
        contexto = _json(ruta, {}) or {}
        if not contexto.get("foto_tomada_en"):
            continue
        destino = Path(directorio or SEGUIMIENTO) / ruta.parent.name / ruta.name
        anterior = _json(destino, None)
        seg = seguir_ausencias(contexto, anterior, ahora, pedir, pausa)
        if seg is None:
            continue
        if seg.get("partidos") != (anterior or {}).get("partidos"):
            destino.parent.mkdir(parents=True, exist_ok=True)
            destino.write_text(json.dumps(seg, ensure_ascii=False, indent=1) + "\n", encoding="utf-8", newline="\n")
        salida[(ruta.parent.name, contexto.get("jornada"))] = seg
    return salida


def main():
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    try:
        import actualizar_europa as ae
        seguimientos = actualizar_seguimientos(pedir=ae._pedir, pausa=ae.PAUSA_S)
    except Exception as e:                      # sin red el aprendizaje sigue con lo que ya habia
        print(f"  seguimiento de ausencias: {e}")
        seguimientos = actualizar_seguimientos()
    salida = construir(jugadas=_json(JUGADAS, {}), marcador=_json(DATA / "memoria_ia" / "marcador_decisiones.json", {}), seguimientos=seguimientos)
    a = salida["ausencias_despues"]
    print(f"Seguimiento de ausentes: {sum(j['comprobados'] for j in a['jornadas'])} partidos comprobados, "
          f"{sum(j['pendientes'] for j in a['jornadas'])} pendientes de jugarse o de que la fuente los publique.")
    SALIDA.write_text(json.dumps(salida, ensure_ascii=False, indent=1) + "\n", encoding="utf-8", newline="\n")
    print(f"Aprendizaje del contexto: {salida['jornadas_evaluadas']} jornadas cerradas con contexto previo, "
          f"{len(salida['jornadas_con_contexto_sin_cerrar'])} esperando resultados.")
    for j in salida["jornadas"][-1:]:
        print(f"  J{j['jornada']}: fallaron {j['favoritos_que_fallaron']} de {j['favoritos']} favoritos ({j['por_empate']} por empate, "
              f"{j['por_derrota']} por derrota); {j['caidos_sin_ningun_aviso']} sin ningun aviso; {j['avisados_que_ganaron']} avisados que ganaron.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
