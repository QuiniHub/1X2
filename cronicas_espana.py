"""Cronica de TODOS los partidos de Primera y Segunda Division, salgan o no en La Quiniela.

Que hace (23/12/2026, peticion de Marc: "priorizar estas dos competiciones sobre las britanicas"):
- lee el marcador de ESPN por MESES (codigos esp.1 y esp.2); cada partido terminado trae en
  'details' el minuto y el equipo de cada gol y de cada expulsion;
- guarda de cada partido el resultado, el descanso, los goles y las rojas, solo si la cuenta de
  goles coincide con el marcador oficial; si no, lo marca 'incompleta' con su motivo;
- con esas cronicas resume como se le dan los partidos a cada equipo, EN CASA y FUERA por separado
  (quien marca primero, remontadas, ventajas desperdiciadas, descanso, goles por cuartos de hora,
  empates por marcador y resultados contra rivales que iban por encima o por debajo).

Que NO hace: no toca el motor, ni la prediccion, ni ninguna probabilidad. Solo guarda y resume,
para poder estudiar despues si algo de esto mejora a las cuotas. Alineaciones y sustituciones no
estan aqui: piden un resumen por partido (alineaciones_equipos.py lo hace para los de la jornada).

Limites de la fuente: un mes cerrado (anterior al actual y sin partidos pendientes) no se vuelve
a pedir nunca; el mes en curso, como mucho una vez cada HORAS_ENTRE_CONSULTAS. La primera vez son
unas cinco peticiones por competicion; despues, una o ninguna.

Para estudiar un partido solo vale lo anterior a el: resumen_de_equipos(..., hasta=fecha) no usa
ningun partido de esa fecha ni posterior.

Uso:
    python cronicas_espana.py                      actualiza la temporada en curso y publica el resumen
    python cronicas_espana.py --importar F [F...] --codigo esp.1 --temporadas 2023_2024,2024_2025
                                                   guarda marcadores ya descargados (sin red)

Las promociones de ascenso de Segunda (fase 'promotion-...') se guardan con su fase, pero no
entran ni en la tabla ni en el resumen de liga de ningun equipo.
"""
from __future__ import annotations

import argparse
import json
import sys
import time
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

import actualizar_europa as ae
import alineaciones_equipos as al

ROOT = Path(__file__).resolve().parent
DIRECTORIO = ROOT / "data" / "memoria_ia" / "cronicas"
RESUMEN = ROOT / "data" / "memoria_ia" / "guiones_espana.json"
FUENTE = "ESPN (site.api.espn.com, marcador mensual de esp.1 y esp.2: campo details)"
COMPETICIONES = {"esp.1": "Primera Division", "esp.2": "Segunda Division"}
VERSION = 1
HORAS_ENTRE_CONSULTAS = 6
LIMITE_POR_MES = 300              # un mes tiene menos de 80 partidos; sin 'limit' la fuente corta en 100
MES_DE_INICIO = 8                 # la liga empieza en agosto
MINIMO_PARA_COMPARAR = 3          # partidos jugados por los dos para decir quien iba por encima


def ruta(temporada, codigo, directorio=None):
    return Path(directorio or DIRECTORIO) / temporada / f"{codigo}.json"


def cargar(temporada, codigo, directorio=None):
    try:
        datos = json.loads(ruta(temporada, codigo, directorio).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        datos = {}
    return {"version": VERSION, "temporada": temporada, "codigo": codigo, "competicion": COMPETICIONES.get(codigo, codigo), "fuente": FUENTE,
            "meses": {}, "partidos": {}, **(datos if isinstance(datos, dict) and datos.get("version") == VERSION else {})}


def guardar(datos, directorio=None):
    destino = ruta(datos["temporada"], datos["codigo"], directorio)
    destino.parent.mkdir(parents=True, exist_ok=True)
    destino.write_text(json.dumps(datos, ensure_ascii=False, separators=(",", ":")) + "\n", encoding="utf-8", newline="\n")


def _periodo(segundos):
    """El marcador no dice el periodo: sale del reloj. El descuento se queda clavado en el tope
    de su parte (45'+2' -> 2700 s), asi que 'hasta 2700' es primera parte."""
    s = segundos if isinstance(segundos, (int, float)) else None
    return None if s is None else 1 if s <= 2700 else 2 if s <= 5400 else 3 if s <= 6300 else 4


def partido_de(evento):
    """Un evento del marcador de ESPN -> registro compacto, o None si no es un partido.
    {f: inicio UTC, l, v, li, vi (ids de ESPN), fase, estado: pendiente | terminado, cr: cronica}"""
    comp = ((evento or {}).get("competitions") or [{}])[0]
    lados = {c.get("homeAway"): c for c in comp.get("competitors") or []}
    if set(lados) != {"home", "away"} or not evento.get("id") or not evento.get("date"):
        return None
    tipo = (comp.get("status") or {}).get("type") or {}
    base = {"f": evento["date"], "l": (lados["home"].get("team") or {}).get("displayName"), "v": (lados["away"].get("team") or {}).get("displayName"),
            "li": str((lados["home"].get("team") or {}).get("id")), "vi": str((lados["away"].get("team") or {}).get("id")),
            "fase": (evento.get("season") or {}).get("slug")}
    if not (tipo.get("completed") or tipo.get("name") in al.CON_PRORROGA | {"STATUS_FULL_TIME"}):
        return {**base, "estado": "pendiente", "situacion": tipo.get("name")}
    sucesos = [{**d, "period": {"number": 5 if d.get("shootout") else _periodo((d.get("clock") or {}).get("value"))}} for d in comp.get("details") or []]
    falso_resumen = {"header": {"competitions": [{"competitors": comp.get("competitors")}]}, "keyEvents": sucesos}
    cronica = al.cronica_de(falso_resumen)
    if not sucesos and cronica.get("final") == [0, 0]:
        # un 0-0 sin un solo suceso cuadra con el marcador, pero no se sabe si hubo expulsiones
        cronica = {"estado": "ok", "final": [0, 0], "descanso": [0, 0], "goles": [], "rojas": [], "sin_sucesos": 1}
    return {**base, "estado": "terminado", "duracion": 120 if tipo.get("name") in al.CON_PRORROGA else 90, "cr": cronica}


def temporada_del_evento(evento):
    anio = (evento.get("season") or {}).get("year")
    return f"{anio}_{anio + 1}" if isinstance(anio, int) else None


def ingerir(marcador, codigo, directorio=None, almacenes=None):
    """Guarda en memoria los partidos de un marcador (de la red o de un fichero). Devuelve
    {temporada: datos}. No baja de 'terminado' a 'pendiente' un partido ya guardado."""
    almacenes = almacenes if almacenes is not None else {}
    for evento in (marcador or {}).get("events") or []:
        temporada, registro = temporada_del_evento(evento), partido_de(evento)
        if not temporada or not registro:
            continue
        datos = almacenes.setdefault(temporada, cargar(temporada, codigo, directorio))
        previo = datos["partidos"].get(str(evento["id"]))
        if previo and previo.get("estado") == "terminado" and registro["estado"] != "terminado":
            continue
        datos["partidos"][str(evento["id"])] = registro
    return almacenes


def meses_de(temporada, hoy):
    """Los meses 'AAAAMM' de la temporada desde agosto hasta el mes de 'hoy'."""
    inicio = int(temporada[:4])
    mes, salida = date(inicio, MES_DE_INICIO, 1), []
    while mes <= hoy and mes < date(inicio + 1, 7, 1):
        salida.append(f"{mes.year}{mes.month:02d}")
        mes = date(mes.year + (mes.month == 12), mes.month % 12 + 1, 1)
    return salida


def actualizar(hoy=None, ahora=None, directorio=None, pedir=ae._pedir, pausa=ae.PAUSA_S):
    """Pide los meses que hagan falta de la temporada en curso. Devuelve ({codigo: datos}, resumen)."""
    ahora = ahora or datetime.now(timezone.utc)
    hoy = hoy or ahora.date()
    temporada = ae.temporada_de(hoy)
    este_mes = f"{hoy.year}{hoy.month:02d}"
    resumen, salida = {"peticiones": 0, "meses_cerrados": 0, "fallos": 0}, {}
    for codigo in COMPETICIONES:
        datos = cargar(temporada, codigo, directorio)
        for mes in meses_de(temporada, hoy):
            estado = datos["meses"].get(mes) or {}
            if estado.get("cerrado"):
                resumen["meses_cerrados"] += 1
                continue
            pedido = estado.get("pedido_en")
            if mes == este_mes and pedido and ahora - datetime.fromisoformat(pedido) < timedelta(hours=HORAS_ENTRE_CONSULTAS):
                continue
            try:
                marcador = pedir(f"{ae.BASE}/site/v2/sports/soccer/{codigo}/scoreboard", {"dates": mes, "limit": LIMITE_POR_MES})
            except Exception as e:
                resumen["fallos"] += 1
                print(f"  marcador {codigo} {mes}: {e}")
                continue
            resumen["peticiones"] += 1
            ingerir(marcador, codigo, directorio, {temporada: datos})
            del_mes = [p for p in datos["partidos"].values() if p["f"][:7].replace("-", "") == mes]
            # cerrado: un mes ya pasado, con partidos y sin ninguno pendiente. No se vuelve a pedir.
            datos["meses"][mes] = {"pedido_en": ahora.isoformat(timespec="seconds"), "partidos": len(del_mes),
                                   "cerrado": mes < este_mes and bool(del_mes) and all(p["estado"] == "terminado" for p in del_mes)}
            time.sleep(pausa)
        datos["actualizado_en"] = ahora.isoformat(timespec="seconds")
        guardar(datos, directorio)
        salida[codigo] = datos
    return salida, resumen


def es_promocion(partido):
    """Eliminatoria de ascenso de Segunda: se guarda, pero no es un partido de liga."""
    return str((partido or {}).get("fase") or "").startswith("promotion")


def _resultado(goles_propios, goles_rival):
    return "g" if goles_propios > goles_rival else "e" if goles_propios == goles_rival else "p"


def resumen_de_equipos(partidos, hasta=None):
    """{id de equipo: {equipo, total, casa, fuera, contra_superiores, contra_inferiores}} con los
    partidos TERMINADOS anteriores a 'hasta' (AAAA-MM-DD; None = todos). Nada del dia 'hasta' ni
    posterior entra en la cuenta: sirve para describir a un equipo antes de un partido.
    'superior' es el rival que, justo antes de ese partido, llevaba mas puntos por partido (con
    MINIMO_PARA_COMPARAR jugados los dos); con menos partidos no se compara."""
    jugados = sorted((p for p in partidos.values() if p.get("estado") == "terminado" and not es_promocion(p)
                      and (hasta is None or p["f"][:10] < hasta)), key=lambda p: p["f"])
    equipos, tabla = {}, {}
    for p in jugados:
        final = (p.get("cr") or {}).get("final")
        for ident, nombre, casa in ((p["li"], p["l"], True), (p["vi"], p["v"], False)):
            e = equipos.setdefault(ident, {"equipo": nombre, "_todos": [], "contra_superiores": {"g": 0, "e": 0, "p": 0}, "contra_inferiores": {"g": 0, "e": 0, "p": 0}})
            e["equipo"] = nombre                                    # el ultimo nombre que usa la fuente
            e["_todos"].append({"casa": casa, "cr": p.get("cr")})
        if not final or p.get("duracion") != 90:
            continue                                                # sin marcador oficial o con prorroga: no entra en la tabla
        yo, el = tabla.setdefault(p["li"], [0, 0]), tabla.setdefault(p["vi"], [0, 0])     # [puntos, jugados] ANTES de este partido
        if min(yo[1], el[1]) >= MINIMO_PARA_COMPARAR and yo[0] * el[1] != el[0] * yo[1]:
            local_superior = yo[0] * el[1] > el[0] * yo[1]          # puntos por partido, sin dividir
            equipos[p["li"]]["contra_inferiores" if local_superior else "contra_superiores"][_resultado(final[0], final[1])] += 1
            equipos[p["vi"]]["contra_superiores" if local_superior else "contra_inferiores"][_resultado(final[1], final[0])] += 1
        yo[0], el[0] = yo[0] + (3 if final[0] > final[1] else 1 if final[0] == final[1] else 0), el[0] + (3 if final[1] > final[0] else 1 if final[0] == final[1] else 0)
        yo[1], el[1] = yo[1] + 1, el[1] + 1
    for e in equipos.values():
        todos = e.pop("_todos")
        e.update({"total": al.guion_de(todos), "casa": al.guion_de([x for x in todos if x["casa"]]), "fuera": al.guion_de([x for x in todos if not x["casa"]])})
    return equipos


def validacion(partidos):
    terminados = [(i, p) for i, p in partidos.items() if p.get("estado") == "terminado"]
    malos = [{"evento": i, "partido": f"{p['l']} - {p['v']}", "fecha": p["f"][:10], "motivo": (p.get("cr") or {}).get("motivo")}
             for i, p in terminados if (p.get("cr") or {}).get("estado") != "ok"]
    return {"terminados": len(terminados), "pendientes": len(partidos) - len(terminados), "cronica_valida": len(terminados) - len(malos),
            "incompletas": malos, "sin_sucesos": sum(1 for _, p in terminados if (p.get("cr") or {}).get("sin_sucesos")),
            "de_liga": sum(1 for _, p in terminados if not es_promocion(p)), "de_promocion": sum(1 for _, p in terminados if es_promocion(p)),
            "goles": sum(len((p.get("cr") or {}).get("goles") or []) for _, p in terminados)}


def publicar(almacenes, ahora=None, destino=None):
    ahora = ahora or datetime.now(timezone.utc)
    salida = {"version": VERSION, "generado_en": ahora.isoformat(timespec="seconds"), "fuente": FUENTE,
              "que_es": ("Como se le dan los partidos de liga a cada equipo de Primera y Segunda, en casa y fuera, con la cronica de goles "
                         "de TODOS sus partidos (no solo los de La Quiniela). EN OBSERVACION: son cuentas, no probabilidades; no cambian "
                         "el motor ni el boleto. Para estudiar un partido hay que recalcularlas solo con lo anterior a el."),
              "lo_que_falta": "rendimiento con titulares y con suplentes: hacen falta las alineaciones de cada partido (un resumen por partido)",
              "competiciones": {}}
    for codigo, datos in almacenes.items():
        salida["competiciones"][codigo] = {"competicion": datos["competicion"], "temporada": datos["temporada"],
                                           "validacion": validacion(datos["partidos"]), "equipos": resumen_de_equipos(datos["partidos"])}
    destino = Path(destino or RESUMEN)
    previo = None
    try:
        previo = json.loads(destino.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        pass
    sin_hora = lambda d: {k: v for k, v in (d or {}).items() if k != "generado_en"}
    if sin_hora(previo) != sin_hora(salida):                       # no se reescribe solo por la marca de tiempo
        destino.parent.mkdir(parents=True, exist_ok=True)
        destino.write_text(json.dumps(salida, ensure_ascii=False, indent=1) + "\n", encoding="utf-8", newline="\n")
    return salida


def main(argv=None):
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--importar", nargs="+", default=None, help="marcadores de ESPN ya descargados (JSON); no usa la red")
    ap.add_argument("--codigo", choices=sorted(COMPETICIONES), default=None)
    ap.add_argument("--temporadas", default=None, help="solo estas, separadas por comas (2023_2024,2024_2025); lo demas no se guarda")
    args = ap.parse_args(argv)
    if args.importar:
        if not args.codigo:
            print("NO SE IMPORTA: falta --codigo (esp.1 o esp.2).")
            return 1
        almacenes = {}
        for fichero in args.importar:               # un partido puede venir en dos marcadores anuales: gana el terminado
            ingerir(json.loads(Path(fichero).read_text(encoding="utf-8")), args.codigo, almacenes=almacenes)
        quiero = {x.strip() for x in args.temporadas.split(",")} if args.temporadas else None
        for temporada, datos in sorted(almacenes.items()):
            if quiero is not None and temporada not in quiero:
                print(f"{args.codigo} {temporada}: no se guarda (fuera de --temporadas; {len(datos['partidos'])} partidos en los ficheros).")
                continue
            datos["actualizado_en"] = datetime.now(timezone.utc).isoformat(timespec="seconds")
            guardar(datos)
            v = validacion(datos["partidos"])
            print(f"{args.codigo} {temporada}: {v['terminados']} terminados ({v['de_liga']} de liga, {v['de_promocion']} de promocion), "
                  f"{v['cronica_valida']} con cronica valida, {len(v['incompletas'])} incompletas, {v['pendientes']} pendientes, {v['goles']} goles.")
        return 0
    almacenes, resumen = actualizar()
    publicar(almacenes)
    for codigo, datos in almacenes.items():
        v = validacion(datos["partidos"])
        print(f"Cronicas {codigo} {datos['temporada']}: {v['terminados']} terminados ({v['cronica_valida']} con cronica valida, "
              f"{len(v['incompletas'])} incompletas), {v['pendientes']} pendientes, {v['goles']} goles.")
    print(f"  ESPN: {resumen['peticiones']} peticiones, {resumen['meses_cerrados']} meses ya cerrados, {resumen['fallos']} fallos.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
