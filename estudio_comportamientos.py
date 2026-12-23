"""Estudio predictivo de comportamientos futbolisticos en Primera y Segunda (23/12/2026).

Pregunta: sabiendo como se le han dado los partidos a un equipo HASTA AYER (ventajas que
desperdicia, puntos que rescata, si encaja primero, si remonta, goles que encaja desde el 80,
empates a cero, como le va contra rivales superiores o inferiores), se predice mejor que con
las cuotas solas?

Es un estudio, no un modulo del motor: no cambia ninguna probabilidad ni ningun boleto.

Orden obligatorio (peticion de Codex y de Marc):
    python estudio_comportamientos.py registrar            escribe el prerregistro (sin mirar resultados)
    python estudio_comportamientos.py ejecutar [--csv D]   solo si el prerregistro existe y es de esta version

Datos:
- cronicas: data/memoria_ia/cronicas/<temporada>/esp.1.json y esp.2.json (ESPN, validadas);
- cuotas: football-data.co.uk, media del mercado (AvgH/AvgD/AvgA; si falta, Bet365), sin
  margen por reparto proporcional.

Solo informacion anterior al partido: los rasgos de un equipo salen de sus partidos de liga de
ESA temporada con fecha estrictamente anterior, en la misma sede (casa o fuera) en la que juega
el partido. La clasificacion que decide quien es "superior" es la de antes de cada partido.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import math
import random
import sys
from collections import defaultdict
from datetime import datetime, timezone
from pathlib import Path

import cronicas_espana as ce
import validar_cronicas_espana as vc

ROOT = Path(__file__).resolve().parent
DIRECTORIO = ROOT / "data" / "memoria_ia" / "estudios"
PRERREGISTRO = DIRECTORIO / "comportamientos_prerregistro.json"
RESULTADOS = DIRECTORIO / "comportamientos_resultados.json"

VERSION = "2026-12-23.1"
TEMPORADAS = {"2023_2024": "2324", "2024_2025": "2425", "2025_2026": "2526", "2026_2027": "2627"}
COMPETICIONES = {"esp.1": "SP1.csv", "esp.2": "SP2.csv"}
PLIEGUES = ("2024_2025", "2025_2026", "2026_2027")   # cada una se predice con las temporadas ANTERIORES
MIN_SEDE = 5              # partidos previos del equipo en esa sede, misma temporada
MIN_CASOS = 3             # casos previos del denominador (partidos por delante, por detras, contra superiores...)
MIN_TABLA = 3             # partidos jugados por los dos para decir quien va por encima
UMBRAL_FAVORITO = 0.45    # el mismo "partido con dueno" del resto del proyecto
MIN_ENTRENAMIENTO = 150
MIN_PRUEBA = 50
PERMUTACIONES = 10000
SEMILLA = 20261223
ALFA = 0.05

HIPOTESIS = [
    {"id": "H1", "nombre": "Favoritos que desperdician ventajas", "sedes": ["casa", "fuera"],
     "sujeto": "el favorito de las cuotas (su signo vale 45 % o mas y es el mayor de 1 y 2), jugando en esa sede",
     "rasgo": "de sus partidos previos en esa sede en los que fue por delante en algun momento, la parte que NO gano (minimo 3 partidos por delante)",
     "objetivo": "el favorito no gana", "mercado": "1 menos la probabilidad de su signo"},
    {"id": "H2", "nombre": "Visitantes que rescatan puntos", "sedes": ["fuera"],
     "sujeto": "el visitante",
     "rasgo": "de sus partidos previos fuera en los que fue por detras en algun momento, la parte que no perdio (minimo 3 partidos por detras)",
     "objetivo": "el visitante no pierde (X o 2)", "mercado": "X mas 2"},
    {"id": "H3", "nombre": "Equipos que encajan primero frecuentemente", "sedes": ["casa", "fuera"],
     "sujeto": "el equipo que juega en esa sede",
     "rasgo": "parte de sus partidos previos en esa sede en los que el primer gol fue del rival (el 0-0 cuenta como no encajar primero)",
     "objetivo": "ese equipo no gana", "mercado": "1 menos la probabilidad de su signo"},
    {"id": "H4", "nombre": "Equipos con capacidad de remontada", "sedes": ["casa", "fuera"],
     "sujeto": "el equipo que juega en esa sede",
     "rasgo": "de sus partidos previos en esa sede en los que fue por detras en algun momento, la parte que acabo ganando (minimo 3 partidos por detras)",
     "objetivo": "ese equipo gana", "mercado": "la probabilidad de su signo"},
    {"id": "H5", "nombre": "Equipos que encajan desde el minuto 80", "sedes": ["casa", "fuera"],
     "sujeto": "el equipo que juega en esa sede",
     "rasgo": "goles encajados del minuto 80 en adelante (descuento incluido) por partido previo en esa sede",
     "objetivo": "ese equipo no gana", "mercado": "1 menos la probabilidad de su signo"},
    {"id": "H6", "nombre": "Especialistas en empates 0-0", "sedes": ["partido"],
     "sujeto": "el partido (los dos equipos)",
     "rasgo": "media de la parte de 0-0 del local en sus partidos previos en casa y la del visitante en sus partidos previos fuera",
     "objetivo": "el partido acaba en empate (X)", "mercado": "la probabilidad de la X"},
    {"id": "H7", "nombre": "Equipos que rinden especialmente bien contra rivales superiores", "sedes": ["casa", "fuera"],
     "sujeto": "el equipo que, antes del partido, lleva menos puntos por partido que su rival (3 jugados los dos), jugando en esa sede",
     "rasgo": "puntos por partido en sus partidos previos en esa sede contra rivales que entonces iban por encima (minimo 3)",
     "objetivo": "ese equipo no pierde", "mercado": "1 menos la probabilidad del signo del rival"},
    {"id": "H8", "nombre": "Favoritos que tropiezan contra rivales inferiores", "sedes": ["casa", "fuera"],
     "sujeto": "el favorito de las cuotas (45 % o mas) que ademas lleva mas puntos por partido que su rival, jugando en esa sede",
     "rasgo": "parte de sus partidos previos en esa sede contra rivales que entonces iban por debajo que NO gano (minimo 3)",
     "objetivo": "el favorito no gana", "mercado": "1 menos la probabilidad de su signo"},
]


def pruebas_previstas():
    """Las pruebas de la familia: hipotesis x sede x competicion. Son 28 y la correccion las cuenta todas."""
    return [f"{h['id']}|{sede}|{codigo}" for h in HIPOTESIS for sede in h["sedes"] for codigo in COMPETICIONES]


def prerregistro():
    return {
        "version": VERSION,
        "que_es": "Definiciones escritas ANTES de ejecutar el estudio. Ninguna hipotesis es una regla ni toca el motor.",
        "direccion_esperada": "En las ocho: cuanto mayor es el rasgo, mas probable es el objetivo de lo que dicen las cuotas (coeficiente positivo).",
        "hipotesis": HIPOTESIS,
        "datos": {
            "partidos": "liga de Primera (esp.1) y Segunda (esp.2), temporadas 2023/24 a 2026/27 (la ultima hasta hoy), con cronica valida; las promociones de ascenso no entran",
            "cuotas": "football-data.co.uk, media del mercado (AvgH, AvgD, AvgA; Bet365 si falta), sin margen por reparto proporcional",
            "solo_lo_anterior": (f"rasgos con los partidos de liga de la MISMA temporada y fecha estrictamente anterior, en la misma sede; minimo {MIN_SEDE} "
                                 f"partidos previos en esa sede y {MIN_CASOS} casos en los rasgos condicionados; superior o inferior segun los puntos por partido "
                                 f"de antes del partido, con {MIN_TABLA} jugados los dos"),
        },
        "metodo": {
            "separacion": "Primera y Segunda por separado; casa y fuera por separado (el rasgo se calcula en la sede en la que se juega el partido)",
            "modelo": "regresion logistica del objetivo sobre el logit de la probabilidad del mercado y el rasgo tipificado con la media y la desviacion del entrenamiento",
            "comparacion": "contra la misma regresion sin el rasgo (mercado recalibrado con el mismo entrenamiento); se publica tambien el mercado sin recalibrar",
            "validacion": (f"cronologica fuera de muestra: cada temporada de {list(PLIEGUES)} se predice entrenando solo con las anteriores; "
                           f"un pliegue necesita {MIN_ENTRENAMIENTO} partidos de entrenamiento y {MIN_PRUEBA} de prueba"),
            "medidas": "log-loss y Brier fuera de muestra, calibracion por cuartos de la probabilidad prevista, y en el tercio alto del rasgo lo observado frente a lo previsto por el mercado y por el modelo",
            "significacion": (f"prueba de permutacion de signos, unilateral, sobre la diferencia de log-loss partido a partido ({PERMUTACIONES} permutaciones, "
                              f"semilla {SEMILLA}); correccion de Holm sobre las {len(pruebas_previstas())} pruebas previstas, se puedan evaluar o no"),
        },
        "criterio_de_exito": [
            "el coeficiente del rasgo tiene el signo esperado en todos los pliegues evaluados",
            f"el log-loss fuera de muestra mejora al mercado recalibrado con p de Holm menor que {ALFA}",
            "el Brier fuera de muestra tambien mejora",
            "la mejora de log-loss aparece por separado en al menos dos pliegues",
        ],
        "que_pasa_si_se_cumple": "pasa a seguimiento prospectivo en observacion; no se convierte en regla ni cambia el motor sin otra validacion posterior",
        "que_pasa_si_no": "se publica igual como resultado negativo y no se vuelve a proponer con otra definicion sin registrarla antes",
        "efecto_en_el_14": ("solo para las hipotesis que cumplan el criterio: estructura de 18 EUR (un triple y tres dobles) colocada con las cuotas y con la "
                            "probabilidad ajustada en las jornadas de la 2026/27 con capturas de cuotas fechadas; si ninguna lo cumple, no se calcula"),
        "pruebas_previstas": pruebas_previstas(),
    }


def _huella(datos):
    return hashlib.sha256(json.dumps(datos, ensure_ascii=False, sort_keys=True).encode("utf-8")).hexdigest()


# ---------------------------------------------------------------------------
# Datos: un partido con sus cuotas y el guion de cada equipo
# ---------------------------------------------------------------------------
def guion(cronica, lado):
    """Lo que le paso a un equipo en un partido, leido de los goles en orden."""
    otro = "visitante" if lado == "local" else "local"
    yo = el = 0
    delante = detras = False
    primero = None
    encajados_80 = 0
    for g in sorted((cronica or {}).get("goles") or [], key=lambda g: (g.get("per") or 0, g.get("m") or 0, g.get("x") or 0)):
        if primero is None:
            primero = g.get("lado")
        if g.get("lado") == lado:
            yo += 1
        elif g.get("lado") == otro:
            el += 1
            if g.get("per") == 2 and (g.get("m") or 0) >= 80:
                encajados_80 += 1
        delante, detras = delante or yo > el, detras or el > yo
    resultado = "g" if yo > el else "e" if yo == el else "p"
    return {"resultado": resultado, "puntos": 3 if resultado == "g" else 1 if resultado == "e" else 0,
            "encajo_primero": primero == otro, "por_delante": delante, "por_detras": detras,
            "encajados_80": encajados_80, "cero_cero": yo == 0 and el == 0}


def sin_margen(cuotas):
    """{signo: probabilidad} repartiendo el margen en proporcion; None si alguna cuota no vale."""
    try:
        inversas = {s: 1.0 / float(c) for s, c in cuotas.items()}
    except (TypeError, ValueError, ZeroDivisionError):
        return None
    total = sum(inversas.values())
    if len(inversas) != 3 or total <= 0 or any(v <= 0 or v >= 1 for v in inversas.values()):
        return None
    return {s: v / total for s, v in inversas.items()}


def cuotas_del_csv(contenido):
    """{(local, visitante): probabilidades sin margen} de un CSV de football-data."""
    import csv
    import io
    salida = {}
    for f in csv.DictReader(io.StringIO(contenido)):
        local, visitante = (f.get("HomeTeam") or "").strip(), (f.get("AwayTeam") or "").strip()
        if not local or not visitante:
            continue
        for casa in ("Avg", "B365"):
            q = sin_margen({"1": f.get(casa + "H"), "X": f.get(casa + "D"), "2": f.get(casa + "A")})
            if q:
                salida[(local, visitante)] = q
                break
    return salida


def partidos_con_cuotas(partidos, contenido_csv, temporada, codigo):
    """Partidos de liga con cronica valida y cuotas, ordenados por fecha."""
    liga = [p for p in partidos.values() if p.get("estado") == "terminado" and not ce.es_promocion(p)]
    mapa = vc.emparejar_equipos(liga, vc.filas_del_csv(contenido_csv))
    cuotas = cuotas_del_csv(contenido_csv)
    salida, sin_cuotas, sin_cronica = [], 0, 0
    for p in sorted(liga, key=lambda p: p["f"]):
        cr = p.get("cr") or {}
        q = cuotas.get((mapa.get(p["li"]), mapa.get(p["vi"])))
        if cr.get("estado") != "ok":
            sin_cronica += 1                 # sigue contando para la tabla con su marcador oficial, pero no tiene guion
        if not q:
            sin_cuotas += 1
        salida.append({"temporada": temporada, "codigo": codigo, "fecha": p["f"][:10], "inicio": p["f"], "li": p["li"], "vi": p["vi"],
                       "l": p["l"], "v": p["v"], "final": cr.get("final"), "q": q, "con_guion": cr.get("estado") == "ok",
                       "guion": {"local": guion(cr, "local"), "visitante": guion(cr, "visitante")} if cr.get("estado") == "ok" else None})
    return salida, {"de_liga": len(liga), "sin_cuotas": sin_cuotas, "sin_cronica_valida": sin_cronica}


# ---------------------------------------------------------------------------
# Rasgos: solo con lo anterior a cada partido
# ---------------------------------------------------------------------------
def _parte(numerador, denominador, minimo):
    return numerador / denominador if denominador >= minimo else None


def _ppp(tabla, ident):
    puntos, jugados = tabla.get(ident, (0, 0))
    return (puntos, jugados)


def _superior(tabla, a, b):
    """True si 'a' lleva mas puntos por partido que 'b', False si menos, None si no se puede decir."""
    (pa, ja), (pb, jb) = _ppp(tabla, a), _ppp(tabla, b)
    if min(ja, jb) < MIN_TABLA or pa * jb == pb * ja:
        return None
    return pa * jb > pb * ja


def rasgos_de(entradas):
    """Rasgos de un equipo en una sede a partir de sus entradas previas (ya filtradas por sede)."""
    n = len(entradas)
    if n < MIN_SEDE:
        return None
    cuenta = lambda cond: sum(1 for e in entradas if cond(e))
    delante, detras = cuenta(lambda e: e["por_delante"]), cuenta(lambda e: e["por_detras"])
    superiores = [e for e in entradas if e["rival_superior"] is True]
    inferiores = [e for e in entradas if e["rival_superior"] is False]
    return {
        "n": n,
        "desperdicia": _parte(cuenta(lambda e: e["por_delante"] and e["resultado"] != "g"), delante, MIN_CASOS),
        "rescata": _parte(cuenta(lambda e: e["por_detras"] and e["resultado"] != "p"), detras, MIN_CASOS),
        "encaja_primero": cuenta(lambda e: e["encajo_primero"]) / n,
        "remonta": _parte(cuenta(lambda e: e["por_detras"] and e["resultado"] == "g"), detras, MIN_CASOS),
        "encaja_80": sum(e["encajados_80"] for e in entradas) / n,
        "cero_cero": cuenta(lambda e: e["cero_cero"]) / n,
        "puntos_contra_superiores": _parte(sum(e["puntos"] for e in superiores), len(superiores), MIN_CASOS),
        "tropieza_contra_inferiores": _parte(sum(1 for e in inferiores if e["resultado"] != "g"), len(inferiores), MIN_CASOS),
    }


def filas_de_estudio(partidos):
    """Recorre una temporada de una competicion por FECHAS y devuelve las filas de cada prueba.

    Los partidos de un mismo dia se describen todos con lo anterior a ese dia y solo despues
    se anaden al historial: ningun partido ve a otro del mismo dia.
    Devuelve {"H1|casa": [{"x", "p0", "y", ...}], ...}."""
    filas = defaultdict(list)
    historial = defaultdict(lambda: {"casa": [], "fuera": []})
    tabla = {}
    por_dia = defaultdict(list)
    for p in partidos:
        por_dia[p["fecha"]].append(p)
    for dia in sorted(por_dia):
        hoy = por_dia[dia]
        for p in hoy:
            q = p["q"]
            if not q or not p["final"]:
                continue
            gl, gv = p["final"]
            signo = "1" if gl > gv else "X" if gl == gv else "2"
            base = {"temporada": p["temporada"], "codigo": p["codigo"], "fecha": p["fecha"], "partido": f"{p['l']} - {p['v']}"}
            lados = {"casa": {"id": p["li"], "rival": p["vi"], "signo": "1", "rasgos": rasgos_de(historial[p["li"]]["casa"])},
                     "fuera": {"id": p["vi"], "rival": p["li"], "signo": "2", "rasgos": rasgos_de(historial[p["vi"]]["fuera"])}}
            favorito = "casa" if q["1"] >= q["2"] else "fuera"
            hay_favorito = q[lados[favorito]["signo"]] >= UMBRAL_FAVORITO

            def anade(clave, x, p0, y):
                if x is not None:
                    filas[clave].append({**base, "x": x, "p0": p0, "y": int(y)})

            for sede, lado in lados.items():
                r = lado["rasgos"]
                if not r:
                    continue
                suyo, rival = q[lado["signo"]], q["2" if lado["signo"] == "1" else "1"]
                gana, pierde = signo == lado["signo"], signo not in (lado["signo"], "X")
                es_favorito = hay_favorito and favorito == sede
                superior = _superior(tabla, lado["id"], lado["rival"])
                if es_favorito:
                    anade(f"H1|{sede}", r["desperdicia"], 1 - suyo, not gana)
                if sede == "fuera":
                    anade("H2|fuera", r["rescata"], 1 - rival, not pierde)
                anade(f"H3|{sede}", r["encaja_primero"], 1 - suyo, not gana)
                anade(f"H4|{sede}", r["remonta"], suyo, gana)
                anade(f"H5|{sede}", r["encaja_80"], 1 - suyo, not gana)
                if superior is False:
                    anade(f"H7|{sede}", r["puntos_contra_superiores"], 1 - rival, not pierde)
                if es_favorito and superior is True:
                    anade(f"H8|{sede}", r["tropieza_contra_inferiores"], 1 - suyo, not gana)
            if lados["casa"]["rasgos"] and lados["fuera"]["rasgos"]:
                anade("H6|partido", (lados["casa"]["rasgos"]["cero_cero"] + lados["fuera"]["rasgos"]["cero_cero"]) / 2, q["X"], signo == "X")
        # ahora si: los partidos del dia entran en el historial y en la tabla
        antes = dict(tabla)
        for p in hoy:
            if not p["final"]:
                continue
            gl, gv = p["final"]
            if p["con_guion"]:
                historial[p["li"]]["casa"].append({**p["guion"]["local"], "rival_superior": _superior(antes, p["vi"], p["li"])})
                historial[p["vi"]]["fuera"].append({**p["guion"]["visitante"], "rival_superior": _superior(antes, p["li"], p["vi"])})
            for ident, propios, ajenos in ((p["li"], gl, gv), (p["vi"], gv, gl)):
                puntos, jugados = tabla.get(ident, (0, 0))
                tabla[ident] = (puntos + (3 if propios > ajenos else 1 if propios == ajenos else 0), jugados + 1)
    return filas


# ---------------------------------------------------------------------------
# Modelo y medidas
# ---------------------------------------------------------------------------
def _logit(p):
    p = min(0.99, max(0.01, p))
    return math.log(p / (1 - p))


def _sigmoide(z):
    return 1 / (1 + math.exp(-z)) if z >= 0 else math.exp(z) / (1 + math.exp(z))


def _resolver(matriz, vector):
    """Sistema lineal pequeno por eliminacion de Gauss con pivote."""
    n = len(vector)
    m = [fila[:] + [vector[i]] for i, fila in enumerate(matriz)]
    for i in range(n):
        pivote = max(range(i, n), key=lambda r: abs(m[r][i]))
        m[i], m[pivote] = m[pivote], m[i]
        if abs(m[i][i]) < 1e-12:
            return None
        for r in range(n):
            if r != i:
                f = m[r][i] / m[i][i]
                m[r] = [a - f * b for a, b in zip(m[r], m[i])]
    return [m[i][n] / m[i][i] for i in range(n)]


def ajustar_logistica(X, y, iteraciones=50, pena=1e-6):
    """Regresion logistica por Newton. X: filas de regresores (con la constante). Devuelve los coeficientes."""
    k = len(X[0])
    beta = [0.0] * k
    for _ in range(iteraciones):
        grad = [0.0] * k
        hess = [[pena if i == j else 0.0 for j in range(k)] for i in range(k)]
        for fila, obs in zip(X, y):
            p = _sigmoide(sum(b * v for b, v in zip(beta, fila)))
            for i in range(k):
                grad[i] += (obs - p) * fila[i]
                for j in range(k):
                    hess[i][j] += p * (1 - p) * fila[i] * fila[j]
        grad = [g - pena * b for g, b in zip(grad, beta)]
        paso = _resolver(hess, grad)
        if paso is None:
            break
        beta = [b + s for b, s in zip(beta, paso)]
        if max(abs(s) for s in paso) < 1e-8:
            break
    return beta


def _perdida(p, y):
    p = min(1 - 1e-9, max(1e-9, p))
    return -(math.log(p) if y else math.log(1 - p))


def p_de_permutacion(diferencias, permutaciones=PERMUTACIONES, semilla=SEMILLA):
    """P unilateral de que la media de las diferencias sea mayor que cero, cambiando signos al azar."""
    if not diferencias:
        return None
    observada = sum(diferencias)
    azar = random.Random(semilla)
    iguales_o_mas = sum(1 for _ in range(permutaciones)
                        if sum(d if azar.random() < 0.5 else -d for d in diferencias) >= observada - 1e-12)
    return (iguales_o_mas + 1) / (permutaciones + 1)


def holm(valores, total):
    """{clave: p ajustada} con la correccion de Holm sobre 'total' pruebas (las que faltan cuentan)."""
    ordenadas = sorted(valores.items(), key=lambda kv: kv[1])
    ajustadas, maximo = {}, 0.0
    for i, (clave, p) in enumerate(ordenadas):
        maximo = max(maximo, min(1.0, (total - i) * p))
        ajustadas[clave] = maximo
    return ajustadas


def evaluar(filas, pliegues=PLIEGUES, con_predicciones=False):
    """Validacion cronologica de una prueba. Devuelve el informe con todo lo medido.
    Con 'con_predicciones' anade en '_predicciones' cada partido de prueba con su fila de origen
    (para medir decisiones con ellas); quien lo pida debe quitarlo antes de publicar."""
    predicciones, por_pliegue = [], []
    for temporada in pliegues:
        entreno = [f for f in filas if f["temporada"] < temporada]
        prueba = [f for f in filas if f["temporada"] == temporada]
        if len(entreno) < MIN_ENTRENAMIENTO or len(prueba) < MIN_PRUEBA:
            por_pliegue.append({"temporada": temporada, "entrenamiento": len(entreno), "prueba": len(prueba), "evaluado": False})
            continue
        media = sum(f["x"] for f in entreno) / len(entreno)
        desviacion = math.sqrt(sum((f["x"] - media) ** 2 for f in entreno) / len(entreno))
        if desviacion < 1e-9:
            por_pliegue.append({"temporada": temporada, "entrenamiento": len(entreno), "prueba": len(prueba), "evaluado": False, "motivo": "el rasgo no varia"})
            continue
        z = lambda f: (f["x"] - media) / desviacion
        y = [f["y"] for f in entreno]
        base = ajustar_logistica([[1.0, _logit(f["p0"])] for f in entreno], y)
        completo = ajustar_logistica([[1.0, _logit(f["p0"]), z(f)] for f in entreno], y)
        corte = sorted(f["x"] for f in entreno)[(2 * len(entreno)) // 3]
        del_pliegue = []
        for f in prueba:
            p_base = _sigmoide(base[0] + base[1] * _logit(f["p0"]))
            p_modelo = _sigmoide(completo[0] + completo[1] * _logit(f["p0"]) + completo[2] * z(f))
            del_pliegue.append({"y": f["y"], "p0": f["p0"], "p_base": p_base, "p_modelo": p_modelo, "alto": f["x"] >= corte, "fila": f})
        predicciones += del_pliegue
        mejora = sum(_perdida(d["p_base"], d["y"]) - _perdida(d["p_modelo"], d["y"]) for d in del_pliegue) / len(del_pliegue)
        por_pliegue.append({"temporada": temporada, "entrenamiento": len(entreno), "prueba": len(prueba), "evaluado": True,
                            "coeficiente_del_rasgo": round(completo[2], 4), "mejora_de_log_loss": round(mejora, 5)})
    evaluados = [p for p in por_pliegue if p["evaluado"]]
    informe = {"filas": len(filas), "pliegues": por_pliegue, "evaluable": bool(predicciones)}
    if not predicciones:
        return informe
    n = len(predicciones)
    media_de = lambda f: sum(f(d) for d in predicciones) / n
    diferencias = [_perdida(d["p_base"], d["y"]) - _perdida(d["p_modelo"], d["y"]) for d in predicciones]
    altos = [d for d in predicciones if d["alto"]]
    cuartos = []
    orden = sorted(predicciones, key=lambda d: d["p_modelo"])
    for i in range(4):
        tramo = orden[i * n // 4:(i + 1) * n // 4]
        if tramo:
            cuartos.append({"partidos": len(tramo), "previsto_por_el_modelo": round(sum(d["p_modelo"] for d in tramo) / len(tramo), 4),
                            "observado": round(sum(d["y"] for d in tramo) / len(tramo), 4)})
    informe.update({
        "fuera_de_muestra": n,
        "observado": round(media_de(lambda d: d["y"]), 4),
        "previsto_por_el_mercado": round(media_de(lambda d: d["p0"]), 4),
        "log_loss": {"mercado_sin_recalibrar": round(media_de(lambda d: _perdida(d["p0"], d["y"])), 5),
                     "mercado_recalibrado": round(media_de(lambda d: _perdida(d["p_base"], d["y"])), 5),
                     "con_el_rasgo": round(media_de(lambda d: _perdida(d["p_modelo"], d["y"])), 5)},
        "brier": {"mercado_sin_recalibrar": round(media_de(lambda d: (d["p0"] - d["y"]) ** 2), 5),
                  "mercado_recalibrado": round(media_de(lambda d: (d["p_base"] - d["y"]) ** 2), 5),
                  "con_el_rasgo": round(media_de(lambda d: (d["p_modelo"] - d["y"]) ** 2), 5)},
        "mejora_de_log_loss": round(sum(diferencias) / n, 5),
        "p_sin_corregir": p_de_permutacion(diferencias),
        "signo_esperado_en_todos_los_pliegues": all(p["coeficiente_del_rasgo"] > 0 for p in evaluados),
        "pliegues_con_mejora": sum(1 for p in evaluados if p["mejora_de_log_loss"] > 0),
        "tercio_alto_del_rasgo": ({"partidos": len(altos), "observado": round(sum(d["y"] for d in altos) / len(altos), 4),
                                   "previsto_por_el_mercado": round(sum(d["p0"] for d in altos) / len(altos), 4),
                                   "previsto_por_el_modelo": round(sum(d["p_modelo"] for d in altos) / len(altos), 4)} if altos else None),
        "calibracion_por_cuartos": cuartos,
    })
    if con_predicciones:
        informe["_predicciones"] = predicciones
    return informe


def veredictos(pruebas, total=None):
    """Aplica Holm sobre TODAS las pruebas previstas y el criterio de exito escrito en el prerregistro.
    'total' es el numero de pruebas de la familia (por defecto, las 28 de este estudio)."""
    total = total or len(pruebas_previstas())
    ps = {clave: p["p_sin_corregir"] for clave, p in pruebas.items() if p.get("evaluable")}
    ajustadas = holm(ps, total)
    for clave, p in pruebas.items():
        if not p.get("evaluable"):
            p["veredicto"] = "no evaluable: faltan partidos en algun pliegue"
            continue
        p["p_de_holm"] = round(ajustadas[clave], 4)
        cumple = {"signo": p["signo_esperado_en_todos_los_pliegues"], "log_loss": p["mejora_de_log_loss"] > 0 and ajustadas[clave] < ALFA,
                  "brier": p["brier"]["con_el_rasgo"] < p["brier"]["mercado_recalibrado"], "dos_pliegues": p["pliegues_con_mejora"] >= 2}
        p["criterio"] = cumple
        p["veredicto"] = "cumple el criterio: pasa a seguimiento prospectivo" if all(cumple.values()) else "no demostrada"
    return pruebas


def _csv(temporada, codigo, directorio):
    if directorio:
        return (Path(directorio) / f"{TEMPORADAS[temporada]}_{COMPETICIONES[codigo]}").read_text(encoding="utf-8-sig", errors="replace")
    import requests
    r = requests.get(vc.URL.format(temporada=TEMPORADAS[temporada], fichero=COMPETICIONES[codigo]),
                     headers={"User-Agent": "quiniela-ia-pipeline/1.0 (python-requests)"}, timeout=25)
    r.raise_for_status()
    return r.content.decode("utf-8-sig", errors="replace")


def ejecutar(directorio_csv=None):
    registro = json.loads(PRERREGISTRO.read_text(encoding="utf-8"))
    if registro.get("contenido", {}).get("version") != VERSION or registro.get("sha256") != _huella(prerregistro()):
        raise SystemExit("NO SE EJECUTA: el prerregistro guardado no es el de esta version del estudio. Registrar antes.")
    filas, datos = defaultdict(list), {}
    for codigo in COMPETICIONES:
        for temporada in TEMPORADAS:
            partidos = ce.cargar(temporada, codigo)["partidos"]
            if not partidos:
                datos[f"{codigo}|{temporada}"] = {"de_liga": 0}
                continue
            lista, cuenta = partidos_con_cuotas(partidos, _csv(temporada, codigo, directorio_csv), temporada, codigo)
            datos[f"{codigo}|{temporada}"] = cuenta
            for clave, nuevas in filas_de_estudio(lista).items():
                filas[f"{clave}|{codigo}"] += nuevas
    pruebas = veredictos({clave: evaluar(filas.get(clave, [])) for clave in pruebas_previstas()})
    cumplen = [c for c, p in pruebas.items() if p.get("veredicto", "").startswith("cumple")]
    salida = {"version": VERSION, "ejecutado_en": datetime.now(timezone.utc).isoformat(timespec="seconds"),
              "prerregistro": {"sha256": registro["sha256"], "registrado_en": registro["registrado_en"]},
              "aviso": ("'observado' es lo que paso; 'previsto' es una probabilidad estimada antes del partido. Ningun resultado de aqui "
                        "cambia el motor ni el boleto."),
              "datos": datos, "pruebas": pruebas, "cumplen_el_criterio": cumplen,
              "efecto_en_el_14": ("no se calcula: ninguna hipotesis cumple el criterio y no hay probabilidad ajustada que colocar" if not cumplen
                                  else "pendiente: hay hipotesis que cumplen; calcular con las capturas fechadas de la 2026/27")}
    DIRECTORIO.mkdir(parents=True, exist_ok=True)
    RESULTADOS.write_text(json.dumps(salida, ensure_ascii=False, indent=1) + "\n", encoding="utf-8", newline="\n")
    return salida


def main(argv=None):
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    sub = ap.add_subparsers(dest="orden", required=True)
    sub.add_parser("registrar", help="escribe el prerregistro; se niega si ya hay resultados de esta version")
    e = sub.add_parser("ejecutar", help="ejecuta el estudio registrado")
    e.add_argument("--csv", default=None, help="carpeta con los CSV de football-data ya descargados (2324_SP1.csv...); sin ella usa la red")
    args = ap.parse_args(argv)
    if args.orden == "registrar":
        if RESULTADOS.exists():
            try:
                if json.loads(RESULTADOS.read_text(encoding="utf-8")).get("version") == VERSION:
                    print("NO SE REGISTRA: ya hay resultados de esta version. Una definicion nueva necesita una version nueva.")
                    return 1
            except ValueError:
                pass
        contenido = prerregistro()
        DIRECTORIO.mkdir(parents=True, exist_ok=True)
        PRERREGISTRO.write_text(json.dumps({"registrado_en": datetime.now(timezone.utc).isoformat(timespec="seconds"),
                                            "sha256": _huella(contenido), "contenido": contenido}, ensure_ascii=False, indent=1) + "\n",
                                encoding="utf-8", newline="\n")
        print(f"Prerregistro {VERSION} escrito: {len(HIPOTESIS)} hipotesis, {len(pruebas_previstas())} pruebas previstas.")
        return 0
    salida = ejecutar(args.csv)
    for clave, p in salida["pruebas"].items():
        if not p.get("evaluable"):
            print(f"{clave}: {p['veredicto']} ({p['filas']} filas)")
            continue
        print(f"{clave}: n={p['fuera_de_muestra']} observado {p['observado']:.3f} mercado {p['previsto_por_el_mercado']:.3f} | log-loss "
              f"{p['log_loss']['mercado_recalibrado']:.4f} -> {p['log_loss']['con_el_rasgo']:.4f} (mejora {p['mejora_de_log_loss']:+.5f}) | "
              f"p {p['p_sin_corregir']:.3f} Holm {p['p_de_holm']:.3f} | {p['veredicto']}")
    print(f"Cumplen el criterio: {salida['cumplen_el_criterio'] or 'ninguna'}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
