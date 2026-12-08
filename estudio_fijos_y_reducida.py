"""Estudio (08/12/2026): que fijos fallan y reducida contra directa.

No forma parte del pipeline. Solo lee datos del repo y escribe
reports/estudio_fijos_y_reducida.json.

PARTE A - FIJOS. Hipotesis fijadas ANTES de mirar el resultado:
  H1 favorito VISITANTE en Segunda gana menos de lo que dicen las cuotas.
  H2 favorito VISITANTE en Primera con p>=0,50 ("gigante fuera") gana menos.
  H3 favorito LOCAL en Primera con p>=0,60 gana menos.
  H4 favorito LOCAL en Segunda gana menos.
  Datos: data/memoria_ia/historico_ligas_espana.json (23/24-25/26, cuotas
  de football-data sin margen). Contraste: z = (victorias - suma p) /
  raiz(suma p(1-p)), una cola (gana menos), correccion de Holm sobre las 4.
  Descriptivo aparte: nuestros fijos sellados de la 26/27.

PARTE B - REDUCIDA CONTRA DIRECTA. Se usa la reducida REAL de la J27
  (4T+5D, 238 columnas, fichero de Losilla) como patron y se trasplanta a
  cada jornada de la 26/27 con foto pre-cierre: los 4 partidos mas inciertos
  llevan triple y los 5 siguientes doble (misma regla para todos los
  boletos). Se compara con directas de coste igual o menor colocadas con la
  misma regla. Calculo EXACTO (sin simulacion) de la probabilidad de que la
  mejor columna llegue a 10, 11, 12, 13 y 14, con las probabilidades de la
  foto pre-cierre; y recuento con los resultados reales.
  Limite: solo hay un diseno de reducida con columnas conocidas.
"""
import itertools
import json
import math
import sys
from pathlib import Path

import numpy as np

RAIZ = Path(__file__).resolve().parent
SIG = ["1", "X", "2"]


def p_una_cola(z):
    return 0.5 * math.erfc(-z / math.sqrt(2))  # P(Z <= z)


def holm(pvals):
    orden = sorted(range(len(pvals)), key=lambda i: pvals[i])
    aj, previo = [None] * len(pvals), 0.0
    for k, i in enumerate(orden):
        v = min(1.0, (len(pvals) - k) * pvals[i])
        previo = max(previo, v)
        aj[i] = previo
    return aj


# ---------------------------------------------------------------- PARTE A
def cargar_liga():
    d = json.load(open(RAIZ / "data/memoria_ia/historico_ligas_espana.json", encoding="utf-8"))
    out, sin_cuota = [], 0
    for liga, v in d["ligas"].items():
        for temp, tv in v["temporadas"].items():
            for p in tv["partidos"]:
                c = [p.get("cuota_1"), p.get("cuota_x"), p.get("cuota_2")]
                if not all(isinstance(x, (int, float)) and x > 1 for x in c):
                    sin_cuota += 1
                    continue
                inv = [1 / x for x in c]
                s = sum(inv)
                pr = [x / s for x in inv]
                assert p["signo"] in SIG
                out.append({"liga": liga, "temp": temp, "p": pr, "signo": p["signo"]})
    return out, sin_cuota


def celda(partidos, filtro):
    n = w = 0
    sp = var = 0.0
    for m in partidos:
        fav = max(range(3), key=lambda i: m["p"][i])
        if fav == 1 or not filtro(m, fav, m["p"][fav]):
            continue
        n += 1
        w += m["signo"] == SIG[fav]
        sp += m["p"][fav]
        var += m["p"][fav] * (1 - m["p"][fav])
    if n == 0:
        return {"n": 0}
    z = (w - sp) / math.sqrt(var)
    return {"n": n, "gana_pct": round(100 * w / n, 2), "cuotas_pct": round(100 * sp / n, 2),
            "dif_pts": round(100 * (w - sp) / n, 2), "z": round(z, 3), "p_una_cola": round(p_una_cola(z), 4)}


def parte_a():
    partidos, sin_cuota = cargar_liga()
    H = {
        "H1_visitante_favorito_segunda": lambda m, f, p: m["liga"] == "segunda" and f == 2,
        "H2_visitante_favorito_primera_p50": lambda m, f, p: m["liga"] == "primera" and f == 2 and p >= 0.50,
        "H3_local_favorito_primera_p60": lambda m, f, p: m["liga"] == "primera" and f == 0 and p >= 0.60,
        "H4_local_favorito_segunda": lambda m, f, p: m["liga"] == "segunda" and f == 0,
    }
    res = {k: celda(partidos, f) for k, f in H.items()}
    aj = holm([res[k]["p_una_cola"] for k in H])
    for k, a in zip(H, aj):
        res[k]["p_holm"] = round(a, 4)
    # descriptivo por tramos (no son contrastes)
    tramos = [(0.34, 0.45), (0.45, 0.55), (0.55, 0.65), (0.65, 1.01)]
    desc = {}
    for liga in ("primera", "segunda"):
        for lado, idx in (("local", 0), ("visitante", 2)):
            for a, b in tramos:
                desc[f"{liga}_{lado}_{int(a*100)}_{int(b*100)}"] = celda(
                    partidos, lambda m, f, p, liga=liga, idx=idx, a=a, b=b: m["liga"] == liga and f == idx and a <= p < b)
    return {"partidos_con_cuota": len(partidos), "sin_cuota": sin_cuota, "contrastes": res, "descriptivo_tramos": desc}


def fijos_sellados():
    """Nuestros fijos sellados en la 26/27, por tipo. Descriptivo."""
    jug = json.load(open(RAIZ / "data/quinielas_jugadas.json", encoding="utf-8"))["jugadas"]
    filas = []
    for e in jug:
        if e.get("temporada") != "2026_2027" or not e.get("signos"):
            continue
        n = e["jornada"]
        f = RAIZ / f"data/jornadas/jornada_{n}.json"
        if not f.exists():
            continue
        j = json.load(open(f, encoding="utf-8"))
        fechas = [p.get("fecha", "") for p in j["partidos"]]
        if not all(x >= "2026-08-01" for x in fechas if x):
            continue  # fichero de otra temporada
        por_num = {p["num"]: p for p in j["partidos"]}
        for i, s in enumerate(e["signos"][:14], start=1):
            s = s.upper()
            p = por_num.get(i)
            if not p or p.get("signo_oficial") not in SIG or len(s) != 1:
                continue
            comp = p.get("competicion_resuelta", "?")
            filas.append({"jornada": n, "comp": comp, "signo": s, "ok": s == p["signo_oficial"], "sale": p["signo_oficial"]})
    tabla = {}
    for r in filas:
        for clave in (f"{r['comp']}|{r['signo']}", f"TODAS|{r['signo']}", f"{r['comp']}|todos", "TODAS|todos"):
            t = tabla.setdefault(clave, {"n": 0, "ok": 0, "cae_por_X": 0})
            t["n"] += 1
            t["ok"] += r["ok"]
            t["cae_por_X"] += (not r["ok"]) and r["sale"] == "X"
    for t in tabla.values():
        t["pct"] = round(100 * t["ok"] / t["n"], 1)
    return {"fijos": len(filas), "tabla": dict(sorted(tabla.items()))}


# ---------------------------------------------------------------- PARTE B
SELLADO_J27 = ["1X2", "1X2", "12", "1", "1", "2", "1X", "1", "1X", "1X", "2", "12", "1X2", "1X2"]


def patron_reducida(ruta, probs27):
    """Devuelve el patron como rangos: por columna, para cada triple (ordenados
    de mas a menos incierto en la J27) el rango 0/1/2 del signo jugado, y para
    cada doble el rango 0/1 dentro del doble. Rango 0 = el signo mas probable."""
    cols = [l.strip() for l in open(ruta, encoding="utf-8", errors="replace") if l.strip()]
    assert len(cols) == 238 and len(set(cols)) == 238, "se esperaban 238 columnas distintas"
    for c in cols:
        for i, s in enumerate(SELLADO_J27):
            assert c[i] in s, "columna fuera del boleto sellado"
    tri = [i for i, s in enumerate(SELLADO_J27) if len(s) == 3]
    dob = [i for i, s in enumerate(SELLADO_J27) if len(s) == 2]
    inc = lambda i: 1 - max(probs27[i])
    tri.sort(key=inc, reverse=True)
    dob.sort(key=inc, reverse=True)

    def rango(i, signo):
        cand = sorted(SELLADO_J27[i], key=lambda s: probs27[i][SIG.index(s)], reverse=True)
        return cand.index(signo)

    pat = np.array([[rango(i, c[i]) for i in tri + dob] for c in cols], dtype=np.int8)
    # comprobacion de la garantia: todo desarrollo del 4T+5D esta a distancia <=1 de alguna columna
    peor = 0
    for comb in itertools.product(*([range(3)] * 4 + [range(2)] * 5)):
        d = int((pat != np.array(comb, dtype=np.int8)).sum(axis=1).min())
        peor = max(peor, d)
    return pat, peor


def probs_jornada(n):
    f = RAIZ / f"data/backtesting/pre_cierre/jornada_{n}.json"
    if not f.exists():
        return None
    ps = json.load(open(f, encoding="utf-8"))["prediccion"]["partidos"]
    j = json.load(open(RAIZ / f"data/jornadas/jornada_{n}.json", encoding="utf-8"))
    if not all(p.get("fecha", "") >= "2026-08-01" for p in j["partidos"]):
        return None
    of = {p["num"]: p.get("signo_oficial") for p in j["partidos"]}
    probs, real = [], []
    for p in sorted(ps, key=lambda x: x["num"])[:14]:
        pr = [float(p["probabilidades"][s]) for s in SIG]
        t = sum(pr)
        probs.append([x / t for x in pr])
        real.append(of.get(p["num"]))
    if len(probs) != 14 or any(r not in SIG for r in real):
        return None
    return probs, real


def dist_fijos(ps_ok):
    """Distribucion del numero de fijos acertados (convolucion exacta)."""
    d = np.array([1.0])
    for p in ps_ok:
        d = np.convolve(d, [1 - p, p])
    return d


def evaluar(probs, real, T, D, patron=None):
    """Boleto con T triples en los mas inciertos y D dobles en los siguientes.
    Si patron es None es directa. Devuelve (P(mejor>=k) para k=10..14, mejor real)."""
    orden = sorted(range(14), key=lambda i: 1 - max(probs[i]), reverse=True)
    tri, dob, fij = orden[:T], orden[T:T + D], orden[T + D:]
    rk = {i: sorted(range(3), key=lambda s: probs[i][s], reverse=True) for i in range(14)}
    dfij = dist_fijos([probs[i][rk[i][0]] for i in fij])
    cub = tri + dob
    # resultado de cada partido cubierto expresado en rango (0,1,2)
    if patron is None:
        # directa: acierta el partido cubierto si el rango cae dentro de lo jugado
        pc = [1.0] * T + [probs[i][rk[i][0]] + probs[i][rk[i][1]] for i in dob]
        dcub = dist_fijos(pc)
        total = np.convolve(dfij, dcub)
        real_hits = sum(real[i] == SIG[rk[i][0]] for i in fij) + T + sum(
            real[i] in (SIG[rk[i][0]], SIG[rk[i][1]]) for i in dob)
    else:
        assert patron.shape[1] == T + D
        dcub = np.zeros(T + D + 1)
        for comb in itertools.product(range(3), repeat=T + D):
            pr = 1.0
            for i, r in zip(cub, comb):
                pr *= probs[i][rk[i][r]]
            mejor = int((patron == np.array(comb, dtype=np.int8)).sum(axis=1).max())
            dcub[mejor] += pr
        total = np.convolve(dfij, dcub)
        comb_real = np.array([rk[i].index(SIG.index(real[i])) for i in cub], dtype=np.int8)
        real_hits = sum(real[i] == SIG[rk[i][0]] for i in fij) + int((patron == comb_real).sum(axis=1).max())
    assert abs(total.sum() - 1) < 1e-9 and len(total) == 15
    return [float(total[k:].sum()) for k in range(10, 15)], int(real_hits)


def parte_b(ruta_cols):
    p27 = probs_jornada(27)
    assert p27, "falta la foto pre-cierre de la J27"
    patron, peor = patron_reducida(ruta_cols, p27[0])
    boletos = {
        "reducida_4T5D_238col_178.50": (4, 5, patron, 238),
        "directa_3T3D_216col_162.00": (3, 3, None, 216),
        "directa_1T6D_192col_144.00": (1, 6, None, 192),
        "directa_4T1D_162col_121.50": (4, 1, None, 162),
        "directa_2T4D_144col_108.00": (2, 4, None, 144),
        "directa_0T7D_128col_96.00": (0, 7, None, 128),
        "directa_completa_4T5D_2592col_1944.00": (4, 5, None, 2592),
    }
    acum = {k: {"prob": np.zeros(5), "real": []} for k in boletos}
    jornadas = []
    for n in range(1, 28):
        pj = probs_jornada(n)
        if not pj:
            continue
        jornadas.append(n)
        for k, (T, D, pat, _) in boletos.items():
            pr, rh = evaluar(pj[0], pj[1], T, D, pat)
            acum[k]["prob"] += pr
            acum[k]["real"].append(rh)
    out = {"jornadas": jornadas, "garantia_patron_distancia_max": peor, "boletos": {}}
    for k, (T, D, pat, ncol) in boletos.items():
        pr = acum[k]["prob"] / len(jornadas)
        rl = acum[k]["real"]
        out["boletos"][k] = {
            "columnas": ncol, "coste_eur": ncol * 0.75,
            "prob_media_mejor_columna": {f">={a}": round(100 * float(x), 2) for a, x in zip(range(10, 15), pr)},
            "prob_por_100_eur": {f">={a}": round(100 * float(x) / (ncol * 0.75) * 100, 2) for a, x in zip(range(10, 15), pr)},
            "real_26_27": {f">={a}": sum(1 for r in rl if r >= a) for a in range(10, 15)},
            "real_media_mejor_columna": round(sum(rl) / len(rl), 2),
        }
    return out


def main():
    ruta = sys.argv[1] if len(sys.argv) > 1 else None
    rep = {"generado": "2026-12-08", "parte_a_fijos": parte_a(), "fijos_sellados_26_27": fijos_sellados()}
    if ruta:
        rep["parte_b_reducida_vs_directa"] = parte_b(ruta)
    else:
        rep["parte_b_reducida_vs_directa"] = "no ejecutada: falta la ruta del fichero de columnas"
    (RAIZ / "reports").mkdir(exist_ok=True)
    json.dump(rep, open(RAIZ / "reports/estudio_fijos_y_reducida.json", "w", encoding="utf-8"), ensure_ascii=False, indent=2)
    print(json.dumps(rep, ensure_ascii=False, indent=1))


if __name__ == "__main__":
    main()
