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
2. Hay 14 hipotesis con direccion mirandose a la vez. Si se mira cada una al 5 %, alguna parecera
   buena por puro azar. Por eso la exigencia se reparte entre todas (Holm-Bonferroni sobre las 14,
   se hayan podido mirar o no).
3. La que pase eso es solo un INDICIO. Tiene que volver a salir en las jornadas POSTERIORES al dia
   en que se detecto (fuera de muestra), con otras MINIMO_APARICIONES apariciones nuevas.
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
CRITERIO = (f"Prerregistrado el 22/12/2026: una senal no se mira con menos de {MINIMO_APARICIONES} apariciones registradas antes del "
            "cierre, y llegar a ese minimo no aprueba nada. Se compara lo que salio con lo que decian las cuotas (esperado), repartiendo "
            f"la exigencia del {round(ALFA * 100)} % entre todas las hipotesis con direccion (Holm-Bonferroni). Lo que pase es un indicio "
            f"que tiene que repetirse en jornadas posteriores, con otras {MINIMO_APARICIONES} apariciones. El boleto experimental se compara "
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
            "desconocido": len(c.get("desconocido") or [])}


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


def holm(p_valores, total, alfa=ALFA):
    """Holm-Bonferroni: de menor a mayor, el k-esimo pasa si p <= alfa / (total - k) y han pasado
    todos los anteriores. 'total' son TODAS las hipotesis que se estan mirando, tambien las que
    aun no tienen datos (cuentan como p = 1). Devuelve {clave: (umbral, pasa)}."""
    salida, sigue = {}, True
    for k, (clave, p) in enumerate(sorted(p_valores.items(), key=lambda x: (x[1], x[0]))):
        umbral = alfa / max(1, total - k)
        sigue = sigue and p <= umbral
        salida[clave] = (umbral, sigue)
    return salida


def _muestras(jornadas):
    """Por senal con direccion: lista de (salio lo que apuntaba, probabilidad que le daban las cuotas)."""
    m = {}
    for j in jornadas:
        for f in j["partidos"]:
            for s in f["senales"]:
                if "esperado" in s:
                    m.setdefault(s["id"], []).append((bool(s["salio_lo_que_apuntaba"]), s["esperado"]))
    return m


def _contraste(muestras, total):
    """p-valor de cada senal que llega al minimo, y si pasa repartiendo la exigencia entre 'total'."""
    p = {i: cola_superior([q for _, q in v], sum(o for o, _ in v)) for i, v in muestras.items() if len(v) >= MINIMO_APARICIONES}
    corte = holm(p, total)
    return {i: {"p_valor": round(p[i], 5), "umbral_corregido": round(corte[i][0], 5), "pasa": corte[i][1]} for i in p}


def evaluar_hipotesis(jornadas, direccionales):
    """Estado de cada hipotesis con direccion. 'jornadas' en orden cronologico.
    pocos_datos -> sin_indicio | indicio_pendiente_de_confirmar -> no_confirmado | confirmado_fuera_de_muestra.
    Ningun estado cambia nada por si solo."""
    total = len(direccionales)
    detectado = {}                       # senal -> (indice de la jornada en que paso por primera vez, su contraste)
    for k in range(len(jornadas)):
        for ident, c in _contraste(_muestras(jornadas[:k + 1]), total).items():
            if c["pasa"] and ident not in detectado:
                detectado[ident] = (k, c)
    todas, ahora = _muestras(jornadas), _contraste(_muestras(jornadas), total)
    indicios = len(detectado)
    salida = {}
    for ident in direccionales:
        v = todas.get(ident, [])
        fila = {"apariciones": len(v), "salio_lo_que_apuntaba": sum(o for o, _ in v), "esperado_por_cuotas": round(sum(q for _, q in v), 2),
                "llega_al_minimo_para_mirarla": len(v) >= MINIMO_APARICIONES, "contraste": ahora.get(ident)}
        if len(v) < MINIMO_APARICIONES:
            fila["estado"] = "pocos_datos"
        elif ident not in detectado:
            fila["estado"] = "sin_indicio"
        else:
            k, c = detectado[ident]
            despues = _muestras(jornadas[k + 1:]).get(ident, [])
            fuera = {"detectado_en": {"temporada": jornadas[k].get("temporada"), "jornada": jornadas[k].get("jornada"), **c},
                     "apariciones_posteriores": len(despues), "salio_lo_que_apuntaba": sum(o for o, _ in despues),
                     "esperado_por_cuotas": round(sum(q for _, q in despues), 2)}
            if len(despues) < MINIMO_APARICIONES:
                fila["estado"] = "indicio_pendiente_de_confirmar"
            else:
                p = cola_superior([q for _, q in despues], fuera["salio_lo_que_apuntaba"])
                fuera["p_valor"], fuera["umbral"] = round(p, 5), round(ALFA / indicios, 5)
                fila["estado"] = "confirmado_fuera_de_muestra" if p <= ALFA / indicios else "no_confirmado"
            fila["fuera_de_muestra"] = fuera
        salida[ident] = fila
    return {"hipotesis_con_direccion": total, "alfa": ALFA, "metodo": "Holm-Bonferroni sobre todas las hipotesis con direccion; una cola "
            "(que salga lo que apunta MAS de lo que dicen las cuotas); cuenta exacta con la probabilidad de cada aparicion",
            "aviso": "Llegar al minimo no aprueba nada. Un indicio tiene que repetirse en jornadas posteriores. Aun confirmado, decide Marc.",
            "limite": "Las apariciones de una misma jornada no son del todo independientes y las cuotas ya son muy buenas: lo esperable es 'sin_indicio'.",
            "por_hipotesis": salida}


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


def construir(directorio_fotos=None, directorio_jornadas=None, jugadas=None, ahora=None, marcador=None):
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
        "acumulado": acumular(evaluadas), "hipotesis": evaluar_hipotesis(evaluadas, direccionales), "jornadas": evaluadas,
        "retrospectivo": {"jornadas": [], "nota": "Vacio. Aqui irian, aparte, los analisis hechos con datos reconstruidos despues del cierre."},
        "intercambios": "Los intercambios al mismo precio los mide decisiones_boleto.py (marcador_decisiones.json); aqui se copia su saldo por jornada.",
    }


def main():
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    salida = construir(jugadas=_json(JUGADAS, {}), marcador=_json(DATA / "memoria_ia" / "marcador_decisiones.json", {}))
    SALIDA.write_text(json.dumps(salida, ensure_ascii=False, indent=1) + "\n", encoding="utf-8", newline="\n")
    print(f"Aprendizaje del contexto: {salida['jornadas_evaluadas']} jornadas cerradas con contexto previo, "
          f"{len(salida['jornadas_con_contexto_sin_cerrar'])} esperando resultados.")
    for j in salida["jornadas"][-1:]:
        print(f"  J{j['jornada']}: fallaron {j['favoritos_que_fallaron']} de {j['favoritos']} favoritos ({j['por_empate']} por empate, "
              f"{j['por_derrota']} por derrota); {j['caidos_sin_ningun_aviso']} sin ningun aviso; {j['avisados_que_ganaron']} avisados que ganaron.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
