"""Contrasta las cronicas de ESPN de Primera y Segunda con una fuente independiente.

Herramienta manual (no esta en la actualizacion automatica). Compara cada partido de liga de
data/memoria_ia/cronicas/<temporada>/esp.1.json y esp.2.json con la fila del mismo partido en
los CSV de football-data.co.uk, que traen resultado, DESCANSO (HTHG/HTAG), EXPULSIONES por
equipo (HR/AR) y fecha:

- marcador final: el de la cronica contra FTHG/FTAG;
- descanso: los goles de la cronica hasta el minuto 45 (con su descuento) contra HTHG/HTAG. Es
  la comprobacion indirecta de minuto y de equipo goleador: un gol con el minuto o el equipo
  cambiados descuadra el descanso o el final;
- expulsiones: las rojas de la cronica por equipo contra HR/AR;
- fecha: el dia de ESPN (inicio en UTC) contra el dia del CSV (se admite un dia de diferencia).

Los equipos se emparejan sin lista de alias: por cada temporada se casa cada identificador de
ESPN con el nombre del CSV que mas veces juega el mismo dia con el mismo resultado.

Lo que esta comprobacion NO puede decir: si el minuto exacto de un gol es correcto dentro de su
parte, ni quien lo marco. Las promociones de ascenso no estan en los CSV: se listan aparte.

Uso:
    python validar_cronicas_espana.py [--csv DIRECTORIO]    (con --csv no usa la red)
"""
from __future__ import annotations

import argparse
import csv
import io
import json
import sys
from collections import Counter, defaultdict
from datetime import date, datetime, timezone
from pathlib import Path

import cronicas_espana as ce

ROOT = Path(__file__).resolve().parent
SALIDA = ce.DIRECTORIO / "validacion_historica.json"
TEMPORADAS = {"2023_2024": "2324", "2024_2025": "2425", "2025_2026": "2526"}
CSV_DE = {"esp.1": "SP1.csv", "esp.2": "SP2.csv"}
URL = "https://www.football-data.co.uk/mmz4281/{temporada}/{fichero}"


def _fecha(texto):
    for formato in ("%d/%m/%Y", "%d/%m/%y"):
        try:
            return datetime.strptime(texto.strip(), formato).date()
        except (ValueError, AttributeError):
            pass
    return None


def _entero(valor):
    try:
        return int(float(valor))
    except (TypeError, ValueError):
        return None


def filas_del_csv(contenido):
    """Filas utiles de un CSV de football-data: fecha, equipos, final, descanso y rojas."""
    filas = []
    for f in csv.DictReader(io.StringIO(contenido)):
        fila = {"fecha": _fecha(f.get("Date") or ""), "local": (f.get("HomeTeam") or "").strip(), "visitante": (f.get("AwayTeam") or "").strip(),
                "final": [_entero(f.get("FTHG")), _entero(f.get("FTAG"))], "descanso": [_entero(f.get("HTHG")), _entero(f.get("HTAG"))],
                "rojas": [_entero(f.get("HR")), _entero(f.get("AR"))]}
        if fila["fecha"] and fila["local"] and fila["visitante"] and None not in fila["final"]:
            filas.append(fila)
    return filas


def _dia(partido):
    return date.fromisoformat(partido["f"][:10])


def emparejar_equipos(partidos, filas):
    """{id de ESPN: nombre del CSV}: el nombre que mas veces coincide en dia (+-1) y resultado."""
    por_dia = defaultdict(list)
    for f in filas:
        por_dia[f["fecha"]].append(f)
    votos = defaultdict(Counter)
    for p in partidos:
        final = (p.get("cr") or {}).get("final")
        for desfase in (0, -1, 1):
            for f in por_dia.get(date.fromordinal(_dia(p).toordinal() + desfase), []):
                if f["final"] == final:
                    votos[p["li"]][f["local"]] += 1
                    votos[p["vi"]][f["visitante"]] += 1
    mapa, usados = {}, set()
    # primero los mas claros: un nombre no puede quedar asignado a dos identificadores
    for ident, cuenta in sorted(votos.items(), key=lambda kv: -kv[1].most_common(1)[0][1]):
        for nombre, _ in cuenta.most_common():
            if nombre not in usados:
                mapa[ident] = nombre
                usados.add(nombre)
                break
    return mapa


def descanso_de(cronica):
    """Goles hasta el descanso contados desde los goles de la cronica (no el campo 'descanso')."""
    cuenta = [0, 0]
    for g in (cronica or {}).get("goles") or []:
        if g.get("per") == 1:
            cuenta[0 if g.get("lado") == "local" else 1] += 1
    return cuenta


def rojas_de(cronica):
    """Expulsiones de JUGADORES por equipo: las que no traen jugador son de entrenadores o banquillo."""
    cuenta = [0, 0]
    for r in (cronica or {}).get("rojas") or []:
        if not r.get("sin_jugador"):
            cuenta[0 if r.get("lado") == "local" else 1] += 1
    return cuenta


def contrastar(partidos, filas):
    """Compara los partidos de liga terminados con las filas del CSV. Devuelve el informe."""
    liga = [(i, p) for i, p in partidos.items() if p.get("estado") == "terminado" and not ce.es_promocion(p)]
    promocion = [{"evento": i, "fecha": p["f"][:10], "partido": f"{p['l']} - {p['v']}", "fase": p.get("fase"),
                  "final": (p.get("cr") or {}).get("final"), "duracion": p.get("duracion"), "cronica": (p.get("cr") or {}).get("estado")}
                 for i, p in sorted(partidos.items(), key=lambda kv: kv[1]["f"]) if p.get("estado") == "terminado" and ce.es_promocion(p)]
    mapa = emparejar_equipos([p for _, p in liga], filas)
    por_pareja = {(f["local"], f["visitante"]): f for f in filas}
    informe = {"partidos_de_liga": len(liga), "filas_del_csv": len(filas), "emparejados": 0, "sin_emparejar": [],
               "final": {"coinciden": 0, "difieren": []}, "descanso": {"coinciden": 0, "sin_dato": 0, "difieren": []},
               "expulsiones": {"coinciden": 0, "sin_dato": 0, "difieren": []},
               "fecha": {"mismo_dia": 0, "un_dia": 0, "difieren": []},
               "campo_descanso_distinto_de_los_goles": [], "cronicas_incompletas": [], "promocion": promocion}
    vistos = set()
    for ident, p in sorted(liga, key=lambda kv: kv[1]["f"]):
        etiqueta = {"evento": ident, "fecha": p["f"][:10], "partido": f"{p['l']} - {p['v']}"}
        cr = p.get("cr") or {}
        if cr.get("estado") != "ok":
            informe["cronicas_incompletas"].append({**etiqueta, "motivo": cr.get("motivo"), "final": cr.get("final")})
        fila = por_pareja.get((mapa.get(p["li"]), mapa.get(p["vi"])))
        if not fila:
            informe["sin_emparejar"].append(etiqueta)
            continue
        vistos.add((fila["local"], fila["visitante"]))
        informe["emparejados"] += 1
        if cr.get("final") == fila["final"]:
            informe["final"]["coinciden"] += 1
        else:
            informe["final"]["difieren"].append({**etiqueta, "espn": cr.get("final"), "csv": fila["final"]})
        if cr.get("estado") == "ok":
            if cr.get("descanso") is not None and cr.get("descanso") != descanso_de(cr):
                informe["campo_descanso_distinto_de_los_goles"].append({**etiqueta, "campo": cr.get("descanso"), "goles": descanso_de(cr)})
            if None in fila["descanso"]:
                informe["descanso"]["sin_dato"] += 1
            elif descanso_de(cr) == fila["descanso"]:
                informe["descanso"]["coinciden"] += 1
            else:
                informe["descanso"]["difieren"].append({**etiqueta, "espn": descanso_de(cr), "csv": fila["descanso"],
                                                        "goles": [f"{g.get('m')}{'+' + str(g['x']) if g.get('x') else ''} {g.get('lado')}" for g in cr.get("goles") or []]})
        if None in fila["rojas"] or cr.get("sin_sucesos"):
            informe["expulsiones"]["sin_dato"] += 1
        elif rojas_de(cr) == fila["rojas"]:
            informe["expulsiones"]["coinciden"] += 1
        else:
            informe["expulsiones"]["difieren"].append({**etiqueta, "espn": rojas_de(cr), "csv": fila["rojas"]})
        dias = abs((_dia(p) - fila["fecha"]).days)
        if dias == 0:
            informe["fecha"]["mismo_dia"] += 1
        elif dias == 1:
            informe["fecha"]["un_dia"] += 1
        else:
            informe["fecha"]["difieren"].append({**etiqueta, "csv": fila["fecha"].isoformat()})
    informe["filas_del_csv_sin_partido"] = [{"fecha": f["fecha"].isoformat(), "partido": f"{f['local']} - {f['visitante']}"}
                                            for f in filas if (f["local"], f["visitante"]) not in vistos]
    return informe


def _csv(temporada, codigo, directorio):
    if directorio:
        return (Path(directorio) / f"{TEMPORADAS[temporada]}_{CSV_DE[codigo]}").read_text(encoding="utf-8-sig", errors="replace")
    import requests
    r = requests.get(URL.format(temporada=TEMPORADAS[temporada], fichero=CSV_DE[codigo]),
                     headers={"User-Agent": "quiniela-ia-pipeline/1.0 (python-requests)"}, timeout=25)
    r.raise_for_status()
    return r.content.decode("utf-8-sig", errors="replace")


def main(argv=None):
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--csv", default=None, help="carpeta con los CSV ya descargados, llamados 2324_SP1.csv, 2324_SP2.csv...")
    args = ap.parse_args(argv)
    salida = {"generado_en": datetime.now(timezone.utc).isoformat(timespec="seconds"),
              "fuente_de_contraste": "football-data.co.uk (SP1.csv y SP2.csv: FTHG/FTAG, HTHG/HTAG, HR/AR, Date)",
              "que_no_comprueba": "el minuto exacto de cada gol dentro de su parte ni el goleador; las promociones no estan en los CSV",
              "temporadas": {}}
    for temporada in TEMPORADAS:
        for codigo in CSV_DE:
            datos = ce.cargar(temporada, codigo)
            if not datos["partidos"]:
                print(f"{codigo} {temporada}: sin cronicas guardadas.")
                continue
            informe = contrastar(datos["partidos"], filas_del_csv(_csv(temporada, codigo, args.csv)))
            salida["temporadas"].setdefault(temporada, {})[codigo] = informe
            print(f"{codigo} {temporada}: {informe['emparejados']} de {informe['partidos_de_liga']} emparejados | final {informe['final']['coinciden']} iguales, "
                  f"{len(informe['final']['difieren'])} distintos | descanso {informe['descanso']['coinciden']} iguales, {len(informe['descanso']['difieren'])} distintos | "
                  f"rojas {informe['expulsiones']['coinciden']} iguales, {len(informe['expulsiones']['difieren'])} distintas | fecha {informe['fecha']['mismo_dia']} mismo dia, "
                  f"{informe['fecha']['un_dia']} a un dia, {len(informe['fecha']['difieren'])} mas lejos | promocion {len(informe['promocion'])}")
    SALIDA.parent.mkdir(parents=True, exist_ok=True)
    SALIDA.write_text(json.dumps(salida, ensure_ascii=False, indent=1) + "\n", encoding="utf-8", newline="\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
