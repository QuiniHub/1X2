"""Que se vio, que se dejo fuera y que habria costado cubrirlo: registro ANTES del cierre.

Por que existe (Marc, 11/12/2026, sobre una propuesta externa: "¿esto lo hace la web?").
La foto pre-cierre guarda lo que dijo la web, pero no el boleto que de verdad se va a
jugar ni, signo a signo, lo que ese boleto deja fuera. Sin eso, al cerrar la jornada no
se puede distinguir "la vimos y no la pagamos" de "cubrirla habria costado otro acierto".

Que guarda `registrar` (antes del cierre; despues se niega):
  - el boleto acordado, el pleno y el Elige 8 (este se evalua aparte);
  - por cada signo dejado fuera con 20 % o mas en las cuotas: las cuotas del partido, si
    estaba nombrado (por la web o a mano, con su motivo de futbol, fuente y hora), cuantas
    bajas tenia cada equipo, y el cambio AL MISMO PRECIO que lo habria cubierto: que
    signo entra, de que partido sale otro y cuanto mueve la probabilidad de 14.

Que hace `evaluar` cuando hay resultados: dice si el signo dejado fuera salio y que
habria hecho ese cambio con el boleto real: aciertos ganados, aciertos perdidos y si
habria dado los 14.

SOLO ARCHIVO Y MEDIDA. No toca probabilidades ni signos.

PREGUNTA ESCRITA ANTES DE TENER DATOS (11/12/2026): los cambios al mismo precio para
cubrir un signo NOMBRADO, ¿ganan mas aciertos de los que pierden? Se mira con 30 cambios
nombrados evaluados. Si ganan al menos 20 de 30 (binomial p = 0,049), se propone a Marc
aplicarlos; con cualquier otro resultado se sigue colocando por probabilidad. Es UNA
pregunta; los cambios no nombrados son descripcion.
"""
import argparse
import json
import sys
from datetime import datetime, timezone
from pathlib import Path

import revisar_boleto as rb

ROOT = Path(__file__).resolve().parent
DATA = ROOT / "data"
DIR_REGISTROS = DATA / "memoria_ia" / "decisiones_boleto"
MARCADOR = DATA / "memoria_ia" / "marcador_decisiones.json"
PREDICCION = DATA / "predicciones" / "ultima_prediccion.json"
FOTOS = DATA / "backtesting" / "pre_cierre"
S = ("1", "X", "2")
UMBRAL_ALTERNATIVA = 0.20
CRITERIO = {
    "escrito_el": "2026-12-11",
    "pregunta": "Los cambios al mismo precio para cubrir un signo NOMBRADO, ¿ganan mas aciertos de los que pierden?",
    "cuando": "con 30 cambios nombrados evaluados (los que no mueven ningun acierto no cuentan)",
    "decision": {"proponerlo_a_marc": "ganan al menos 20 de 30 (binomial p = 0,049)",
                 "seguir_por_probabilidad": "cualquier otro resultado"},
}


def _json(ruta, defecto=None):
    try:
        return json.loads(Path(ruta).read_text(encoding="utf-8"))
    except Exception:
        return defecto


def _hora(texto):
    try:
        h = datetime.fromisoformat(str(texto).replace("Z", "+00:00"))
        return h if h.tzinfo else h.replace(tzinfo=timezone.utc)
    except Exception:
        return None


def _p14(signos, probs):
    p = 1.0
    for s, q in zip(signos, probs):
        p *= sum(q[c] for c in s)
    return p


def partidos_y_consenso(prediccion):
    partidos = {p["num"]: p for p in prediccion.get("partidos") or [] if isinstance(p.get("num"), int) and 1 <= p["num"] <= 14}
    return partidos, [rb.probs_mercado(partidos[n])[0] if n in partidos else None for n in range(1, 15)]


def cuotas_reales(prediccion):
    """(14 ternas, fuente) de la columna real de Losilla para la jornada publicada, o
    (None, motivo). Es la vara de la tarjeta 'A por 14'; el consenso es la del revisor."""
    try:
        import optimizador_boleto as ob
        import publicar_optimizador_boleto as pub
        datos = ob.datos_jornada_actual()
        if datos.get("jornada") != prediccion.get("jornada"):
            return None, "consenso (las cuotas publicadas son de otra jornada)"
        cuotas, fuente = pub.probabilidades_de_referencia(datos)
        return (cuotas, fuente) if str(fuente).startswith("cuotas") else (None, "consenso (sin cuotas reales completas)")
    except Exception as exc:
        return None, f"consenso (sin cuotas reales: {type(exc).__name__})"


def _bajas(prediccion, num, lado):
    ficha = ((((prediccion.get("disponibilidad") or {}).get("partidos") or {}).get(str(num)) or {}).get(lado)) or {}
    return ficha.get("bajas_seguras") if ficha.get("fuente_bajas") not in (None, "sin_fuente") else None


def construir_registro(signos, prediccion, notas=None, elige8=None, pleno=None, corte=None, ahora=None,
                       cuotas=None, origen="acordado_en_chat"):
    """notas: {(num, signo): {"motivo", "fuente"}} para lo nombrado a mano."""
    ahora = ahora or datetime.now(timezone.utc)
    signos = rb.normalizar_signos(signos)
    notas = notas or {}
    partidos, consenso = partidos_y_consenso(prediccion)
    if cuotas is None:
        cuotas, fuente = cuotas_reales(prediccion)
    else:
        fuente = "cuotas (dadas por quien llama)"
    vara = cuotas or consenso
    nombrada_web = prediccion.get("sorpresa_nombrada") or {}
    dejados = []
    for n in range(1, 15):
        if n not in partidos or vara[n - 1] is None or len(signos[n - 1]) >= 3:
            continue
        for s in S:
            if s in signos[n - 1] or vara[n - 1][s] < UMBRAL_ALTERNATIVA:
                continue
            nota = notas.get((n, s)) or {}
            de_la_web = nombrada_web.get("num") == n and nombrada_web.get("signo") == s
            cambio = rb.cambio_mismo_precio(signos, partidos, n, s)
            fila = {
                "num": n, "partido": f"{partidos[n].get('local')} - {partidos[n].get('visitante')}",
                "jugado": signos[n - 1], "dejado_fuera": s,
                "cuotas": {k: round(v * 100, 1) for k, v in vara[n - 1].items()},
                "nombrado": bool(nota) or de_la_web,
                "nombrado_por": ("claude" if nota else "") + ("+web" if nota and de_la_web else "web" if de_la_web else ""),
                "bajas_seguras": {"local": _bajas(prediccion, n, "local"), "visitante": _bajas(prediccion, n, "visitante")},
            }
            if nota:
                fila["motivo"] = nota.get("motivo")
                fila["fuente_motivo"] = nota.get("fuente")
            if de_la_web:
                fila["senales_web"] = [x.get("texto") for x in nombrada_web.get("senales") or []]
            if cambio:
                fila["cambio_mismo_precio"] = {
                    "entra": s, "donante": cambio["donante"],
                    "partido_donante": f"{partidos[cambio['donante']].get('local')} - {partidos[cambio['donante']].get('visitante')}",
                    "sale": cambio["signo_que_sale"], "signos": cambio["signos"],
                    "p14_antes": round(_p14(signos, vara), 6), "p14_despues": round(_p14(cambio["signos"], vara), 6),
                }
            else:
                fila["cambio_mismo_precio"] = None      # no hay otra casilla del mismo tamano de la que quitar
            dejados.append(fila)
    columnas = 1
    for s in signos:
        columnas *= len(s)
    return {
        "version": "1.0",
        "jornada": prediccion.get("jornada"),
        "guardado_en": ahora.replace(microsecond=0).isoformat(),
        "corte_utc": corte.isoformat() if corte else None,
        "antes_del_cierre": bool(corte and ahora < corte),
        "origen": origen,
        "prediccion_generada_en": prediccion.get("generado_en"),
        "fuente_probabilidad": fuente,
        "disponibilidad_leida_en": ((prediccion.get("disponibilidad") or {}).get("generado_en")),
        "boleto": {"signos": signos, "columnas": columnas, "coste_eur": round(columnas * rb.PRECIO_APUESTA, 2),
                   "p14": round(_p14(signos, vara), 6), "pleno15": pleno},
        "elige8": {"partidos": sorted(elige8), "nota": "se evalua aparte; no entra en la comparacion de la Quiniela"} if elige8 else None,
        "criterio": CRITERIO,
        "dejados_fuera": dejados,
    }


def evaluar(registro, oficiales):
    """Que habria hecho cada cambio con el boleto real. oficiales: 14 signos."""
    signos = registro["boleto"]["signos"]
    aciertos = sum(1 for s, o in zip(signos, oficiales) if o in s)
    filas = []
    for d in registro.get("dejados_fuera") or []:
        salio = oficiales[d["num"] - 1] == d["dejado_fuera"]
        fila = {"num": d["num"], "partido": d["partido"], "dejado_fuera": d["dejado_fuera"], "nombrado": d["nombrado"], "salio": salio}
        c = d.get("cambio_mismo_precio")
        if c:
            pierde = oficiales[c["donante"] - 1] == c["sale"]
            con_cambio = sum(1 for s, o in zip(c["signos"], oficiales) if o in s)
            fila.update({"donante": c["donante"], "sale": c["sale"], "gana_un_acierto": salio, "pierde_un_acierto": pierde,
                         "saldo": int(salio) - int(pierde), "aciertos_con_cambio": con_cambio,
                         "habria_dado_14": con_cambio == 14 and aciertos < 14,
                         "habria_quitado_el_14": aciertos == 14 and con_cambio < 14})
        filas.append(fila)
    nombrados = [f for f in filas if f["nombrado"]]
    return {
        "jornada": registro.get("jornada"), "antes_del_cierre": registro.get("antes_del_cierre"),
        "aciertos_del_boleto": aciertos, "oficiales": list(oficiales),
        "nombrados_que_salieron": [f"P{f['num']} {f['dejado_fuera']}" for f in nombrados if f["salio"]],
        "vistas_y_no_pagadas": sum(1 for f in nombrados if f["salio"]),
        "salieron_sin_nombrar": [f"P{f['num']} {f['dejado_fuera']}" for f in filas if f["salio"] and not f["nombrado"]],
        "cambios": filas,
    }


def resumen(evaluaciones):
    """Solo cuentan los registros hechos antes del cierre."""
    validas = [e for e in evaluaciones if e.get("antes_del_cierre")]
    def cuenta(filtro):
        cambios = [c for e in validas for c in e["cambios"] if "saldo" in c and filtro(c)]
        return {"cambios": len(cambios), "ganan": sum(1 for c in cambios if c["saldo"] > 0),
                "pierden": sum(1 for c in cambios if c["saldo"] < 0), "igual": sum(1 for c in cambios if c["saldo"] == 0),
                "habrian_dado_14": sum(1 for c in cambios if c.get("habria_dado_14"))}
    nombrados = cuenta(lambda c: c["nombrado"])
    decisivos = nombrados["ganan"] + nombrados["pierden"]
    return {
        "jornadas": len(validas),
        "vistas_y_no_pagadas": sum(e["vistas_y_no_pagadas"] for e in validas),
        "cambios_nombrados": nombrados,
        "cambios_sin_nombrar": cuenta(lambda c: not c["nombrado"]),
        "criterio": CRITERIO,
        "estado": ("midiendo: %d de 30 cambios nombrados que mueven aciertos" % decisivos) if decisivos < 30
                  else ("proponerlo_a_marc" if nombrados["ganan"] >= 20 else "seguir_por_probabilidad"),
    }


def ruta_registro(temporada, jornada):
    return DIR_REGISTROS / str(temporada) / f"jornada_{jornada}.json"


def construir_marcador():
    """Evalua todos los registros cuya jornada este cerrada y sea la misma jornada real."""
    import cronologia_jornadas as cj
    evaluaciones = []
    for ruta in sorted(DIR_REGISTROS.glob("*/jornada_*.json")):
        reg = _json(ruta, {}) or {}
        jor = _json(DATA / "jornadas" / f"jornada_{reg.get('jornada')}.json", {}) or {}
        partidos = sorted([p for p in jor.get("partidos") or [] if isinstance(p.get("num"), int) and p["num"] <= 14], key=lambda p: p["num"])
        oficiales = [p.get("signo_oficial") for p in partidos]
        if jor.get("estado") != "cerrada" or len(partidos) != 14 or any(o not in S for o in oficiales):
            continue
        # El numero no identifica la jornada: los equipos tienen que ser los del registro.
        nombres = [f"{p.get('local')} - {p.get('visitante')}" for p in partidos]
        propios = {d["num"]: d["partido"] for d in reg.get("dejados_fuera") or []}
        if any(not all(cj.mismo_equipo(a, b) for a, b in zip(propios[n].split(" - "), nombres[n - 1].split(" - "))) for n in propios):
            continue
        evaluaciones.append({**evaluar(reg, oficiales), "temporada": ruta.parent.name, "guardado_en": reg.get("guardado_en")})
    return {"version": "1.0", "actualizado_en": datetime.now(timezone.utc).replace(microsecond=0).isoformat(),
            "aviso": "Solo medida: que habria pasado al cubrir lo que el boleto real dejo fuera, al mismo precio.",
            "resumen": resumen(evaluaciones), "jornadas": evaluaciones}


def _parsear_nota(texto):
    num, signo, resto = texto.split(":", 2)
    motivo, _, fuente = resto.partition("|")
    return (int(num), signo.strip().upper()), {"motivo": motivo.strip(), "fuente": fuente.strip() or None}


def main(argv=None):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    ap = argparse.ArgumentParser(description="Registro de lo que el boleto deja fuera (antes del cierre) y su medida")
    sub = ap.add_subparsers(dest="orden")
    r = sub.add_parser("registrar")
    r.add_argument("signos")
    r.add_argument("--nota", action="append", default=[], help='lo nombrado a mano: 6:X:"motivo|fuente"')
    r.add_argument("--elige8", default="")
    r.add_argument("--pleno", default=None)
    r.add_argument("--origen", default="acordado_en_chat")
    sub.add_parser("marcador")
    args = ap.parse_args(argv)
    if args.orden == "registrar":
        import marcador_meta_14 as mm
        prediccion = _json(PREDICCION, {}) or {}
        n = prediccion.get("jornada")
        snap = _json(FOTOS / f"jornada_{n}.json", {}) or {}
        corte = mm.corte_de(snap, _json(DATA / "jornadas" / f"jornada_{n}.json", {}) or {})
        ahora = datetime.now(timezone.utc)
        if not corte or ahora >= corte or snap.get("jornada") != n:
            print("NO SE REGISTRA: la jornada ya ha cerrado o no hay foto de esta jornada. Un registro posterior no mide nada.")
            return 1
        reg = construir_registro(args.signos, prediccion, dict(_parsear_nota(x) for x in args.nota),
                                 [int(x) for x in args.elige8.split(",") if x.strip()], args.pleno, corte, ahora, origen=args.origen)
        ruta = ruta_registro(snap.get("temporada"), n)
        ruta.parent.mkdir(parents=True, exist_ok=True)
        ruta.write_text(json.dumps(reg, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        print(f"Registro J{n} guardado ({reg['guardado_en']}, corte {reg['corte_utc']}): {len(reg['dejados_fuera'])} signos dejados fuera, "
              f"{sum(1 for d in reg['dejados_fuera'] if d['nombrado'])} nombrados. Vara: {reg['fuente_probabilidad']}.")
        for d in reg["dejados_fuera"]:
            c = d.get("cambio_mismo_precio")
            print(f"  P{d['num']} {d['partido']}: fuera {d['dejado_fuera']} ({d['cuotas'][d['dejado_fuera']]} %)"
                  + (" [NOMBRADO]" if d["nombrado"] else "")
                  + (f" | cubrirlo: sale {c['sale']} de P{c['donante']}; 14: {c['p14_antes'] * 100:.3f} % -> {c['p14_despues'] * 100:.3f} %" if c else " | sin cambio posible al mismo precio"))
        return 0
    marcador = construir_marcador()
    MARCADOR.write_text(json.dumps(marcador, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"Marcador de decisiones: {marcador['resumen']['jornadas']} jornadas; {marcador['resumen']['estado']}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
