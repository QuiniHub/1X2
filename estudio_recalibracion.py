"""Estudio prerregistrado de recalibracion (auditoria externa 09/12/2026). NO toca el motor.

Pregunta: la auditoria vio que el motor da a la X mas de lo que sale y al favorito
menos de lo que gana. ¿Corregirlo con una recalibracion aprendida SOLO con jornadas
anteriores mejora la probabilidad publicada fuera de muestra?

Prerregistro (escrito antes de ejecutar):
- Datos: fotos pre-cierre de la 26/27 con resultado oficial, en orden de fecha.
- Walk-forward: cada jornada se predice con parametros ajustados en las anteriores
  (minimo 8 jornadas de entrenamiento).
- Variantes: A publicada; B consenso Losilla tal cual; C publicada con exponente
  (p^g renormalizado); D consenso con exponente; E consenso con la X multiplicada por k.
- Metrica: log-loss medio. Criterio para proponer un cambio en el motor: mejora
  >= 0,005 frente a A Y frente a B, con IC95 (bootstrap por jornada) que no cruce 0.
  Si no se cumple: NO_DESPLEGAR.
"""
import json
import math
import random
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent
S = ("1", "X", "2")
MIN_TRAIN = 8
INICIO_TEMPORADA = "2026-08-10"  # primera jornada de la 26/27; la ultima de la 25/26 acabo el 09/08


def norm(d):
    t = sum(max(float(d[s]), 1e-6) for s in S)
    return {s: max(float(d[s]), 1e-6) / t for s in S}


def mercado_de_otra_jornada(n, partidos, historico):
    """True si el 'mercado_losilla' de la foto NO es el de su jornada. Las fotos J9, J15 y
    J21 se tomaron cuando Losilla aun mostraba la jornada anterior y el mercado se cruzo
    por numero de casilla (hallado el 09/12/2026): coinciden al 0,0 con la jornada previa."""
    propio = {int(p["numero"]): p.get("probabilidades_signo") or {}
              for p in ((historico.get(f"jornada_{n:02d}") or {}).get("partidos") or []) if int(p.get("numero") or 99) <= 14}
    difs = [max(abs(float(p["mercado_losilla"][s]) - float(propio[p["num"]][s])) for s in S)
            for p in partidos if p["num"] in propio and propio[p["num"]] and p.get("mercado_losilla")]
    return bool(difs) and sum(difs) / len(difs) > 10


def cargar():
    filas = []
    historico = json.loads((ROOT / "data/memoria_ia/fuente_losilla.json").read_text(encoding="utf-8")).get("historico_probabilidades") or {}
    for f in (ROOT / "data/backtesting/pre_cierre").glob("jornada_*.json"):
        snap = json.loads(f.read_text(encoding="utf-8"))
        creado = str(snap.get("creado_en") or "")
        if creado < "2026-08-01":
            continue
        n = int(f.stem.split("_")[1])
        jor = json.loads((ROOT / f"data/jornadas/jornada_{n}.json").read_text(encoding="utf-8"))
        # Solo jornadas CERRADAS de la 26/27 (la J76 de la 25/26 se jugo en agosto de 2026 y
        # una jornada abierta no esta completa). Auditoria externa 09/12/2026.
        fechas = [str(p.get("fecha") or "") for p in jor["partidos"] if p.get("fecha")]
        if jor.get("estado") != "cerrada" or not fechas or min(fechas) < INICIO_TEMPORADA:
            continue
        if mercado_de_otra_jornada(n, snap["prediccion"]["partidos"], historico):
            continue
        of = {p["num"]: p.get("signo_oficial") for p in jor["partidos"]}
        for p in snap["prediccion"]["partidos"]:
            m = p.get("mercado_losilla") or {}
            if p["num"] > 14 or of.get(p["num"]) not in S or sum(float(m.get(s) or 0) for s in S) <= 0:
                continue
            filas.append({"j": n, "t": creado, "A": norm(p["probabilidades"]), "B": norm(m), "y": of[p["num"]]})
    return sorted(filas, key=lambda r: (r["t"], r["j"]))


def expo(p, g):
    return norm({s: p[s] ** g for s in S})


def mult_x(p, k):
    return norm({"1": p["1"], "X": p["X"] * k, "2": p["2"]})


def ll(filas, f):
    return sum(-math.log(f(r)[r["y"]]) for r in filas) / len(filas)


def ajustar(train, base, transf, rejilla):
    return min(rejilla, key=lambda v: ll(train, lambda r: transf(r[base], v)))


def main():
    filas = cargar()
    jornadas = []
    for r in filas:
        if r["j"] not in jornadas:
            jornadas.append(r["j"])
    G = [round(0.8 + 0.05 * i, 2) for i in range(17)]   # 0,80 .. 1,60
    K = [round(0.6 + 0.05 * i, 2) for i in range(13)]   # 0,60 .. 1,20
    fuera, elegidos = [], []
    for i, j in enumerate(jornadas):
        if i < MIN_TRAIN:
            continue
        train = [r for r in filas if r["j"] in jornadas[:i]]
        gC, gD, kE = ajustar(train, "A", expo, G), ajustar(train, "B", expo, G), ajustar(train, "B", mult_x, K)
        elegidos.append({"jornada": j, "g_publicada": gC, "g_consenso": gD, "k_x_consenso": kE})
        for r in (x for x in filas if x["j"] == j):
            fuera.append({"j": j, "y": r["y"], "A": r["A"], "B": r["B"], "C": expo(r["A"], gC),
                          "D": expo(r["B"], gD), "E": mult_x(r["B"], kE)})
    V = "ABCDE"
    res = {v: {"log_loss": round(sum(-math.log(r[v][r["y"]]) for r in fuera) / len(fuera), 4),
               "top1": round(100 * sum(max(S, key=lambda s: r[v][s]) == r["y"] for r in fuera) / len(fuera), 1),
               "x_media": round(100 * sum(r[v]["X"] for r in fuera) / len(fuera), 1)} for v in V}
    rnd = random.Random(20261209)
    js = sorted({r["j"] for r in fuera})
    porj = {j: [r for r in fuera if r["j"] == j] for j in js}

    def dif(a, b, muestra):
        rs = [r for j in muestra for r in porj[j]]
        return sum(math.log(r[b][r["y"]]) - math.log(r[a][r["y"]]) for r in rs) / len(rs)  # ll(a)-ll(b)

    comp = {}
    for a in "CDE":
        for b in "AB":
            bs = sorted(dif(a, b, [rnd.choice(js) for _ in js]) for _ in range(4000))
            comp[f"{a}_menos_{b}"] = {"dif": round(dif(a, b, js), 4), "ic95": [round(bs[100], 4), round(bs[3899], 4)]}
    comp["A_menos_B"] = {"dif": round(dif("A", "B", js), 4)}
    pasa = [a for a in "CDE" if all(comp[f"{a}_menos_{b}"]["dif"] <= -0.005 and comp[f"{a}_menos_{b}"]["ic95"][1] < 0 for b in "AB")]
    salida = {"generado_en": datetime.now(timezone.utc).replace(microsecond=0).isoformat(),
              "partidos_total": len(filas), "jornadas_total": len(jornadas),
              "partidos_fuera_de_muestra": len(fuera), "jornadas_fuera_de_muestra": len(js),
              "x_real_fuera_de_muestra": round(100 * sum(r["y"] == "X" for r in fuera) / len(fuera), 1),
              "variantes": {"A": "publicada", "B": "consenso Losilla", "C": "publicada^g", "D": "consenso^g", "E": "consenso con X*k"},
              "resultados": res, "comparaciones": comp, "parametros_por_jornada": elegidos,
              "veredicto": ("PROPONER " + ",".join(pasa)) if pasa else "NO_DESPLEGAR"}
    (ROOT / "reports/estudio_recalibracion.json").write_text(json.dumps(salida, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    print(json.dumps({k: v for k, v in salida.items() if k != "parametros_por_jornada"}, ensure_ascii=False, indent=1))
    print([(e["jornada"], e["g_publicada"], e["g_consenso"], e["k_x_consenso"]) for e in elegidos])


if __name__ == "__main__":
    main()
