# -*- coding: utf-8 -*-
"""Estudio: sobrerreaccion a las rachas (07/12/2026).

Pregunta de Marc: ¿las rachas/dinamicas de los equipos predicen algo que las
cuotas y la masa de La Quiniela no tengan ya en cuenta, o al reves, las
sobrevaloran? (Wheatcroft 2020; Parsons & Rohde 2015.)

NO forma parte del pipeline. Solo lee datos y escribe
reports/estudio_sobrerreaccion_rachas.json.

PRERREGISTRO (fijado antes de mirar ningun resultado):
  Datos A: data/memoria_ia/historico_ligas_espana.json (football-data.co.uk,
           1a y 2a, 2023/24-2025/26, cuotas Bet365 previas al partido).
  Datos B: data/memoria_ia/historico_quinielas_lae.json (% de la masa,
           webprincipal.com), cruzado partido a partido con A.
  Probabilidad de mercado: cuotas sin margen por normalizacion proporcional.
  Sorpresa reciente S_k(equipo): suma, en sus ultimos k partidos de liga de
           esa temporada (antes de la fecha), de (puntos - puntos esperados
           por las cuotas). k=5 principal; k=3 y k=8 robustez.
  D = S_local - S_visitante (exige k partidos previos a ambos).
  Familia principal (7 contrastes, Holm al 5%):
    T1 pendiente de r=(ptsL-EptsL)-(ptsV-EptsV) sobre D (k=5). <0 = el
       mercado sobrerreacciona; >0 = infravalora la dinamica.
    T3a racha de >=3 victorias seguidas: gana mas/menos de lo que dicen las cuotas.
    T3b racha de >=3 derrotas seguidas: idem.
    T3c >=5 partidos sin perder: idem.
    T3d >=5 partidos sin ganar: idem.
    M1 la masa carga al equipo en dinamica mas que las cuotas:
       (m1-m2)-(p1-p2) sobre D, controlando (p1-p2).
    M2 el resultado frente a la masa: (I1-I2)-(m1-m2) sobre D, controlando (p1-p2).
  Secundario: T2 terciles de D; T4 validacion fuera de muestra por temporada
    (entrenar en temporadas anteriores, probar en la siguiente).
  Errores estandar: agrupados por fecha de partido; ademas p por permutacion
    (D barajada dentro de liga-temporada) en T1.
  Control de calidad: replica del hallazgo del 26/11 (favorito local >=55%
    con >=2,2 puntos en sus ultimos 5 en casa: 75,7% vs 66,3%, n=214).
"""
import json
import math
import random
import re
import unicodedata
from collections import defaultdict
from datetime import date
from pathlib import Path

import numpy as np

RAIZ = Path(__file__).resolve().parent
SEMILLA = 20261207


# ---------------------------------------------------------------- carga A
def cargar_liga():
    d = json.load(open(RAIZ / "data/memoria_ia/historico_ligas_espana.json", encoding="utf-8"))
    partidos, descartados = [], 0
    for liga, v in d["ligas"].items():
        for temp, tv in v["temporadas"].items():
            for p in tv["partidos"]:
                c = [p.get("cuota_1"), p.get("cuota_x"), p.get("cuota_2")]
                if not all(isinstance(x, (int, float)) and x > 1 for x in c):
                    descartados += 1
                    cuotas = None
                else:
                    inv = [1 / x for x in c]
                    s = sum(inv)
                    cuotas = [x / s for x in inv]
                y, m, dd = map(int, p["fecha"].split("-"))
                partidos.append({
                    "liga": liga, "temp": temp, "fecha": date(y, m, dd),
                    "local": p["local"], "visit": p["visitante"],
                    "gl": p["gl"], "gv": p["gv"], "signo": p["signo"], "p": cuotas,
                })
    partidos.sort(key=lambda x: (x["fecha"], x["liga"], x["local"]))
    return partidos, descartados


PTS = {"1": (3, 0), "X": (1, 1), "2": (0, 3)}


def anotar_forma(partidos):
    """Para cada partido, forma previa de local y visitante (sin fuga de futuro)."""
    hist = defaultdict(list)      # (liga,temp,equipo) -> lista cronologica
    for p in partidos:
        kl, kv = (p["liga"], p["temp"], p["local"]), (p["liga"], p["temp"], p["visit"])
        for lado, k in (("L", kl), ("V", kv)):
            h = hist[k]
            assert all(x["fecha"] < p["fecha"] for x in h), "fuga de futuro"
            f = {"n": len(h)}
            for kk in (3, 5, 8):
                ult = h[-kk:]
                f[f"S{kk}"] = sum(x["pts"] - x["epts"] for x in ult if x["epts"] is not None) \
                    if len(h) >= kk and all(x["epts"] is not None for x in ult) else None
            res = [x["r"] for x in h]

            def racha(cond):
                n = 0
                for r in reversed(res):
                    if cond(r):
                        n += 1
                    else:
                        break
                return n
            f["vict"] = racha(lambda r: r == "G")
            f["derr"] = racha(lambda r: r == "P")
            f["sin_perder"] = racha(lambda r: r != "P")
            f["sin_ganar"] = racha(lambda r: r != "G")
            casa = [x for x in h if x["casa"]]
            f["n_casa"] = len(casa)
            f["ppp_casa5"] = (sum(x["pts"] for x in casa[-5:]) / len(casa[-5:])) if casa else None
            p["f" + lado] = f
        pl, pv = PTS[p["signo"]]
        if p["p"]:
            el = 3 * p["p"][0] + p["p"][1]
            ev = 3 * p["p"][2] + p["p"][1]
        else:
            el = ev = None
        hist[kl].append({"fecha": p["fecha"], "pts": pl, "epts": el, "casa": True,
                         "r": "G" if pl == 3 else "E" if pl == 1 else "P"})
        hist[kv].append({"fecha": p["fecha"], "pts": pv, "epts": ev, "casa": False,
                         "r": "G" if pv == 3 else "E" if pv == 1 else "P"})
    return partidos


# ------------------------------------------------------------ estadistica
def ols_cluster(y, X, grupos):
    """MCO con errores agrupados (CR1). Devuelve beta, ee, z, p (normal)."""
    y = np.asarray(y, float)
    X = np.asarray(X, float)
    n, k = X.shape
    XtX_inv = np.linalg.inv(X.T @ X)
    beta = XtX_inv @ X.T @ y
    e = y - X @ beta
    carne = np.zeros((k, k))
    ids = defaultdict(list)
    for i, g in enumerate(grupos):
        ids[g].append(i)
    for idx in ids.values():
        s = X[idx].T @ e[idx]
        carne += np.outer(s, s)
    G = len(ids)
    V = XtX_inv @ carne @ XtX_inv * (G / (G - 1)) * ((n - 1) / (n - k))
    ee = np.sqrt(np.diag(V))
    z = beta / ee
    p = [math.erfc(abs(v) / math.sqrt(2)) for v in z]
    return beta, ee, z, p, G


def p_normal(z):
    return math.erfc(abs(z) / math.sqrt(2))


def test_grupo(obs):
    """obs: lista de (gano 0/1, prob mercado, fecha). z de calibracion + IC bootstrap por fecha."""
    n = len(obs)
    if n == 0:
        return None
    w = sum(o[0] for o in obs)
    e = sum(o[1] for o in obs)
    var = sum(o[1] * (1 - o[1]) for o in obs)
    z = (w - e) / math.sqrt(var)
    rng = random.Random(SEMILLA)
    por_fecha = defaultdict(list)
    for o in obs:
        por_fecha[o[2]].append(o[0] - o[1])
    claves = list(por_fecha)
    difs = []
    for _ in range(4000):
        tot, cnt = 0.0, 0
        for _k in range(len(claves)):
            v = por_fecha[claves[rng.randrange(len(claves))]]
            tot += sum(v)
            cnt += len(v)
        difs.append(tot / cnt if cnt else 0.0)
    difs.sort()
    return {"n": n, "real_pct": round(100 * w / n, 2), "mercado_pct": round(100 * e / n, 2),
            "dif_pts": round(100 * (w - e) / n, 2), "z": round(z, 3), "p": round(p_normal(z), 4),
            "ic95_dif_pts": [round(100 * difs[100], 2), round(100 * difs[3899], 2)]}


def holm(pvals):
    orden = sorted(pvals.items(), key=lambda kv: kv[1])
    m, out, sigue = len(orden), {}, True
    for i, (k, p) in enumerate(orden):
        umbral = 0.05 / (m - i)
        sig = sigue and p <= umbral
        sigue = sig
        out[k] = {"p": round(p, 5), "umbral_holm": round(umbral, 5), "significativo": bool(sig)}
    return out


def logloss(P, signos):
    idx = {"1": 0, "X": 1, "2": 2}
    return [-math.log(max(p[idx[s]], 1e-12)) for p, s in zip(P, signos)]


def inclinar(p, d, beta):
    w = [p[0] * math.exp(beta * d), p[1], p[2] * math.exp(-beta * d)]
    s = sum(w)
    return [x / s for x in w]


def ajustar_beta(filas):
    """Maxima verosimilitud de beta en p'_i ∝ p_i·exp(beta·D·s_i), s=(+1,0,-1)."""
    mejor, mejor_ll = 0.0, None
    for b in np.linspace(-0.5, 0.5, 2001):
        ll = -sum(logloss([inclinar(f["p"], f["D"], b) for f in filas], [f["signo"] for f in filas]))
        if mejor_ll is None or ll > mejor_ll:
            mejor, mejor_ll = float(b), ll
    return mejor


# ---------------------------------------------------------------- cruce B
ALIAS = {
    "ATHLETIC BILBAO": "ATHLETIC CLUB", "BETIS": "REAL BETIS", "BURGOS": "BURGOS CF",
    "CELTA": "CELTA VIGO", "CEUTA": "AD CEUTA", "CULTURAL": "CULTURAL LEONESA",
    "DEPORTIVO": "LA CORUNA", "FC BARCELONA": "BARCELONA", "RACFERROL": "RACING FERROL",
    "RACSANTANDER": "RACING SANTANDER", "RAYO VALLEC": "VALLECANO", "REAL SOCIEDAD": "SOCIEDAD",
    "SPORTING GIJON": "SP GIJON", "REAL SOCIEDAD B": "SOCIEDAD B",
}


def norm(s):
    s = unicodedata.normalize("NFKD", str(s)).encode("ascii", "ignore").decode().upper()
    s = re.sub(r"[^A-Z0-9 ()]", "", s).strip()
    return ALIAS.get(s, s)


def cruzar_masa(partidos):
    q = json.load(open(RAIZ / "data/memoria_ia/historico_quinielas_lae.json", encoding="utf-8"))
    indice = defaultdict(list)
    equipos = set()
    for p in partidos:
        indice[(norm(p["local"]), norm(p["visit"]))].append(p)
        equipos.add(norm(p["local"]))
    cruzados, sin_cruce, descartes = [], [], defaultdict(int)
    usados = set()
    for temp in ("2023/2024", "2024/2025", "2025/2026"):
        for j in q["temporadas"][temp]["jornadas"]:
            for qp in j["partidos"]:
                if not isinstance(qp.get("num"), int) or qp["num"] > 14:
                    descartes["pleno15"] += 1
                    continue
                l, v = norm(qp.get("local", "")), norm(qp.get("visitante", ""))
                if "(F)" in l or "(F)" in v:
                    descartes["femenino"] += 1
                    continue
                if l not in equipos or v not in equipos:
                    descartes["no_es_liga_espanola"] += 1
                    continue
                if any(qp.get(k) is None for k in ("porc1", "porcX", "porc2")):
                    descartes["sin_porcentaje"] += 1
                    continue
                m = re.search(r"(\d{2})-(\d{2})", str(qp.get("fecha", "")))
                cands = []
                for p in indice.get((l, v), []):
                    mismo_res = f"{p['gl']}-{p['gv']}" == str(qp.get("resultado", "")).strip()
                    cerca = False
                    if m:
                        dq, mq = int(m.group(1)), int(m.group(2))
                        for delta in (-1, 0, 1):
                            try:
                                dref = date(p["fecha"].year, mq, dq)
                            except ValueError:
                                continue
                            if abs((p["fecha"] - dref).days) <= 1:
                                cerca = True
                    if mismo_res and cerca:
                        cands.append(p)
                if len(cands) != 1:
                    sin_cruce.append((temp, j.get("jornada"), qp.get("local"), qp.get("visitante"),
                                      qp.get("fecha"), qp.get("resultado"), len(cands)))
                    continue
                p = cands[0]
                clave = (p["liga"], p["temp"], p["local"], p["visit"])
                if clave in usados:
                    descartes["duplicado_en_quiniela"] += 1
                    continue
                usados.add(clave)
                s = qp["porc1"] + qp["porcX"] + qp["porc2"]
                if not 97 <= s <= 103:
                    descartes["porcentajes_no_suman_100"] += 1
                    continue
                if qp.get("signo_oficial") not in (p["signo"],):
                    descartes["signo_no_coincide"] += 1
                    continue
                cruzados.append((p, [qp["porc1"] / s, qp["porcX"] / s, qp["porc2"] / s]))
    return cruzados, sin_cruce, dict(descartes)


# ------------------------------------------- E: la masa de verdad (26/27)
ALIAS_LOSILLA = {"AT.MADRID": "ath madrid", "ATH.CLUB": "ath bilbao", "CELTA": "celta vigo",
                 "DEPORTIVO": "la coruna", "RACING S.": "santander", "RAYO": "vallecano",
                 "SPORTING": "sp gijon"}


def masa_2627():
    """EXPLORATORIO (definido el 07/12 al descubrir que los % historicos de
    webprincipal NO son la masa, y antes de mirar ningun dato de 26/27).
    Masa = columna LAE de Losilla; referencia = columna Real de Losilla.
    Racha = partidos de liga 26/27 previos a la fecha (calendarios del repo)."""
    from sorpresa_nombrada import cargar_calendarios
    from modelo_dixon_coles import clave_equipo
    cal = sorted([p for p in cargar_calendarios() if p["fecha"] >= date(2026, 8, 1)], key=lambda p: p["fecha"])
    por_par = {}
    for p in cal:
        por_par.setdefault((p["kl"], p["kv"]), p)
    equipos = {p["kl"] for p in cal} | {p["kv"] for p in cal}

    def clave(n):
        n = str(n or "").strip()
        if "(F)" in n:
            return None
        return ALIAS_LOSILLA.get(n) or clave_equipo(n)

    def rachas(k, hasta):
        res = []
        for p in cal:
            if p["fecha"] >= hasta:
                break
            if p["kl"] == k:
                res.append("G" if p["signo"] == "1" else "E" if p["signo"] == "X" else "P")
            elif p["kv"] == k:
                res.append("G" if p["signo"] == "2" else "E" if p["signo"] == "X" else "P")

        def cuenta(cond):
            n = 0
            for r in reversed(res):
                if cond(r):
                    n += 1
                else:
                    break
            return n
        return {"n": len(res), "vict": cuenta(lambda r: r == "G"), "derr": cuenta(lambda r: r == "P"),
                "sin_perder": cuenta(lambda r: r != "P"), "sin_ganar": cuenta(lambda r: r != "G")}

    f = json.load(open(RAIZ / "data/memoria_ia/fuente_losilla.json", encoding="utf-8"))
    obs, desc = [], defaultdict(int)
    vistos = set()
    for jk, j in sorted(f["historico_probabilidades"].items()):
        for x in j.get("partidos") or []:
            if x.get("tipo") != "1X2":
                desc["no_1X2"] += 1
                continue
            kl, kv = clave(x.get("local")), clave(x.get("visitante"))
            if kl not in equipos or kv not in equipos:
                desc["no_es_liga_espanola"] += 1
                continue
            p = por_par.get((kl, kv))
            if not p:
                desc["sin_partido_en_calendario"] += 1
                continue
            fd = x.get("fuentes_detalle") or {}
            lae, real = fd.get("lae"), fd.get("real")
            if not lae or not real or sum(lae.values()) < 95 or sum(real.values()) < 95:
                desc["sin_lae_o_real"] += 1
                continue
            if (kl, kv) in vistos:
                desc["repetido"] += 1
                continue
            try:
                jf = json.load(open(RAIZ / f"data/jornadas/jornada_{int(j['jornada'])}.json", encoding="utf-8"))
                fechas = [date(*map(int, q["fecha"].split("-"))) for q in jf["partidos"] if q.get("fecha")]
                if not fechas or not (min(fechas) - __import__("datetime").timedelta(days=2) <= p["fecha"]
                                      <= max(fechas) + __import__("datetime").timedelta(days=2)):
                    desc["fecha_fuera_de_la_jornada"] += 1
                    continue
            except Exception:
                desc["jornada_ilegible"] += 1
                continue
            vistos.add((kl, kv))
            sl, sr = sum(lae.values()), sum(real.values())
            for lado, k, s_gana in (("L", kl, "1"), ("V", kv, "2")):
                r = rachas(k, p["fecha"])
                obs.append({"jornada": int(j["jornada"]), "equipo": k, "lado": lado,
                            "m": lae[s_gana] / sl, "r": real[s_gana] / sr,
                            "gana": int(p["signo"] == s_gana), **r})
    salida = {"partidos": len(vistos), "observaciones_equipo": len(obs), "descartes": dict(desc),
              "nota": "exploratorio; muestra de una sola temporada"}
    if not obs:
        return salida
    salida["sesgo_general"] = {}
    for nombre, lo, hi in (("no_favorito_<30", 0, .30), ("medio_30_50", .30, .50), ("favorito_50_65", .50, .65),
                           ("favorito_>65", .65, 1.01)):
        g = [o for o in obs if lo <= o["r"] < hi]
        if g:
            salida["sesgo_general"][nombre] = {"n": len(g), "real_losilla_pct": round(100 * np.mean([o["r"] for o in g]), 1),
                                               "masa_lae_pct": round(100 * np.mean([o["m"] for o in g]), 1),
                                               "gana_pct": round(100 * np.mean([o["gana"] for o in g]), 1)}
    salida["rachas"] = {}
    for nombre, campo, minimo in (("3_victorias", "vict", 3), ("3_derrotas", "derr", 3),
                                  ("5_sin_perder", "sin_perder", 5), ("5_sin_ganar", "sin_ganar", 5)):
        flag = [1.0 if o[campo] >= minimo else 0.0 for o in obs]
        g = [o for o, fl in zip(obs, flag) if fl]
        if len(g) < 8:
            salida["rachas"][nombre] = {"n": len(g), "nota": "muestra insuficiente"}
            continue
        X = [[1.0, o["r"], o["r"] ** 2, fl] for o, fl in zip(obs, flag)]
        b, ee, z, pp, G = ols_cluster([o["m"] - o["r"] for o in obs], X, [o["jornada"] for o in obs])
        salida["rachas"][nombre] = {
            "n": len(g), "real_losilla_pct": round(100 * np.mean([o["r"] for o in g]), 1),
            "masa_lae_pct": round(100 * np.mean([o["m"] for o in g]), 1),
            "gana_pct": round(100 * np.mean([o["gana"] for o in g]), 1),
            "carga_extra_de_la_masa_pts": round(100 * float(b[3]), 2), "ee_pts": round(100 * float(ee[3]), 2),
            "z": round(float(z[3]), 2), "p": round(pp[3], 4), "jornadas": G}
    return salida


# ------------------------------------------------------------------ main
def main():
    out = {"generado": "2026-12-07", "prerregistro": __doc__}
    partidos, sin_cuota = cargar_liga()
    anotar_forma(partidos)
    out["datos_A"] = {"partidos": len(partidos), "sin_cuota": sin_cuota}
    val = [p for p in partidos if p["p"]]

    # control de calibracion global del mercado
    out["calibracion_mercado"] = {
        s: {"real_pct": round(100 * sum(p["signo"] == s for p in val) / len(val), 2),
            "mercado_pct": round(100 * sum(p["p"][i] for p in val) / len(val), 2)}
        for i, s in enumerate("1X2")}

    # replica 26/11
    rep = [(int(p["signo"] == "1"), p["p"][0], p["fecha"]) for p in val
           if p["p"][0] >= 0.55 and p["fL"]["n_casa"] >= 3 and p["fL"]["ppp_casa5"] >= 2.2]
    out["replica_26_11"] = test_grupo(rep)

    # T1 y robustez
    def filas_k(k):
        F = []
        for p in val:
            a, b = p["fL"][f"S{k}"], p["fV"][f"S{k}"]
            if a is None or b is None:
                continue
            pl, pv = PTS[p["signo"]]
            el, ev = 3 * p["p"][0] + p["p"][1], 3 * p["p"][2] + p["p"][1]
            F.append({"D": a - b, "r": (pl - el) - (pv - ev), "fecha": p["fecha"], "p": p["p"],
                      "signo": p["signo"], "liga": p["liga"], "temp": p["temp"], "ref": p})
        return F

    pv_familia = {}
    out["T1"] = {}
    for k in (5, 3, 8):
        F = filas_k(k)
        y = [f["r"] for f in F]
        X = [[1.0, f["D"]] for f in F]
        b, ee, z, p, G = ols_cluster(y, X, [f["fecha"] for f in F])
        res = {"n": len(F), "fechas": G, "pendiente": round(float(b[1]), 5), "ee": round(float(ee[1]), 5),
               "z": round(float(z[1]), 3), "p": round(p[1], 4),
               "D_media": round(float(np.mean([f["D"] for f in F])), 4),
               "D_desv": round(float(np.std([f["D"] for f in F])), 4)}
        if k == 5:
            rng = random.Random(SEMILLA)
            grupos = defaultdict(list)
            for i, f in enumerate(F):
                grupos[(f["liga"], f["temp"])].append(i)
            Dv = np.array([f["D"] for f in F])
            yv = np.array(y)

            def pend(dv):
                dc = dv - dv.mean()
                return float((dc * (yv - yv.mean())).sum() / (dc * dc).sum())
            obs = pend(Dv)
            mayor = 0
            NP = 5000
            for _ in range(NP):
                perm = Dv.copy()
                for idx in grupos.values():
                    sub = [perm[i] for i in idx]
                    rng.shuffle(sub)
                    for i, vv in zip(idx, sub):
                        perm[i] = vv
                if abs(pend(perm)) >= abs(obs):
                    mayor += 1
            res["p_permutacion"] = round((mayor + 1) / (NP + 1), 4)
            pv_familia["T1_pendiente_k5"] = p[1]
            res["por_liga"] = {}
            for lg in ("primera", "segunda"):
                Fl = [f for f in F if f["liga"] == lg]
                bb, e2, z2, p2, _ = ols_cluster([f["r"] for f in Fl], [[1.0, f["D"]] for f in Fl],
                                                [f["fecha"] for f in Fl])
                res["por_liga"][lg] = {"n": len(Fl), "pendiente": round(float(bb[1]), 5),
                                       "z": round(float(z2[1]), 3), "p": round(p2[1], 4)}
            res["por_temporada"] = {}
            for t in sorted(set(f["temp"] for f in F)):
                Fl = [f for f in F if f["temp"] == t]
                bb, e2, z2, p2, _ = ols_cluster([f["r"] for f in Fl], [[1.0, f["D"]] for f in Fl],
                                                [f["fecha"] for f in Fl])
                res["por_temporada"][t] = {"n": len(Fl), "pendiente": round(float(bb[1]), 5),
                                           "z": round(float(z2[1]), 3), "p": round(p2[1], 4)}
        out["T1"][f"k{k}"] = res

    # T2 terciles de D (k=5)
    F5 = filas_k(5)
    orden = sorted(F5, key=lambda f: f["D"])
    n3 = len(orden) // 3
    out["T2_terciles"] = {}
    for nombre, sub in (("visitante_en_mejor_dinamica", orden[:n3]), ("parejos", orden[n3:2 * n3]),
                        ("local_en_mejor_dinamica", orden[2 * n3:])):
        out["T2_terciles"][nombre] = {
            "D_medio": round(float(np.mean([f["D"] for f in sub])), 3),
            "gana_local": test_grupo([(int(f["signo"] == "1"), f["p"][0], f["fecha"]) for f in sub]),
            "empate": test_grupo([(int(f["signo"] == "X"), f["p"][1], f["fecha"]) for f in sub]),
            "gana_visitante": test_grupo([(int(f["signo"] == "2"), f["p"][2], f["fecha"]) for f in sub])}

    # T3 rachas
    def obs_racha(campo, minimo, lado=None):
        O = []
        for p in val:
            if lado in (None, "L") and p["fL"][campo] >= minimo:
                O.append((int(p["signo"] == "1"), p["p"][0], p["fecha"]))
            if lado in (None, "V") and p["fV"][campo] >= minimo:
                O.append((int(p["signo"] == "2"), p["p"][2], p["fecha"]))
        return O

    def obs_no_pierde(campo, minimo):
        O = []
        for p in val:
            if p["fL"][campo] >= minimo:
                O.append((int(p["signo"] != "2"), p["p"][0] + p["p"][1], p["fecha"]))
            if p["fV"][campo] >= minimo:
                O.append((int(p["signo"] != "1"), p["p"][2] + p["p"][1], p["fecha"]))
        return O
    out["T3_rachas"] = {}
    for clave, campo, minimo in (("T3a_3_victorias", "vict", 3), ("T3b_3_derrotas", "derr", 3),
                                 ("T3c_5_sin_perder", "sin_perder", 5), ("T3d_5_sin_ganar", "sin_ganar", 5)):
        r = {"gana_todos": test_grupo(obs_racha(campo, minimo)),
             "gana_en_casa": test_grupo(obs_racha(campo, minimo, "L")),
             "gana_fuera": test_grupo(obs_racha(campo, minimo, "V")),
             "no_pierde_todos": test_grupo(obs_no_pierde(campo, minimo))}
        out["T3_rachas"][clave] = r
        pv_familia[clave] = r["gana_todos"]["p"]
    out["T3_robustez"] = {
        "4_victorias": test_grupo(obs_racha("vict", 4)), "5_victorias": test_grupo(obs_racha("vict", 5)),
        "4_derrotas": test_grupo(obs_racha("derr", 4)), "8_sin_perder": test_grupo(obs_racha("sin_perder", 8)),
        "8_sin_ganar": test_grupo(obs_racha("sin_ganar", 8))}

    # T4 fuera de muestra
    out["T4_fuera_de_muestra"] = {}
    for entreno, prueba in ((["2023/2024"], "2024/2025"), (["2023/2024", "2024/2025"], "2025/2026")):
        tr = [f for f in F5 if f["temp"] in entreno]
        te = [f for f in F5 if f["temp"] == prueba]
        beta = ajustar_beta(tr)
        base = logloss([f["p"] for f in te], [f["signo"] for f in te])
        mod = logloss([inclinar(f["p"], f["D"], beta) for f in te], [f["signo"] for f in te])
        dif = np.array(base) - np.array(mod)
        rng = np.random.default_rng(SEMILLA)
        bs = sorted(float(dif[rng.integers(0, len(dif), len(dif))].mean()) for _ in range(4000))
        out["T4_fuera_de_muestra"][prueba] = {
            "n_entreno": len(tr), "n_prueba": len(te), "beta_entrenada": round(beta, 4),
            "logloss_cuotas": round(float(np.mean(base)), 5), "logloss_cuotas_mas_D": round(float(np.mean(mod)), 5),
            "mejora": round(float(dif.mean()), 5), "ic95_mejora": [round(bs[100], 5), round(bs[3899], 5)]}

    # B: la masa
    cruzados, sin_cruce, descartes = cruzar_masa(partidos)
    out["datos_B"] = {"cruzados": len(cruzados), "sin_cruce": len(sin_cruce), "descartes": descartes,
                      "ejemplos_sin_cruce": [list(map(str, x)) for x in sin_cruce[:15]]}
    mm = np.array([m[0] for p, m in cruzados if p["p"]])
    pp1 = np.array([p["p"][0] for p, m in cruzados if p["p"]])
    out["control_B_es_la_masa"] = {
        "correlacion_porc1_con_cuotas": round(float(np.corrcoef(mm, pp1)[0, 1]), 4),
        "diferencia_media_abs_pts": round(100 * float(np.abs(mm - pp1).mean()), 2),
        "veredicto": "Los % historicos de webprincipal siguen a las cuotas (sin sesgo al favorito): NO son el % "
                     "apostado por la masa. M1 y M2 NO contrastan la hipotesis de la masa; se dejan por "
                     "transparencia y se excluyen de la conclusion."}
    FM = []
    for p, m in cruzados:
        if not p["p"] or p["fL"]["S5"] is None or p["fV"]["S5"] is None:
            continue
        I = {"1": 1, "X": 0, "2": -1}[p["signo"]]
        FM.append({"D": p["fL"]["S5"] - p["fV"]["S5"], "fav": p["p"][0] - p["p"][2],
                   "masa": m[0] - m[2], "I": I, "fecha": p["fecha"], "p": p["p"], "m": m, "ref": p})
    X = [[1.0, f["D"], f["fav"]] for f in FM]
    g = [f["fecha"] for f in FM]
    b, ee, z, pp, G = ols_cluster([f["masa"] - f["fav"] for f in FM], X, g)
    out["M1_masa_vs_cuotas"] = {"n": len(FM), "fechas": G,
                                "coef_D": round(float(b[1]), 5), "ee_D": round(float(ee[1]), 5),
                                "z_D": round(float(z[1]), 3), "p_D": round(pp[1], 5),
                                "coef_favoritismo": round(float(b[2]), 4), "z_favoritismo": round(float(z[2]), 2)}
    pv_familia["M1_masa_carga_dinamica"] = pp[1]
    b, ee, z, pp, G = ols_cluster([f["I"] - f["masa"] for f in FM], X, g)
    out["M2_resultado_vs_masa"] = {"n": len(FM), "coef_D": round(float(b[1]), 5), "ee_D": round(float(ee[1]), 5),
                                   "z_D": round(float(z[1]), 3), "p_D": round(pp[1], 5),
                                   "coef_favoritismo": round(float(b[2]), 4), "z_favoritismo": round(float(z[2]), 2)}
    pv_familia["M2_resultado_vs_masa"] = pp[1]

    # tabla practica: equipo en racha, masa vs cuotas vs realidad (solo partidos de quiniela)
    def tabla_masa(campo, minimo):
        filas = []
        for p, m in cruzados:
            if not p["p"]:
                continue
            if p["fL"][campo] >= minimo:
                filas.append((int(p["signo"] == "1"), p["p"][0], m[0], p["fecha"]))
            if p["fV"][campo] >= minimo:
                filas.append((int(p["signo"] == "2"), p["p"][2], m[2], p["fecha"]))
        if not filas:
            return None
        n = len(filas)
        return {"n": n, "gana_real_pct": round(100 * sum(f[0] for f in filas) / n, 2),
                "cuotas_pct": round(100 * sum(f[1] for f in filas) / n, 2),
                "masa_pct": round(100 * sum(f[2] for f in filas) / n, 2),
                "frente_a_cuotas": test_grupo([(f[0], f[1], f[3]) for f in filas]),
                "frente_a_masa": test_grupo([(f[0], min(max(f[2], 1e-6), 1 - 1e-6), f[3]) for f in filas])}
    out["tabla_masa_rachas"] = {
        "3_victorias": tabla_masa("vict", 3), "3_derrotas": tabla_masa("derr", 3),
        "5_sin_perder": tabla_masa("sin_perder", 5), "5_sin_ganar": tabla_masa("sin_ganar", 5)}
    # control: sesgo general de la masa al favorito (para no confundirlo con la racha)
    favs = [(int(p["signo"] == "1"), p["p"][0], m[0], p["fecha"]) for p, m in cruzados if p["p"] and p["p"][0] >= 0.5]
    out["control_masa_favorito_local_50"] = {
        "n": len(favs), "gana_real_pct": round(100 * sum(f[0] for f in favs) / len(favs), 2),
        "cuotas_pct": round(100 * sum(f[1] for f in favs) / len(favs), 2),
        "masa_pct": round(100 * sum(f[2] for f in favs) / len(favs), 2)}

    out["holm_familia_prerregistrada_7"] = holm(pv_familia)
    out["holm_solo_cuotas_5"] = holm({k: v for k, v in pv_familia.items() if not k.startswith("M")})
    out["E_masa_2627_exploratorio"] = masa_2627()
    destino = RAIZ / "reports" / "estudio_sobrerreaccion_rachas.json"
    destino.parent.mkdir(exist_ok=True)
    json.dump(out, open(destino, "w", encoding="utf-8"), ensure_ascii=False, indent=2, default=str)
    return out


if __name__ == "__main__":
    r = main()
    r.pop("prerregistro")
    print(json.dumps(r, ensure_ascii=False, indent=1, default=str))
