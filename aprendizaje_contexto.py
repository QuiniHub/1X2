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

CRITERIO, escrito antes de ver un solo resultado: con menos de MINIMO_APARICIONES apariciones
de una senal no se dice nada de ella. Y con mas, este fichero SOLO INFORMA: no cambia ninguna
probabilidad ni ninguna regla. Eso lo decide Marc.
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
CRITERIO = (f"Prerregistrado el 22/12/2026: una senal no se valora con menos de {MINIMO_APARICIONES} apariciones registradas antes del "
            "cierre. Se compara lo que hizo el favorito con lo que decian las cuotas (esperado). El boleto experimental se compara con "
            "el de solo cuotas a igual estructura: aciertos y sorpresas cubiertas. Nada de esto cambia el motor ni el boleto por si solo.")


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
    senales = [{"id": s["id"], "lado": s.get("lado"), "papel": papel_de(s, fav),
                **({"salio_lo_que_apuntaba": oficial in s["a_favor_de"], "esperado": round(sum(q[g] for g in s["a_favor_de"]), 4)}
                   if s.get("a_favor_de") else {})} for s in c.get("senales") or []]
    return {"num": num, "partido": c.get("partido"), "favorito": fav, "p_favorito": q[fav], "resultado": oficial,
            "favorito_gano": oficial == fav, "fallo_por": None if oficial == fav else ("empate" if oficial == "X" else "derrota"),
            "senales": senales, "avisos_contra_el_favorito": sum(s["papel"] == "contra_el_favorito" for s in senales),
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


def acumular(jornadas):
    """Tabla por senal y papel, con dos filas de referencia: todos los favoritos y los que no
    tenian ningun aviso en contra. Y la cuenta de los boletos por estructura."""
    senales = {"todos_los_favoritos": _fila_vacia(), "sin_ningun_aviso_contra_el_favorito": _fila_vacia()}
    boletos = {}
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
    for fila in senales.values():
        fila["se_puede_valorar"] = fila["apariciones"] >= MINIMO_APARICIONES
    return {"senales": senales, "boletos": boletos}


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
    return {
        "version": 1, "actualizado_en": ahora.replace(microsecond=0).isoformat(),
        "que_es": "Lo aprendido de las jornadas cerradas con el contexto guardado antes del cierre. SOLO INFORMA.",
        "criterio": CRITERIO, "minimo_de_apariciones": MINIMO_APARICIONES,
        "jornadas_evaluadas": len(evaluadas), "jornadas_con_contexto_sin_cerrar": pendientes,
        "acumulado": acumular(evaluadas), "jornadas": evaluadas,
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
