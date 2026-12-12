# -*- coding: utf-8 -*-
"""Estudio: cuando juega uno de abajo contra uno de arriba, ¿sale mas empate (o mas
sorpresa) de lo que dicen las cuotas? (12/12/2026)

Origen: Marc, 12/12/2026, tras los dos partidos del viernes (Elche 19º 0-0 Sevilla 5º;
Almeria 2º 3-3 Albacete 17º): "me gustaria que la web fuera capaz de poner en valor,
predecir la X o el resultado sorpresa contra las matematicas".

NO forma parte del pipeline. Lee los CSV publicos de football-data.co.uk (los mismos de
estudio_x_pocos_goles.py) y escribe reports/estudio_x_abajo_contra_arriba.json.

PRERREGISTRO (escrito antes de ejecutar nada):
  Datos: 1a y 2a de España, 2023/24, 2024/25 y 2025/26. Cuotas Bet365 (B365H/D/A),
    probabilidades sin margen (proporcional).
  Clasificacion: la que resulta de los partidos del propio CSV jugados ANTES de la fecha
    del partido (puntos, diferencia de goles, goles a favor). Solo partidos en los que los
    dos equipos llevan 8 o mas jugados.
  "De abajo": entre los cinco ultimos. "De arriba": entre los seis primeros.
  Grupo A: el de abajo juega en casa contra el de arriba (caso Elche-Sevilla).
  Grupo B: el de arriba juega en casa contra el de abajo (caso Almeria-Albacete).
  H1 (principal, una cola): en A + B juntos sale mas X que la suma de pX de las cuotas.
     z = (X - suma pX) / raiz(suma pX (1 - pX)).
  H2 (secundaria, una cola): en A + B juntos el favorito de las cuotas gana menos de lo
     previsto (la "sorpresa contra las matematicas": empate o victoria del otro).
  Decision escrita antes: CANDIDATA solo si z(H1) >= 1,64 Y la X sale por encima de lo
     previsto en las tres temporadas por separado. En cualquier otro caso: NO CONFIRMADA,
     no se toca ningun boleto ni el motor. A, B, cada liga y H2 son descripcion.
"""
import csv
import io
import json
import math
from collections import defaultdict
from datetime import datetime
from pathlib import Path

import requests

RAIZ = Path(__file__).resolve().parent
CLIENTE = {"User-Agent": "quiniela-ia-pipeline/1.0 (python-requests)"}
TEMPORADAS = [("2324", "2023/2024"), ("2425", "2024/2025"), ("2526", "2025/2026")]
LIGAS = {"primera": "SP1.csv", "segunda": "SP2.csv"}
MIN_JUGADOS, ULTIMOS, PRIMEROS = 8, 5, 6


def _num(v):
    try:
        x = float(v)
        return x if x > 1 else None
    except (TypeError, ValueError):
        return None


def _fecha(texto):
    for formato in ("%d/%m/%Y", "%d/%m/%y"):
        try:
            return datetime.strptime(str(texto).strip(), formato)
        except ValueError:
            continue
    return None


def partidos_de(texto_csv, liga, temp):
    """Filas del CSV con la posicion de cada equipo ANTES del partido."""
    crudos = []
    for f in csv.DictReader(io.StringIO(texto_csv)):
        fecha, res = _fecha(f.get("Date")), (f.get("FTR") or "").strip()
        try:
            gl, gv = int(f.get("FTHG")), int(f.get("FTAG"))
        except (TypeError, ValueError):
            continue
        if not fecha or res not in ("H", "D", "A") or not f.get("HomeTeam") or not f.get("AwayTeam"):
            continue
        crudos.append({"fecha": fecha, "local": f["HomeTeam"].strip(), "visitante": f["AwayTeam"].strip(), "gl": gl, "gv": gv,
                       "res": res, "cuotas": (_num(f.get("B365H")), _num(f.get("B365D")), _num(f.get("B365A")))})
    crudos.sort(key=lambda p: p["fecha"])
    equipos = sorted({p["local"] for p in crudos} | {p["visitante"] for p in crudos})
    tabla = {e: {"pj": 0, "pts": 0, "gf": 0, "gc": 0} for e in equipos}
    filas, i = [], 0
    while i < len(crudos):
        dia = [p for p in crudos if p["fecha"] == crudos[i]["fecha"]]
        orden = sorted(equipos, key=lambda e: (-tabla[e]["pts"], -(tabla[e]["gf"] - tabla[e]["gc"]), -tabla[e]["gf"], e))
        puesto = {e: n + 1 for n, e in enumerate(orden)}
        for p in dia:                                   # la tabla es la de ANTES de ese dia
            h, d, a = p["cuotas"]
            if h and d and a and tabla[p["local"]]["pj"] >= MIN_JUGADOS and tabla[p["visitante"]]["pj"] >= MIN_JUGADOS:
                inv = [1 / h, 1 / d, 1 / a]
                s = sum(inv)
                p1, px, p2 = (x / s for x in inv)
                filas.append({"liga": liga, "temp": temp, "fecha": p["fecha"].date().isoformat(), "n_equipos": len(equipos),
                              "puesto_local": puesto[p["local"]], "puesto_visitante": puesto[p["visitante"]],
                              "p1": p1, "px": px, "p2": p2, "x": int(p["res"] == "D"),
                              "gana_favorito": int((p["res"] == "H") if p1 >= p2 else (p["res"] == "A"))})
        for p in dia:
            for eq, gf, gc in ((p["local"], p["gl"], p["gv"]), (p["visitante"], p["gv"], p["gl"])):
                t = tabla[eq]
                t["pj"] += 1
                t["gf"] += gf
                t["gc"] += gc
                t["pts"] += 3 if gf > gc else 1 if gf == gc else 0
        i += len(dia)
    return filas


def grupo(f):
    abajo = lambda puesto: puesto > f["n_equipos"] - ULTIMOS
    arriba = lambda puesto: puesto <= PRIMEROS
    if abajo(f["puesto_local"]) and arriba(f["puesto_visitante"]):
        return "A"
    if arriba(f["puesto_local"]) and abajo(f["puesto_visitante"]):
        return "B"
    return None


def medir(filas):
    n = len(filas)
    if not n:
        return {"n": 0}
    x, ex = sum(f["x"] for f in filas), sum(f["px"] for f in filas)
    vx = sum(f["px"] * (1 - f["px"]) for f in filas)
    pf = [max(f["p1"], f["p2"]) for f in filas]
    g, eg, vg = sum(f["gana_favorito"] for f in filas), sum(pf), sum(p * (1 - p) for p in pf)
    return {"n": n, "x_prevista_pct": round(100 * ex / n, 1), "x_salio_pct": round(100 * x / n, 1),
            "x_previstas": round(ex, 1), "x_salieron": x, "z_x": round((x - ex) / math.sqrt(vx), 2),
            "favorito_previsto_pct": round(100 * eg / n, 1), "favorito_gano_pct": round(100 * g / n, 1),
            "z_favorito": round((g - eg) / math.sqrt(vg), 2)}


def construir(filas):
    marcadas = [dict(f, grupo=grupo(f)) for f in filas]
    ab = [f for f in marcadas if f["grupo"]]
    por_temp = {t: medir([f for f in ab if f["temp"] == t]) for _, t in TEMPORADAS}
    h1 = medir(ab)
    encima_en_todas = all(v.get("n") and v["x_salio_pct"] > v["x_prevista_pct"] for v in por_temp.values())
    return {
        "generado": "2026-12-12",
        "pregunta": "de abajo contra de arriba: ¿sale mas X (o mas sorpresa) de lo que dicen las cuotas?",
        "definicion": {"minimo_jugados": MIN_JUGADOS, "de_abajo": f"{ULTIMOS} ultimos", "de_arriba": f"{PRIMEROS} primeros"},
        "partidos_con_clasificacion": len(filas),
        "H1_A_mas_B": h1,
        "por_temporada": por_temp,
        "A_abajo_en_casa": medir([f for f in ab if f["grupo"] == "A"]),
        "B_arriba_en_casa": medir([f for f in ab if f["grupo"] == "B"]),
        "por_liga": {l: medir([f for f in ab if f["liga"] == l]) for l in LIGAS},
        "resto_de_partidos": medir([f for f in marcadas if not f["grupo"]]),
        "veredicto": "CANDIDATA" if h1.get("n") and h1["z_x"] >= 1.64 and encima_en_todas else "NO CONFIRMADA",
    }


def main():
    filas = []
    for codigo, temp in TEMPORADAS:
        for liga, fichero in LIGAS.items():
            r = requests.get(f"https://www.football-data.co.uk/mmz4281/{codigo}/{fichero}", headers=CLIENTE, timeout=30)
            r.raise_for_status()
            filas += partidos_de(r.content.decode("utf-8-sig", errors="replace"), liga, temp)
    informe = construir(filas)
    (RAIZ / "reports" / "estudio_x_abajo_contra_arriba.json").write_text(json.dumps(informe, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(informe, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
