# -*- coding: utf-8 -*-
"""Estudio: ¿la X esta infravalorada en los partidos que apuntan a pocos goles? (11/12/2026)

Hipotesis propuesta en la auditoria externa del 11/12/2026 y pedida por Marc
("debe aprender de todas las veces que no salen los % mas altos"): entre dos
partidos con cuotas 1X2 parecidas, el que apunta a menos goles puede tener la X
infravalorada.

NO forma parte del pipeline. Lee los CSV publicos de football-data.co.uk (los
mismos que ya usa actualizar_ligas_football_data.py) y escribe
reports/estudio_x_pocos_goles.json.

PRERREGISTRO (escrito antes de ejecutar nada):
  Datos: 1a y 2a de España, 2023/24, 2024/25 y 2025/26. Cuotas Bet365 de
    cierre de apuestas previas: B365H/D/A y B365>2.5 / B365<2.5. Si una liga-
    temporada no trae las de goles, se usa la media del mercado (Avg>2.5 /
    Avg<2.5) y se dice.
  pX = probabilidad de empate de las cuotas 1X2 sin margen (proporcional).
  pU = probabilidad de menos de 2,5 goles sin margen (proporcional).
  G1 (principal, una cola): pendiente b de (I_X - pX) sobre (pU - media de pU).
     b > 0 = con mas pinta de pocos goles sale mas X de la que dicen las cuotas.
     Error estandar robusto agrupado por fecha.
  G2 (fuera de muestra): ajuste pX' = pX + b * (pU - media), con b y media
     estimados SOLO con temporadas anteriores. Se compara el Brier de la X
     (media de (I_X - p)^2) contra las cuotas en 2024/25 (entrena 2023/24) y
     en 2025/26 (entrena 2023/24 + 2024/25).
  G3 (descriptivo): terciles de pU dentro de los partidos sin dueño
     (favorito < 45 %): X prevista frente a X que salio.
  Decision escrita antes: CANDIDATA solo si z(G1) >= 1,64 Y el Brier mejora en
     las dos temporadas de prueba. En cualquier otro caso: NO CONFIRMADA, no se
     toca ningun boleto ni el motor.
"""
import csv
import io
import json
import math
from collections import defaultdict
from pathlib import Path

import requests

RAIZ = Path(__file__).resolve().parent
CLIENTE = {"User-Agent": "quiniela-ia-pipeline/1.0 (python-requests)"}
TEMPORADAS = [("2324", "2023/2024"), ("2425", "2024/2025"), ("2526", "2025/2026")]
LIGAS = {"primera": "SP1.csv", "segunda": "SP2.csv"}


def _num(v):
    try:
        x = float(v)
        return x if x > 1 else None
    except (TypeError, ValueError):
        return None


def cargar():
    filas, fuentes = [], {}
    for codigo, temp in TEMPORADAS:
        for liga, fichero in LIGAS.items():
            url = f"https://www.football-data.co.uk/mmz4281/{codigo}/{fichero}"
            r = requests.get(url, headers=CLIENTE, timeout=30)
            r.raise_for_status()
            usadas = defaultdict(int)
            for f in csv.DictReader(io.StringIO(r.content.decode("utf-8-sig", errors="replace"))):
                h, d, a = _num(f.get("B365H")), _num(f.get("B365D")), _num(f.get("B365A"))
                res = (f.get("FTR") or "").strip()
                if not (h and d and a) or res not in ("H", "D", "A"):
                    continue
                goles = None
                for mas, menos in (("B365>2.5", "B365<2.5"), ("Avg>2.5", "Avg<2.5"), ("BbAv>2.5", "BbAv<2.5")):
                    o, u = _num(f.get(mas)), _num(f.get(menos))
                    if o and u:
                        goles = (o, u, mas)
                        break
                if not goles:
                    usadas["sin_cuota_de_goles"] += 1
                    continue
                usadas[goles[2]] += 1
                inv = [1 / h, 1 / d, 1 / a]
                s = sum(inv)
                p1, px, p2 = (x / s for x in inv)
                pu = (1 / goles[1]) / (1 / goles[0] + 1 / goles[1])
                filas.append({"liga": liga, "temp": temp, "fecha": f.get("Date"), "px": px, "pfav": max(p1, px, p2),
                              "pu": pu, "x": 1 if res == "D" else 0})
            fuentes[f"{liga} {temp}"] = dict(usadas)
    return filas, fuentes


def pendiente(filas, media=None):
    """OLS de (x - px) sobre (pu - media) con error agrupado por fecha."""
    media = sum(f["pu"] for f in filas) / len(filas) if media is None else media
    sxx = sum((f["pu"] - media) ** 2 for f in filas)
    b = sum((f["pu"] - media) * (f["x"] - f["px"]) for f in filas) / sxx
    a = sum(f["x"] - f["px"] for f in filas) / len(filas)
    grupos = defaultdict(float)
    for f in filas:
        grupos[(f["liga"], f["temp"], f["fecha"])] += (f["pu"] - media) * (f["x"] - f["px"] - a - b * (f["pu"] - media))
    ee = math.sqrt(sum(v * v for v in grupos.values())) / sxx
    z = b / ee if ee > 0 else 0.0
    return {"n": len(filas), "media_pU": round(media, 4), "b": round(b, 4), "error_estandar": round(ee, 4),
            "z": round(z, 2), "p_una_cola": round(0.5 * math.erfc(z / math.sqrt(2)), 4)}


def brier(filas, b=0.0, media=0.0):
    return sum((f["x"] - min(0.95, max(0.02, f["px"] + b * (f["pu"] - media)))) ** 2 for f in filas) / len(filas)


def fuera_de_muestra(filas):
    salida = {}
    orden = [t for _, t in TEMPORADAS]
    for i in range(1, len(orden)):
        entrena = [f for f in filas if f["temp"] in orden[:i]]
        prueba = [f for f in filas if f["temp"] == orden[i]]
        est = pendiente(entrena)
        b0, b1 = brier(prueba), brier(prueba, est["b"], est["media_pU"])
        salida[orden[i]] = {"entrena_con": orden[:i], "b": est["b"], "n_prueba": len(prueba),
                            "brier_cuotas": round(b0, 5), "brier_ajustado": round(b1, 5),
                            "mejora": b1 < b0, "diferencia": round(b1 - b0, 5)}
    return salida


def terciles_sin_dueno(filas):
    g = sorted((f for f in filas if f["pfav"] < 0.45), key=lambda f: f["pu"])
    n = len(g)
    salida = []
    for nombre, trozo in (("mas goles esperados", g[:n // 3]), ("intermedio", g[n // 3:2 * n // 3]), ("menos goles esperados", g[2 * n // 3:])):
        esp = sum(f["px"] for f in trozo)
        obs = sum(f["x"] for f in trozo)
        var = sum(f["px"] * (1 - f["px"]) for f in trozo)
        salida.append({"tercil": nombre, "n": len(trozo), "pU_medio_pct": round(sum(f["pu"] for f in trozo) / len(trozo) * 100, 1),
                       "x_prevista_pct": round(esp / len(trozo) * 100, 1), "x_salio_pct": round(obs / len(trozo) * 100, 1),
                       "z": round((obs - esp) / math.sqrt(var), 2)})
    return salida


def main():
    filas, fuentes = cargar()
    g1 = pendiente(filas)
    g2 = fuera_de_muestra(filas)
    rep = {
        "generado": "2026-12-11", "pregunta": "¿la X esta infravalorada cuando se esperan pocos goles?",
        "datos": {"partidos": len(filas), "cuota_de_goles_usada_por_liga_temporada": fuentes},
        "G1_pendiente": {"todo": g1, "primera": pendiente([f for f in filas if f["liga"] == "primera"]),
                         "segunda": pendiente([f for f in filas if f["liga"] == "segunda"])},
        "G2_fuera_de_muestra": g2,
        "G3_terciles_sin_dueno": terciles_sin_dueno(filas),
    }
    confirmada = g1["z"] >= 1.64 and all(v["mejora"] for v in g2.values())
    rep["decision_prerregistrada"] = ("CANDIDATA: pasa a sombra" if confirmada else
                                      "NO CONFIRMADA por el criterio escrito antes (hace falta z >= 1,64 en G1 y mejora de "
                                      "Brier en las dos temporadas de prueba). No se toca ningun boleto ni el motor; lo que "
                                      "salga por liga o por tercil es descripcion, no prueba.")
    json.dump(rep, open(RAIZ / "reports/estudio_x_pocos_goles.json", "w", encoding="utf-8"), ensure_ascii=False, indent=2)
    print(json.dumps(rep, ensure_ascii=False, indent=1))


if __name__ == "__main__":
    main()
