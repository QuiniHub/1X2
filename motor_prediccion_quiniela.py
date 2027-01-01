import argparse
import math
import json
import re
import unicodedata
from datetime import datetime, timezone
from pathlib import Path

from compuerta_jornada import estado_compuerta
from datos_profesionales import buscar_partido as buscar_datos_profesionales_partido
from memoria_autonoma_quiniela import confianza_signos as niveles_confianza_signos

try:
    from modelo_metricas_1x2 import (
        build_prediction_state,
        feature_row_for_match,
        load_trained_model,
        predict_model as predict_modelo_entrenado,
    )
except Exception:
    build_prediction_state = None
    feature_row_for_match = None
    load_trained_model = None
    predict_modelo_entrenado = None


ROOT = Path(__file__).resolve().parent
DATA = ROOT / "data"
MEMORIA = DATA / "memoria_ia" / "aprendizaje_global.json"
APRENDIZAJE_PROPIO = DATA / "aprendizaje_ia.json"
PESOS_DINAMICOS = DATA / "memoria_ia" / "pesos_dinamicos.json"
CONTEXTO_EQUIPOS = DATA / "contexto_equipos.json"
DATOS_PROFESIONALES = DATA / "datos_profesionales.json"
CONTEXTO_COMPETITIVO = DATA / "memoria_ia" / "contexto_competitivo.json"
PATRONES_COMPETITIVOS = DATA / "memoria_ia" / "patrones_competitivos.json"
HISTORIAL_ENFRENTAMIENTOS = DATA / "memoria_ia" / "historial_enfrentamientos.json"
PERFILES_EQUIPOS = DATA / "memoria_ia" / "perfiles_equipos.json"
CLASIFICACIONES_MUNDIAL = DATA / "memoria_ia" / "clasificaciones_mundial_2026.json"
FUENTE_LOSILLA = DATA / "memoria_ia" / "fuente_losilla.json"
CALIBRACION_PROBABILIDADES = DATA / "memoria_ia" / "calibracion_probabilidades.json"
METRICAS_PROBABILISTICAS = DATA / "memoria_ia" / "metricas_probabilisticas.json"
PRETEMPORADA = DATA / "memoria_ia" / "pretemporada_2026_2027.json"
FUENTE_LESIONES_LALIGA = DATA / "memoria_ia" / "fuente_lesiones_laliga.json"
FUENTE_LESIONES_RESPALDO = DATA / "memoria_ia" / "fuente_lesiones_jornadaperfecta.json"
SORPRESAS_MERCADO = DATA / "memoria_ia" / "sorpresas_mercado.json"
JORNADAS = DATA / "jornadas"
PREDICCIONES = DATA / "predicciones"
JUGADAS = DATA / "quinielas_jugadas"
MODELO_PREDICTIVO = DATA / "modelo_predictivo"

PRECIO_APUESTA = 0.75
IMPORTE_MINIMO = 1.50
PRECIO_ELIGE8 = 0.50


def cargar_json(path, defecto=None):
    if defecto is None:
        defecto = {}
    if not path.exists():
        return defecto
    return json.loads(path.read_text(encoding="utf-8"))


def guardar_json(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")


def reparar_mojibake(texto):
    texto = str(texto or "")
    try:
        reparado = texto.encode("latin1").decode("utf-8")
        if "�" not in reparado:
            return reparado
    except (UnicodeEncodeError, UnicodeDecodeError):
        pass
    return texto


def normalizar(texto):
    texto = reparar_mojibake(texto).lower()
    texto = unicodedata.normalize("NFD", texto)
    texto = "".join(c for c in texto if unicodedata.category(c) != "Mn")
    texto = re.sub(r"\b(fc|cf|cd|sd|ud|rcd|rc|sad|club|real|de|del|la|el)\b", " ", texto)
    texto = re.sub(r"[^a-z0-9]+", " ", texto)
    return " ".join(texto.split()).strip()


def detectar_jornada_activa():
    # Auditoria 16/11/2026: la jornada OBJETIVO la decide jornada_objetivo_quiniela
    # (la siguiente a la ultima aprendida, por fecha real). El maximo por fecha
    # de abajo se queda solo como respaldo: con dos jornadas abiertas (J22
    # martes-jueves y J23 fin de semana) devolvia la ultima y se generaba la
    # prediccion equivocada al ejecutar el motor sin argumento.
    try:
        from jornada_objetivo_quiniela import jornada_objetivo_prediccion
        objetivo = int(jornada_objetivo_prediccion() or 0)
        if objetivo and (JORNADAS / f"jornada_{objetivo}.json").exists():
            return objetivo
    except Exception as exc:
        # Auditoria 26/11/2026: antes era "except: pass" y se caia al
        # respaldo sin dejar rastro.
        print(f"AVISO detectar_jornada_activa: jornada_objetivo_prediccion fallo ({type(exc).__name__}: {exc}); se usa el respaldo por fecha.")
    # Orden CRONOLOGICO por fecha real de los partidos, nunca max(numero):
    # la numeracion de La Quiniela se reinicia cada temporada, asi que hoy
    # (J4 de 26/27 conviviendo con jornada_76.json de 25/26) el maximo por
    # numero devolveria 76. Era una mina latente -el pipeline pasa la
    # jornada objetivo por otra via-, desactivada en la auditoria del
    # 01/09/2026. Mismo patron numero-vs-fecha corregido ya 8+ veces.
    candidatas = []
    for path in JORNADAS.glob("jornada_*.json"):
        data = cargar_json(path, {})
        numero = data.get("jornada")
        if not isinstance(numero, int):
            m = re.search(r"(\d+)", path.stem)
            numero = int(m.group(1)) if m else 0
        if not numero:
            continue
        fechas = sorted(
            str(p.get("fecha") or "")[:10]
            for p in data.get("partidos", [])
            if re.match(r"^\d{4}-\d{2}-\d{2}", str(p.get("fecha") or ""))
        )
        candidatas.append(((fechas[-1] if fechas else ""), numero))
    if not candidatas:
        # Antes devolvia 61 fijo (una jornada de la 25/26): mejor parar.
        raise SystemExit("No hay ficheros de jornada en data/jornadas: no se puede decidir la jornada activa.")
    return max(candidatas)[1]


def equipos_memoria(memoria):
    equipos = []
    for liga in ("primera", "segunda"):
        equipos.extend(memoria.get("ligas", {}).get(liga, {}).get("equipos", []))
    return equipos


def es_equipo_liga_f(nombre):
    """Los partidos de Liga F (futbol femenino) llevan un sufijo "(F)" en el
    nombre -ej. "Eibar (F)", "Real Madrid (F)". Bug real confirmado el
    28/08/2026: normalizar("Eibar (F)") da "eibar f", que sigue puntuando
    107.5 contra "SD Eibar" (el club masculino, unico que existe en
    memoria/contexto -no hay ninguna fuente de datos de Liga F en el
    pipeline) porque "eibar" sigue siendo substring completo del resultado.
    Sin este corte, varios partidos de Liga F salian con calidad_datos
    "alta" basada en las estadisticas del equipo MASCULINO homonimo."""
    nombre = str(nombre or "")
    # J23 (22/11/2026): "Tenerife (F) - Madrid CFF" llego sin sufijo en el
    # visitante y el ajuste de Liga F real se salto el partido (0-3, fallo).
    # Un "CFF" (Club de Futbol Femenino) es femenino por definicion.
    # Auditoria 26/11/2026: siete ficheros de jornada traen "Alaves Femenino"
    # (renombrado tras el partido) y el guardian no lo veia: el partido
    # recibia fuerza, alertas y bajas del Deportivo Alaves masculino y se
    # saltaba el modelo de Liga F. "Femenino/Femenina/Femeni" es femenino
    # por definicion (se quitan acentos antes de mirar).
    if re.search(r"\(\s*f\s*\)\s*$", nombre, re.I) or re.search(r"\bCFF\b", nombre):
        return True
    plano = "".join(
        c for c in unicodedata.normalize("NFD", reparar_mojibake(nombre).lower())
        if unicodedata.category(c) != "Mn"
    )
    return bool(re.search(r"\b(femenino|femenina|femeni)\b", plano))


# --- Buscador de nombres (auditoria 26/11/2026, novena aparicion de la
# familia colision-de-nombres). Con un solo token en comun bastaba para
# pasar el umbral de 55, asi que un token GENERICO entregaba los datos de un
# club espanol a otro equipo: "B. Dortmund"/"B. Munich" -> Real Sociedad B
# (por la "b"), "Sporting de Portugal" -> Sporting de Gijon (caso real J24:
# las 5 bajas del Sporting movieron un partido de Champions), "Cd Atletico
# Paso" -> Atletico de Madrid (prior 57% ante el Sevilla en Copa), "Cf Rayo
# Majadahonda" -> Rayo Vallecano, "Racing Ferrol" -> Racing de Santander,
# "R Jaen Cf"/"R. Zaragoza" -> bajas de la Real Sociedad B (por la "r"), y
# "Deportivo" -> Deportivo Alaves (empate resuelto por orden de lista).
# Reglas:
#   1. Los tokens de 1 caracter no cuentan ("R." es "Real", "B." es
#      Borussia/Bayern), salvo la "b" FINAL, que marca filial.
#   2. Un token generico no basta: hace falta al menos un token distintivo
#      en comun (o igualdad completa del nombre).
#   3. El nombre corto de las fuentes espanolas ("Sporting", "Racing",
#      "Rayo", "Atletico", "Deportivo", "Athletic") es SIEMPRE el club de
#      LaLiga: se expande a su forma completa antes de comparar.
#   4. Primer equipo y filial ("Real Sociedad B", "Celta Fortuna") son
#      equipos distintos: nunca casan entre si.
#   5. Empate entre dos equipos distintos = ambiguo = None (antes ganaba
#      el primero de la lista).
TOKENS_GENERICOS_EQUIPO = {
    "madrid", "barcelona",
    "sporting", "atletico", "athletic", "racing", "rayo", "deportivo",
    "deportiva", "union", "balompie", "olimpico", "inter", "dinamo",
}
ABREVIATURAS_EQUIPO = {"at": "atletico", "atl": "atletico", "ath": "athletic"}
NOMBRE_CORTO_EQUIPO = {
    "sporting": "sporting gijon",
    "racing": "racing santander",
    "rayo": "rayo vallecano",
    "atletico": "atletico madrid",
    "deportivo": "deportivo coruna",
    "athletic": "athletic bilbao",
}
TOKENS_RELLENO_EQUIPO = {"futbol"}
MARCADORES_FILIAL_EQUIPO = {"fortuna"}


def tokens_nombre_equipo(nombre):
    """Tokens comparables de un nombre de equipo (ver reglas de arriba)."""
    tokens = [ABREVIATURAS_EQUIPO.get(t, t) for t in normalizar(nombre).split()]
    limpios = []
    for i, token in enumerate(tokens):
        if len(token) == 1 and not (token == "b" and i == len(tokens) - 1 and i > 0):
            continue
        limpios.append(token)
    sin_relleno = [t for t in limpios if t not in TOKENS_RELLENO_EQUIPO]
    if sin_relleno:
        limpios = sin_relleno
    if len(limpios) == 1 and limpios[0] in NOMBRE_CORTO_EQUIPO:
        limpios = NOMBRE_CORTO_EQUIPO[limpios[0]].split()
    return limpios


def _es_filial(tokens):
    return bool(tokens) and (
        (len(tokens) > 1 and tokens[-1] == "b") or any(t in MARCADORES_FILIAL_EQUIPO for t in tokens)
    )


def puntuacion_nombre_equipo(candidato, objetivo):
    if es_equipo_liga_f(objetivo) or es_equipo_liga_f(candidato):
        return 0
    base_tokens = tokens_nombre_equipo(candidato)
    buscado_tokens = tokens_nombre_equipo(objetivo)
    base = " ".join(base_tokens)
    buscado = " ".join(buscado_tokens)
    if not base or not buscado:
        return 0
    if base == buscado:
        return 1000
    if _es_filial(base_tokens) != _es_filial(buscado_tokens):
        return 0

    comunes = [token for token in base_tokens if token in buscado_tokens]
    if not comunes:
        return 0
    # Hace falta al menos un token distintivo en comun: "sporting",
    # "atletico", "madrid"... solos no identifican a ningun club.
    if all(token in TOKENS_GENERICOS_EQUIPO for token in comunes):
        return 0

    cobertura_buscado = len(comunes) / max(len(buscado_tokens), 1)
    cobertura_base = len(comunes) / max(len(base_tokens), 1)
    score = len(comunes) * 30 + cobertura_buscado * 45 + cobertura_base * 35
    if base in buscado or buscado in base:
        score += 20
    score -= abs(len(base_tokens) - len(buscado_tokens)) * 8
    return score


def mejor_coincidencia_nombre(pares, nombre, umbral=55):
    """Devuelve (valor, score) del mejor candidato de `pares` [(nombre_candidato,
    valor), ...] para `nombre`, o (None, 0) si no llega al umbral O si dos
    equipos DISTINTOS empatan en cabeza (ambiguo: mejor sin datos que con
    los datos de otro club). Dos entradas del mismo equipo no son empate."""
    mejor = None
    mejor_score = 0
    mejor_clave = None
    empate = False
    for nombre_candidato, valor in pares or []:
        score = puntuacion_nombre_equipo(nombre_candidato, nombre)
        if score <= 0:
            continue
        clave = " ".join(tokens_nombre_equipo(nombre_candidato))
        if score > mejor_score:
            mejor, mejor_score, mejor_clave, empate = valor, score, clave, False
        elif score == mejor_score and clave != mejor_clave:
            empate = True
    if mejor_score < umbral or empate:
        return None, 0
    return mejor, mejor_score


def mejor_coincidencia_equipo(items, nombre, getter):
    mejor, _ = mejor_coincidencia_nombre(
        [(getter(item), item) for item in items or []], nombre
    )
    return mejor


def buscar_equipo(memoria, nombre):
    return mejor_coincidencia_equipo(
        equipos_memoria(memoria),
        nombre,
        lambda equipo: equipo.get("equipo", ""),
    )


def equipos_contexto(contexto):
    return contexto.get("equipos", {})


def buscar_contexto_equipo(contexto, nombre):
    entradas = [
        {"equipo": equipo, "datos": datos}
        for equipo, datos in equipos_contexto(contexto).items()
    ]
    mejor = mejor_coincidencia_equipo(entradas, nombre, lambda item: item.get("equipo", ""))
    return mejor.get("datos") if mejor else None


def equipos_contexto_competitivo(contexto):
    equipos = []
    for liga in ("primera", "segunda"):
        for equipo in (contexto.get(liga) or {}).get("equipos", []):
            equipos.append({**equipo, "liga": liga})
    return equipos


def buscar_contexto_competitivo(contexto, nombre):
    return mejor_coincidencia_equipo(
        equipos_contexto_competitivo(contexto),
        nombre,
        lambda equipo: equipo.get("equipo", ""),
    )


def valor_motivacion(equipo):
    orden = {"baja": 0, "media": 1, "alta": 2, "maxima": 3}
    if not equipo or not objetivos_en_juego_de_verdad(equipo):
        return 0
    return orden.get(str(equipo.get("motivacion_competitiva", "baja")).lower(), 0)


def objetivo_descenso(equipo):
    # Mismo principio de Marc (28/08/2026) que objetivo_cerrado_motor/
    # necesidad_viva_motor mas abajo: la permanencia solo se juega de
    # verdad a falta de unas 10 jornadas. Via independiente al mismo bug
    # real -ajustar_por_motivacion() leia "objetivos"/"motivacion_competitiva"
    # directamente sin pasar por esos guardas, asi que seguia inflando la
    # urgencia de Levante-Betis en la Jornada 3 (pj=2) incluso despues de
    # arreglar ajustar_por_patrones_aprendidos.
    if not equipo or not objetivos_en_juego_de_verdad(equipo):
        return False
    for objetivo in equipo.get("objetivos", []):
        texto = f"{objetivo.get('objetivo', '')} {objetivo.get('estado', '')}".lower()
        if "descenso" in texto or "riesgo" in texto:
            return True
    return False


def objetivos_texto(equipo):
    if not equipo:
        return "sin contexto competitivo claro"
    objetivos = []
    for objetivo in equipo.get("objetivos", [])[:3]:
        nombre = str(objetivo.get("objetivo", "")).replace("_", " ")
        estado = str(objetivo.get("estado", "")).replace("_", " ")
        if nombre:
            objetivos.append(f"{nombre} ({estado})")
    return ", ".join(objetivos) if objetivos else "sin objetivo fuerte detectado"


def forma_float(tendencias, clave, divisor):
    try:
        return float(tendencias.get(clave) or 0) / divisor
    except Exception:
        return 0.0


def fuerza(equipo, condicion):
    if not equipo:
        return 0.0
    pj = max(float(equipo.get("pj") or 0), 1.0)
    cond = equipo.get(condicion, {})
    cond_pj = max(float(cond.get("pj") or 0), 1.0)
    tendencias = equipo.get("tendencias", {})
    ppg = float(equipo.get("pts") or 0) / pj
    dg = float(equipo.get("dg") or 0) / pj
    cond_ppg = float(cond.get("pts") or 0) / cond_pj
    forma_5 = forma_float(tendencias, "forma_5_pts", 5.0)
    forma_10 = forma_float(tendencias, "forma_10_pts", 10.0)
    aceleracion = forma_5 - forma_10
    empates = float(tendencias.get("empates_pct") or 0)
    return (
        ppg * 30
        + dg * 12
        + cond_ppg * 20
        + forma_5 * 14
        + forma_10 * 12
        + aceleracion * 6
        + empates * 0.08
    )


# Fuerza por calidad de calendario (strength of schedule, 2026-09-06):
# fuerza() cuenta puntos sin mirar contra QUIEN se lograron -ganar 3 puntos
# al lider vale lo mismo que ganarselos al colista, y a principio de
# temporada eso convierte un calendario facil en "fuerza" falsa (2a raiz de
# la autopsia J4 26/27). Correccion de primer orden: puntos extra virtuales
# equivalentes a (ppg medio de los rivales ya enfrentados - ppg medio de la
# liga) por partido jugado. Verificado en backtest sobre J1-J4 26/27 con los
# datos exactos pre-cierre de cada jornada (snapshots de git): junto al
# suelo de mercado paso de 17/48 a 19/48 aciertos de signo top y +1.0pt de
# probabilidad media al signo real, sin empeorar ninguna jornada. K=1.0 es
# el credito teorico completo; 1.5 daba 20/48 pero con peor probabilidad
# media -no se afina mas con solo 48 partidos de muestra.
K_FUERZA_CALENDARIO = 1.0
CALENDARIOS_LIGA = [DATA / "calendario_primera.json", DATA / "calendario_segunda.json"]
_SOS_CALENDARIO_CACHE = None


def _fuerza_calendario_equipos():
    """{nombre_calendario: delta_opp} por liga: cuanto mejor/peor que la
    media de su liga era el rival medio ya enfrentado por cada equipo."""
    global _SOS_CALENDARIO_CACHE
    if _SOS_CALENDARIO_CACHE is not None:
        return _SOS_CALENDARIO_CACHE
    tabla = {}
    for ruta in CALENDARIOS_LIGA:
        cal = cargar_json(ruta, {})
        pts, pj, rivales = {}, {}, {}
        for jor in cal.get("jornadas") or []:
            for p in jor.get("partidos") or []:
                res = str(p.get("resultado") or "")
                if "-" not in res:
                    continue
                try:
                    gl, gv = (int(x) for x in res.split("-", 1))
                except ValueError:
                    continue
                local, visitante = p.get("local"), p.get("visitante")
                pl = 3 if gl > gv else (1 if gl == gv else 0)
                pv = 3 if gv > gl else (1 if gl == gv else 0)
                for equipo, puntos, rival in ((local, pl, visitante), (visitante, pv, local)):
                    if not equipo:
                        continue
                    pts[equipo] = pts.get(equipo, 0) + puntos
                    pj[equipo] = pj.get(equipo, 0) + 1
                    rivales.setdefault(equipo, []).append(rival)
        if not pts:
            continue
        ppg = {e: pts[e] / pj[e] for e in pts}
        media_liga = sum(ppg.values()) / len(ppg)
        for equipo, lista in rivales.items():
            opp = [ppg[r] for r in lista if r in ppg]
            if opp:
                tabla[equipo] = (sum(opp) / len(opp)) - media_liga
    _SOS_CALENDARIO_CACHE = tabla
    return tabla


def ajustar_equipo_por_calendario(equipo, nombre):
    """Copia del equipo de memoria con los puntos corregidos por la calidad
    real de su calendario. Sin datos de calendario (ligas nordicas, Liga F
    -puntuacion_nombre_equipo ya devuelve 0 en cruces de genero-, pj=0) el
    equipo vuelve tal cual: la señal solo actua cuando existe de verdad."""
    if not equipo or float(equipo.get("pj") or 0) <= 0:
        return equipo
    tabla = _fuerza_calendario_equipos()
    mejor, mejor_score = None, 0
    for candidato, delta in tabla.items():
        score = puntuacion_nombre_equipo(candidato, nombre)
        if score > mejor_score:
            mejor, mejor_score = delta, score
    if mejor is None or mejor_score < 55:
        return equipo
    ajustado = dict(equipo)
    ajustado["pts"] = float(equipo.get("pts") or 0) + K_FUERZA_CALENDARIO * float(equipo.get("pj") or 0) * mejor
    ajustado["sos_delta_opp"] = round(mejor, 3)
    return ajustado


_PRETEMPORADA_CACHE = None


def _pretemporada_equipos():
    global _PRETEMPORADA_CACHE
    if _PRETEMPORADA_CACHE is None:
        datos = cargar_json(PRETEMPORADA, {})
        _PRETEMPORADA_CACHE = datos.get("equipos") or {}
    return _PRETEMPORADA_CACHE


def fuerza_pretemporada(nombre_equipo):
    """Estimacion de fuerza a partir de los amistosos de pretemporada -SOLO
    se usa como respaldo cuando la temporada real todavia no tiene ningun
    partido oficial jugado (pj=0 en aprendizaje_global.json). No es indicio
    de nivel tactico real (rotaciones, pruebas), pero el balance V-E-D y la
    dinamica/estado animico de pretemporada si tienen valor real -acordado
    explicitamente con Marc el 2026-08-11 para el arranque de LaLiga 26/27.
    Misma escala que fuerza() (ppg*30 + dg*12) para no descompensar el
    reparto de pesos con el modelo entrenado."""
    equipos = _pretemporada_equipos()
    entradas = [{"equipo": nombre, **datos} for nombre, datos in equipos.items()]
    mejor = mejor_coincidencia_equipo(entradas, nombre_equipo, lambda item: item.get("equipo", ""))
    if not mejor:
        return 0.0
    partidos = max(
        float(mejor.get("v", 0)) + float(mejor.get("e", 0)) + float(mejor.get("d", 0)), 1.0
    )
    ppg = (float(mejor.get("v", 0)) * 3 + float(mejor.get("e", 0))) / partidos
    dg = (float(mejor.get("gf", 0)) - float(mejor.get("gc", 0))) / partidos
    return ppg * 30 + dg * 12


def dinamica_texto(equipo):
    if not equipo:
        return ""
    tendencias = equipo.get("tendencias", {})
    forma_5 = float(tendencias.get("forma_5_pts") or 0)
    forma_10 = float(tendencias.get("forma_10_pts") or 0)
    if forma_10 <= 0:
        return "sin dinámica de 10 jornadas suficiente"
    media_5 = forma_5 / 5.0
    media_10 = forma_10 / 10.0
    if media_5 >= media_10 + 0.35:
        etiqueta = "dinámica positiva reciente"
    elif media_5 <= media_10 - 0.35:
        etiqueta = "dinámica negativa reciente"
    else:
        etiqueta = "dinámica estable"
    return f"forma últimos 5/10: {forma_5:.0f}/{forma_10:.0f} puntos, {etiqueta}"


def normalizar_probs(probs):
    probs = {k: max(float(probs.get(k, 1)), 1.0) for k in ("1", "X", "2")}
    total = sum(probs.values()) or 1
    return {k: round(v / total * 100, 1) for k, v in probs.items()}


def preparar_modelo_predictivo_runtime(root=ROOT):
    manifest = cargar_json(Path(root) / "data" / "modelo_predictivo" / "modelo_actual.json", {})
    runtime = {
        "activo": False,
        "manifest": manifest,
        "motivo": "",
        "modelo": None,
        "states": None,
        "priors": None,
    }
    if not all((build_prediction_state, feature_row_for_match, load_trained_model, predict_modelo_entrenado)):
        runtime["motivo"] = "modulo_modelo_metricas_no_disponible"
        return runtime
    try:
        modelo = load_trained_model(root)
    except Exception as exc:
        runtime["motivo"] = f"error_cargando_modelo: {exc}"
        return runtime
    if modelo is None:
        runtime["motivo"] = "artefacto_modelo_no_disponible"
        return runtime
    try:
        states, priors = build_prediction_state(Path(root) / "data" / "jornadas")
    except Exception as exc:
        runtime["motivo"] = f"error_preparando_estado_historico: {exc}"
        return runtime
    runtime.update({"activo": True, "modelo": modelo, "states": states, "priors": priors, "motivo": "ok"})
    return runtime


def ajustar_por_modelo_entrenado(probs, partido, runtime, peso=0.24):
    if not runtime or not runtime.get("activo"):
        return probs, {
            "activo": False,
            "motivo": (runtime or {}).get("motivo", "runtime_no_inicializado"),
            "peso": 0.0,
        }
    try:
        row = feature_row_for_match(partido, runtime["states"], runtime["priors"], JORNADAS)
        pred = predict_modelo_entrenado(runtime["modelo"], row)
        probs_modelo = {signo: round(float(pred.get(signo, 0.0)) * 100.0, 1) for signo in ("1", "X", "2")}
        mezcladas = normalizar_probs({
            signo: float(probs.get(signo, 0.0)) * (1.0 - peso) + probs_modelo[signo] * peso
            for signo in ("1", "X", "2")
        })
        return mezcladas, {
            "activo": True,
            "peso": peso,
            "probabilidades_modelo": probs_modelo,
            "probabilidades_previas": {signo: probs.get(signo) for signo in ("1", "X", "2")},
            "version_id": (runtime.get("manifest") or {}).get("version_id"),
            "estado_modelo": (runtime.get("manifest") or {}).get("estado"),
            "competicion": row.get("competicion"),
            "baseline_modelo": {signo: round(float(row.get("prob_baseline", {}).get(signo, 0.0)) * 100.0, 1) for signo in ("1", "X", "2")},
        }
    except Exception as exc:
        return probs, {"activo": False, "motivo": f"error_inferencia_modelo: {exc}", "peso": 0.0}


PESOS_DINAMICOS_REFERENCIA = {
    "forma_reciente": 0.20,
    "casa_fuera": 0.15,
    "clasificacion": 0.16,
    "goles": 0.12,
    "empate": 0.10,
    "sorpresa": 0.09,
    "motivacion_competitiva": 0.07,
    "necesidad_descenso_ascenso_europa": 0.07,
    "fatiga": 0.02,
    "bajas": 0.02,
}

LIMITES_PESOS_DINAMICOS = {
    "empate": (0.06, 0.18),
    "sorpresa": (0.05, 0.16),
}


def limitar(valor, minimo, maximo):
    return max(min(float(valor), maximo), minimo)


def limites_peso(clave, referencia):
    return LIMITES_PESOS_DINAMICOS.get(clave, (max(referencia * 0.45, 0.01), min(referencia * 1.8, 0.24)))


def normalizar_con_limites(valores):
    actuales = {clave: max(float(valor), 0.0) for clave, valor in valores.items()}
    for _ in range(8):
        total = sum(actuales.values()) or 1.0
        actuales = {clave: valor / total for clave, valor in actuales.items()}
        fijos = {}
        libres = {}
        for clave, valor in actuales.items():
            minimo, maximo = limites_peso(clave, PESOS_DINAMICOS_REFERENCIA[clave])
            if valor < minimo:
                fijos[clave] = minimo
            elif valor > maximo:
                fijos[clave] = maximo
            else:
                libres[clave] = valor
        if not fijos:
            break
        restante = max(1.0 - sum(fijos.values()), 0.0)
        suma_libres = sum(libres.values()) or 1.0
        actuales = {**fijos, **{clave: valor / suma_libres * restante for clave, valor in libres.items()}}
        if all(limites_peso(clave, PESOS_DINAMICOS_REFERENCIA[clave])[0] <= valor <= limites_peso(clave, PESOS_DINAMICOS_REFERENCIA[clave])[1] for clave, valor in actuales.items()):
            break
    total = sum(actuales.values()) or 1.0
    return {clave: round(valor / total, 4) for clave, valor in actuales.items()}


def normalizar_pesos_dinamicos(pesos, decay=0.94):
    data = dict(pesos or {})
    valores = data.get("pesos") or {}
    normalizados = {}
    for clave, referencia in PESOS_DINAMICOS_REFERENCIA.items():
        try:
            valor = float(valores.get(clave, referencia))
        except (TypeError, ValueError):
            valor = referencia
        valor = referencia + (valor - referencia) * decay
        minimo, maximo = limites_peso(clave, referencia)
        normalizados[clave] = limitar(valor, minimo, maximo)

    normalizados = normalizar_con_limites(normalizados)
    data["pesos"] = normalizados
    data["referencia"] = data.get("referencia") or PESOS_DINAMICOS_REFERENCIA
    data["normalizacion_runtime"] = {
        "aplicada": True,
        "decay": decay,
        "limites": LIMITES_PESOS_DINAMICOS,
        "motivo": "Evitar saturacion de pesos dinamicos antes de ajustar probabilidades.",
    }
    return data


def _clave_perfil_es_liga_f(clave_normalizada):
    # Las claves de perfiles_equipos.json son nombres YA normalizados: el
    # marcador femenino sobrevive como " f" final o "femenino"/"femenina".
    texto = str(clave_normalizada or "")
    return texto.endswith(" f") or "femen" in texto


def ajustar_por_calibracion(probs, calibracion):
    """Cierra el circuito de calibracion (auditoria 01/09/2026: el sistema
    MEDIA que su franja 50-60% solo acertaba el 47% y ese dato no corregia
    nada -aprendizaje decorativo). Corrige el signo top hacia su tasa real
    medida, con tres frenos: solo con muestra suficiente del bucket
    (muestra_suficiente=true, que exige n>=30 en calibrar_probabilidades),
    solo si la desviacion supera los 3 puntos (ruido fuera), y con tope de
    4 puntos de movimiento -un empujon, no un secuestro. Lo recortado (o
    añadido) se reparte proporcionalmente entre los otros dos signos y se
    renormaliza."""
    top = signo_top(probs)
    p_top = float(probs.get(top, 0.0))
    bucket = f"{int(p_top // 10) * 10}-{int(p_top // 10) * 10 + 10}"
    datos = ((calibracion or {}).get("por_bucket_top") or {}).get(bucket) or {}
    if not datos.get("muestra_suficiente"):
        return probs, {"activo": False, "motivo": f"bucket {bucket} sin muestra suficiente"}
    desviacion = float(datos.get("desviacion_calibracion") or 0.0)
    if abs(desviacion) <= 3.0:
        return probs, {"activo": False, "motivo": f"bucket {bucket} bien calibrado ({desviacion:+.1f})"}
    correccion = max(-4.0, min(4.0, desviacion))
    nuevos = dict(probs)
    nuevos[top] = max(1.0, p_top + correccion)
    resto = [s for s in ("1", "X", "2") if s != top]
    total_resto = sum(float(probs.get(s, 0.0)) for s in resto) or 1.0
    for s in resto:
        nuevos[s] = max(1.0, float(probs.get(s, 0.0)) - correccion * float(probs.get(s, 0.0)) / total_resto)
    return normalizar_probs(nuevos), {
        "activo": True,
        "bucket": bucket,
        "desviacion_medida": desviacion,
        "correccion_aplicada": round(correccion, 2),
        "lectura": f"Calibracion real del bucket {bucket}: el motor decia {datos.get('prob_top_media')}% y acerto el {datos.get('precision_real')}% (n={datos.get('total')}); signo top corregido {correccion:+.1f} pts.",
    }


def buscar_perfil_autonomo(perfiles, nombre):
    equipos = (perfiles or {}).get("equipos") or {}
    clave = normalizar(nombre)
    if clave in equipos:
        return equipos[clave]
    # Bug real (01/09/2026, J4 publicada): esta funcion NO pasaba por
    # puntuacion_nombre_equipo (y su corte de Liga F), y con score>=1 un
    # solo token compartido bastaba -"Sevilla (F)" recibia el perfil del
    # Sevilla FC masculino, "Atletico de Madrid (F)" el del Atletico
    # masculino, y "Logroño (F)" el de At. Madrid (F) (casados por el token
    # suelto "f"). Septima aparicion de la familia colision-de-nombres.
    # Regla: los dos lados deben coincidir en genero, y el marcador
    # femenino no cuenta como token de coincidencia.
    es_f = es_equipo_liga_f(nombre) or _clave_perfil_es_liga_f(clave)
    MARCADORES_F = {"f", "femenino", "femenina", "femeni"}

    # Auditoria 26/11/2026 (J25 publicada): "Real Betis Balompie" recibia el
    # perfil de "Belgica" (1 partido, ppp 3,0). La clave venia con mojibake
    # ("ba lgica") y el prefijo de 2 letras "ba" casaba con "balompie",
    # empatando a 1 con "betis"; ganaba la primera del dict. Y "Real
    # Sociedad de Futbol" recibia "r sociedad" (2 partidos) en vez de
    # "sociedad" (la muestra real). Reglas nuevas:
    #   - los tokens de 1 letra ("r" de "R. Sociedad") y el relleno
    #     ("futbol") no cuentan; "at"/"atl"/"ath" se expanden;
    #   - el prefijo solo vale con 3 letras o mas en el token corto;
    #   - un token generico ("rayo", "atletico", "madrid"...) solo no
    #     identifica a nadie: hace falta uno distintivo o cobertura mutua
    #     completa ("Rayo Majadahonda" no es "rayo");
    #   - empate entre claves del MISMO equipo -> la de mas partidos;
    #     empate entre equipos DISTINTOS -> ambiguo -> None.
    def _piezas(texto):
        tokens = [ABREVIATURAS_EQUIPO.get(t, t) for t in str(texto).split() if t not in MARCADORES_F]
        utiles = [
            t for i, t in enumerate(tokens)
            if (len(t) > 1 or (t == "b" and i == len(tokens) - 1 and i > 0)) and t not in TOKENS_RELLENO_EQUIPO
        ]
        if len(utiles) == 1 and utiles[0] in NOMBRE_CORTO_EQUIPO:
            utiles = NOMBRE_CORTO_EQUIPO[utiles[0]].split()
        return frozenset(utiles)

    def _token_casa(p, cs):
        return any(
            c == p or (min(len(p), len(c)) >= 3 and (c.startswith(p) or p.startswith(c)))
            for c in cs
        )

    def _partidos(perfil):
        try:
            return float((perfil or {}).get("partidos_total") or 0)
        except (TypeError, ValueError, AttributeError):
            return 0.0

    piezas = _piezas(clave)
    if not piezas:
        return None
    mejor = None
    mejor_score = 0
    mejor_piezas = None
    ambiguo = False
    for key, perfil in equipos.items():
        if _clave_perfil_es_liga_f(key) != es_f:
            continue
        candidato = _piezas(key)
        if not candidato:
            continue
        # Primer equipo y filial son equipos distintos.
        if ("b" in candidato) != ("b" in piezas):
            continue
        comunes = [p for p in piezas if _token_casa(p, candidato)]
        score = len(comunes)
        if score <= 0:
            continue
        # Bono solo con cobertura MUTUA de tokens. El bono anterior por
        # substring de cadena ("madrid f" es substring de "atletico madrid
        # f") premiaba justo a la clave que IGNORA el token distintivo
        # ("atletico") y entregaba el perfil del club equivocado.
        mutua = all(_token_casa(p, candidato) for p in piezas) \
            and all(_token_casa(c, piezas) for c in candidato)
        if not mutua and all(c in TOKENS_GENERICOS_EQUIPO for c in comunes):
            continue
        if mutua:
            score += 3
        if score > mejor_score:
            mejor, mejor_score, mejor_piezas, ambiguo = perfil, score, candidato, False
        elif score == mejor_score:
            if candidato == mejor_piezas:
                if _partidos(perfil) > _partidos(mejor):
                    mejor = perfil
            else:
                ambiguo = True
    if ambiguo or mejor_score < 1:
        return None
    return mejor


def valor_perfil(perfil, seccion, clave, defecto=0.0):
    try:
        return float(((perfil or {}).get(seccion) or {}).get(clave, defecto) or defecto)
    except (TypeError, ValueError):
        return defecto


def resumen_perfil_autonomo(perfil):
    if not perfil:
        return {}
    resumen = perfil.get("resumen_ponderado") or {}
    forma = perfil.get("forma_reciente") or {}
    return {
        "equipo": perfil.get("equipo"),
        "partidos_total": perfil.get("partidos_total"),
        "puntos_por_partido": resumen.get("puntos_por_partido"),
        "empates_pct": resumen.get("empates_pct"),
        "surprise_score_medio": resumen.get("surprise_score_medio"),
        "forma_5_ppp": forma.get("forma_5_ppp"),
        "forma_10_ppp": forma.get("forma_10_ppp"),
        "racha_actual": forma.get("racha_actual"),
    }


def ajustar_por_perfiles_autonomos(probs, perfiles, local_nombre, visitante_nombre):
    local = buscar_perfil_autonomo(perfiles, local_nombre)
    visitante = buscar_perfil_autonomo(perfiles, visitante_nombre)
    if not local or not visitante:
        return probs, 0.0, [], local, visitante

    p = dict(probs)
    local_ppp = (
        valor_perfil(local, "resumen_ponderado", "puntos_por_partido")
        + valor_perfil(local, "local", "puntos_por_partido")
        + valor_perfil(local, "forma_reciente", "forma_5_ppp")
    ) / 3.0
    visitante_ppp = (
        valor_perfil(visitante, "resumen_ponderado", "puntos_por_partido")
        + valor_perfil(visitante, "visitante", "puntos_por_partido")
        + valor_perfil(visitante, "forma_reciente", "forma_5_ppp")
    ) / 3.0
    diff = local_ppp - visitante_ppp
    ajuste = max(min(diff * 2.4, 4.2), -4.2)
    p["1"] += ajuste
    p["2"] -= ajuste

    empate_medio = (
        valor_perfil(local, "resumen_ponderado", "empates_pct")
        + valor_perfil(visitante, "resumen_ponderado", "empates_pct")
    ) / 2.0
    if empate_medio >= 28:
        p["X"] += min((empate_medio - 28.0) * 0.22, 3.0)
    elif empate_medio <= 17:
        p["X"] -= min((17.0 - empate_medio) * 0.12, 1.2)

    sorpresa_medio = (
        valor_perfil(local, "resumen_ponderado", "surprise_score_medio")
        + valor_perfil(visitante, "resumen_ponderado", "surprise_score_medio")
    ) / 2.0
    riesgo_extra = max(0.0, min((sorpresa_medio - 45.0) * 0.18, 8.0))
    lecturas = [
        "Memoria autonoma: perfiles persistentes ponderados por actualidad ajustan forma y local/visitante.",
        f"Perfil local {local.get('equipo')}: ppp={local_ppp:.2f}; perfil visitante {visitante.get('equipo')}: ppp={visitante_ppp:.2f}.",
    ]
    if empate_medio >= 28:
        lecturas.append(f"Memoria autonoma: tendencia de empate conjunta alta ({empate_medio:.1f}%).")
    if riesgo_extra:
        lecturas.append(f"Memoria autonoma: historial de sorpresa medio elevado ({sorpresa_medio:.1f}).")
    return normalizar_probs(p), round(riesgo_extra, 2), lecturas, local, visitante


def peso_dinamico(pesos, clave):
    try:
        return float((pesos.get("pesos") or {}).get(clave, PESOS_DINAMICOS_REFERENCIA[clave]))
    except (TypeError, ValueError, KeyError):
        return PESOS_DINAMICOS_REFERENCIA.get(clave, 0.0)


def delta_peso(pesos, clave):
    referencia = (pesos.get("referencia") or PESOS_DINAMICOS_REFERENCIA).get(clave, PESOS_DINAMICOS_REFERENCIA.get(clave, 0.0))
    return peso_dinamico(pesos, clave) - float(referencia or 0.0)


def alertas_contexto(datos):
    return {str(alerta).lower() for alerta in (datos or {}).get("alertas", [])}


def ajustar_por_pesos_dinamicos(probs, pesos, local_comp, visitante_comp, contexto_local, contexto_visitante):
    if not pesos or not isinstance(pesos.get("pesos"), dict):
        return probs, 0.0, []

    p = dict(probs)
    riesgo_extra = 0.0
    lecturas = []
    top = signo_top(p)

    d_empate = delta_peso(pesos, "empate")
    if d_empate > 0:
        ajuste = min(d_empate * 38, 1.8)
        p["X"] += ajuste
        riesgo_extra += ajuste * 1.4
        lecturas.append("Pesos dinamicos: se refuerza ligeramente la X por fallos historicos de empate.")

    d_sorpresa = delta_peso(pesos, "sorpresa")
    if d_sorpresa > 0:
        ajuste_top = min(d_sorpresa * 42, 2.0)
        p[top] -= ajuste_top
        for signo in ("1", "X", "2"):
            if signo != top:
                p[signo] += ajuste_top / 2
        # Antes: d_sorpresa * 120 -un multiplicador fuera de escala (aportaba
        # ~7.8 de riesgo el solo, frente a topes de 1-2 del resto) que inflaba
        # la incertidumbre de TODOS los partidos de la jornada (auditoria
        # 01/09/2026). Ahora proporcional al ajuste real aplicado, como los
        # demas.
        riesgo_extra += ajuste_top * 2.0
        lecturas.append("Pesos dinamicos: se suaviza el favorito por memoria de sorpresas no cubiertas.")

    d_clasificacion = delta_peso(pesos, "clasificacion")
    if d_clasificacion < 0 and top in {"1", "2"}:
        ajuste = min(abs(d_clasificacion) * 30, 1.2)
        p[top] -= ajuste
        p["X"] += ajuste * 0.55
        riesgo_extra += ajuste
        lecturas.append("Pesos dinamicos: la clasificacion pura pesa algo menos antes de dejar fijo.")

    d_motivacion = max(delta_peso(pesos, "motivacion_competitiva"), 0.0)
    d_necesidad = max(delta_peso(pesos, "necesidad_descenso_ascenso_europa"), 0.0)
    if (d_motivacion or d_necesidad) and (necesidad_viva_motor(local_comp) or necesidad_viva_motor(visitante_comp)):
        ajuste = min((d_motivacion + d_necesidad) * 22, 1.6)
        if necesidad_viva_motor(local_comp):
            p["1"] += ajuste
        if necesidad_viva_motor(visitante_comp):
            p["2"] += ajuste
        p["X"] += ajuste * 0.5
        riesgo_extra += ajuste * 2.0
        lecturas.append("Pesos dinamicos: la necesidad competitiva viva tiene mas peso acumulado.")

    # Los tres pesos siguientes estaban en pesos_dinamicos.json pero NO se
    # usaban (auditoria 01/09/2026: "goles" era el peso mas alto del archivo
    # y no tenia ningun efecto). Su delta vs referencia dice cuanto fiarse
    # de esa señal BASE, y el signo top es quien la porta -mismos topes
    # pequeños que el resto (nudge, no secuestro). "fatiga" sigue sin
    # conectar a proposito: no existe ninguna fuente de fatiga que modular.
    d_goles = delta_peso(pesos, "goles")
    if abs(d_goles) > 0.005 and top in {"1", "2"}:
        ajuste = max(-1.5, min(1.5, d_goles * 30))
        p[top] += ajuste
        if ajuste < 0:
            p["X"] += abs(ajuste) * 0.55
        riesgo_extra += abs(ajuste) * 0.8
        lecturas.append("Pesos dinamicos: la diferencia de goles esta " + ("ganando" if ajuste > 0 else "perdiendo") + " fiabilidad medida.")

    d_forma = delta_peso(pesos, "forma_reciente")
    if d_forma < -0.005 and top in {"1", "2"}:
        ajuste = min(abs(d_forma) * 25, 1.2)
        p[top] -= ajuste
        p["X"] += ajuste * 0.55
        riesgo_extra += ajuste
        lecturas.append("Pesos dinamicos: la forma reciente ha fallado mas de lo esperado; el favorito se suaviza.")

    d_casa = delta_peso(pesos, "casa_fuera")
    if abs(d_casa) > 0.005:
        ajuste = max(-1.0, min(1.0, d_casa * 25))
        p["1"] += ajuste
        if ajuste < 0:
            p["X"] += abs(ajuste) * 0.5
        riesgo_extra += abs(ajuste) * 0.8
        lecturas.append("Pesos dinamicos: el factor campo se recalibra segun aciertos reales.")

    d_bajas = max(delta_peso(pesos, "bajas"), 0.0)
    if d_bajas:
        alertas_local = alertas_contexto(contexto_local)
        alertas_visitante = alertas_contexto(contexto_visitante)
        alertas_riesgo = {"lesiones", "sanciones", "dudas"}
        ajuste = min(d_bajas * 22, 0.8)
        if alertas_local & alertas_riesgo:
            p["1"] -= ajuste
            p["X"] += ajuste * 0.5
            riesgo_extra += ajuste
        if alertas_visitante & alertas_riesgo:
            p["2"] -= ajuste
            p["X"] += ajuste * 0.5
            riesgo_extra += ajuste

    return normalizar_probs(p), round(riesgo_extra, 2), lecturas


def aplicar_patron_posicion(probs, memoria, posicion):
    perfil = memoria.get("quiniela", {}).get("historico_csv", {}).get("perfil_por_posicion", {}).get(str(posicion), {})
    if not perfil:
        return probs
    return normalizar_probs({
        "1": probs["1"] * 0.88 + float(perfil.get("1", 33.3)) * 0.12,
        "X": probs["X"] * 0.88 + float(perfil.get("X", 33.3)) * 0.12,
        "2": probs["2"] * 0.88 + float(perfil.get("2", 33.3)) * 0.12,
    })


def calcular_probabilidades(memoria, partido):
    local = ajustar_equipo_por_calendario(
        buscar_equipo(memoria, partido.get("local", "")), partido.get("local", "")
    )
    visitante = ajustar_equipo_por_calendario(
        buscar_equipo(memoria, partido.get("visitante", "")), partido.get("visitante", "")
    )
    fl = fuerza(local, "local")
    fv = fuerza(visitante, "visitante")

    # Reinicio de temporada: sin partidos oficiales jugados aun, fuerza() da
    # 0 a todos los equipos por igual y el motor pierde toda capacidad de
    # diferenciar -cae en un reparto casi neutro con el empate siempre
    # inflado. Usar la pretemporada real como estimacion provisional
    # mientras pj siga a 0; se sustituye solo en cuanto haya partidos
    # oficiales de verdad.
    if not local or float(local.get("pj") or 0) == 0:
        fl = fuerza_pretemporada(partido.get("local", ""))
    if not visitante or float(visitante.get("pj") or 0) == 0:
        fv = fuerza_pretemporada(partido.get("visitante", ""))

    diff = fl - fv

    probs = {
        "1": 37 + max(min(diff * 0.52, 24), -20),
        "X": 29 + max(0, 10 - abs(diff) * 0.20),
        "2": 34 + max(min(-diff * 0.52, 24), -20),
    }

    if local and visitante:
        emp_l = float(local.get("tendencias", {}).get("empates_pct") or 0)
        emp_v = float(visitante.get("tendencias", {}).get("empates_pct") or 0)
        if (emp_l + emp_v) / 2 >= 28:
            probs["X"] += 5
        if float(local.get("gc") or 0) / max(float(local.get("pj") or 1), 1) > 1.35:
            probs["2"] += 3
        if float(visitante.get("gc") or 0) / max(float(visitante.get("pj") or 1), 1) > 1.35:
            probs["1"] += 3

    probs = normalizar_probs(probs)
    probs = aplicar_patron_posicion(probs, memoria, partido.get("num"))
    return probs, local, visitante, round(diff, 2)


# Dixon-Coles (1997) como prior estadistico principal para partidos de clubes
# espanoles (02/10/2026, aprobado por Marc tras la investigacion mundial).
# Backtest previo (backtest_dixon_coles.json): sobre los 81 partidos espanoles
# de la quiniela 26/27 J1-J9 (walk-forward, sin fuga de futuro), D-C puro dio
# RPS 0,201 y 53,1% de signo vs 0,222 / 44,4% del motor. El peso 0,7 se elige
# conservador (el barrido daba optimo en 1,0 con n=81 -no sobreajustar, mismo
# criterio que el K del calendario). Se aplica ANTES del ajuste de mercado
# para que la logica prior-vs-mercado existente siga mandando.
PESO_DIXON_COLES = 0.7


_ERROR_DIXON_COLES = None  # ultimo fallo del proveedor (None = sin fallo)


def _proveedor_dixon_coles(local, visitante):
    global _ERROR_DIXON_COLES
    try:
        import modelo_dixon_coles
        resultado = modelo_dixon_coles.probabilidades_dixon_coles(local, visitante)
        _ERROR_DIXON_COLES = getattr(modelo_dixon_coles, "error_entrenamiento", lambda: None)()
        return resultado
    except Exception as exc:
        _ERROR_DIXON_COLES = f"{type(exc).__name__}: {exc}"
        return None


def ajustar_por_dixon_coles(probs, partido, proveedor=None):
    """Mezcla el prior del motor con las probabilidades Dixon-Coles cuando el
    modelo cubre a ambos equipos. Devuelve (probs, traza).

    Auditoria 26/11/2026: la traza distingue "equipo no cubierto" (Liga F,
    selecciones, Champions: normal) de "el modelo ha fallado" (la capa de
    peso 0,7 desaparece para toda la jornada: antes no dejaba rastro)."""
    global _ERROR_DIXON_COLES
    usa_proveedor_real = proveedor is None
    proveedor = proveedor or _proveedor_dixon_coles
    if usa_proveedor_real:
        _ERROR_DIXON_COLES = None
    dc = proveedor(partido.get("local", ""), partido.get("visitante", ""))
    if not dc or not all(s in dc for s in ("1", "X", "2")):
        if usa_proveedor_real and _ERROR_DIXON_COLES:
            return probs, {"activo": False, "motivo": f"error_entrenamiento: {_ERROR_DIXON_COLES}"}
        return probs, {"activo": False, "motivo": "equipo_no_cubierto"}
    nuevo = {
        s: PESO_DIXON_COLES * float(dc[s]) * 100.0 + (1.0 - PESO_DIXON_COLES) * float(probs.get(s) or 0)
        for s in ("1", "X", "2")
    }
    traza = {
        "activo": True,
        "peso": PESO_DIXON_COLES,
        "probs_dc": {s: round(float(dc[s]) * 100.0, 1) for s in ("1", "X", "2")},
    }
    return normalizar_probs(nuevo), traza


def ajustar_por_contexto(probs, contexto_local, contexto_visitante):
    probs = dict(probs)
    riesgo_extra = 0
    lecturas = []

    def penalizar(datos, lado):
        nonlocal riesgo_extra
        if not datos:
            return
        alertas = set(datos.get("alertas", []))
        nombre_lado = "local" if lado == "1" else "visitante"
        contrario = "2" if lado == "1" else "1"
        if "lesiones" in alertas or "sanciones" in alertas:
            probs[lado] -= 3
            probs[contrario] += 2
            probs["X"] += 1
            riesgo_extra += 5
            lecturas.append(f"Contexto {nombre_lado}: posibles bajas/sanciones detectadas.")
        if "dudas" in alertas:
            probs[lado] -= 1.5
            probs["X"] += 1.5
            riesgo_extra += 3
            lecturas.append(f"Contexto {nombre_lado}: dudas de disponibilidad o entrenamiento.")
        if "altas" in alertas:
            probs[lado] += 1.5
            riesgo_extra = max(riesgo_extra - 1, 0)
            lecturas.append(f"Contexto {nombre_lado}: posibles altas o regresos.")

    penalizar(contexto_local, "1")
    penalizar(contexto_visitante, "2")
    return normalizar_probs(probs), riesgo_extra, lecturas



DERBIS_HISTORICOS = {
    tuple(sorted(("real madrid", "barcelona"))),
    tuple(sorted(("atletico madrid", "real madrid"))),
    tuple(sorted(("sevilla", "betis"))),
    tuple(sorted(("athletic", "real sociedad"))),
    tuple(sorted(("espanyol", "barcelona"))),
    tuple(sorted(("deportivo", "celta"))),
    tuple(sorted(("brasil", "argentina"))),
    tuple(sorted(("argentina", "uruguay"))),
    tuple(sorted(("espana", "portugal"))),
    tuple(sorted(("francia", "alemania"))),
    tuple(sorted(("paises bajos", "alemania"))),
    tuple(sorted(("mexico", "estados unidos"))),
}


def normalizar_situacion(valor):
    texto = normalizar(valor or "")
    equivalencias = {
        "ya clasificada": "ya_clasificada",
        "clasificada": "ya_clasificada",
        "ya clasificado": "ya_clasificada",
        "clasificado": "ya_clasificada",
        "eliminada": "eliminada",
        "eliminado": "eliminada",
        "sin opciones": "eliminada",
        "sin opciones matematicas": "eliminada",
    }
    return equivalencias.get(texto, texto.replace(" ", "_"))


def es_ya_clasificada(equipo):
    return normalizar_situacion((equipo or {}).get("situacion_competitiva")) == "ya_clasificada"


def es_eliminada(equipo):
    return normalizar_situacion((equipo or {}).get("situacion_competitiva")) == "eliminada"


def iterar_equipos_mundial(data):
    if isinstance(data, dict):
        if any(k in data for k in ("equipo", "nombre", "seleccion")):
            yield data
        for value in data.values():
            yield from iterar_equipos_mundial(value)
    elif isinstance(data, list):
        for item in data:
            yield from iterar_equipos_mundial(item)


def nombre_item_competitivo(item):
    return item.get("equipo") or item.get("nombre") or item.get("seleccion") or item.get("name") or ""


def buscar_equipo_mundial(clasificaciones_mundial, nombre):
    return mejor_coincidencia_equipo(list(iterar_equipos_mundial(clasificaciones_mundial or {})), nombre, nombre_item_competitivo)


def ligas_losilla(fuente_losilla):
    ligas = (((fuente_losilla or {}).get("clasificaciones") or {}).get("ligas") or {})
    return ligas.items() if isinstance(ligas, dict) else []


def buscar_equipo_losilla(fuente_losilla, nombre):
    pares = []
    for liga, tabla in ligas_losilla(fuente_losilla):
        if not isinstance(tabla, list):
            continue
        for fila in tabla:
            if isinstance(fila, dict):
                pares.append((fila.get("equipo", ""), (fila, liga, tabla)))
    mejor, _ = mejor_coincidencia_nombre(pares, nombre)
    return mejor if mejor else (None, "", [])


def puntos_fila(fila):
    try:
        return float(fila.get("Pts") if fila.get("Pts") is not None else fila.get("pts") or 0)
    except Exception:
        return 0.0


def posicion_fila(fila):
    try:
        return int(fila.get("posicion") or fila.get("pos") or 0)
    except Exception:
        return 0


def pj_fila(fila):
    try:
        return int(fila.get("PJ") if fila.get("PJ") is not None else fila.get("pj") or 0)
    except Exception:
        return 0


def contexto_liga_losilla(fila, liga, tabla):
    if not fila or not tabla:
        return {"descenso": False, "europa_ascenso": False, "sin_objetivos": False}
    tabla_ordenada = sorted(tabla, key=posicion_fila)
    total = len(tabla_ordenada); pos = posicion_fila(fila); pts = puntos_fila(fila); liga_norm = normalizar(liga)
    puestos_descenso = 3 if total >= 16 else max(1, round(total * 0.15))
    corte_descenso_idx = max(total - puestos_descenso, 0)
    pts_corte_descenso = puntos_fila(tabla_ordenada[corte_descenso_idx]) if total else 0
    en_descenso = pos >= max(total - 2, 1); cerca_descenso = pts <= pts_corte_descenso + 3
    plazas_objetivo = 2 if "segunda" in liga_norm else (6 if total >= 16 else max(2, round(total * 0.25)))
    idx_obj = min(max(plazas_objetivo - 1, 0), total - 1)
    pts_corte_obj = puntos_fila(tabla_ordenada[idx_obj]) if total else 0
    en_objetivo = pos <= plazas_objetivo; cerca_objetivo = pts >= pts_corte_obj - 3
    pj_max = max((pj_fila(x) for x in tabla_ordenada), default=0)
    ultimas_5 = pj_max >= 33 if total >= 16 else pj_max >= max(1, total * 2 - 5)
    # Gate de recta final (mina latente detectada en la auditoria del
    # 01/09/2026): esta funcion deducia "descenso"/"europa_ascenso" de la
    # POSICION ACTUAL sin mirar cuantas jornadas quedan -a pj=3 habria
    # disparado +10/-6.5 de motivacion por una tabla que aun no significa
    # nada. Mismo principio que JORNADAS_RESTANTES_PARA_OBJETIVOS_REALES:
    # los objetivos de tabla solo existen a falta de 10 jornadas o menos.
    jornadas_totales = max((total - 1) * 2, 1)
    recta_final = (jornadas_totales - pj_max) <= JORNADAS_RESTANTES_PARA_OBJETIVOS_REALES
    return {"liga": liga, "posicion": pos, "puntos": pts, "total_equipos": total, "descenso": bool(recta_final and (en_descenso or cerca_descenso)), "europa_ascenso": bool(recta_final and (en_objetivo or cerca_objetivo)), "sin_objetivos": bool((not en_descenso and not cerca_descenso) and (not en_objetivo and not cerca_objetivo) and ultimas_5)}


def _mismo_equipo_derbi(nombre, referencia):
    return puntuacion_nombre_equipo(referencia, nombre) >= 55


def partido_es_derbi(partido):
    # Auditoria 26/11/2026: la comparacion era por igualdad exacta de
    # normalizar(), que borra "real", "de", "cf"...: "Real Madrid" quedaba
    # en "madrid" y nunca casaba con "real madrid" de la lista (ni el
    # Clasico, ni el derbi madrileno, ni el vasco), y con los nombres largos
    # de la 26/27 ("Real Betis Balompie", "RCD Espanyol de Barcelona") no
    # casaba ninguno. Ahora se compara equipo a equipo con el buscador de
    # nombres (que distingue Real Madrid de Atletico de Madrid y el primer
    # equipo de su filial).
    local = partido.get("local", "")
    visitante = partido.get("visitante", "")
    for uno, otro in DERBIS_HISTORICOS:
        if (_mismo_equipo_derbi(local, uno) and _mismo_equipo_derbi(visitante, otro)) or (
            _mismo_equipo_derbi(local, otro) and _mismo_equipo_derbi(visitante, uno)
        ):
            return True
    texto = normalizar(" ".join(str(partido.get(k, "")) for k in ("competicion", "liga", "rivalidad", "observaciones", "contexto")))
    return "derbi" in texto or "clasico" in texto or "maxima rivalidad" in texto


def fuente_losilla_para_jornada(fuente_losilla, jornada):
    """Devuelve la fuente Losilla sin su bloque de probabilidades/mercado si
    ese bloque es de OTRA jornada. Caso real (8/11/2026 22:28, primera
    prediccion de la J21): Losilla aun publicaba la J20 y el motor caso por
    NUMERO de partido: el Almeria-Andorra (P3 de la J21) heredo el 8/11/81
    del Valencia-Madrid (P3 de la J20) como "consenso publico", con ajuste
    de mercado activo y aviso de "favorito distinto". Sin jornada en la
    fuente (datos antiguos) no se toca nada."""
    probabilidades = ((fuente_losilla or {}).get("probabilidades") or {})
    jornada_fuente = probabilidades.get("jornada")
    try:
        distinta = (
            jornada is not None and jornada_fuente is not None
            and int(jornada_fuente) != int(jornada)
        )
    except (TypeError, ValueError):
        distinta = False
    if not distinta:
        return fuente_losilla
    print(f"AVISO fuente_losilla: mercado de la jornada {jornada_fuente}, se ignora para la jornada {jornada}.")
    return {**fuente_losilla, "probabilidades": {}}


def _entero_losilla(valor):
    try:
        return int(valor or 0)
    except (TypeError, ValueError):
        return 0


def _mismo_equipo_losilla(a, b):
    if not a or not b:
        return False
    if puntuacion_nombre_equipo(a, b) >= 55:
        return True
    try:
        from cronologia_jornadas import mismo_equipo
        return bool(mismo_equipo(a, b))
    except Exception:
        return False


def fuente_losilla_con_jornada(fuente_losilla, partidos_jornada):
    """Copia de la fuente Losilla con los partidos de la jornada que se
    predice (clave en memoria "_partidos_jornada", no se escribe en disco).
    Sirve para decidir si un partido que solo casa por numero es un problema
    de abreviatura (se acepta) o un cambio de orden (no se acepta)."""
    if not isinstance(fuente_losilla, dict):
        return fuente_losilla
    resumen = [
        {
            "num": _entero_losilla(p.get("num") or p.get("numero")),
            "local": p.get("local", ""),
            "visitante": p.get("visitante", ""),
        }
        for p in partidos_jornada or []
        if isinstance(p, dict)
    ]
    return {**fuente_losilla, "_partidos_jornada": resumen}


def _fuente_losilla_alineada(items_fuente, partidos_jornada, numero):
    """True si el RESTO de la fuente casa con la jornada numero a numero
    (por numero y al menos un equipo). Exige al menos 3 partidos comparables
    y que casen la mitad o mas: con eso la fuente es de esta misma jornada y
    en este mismo orden."""
    por_numero = {}
    for item in items_fuente:
        n = _entero_losilla(item.get("numero"))
        if n and n != numero and (item.get("local") or item.get("visitante")):
            por_numero.setdefault(n, item)
    comparables = 0
    casan = 0
    for p in partidos_jornada or []:
        n = _entero_losilla(p.get("num"))
        item = por_numero.get(n)
        if not item:
            continue
        comparables += 1
        if _mismo_equipo_losilla(item.get("local", ""), p.get("local", "")) or _mismo_equipo_losilla(
            item.get("visitante", ""), p.get("visitante", "")
        ):
            casan += 1
    return casan >= 3 and casan * 2 >= comparables


def emparejar_partido_losilla(fuente_losilla, partido):
    """Devuelve (item, modo). Modos: "numero_y_equipo", "numero_sin_nombres",
    "equipos" (la fuente trae el partido con otro numero),
    "solo_por_numero" y "" (sin mercado).

    Auditoria 26/11/2026: el numero solo no basta. Si la fuente cambia el
    orden o sustituye un partido dentro de la misma jornada, el partido N
    heredaba el mercado (peso 0,85) de OTRO partido. Ahora el numero vale
    si coincide al menos un equipo (o la fuente no trae nombres); si no, se
    busca por los dos equipos. Un "numero" sucio ya no tumba el motor.

    Segunda pasada (27/11/2026): la fuente abrevia ("ATH.CLUB", "Paris SG",
    "Sporting de Portugal") y en jornadas europeas los DOS nombres de un
    partido pueden no casar; el partido se quedaba sin la capa que mas pesa.
    Si el numero coincide, ningun nombre casa, y ademas
      - ninguno de los dos equipos aparece en OTRO partido de la fuente,
      - los equipos del partido N de la fuente no son los de OTRO partido
        de la jornada, y
      - el resto de la fuente esta alineada numero a numero con la jornada,
    entonces es un problema de abreviatura y no de orden: se acepta por
    numero y queda en la traza como "solo_por_numero". Sin los partidos de
    la jornada (fuente_losilla_con_jornada) no se puede demostrar y el
    partido se queda sin mercado, como antes."""
    fuente_losilla = fuente_losilla or {}
    partidos = ((fuente_losilla.get("probabilidades") or {}).get("partidos") or [])
    partidos = [item for item in partidos if isinstance(item, dict)]
    numero = _entero_losilla(partido.get("num") or partido.get("numero"))
    local = partido.get("local", "")
    visitante = partido.get("visitante", "")
    por_numero = None
    for item in partidos:
        if numero and _entero_losilla(item.get("numero")) == numero:
            if not item.get("local") and not item.get("visitante"):
                return item, "numero_sin_nombres"
            if _mismo_equipo_losilla(item.get("local", ""), local) or _mismo_equipo_losilla(item.get("visitante", ""), visitante):
                return item, "numero_y_equipo"
            por_numero = item
            break
    for item in partidos:
        if _mismo_equipo_losilla(item.get("local", ""), local) and _mismo_equipo_losilla(item.get("visitante", ""), visitante):
            if por_numero is not None:
                print(
                    f"AVISO fuente_losilla: el partido {numero} de la fuente es "
                    f"{por_numero.get('local')} - {por_numero.get('visitante')}, no {local} - {visitante}; "
                    f"se usa el partido {item.get('numero')} de la fuente, que si es ese."
                )
            return item, "equipos"
    if por_numero is None:
        return {}, ""
    descripcion = (
        f"el partido {numero} de la fuente es {por_numero.get('local')} - "
        f"{por_numero.get('visitante')} y el de la jornada {local} - {visitante}"
    )
    otros = [item for item in partidos if item is not por_numero]
    nuestros_en_otro = any(
        _mismo_equipo_losilla(nombre_fuente, nombre)
        for item in otros
        for nombre_fuente in (item.get("local", ""), item.get("visitante", ""))
        for nombre in (local, visitante)
    )
    partidos_jornada = fuente_losilla.get("_partidos_jornada") or []
    suyos_en_otro = any(
        _mismo_equipo_losilla(nombre_fuente, nombre)
        for p in partidos_jornada
        if _entero_losilla(p.get("num")) != numero
        for nombre_fuente in (por_numero.get("local", ""), por_numero.get("visitante", ""))
        for nombre in (p.get("local", ""), p.get("visitante", ""))
    )
    if (
        not nuestros_en_otro
        and not suyos_en_otro
        and _fuente_losilla_alineada(partidos, partidos_jornada, numero)
    ):
        print(
            f"AVISO fuente_losilla: {descripcion}; los nombres no casan pero el resto de la "
            "fuente esta alineada con la jornada: se empareja SOLO POR NUMERO."
        )
        return por_numero, "solo_por_numero"
    print(f"AVISO fuente_losilla: {descripcion}; no se puede emparejar y el partido queda sin mercado.")
    return {}, ""


def partido_losilla_por_numero_o_equipos(fuente_losilla, partido):
    return emparejar_partido_losilla(fuente_losilla, partido)[0]


def mercado_losilla_signos(fuente_losilla, partido, traza=None):
    item, modo = emparejar_partido_losilla(fuente_losilla, partido)
    if traza is not None:
        traza["emparejamiento"] = modo or "sin_mercado"
        traza["partido_fuente"] = (
            f"{item.get('local', '')} - {item.get('visitante', '')}" if item else ""
        )
    signos = item.get("probabilidades_signo") or {}
    return {"1": float(signos.get("1") if signos.get("1") is not None else item.get("probabilidad_1") or 0), "X": float(signos.get("X") if signos.get("X") is not None else item.get("probabilidad_X") or 0), "2": float(signos.get("2") if signos.get("2") is not None else item.get("probabilidad_2") or 0)}


def sumar_alerta(detalle, alerta, lectura):
    if alerta not in detalle["alertas"]:
        detalle["alertas"].append(alerta)
    if lectura:
        detalle["lecturas"].append(lectura)


def calcular_ajuste_motivacion(partido, clasificaciones_mundial, fuente_losilla):
    """Devuelve ajustes en puntos porcentuales por motivacion competitiva."""
    probs = {s: float((partido.get("probabilidades") or {}).get(s) or 0) for s in ("1", "X", "2")}
    top = signo_top(probs) if any(probs.values()) else "1"
    detalle = {"activo": False, "ajuste_por_signo": {"1": 0.0, "X": 0.0, "2": 0.0}, "alertas": [], "lecturas": [], "sorpresa_potencial": False, "nivel_sorpresa": "", "forzar_cobertura": "", "mercado_losilla": mercado_losilla_signos(fuente_losilla, partido), "casos_aplicados": []}
    local_nombre = partido.get("local", ""); visitante_nombre = partido.get("visitante", "")
    mundial_local = buscar_equipo_mundial(clasificaciones_mundial, local_nombre); mundial_visitante = buscar_equipo_mundial(clasificaciones_mundial, visitante_nombre)
    losilla_local, liga_local, tabla_local = buscar_equipo_losilla(fuente_losilla, local_nombre)
    losilla_visitante, liga_visitante, tabla_visitante = buscar_equipo_losilla(fuente_losilla, visitante_nombre)
    liga_ctx = {"1": contexto_liga_losilla(losilla_local, liga_local, tabla_local), "2": contexto_liga_losilla(losilla_visitante, liga_visitante, tabla_visitante)}
    if top in {"1", "2"}:
        fav_signo = top; rival_signo = "2" if top == "1" else "1"; fav_mundial = mundial_local if fav_signo == "1" else mundial_visitante; rival_mundial = mundial_visitante if fav_signo == "1" else mundial_local
        if es_ya_clasificada(fav_mundial) and es_eliminada(rival_mundial):
            ajuste = min(max((probs[fav_signo] - probs.get(rival_signo, 0)) * 0.18, 8.0), 15.0)
            detalle["ajuste_por_signo"][fav_signo] -= ajuste; detalle["ajuste_por_signo"][rival_signo] += ajuste; detalle["casos_aplicados"].append("A")
            sumar_alerta(detalle, "favorito_relajado_rival_desesperado", "Motivacion: favorito ya clasificado ante rival eliminado; se ataca la relajacion del favorito.")
    if es_ya_clasificada(mundial_local) and es_ya_clasificada(mundial_visitante):
        detalle["ajuste_por_signo"]["1"] -= 5.0; detalle["ajuste_por_signo"]["2"] -= 5.0; detalle["ajuste_por_signo"]["X"] += 10.0; detalle["casos_aplicados"].append("B")
        sumar_alerta(detalle, "ambos_clasificados_sin_tension", "Motivacion: ambos clasificados; sube la X por menor tension competitiva.")
    for signo, equipo in (("1", mundial_local), ("2", mundial_visitante)):
        texto_equipo = normalizar(" ".join(str((equipo or {}).get(k, "")) for k in ("situacion_competitiva", "estado", "lectura", "partido")))
        ultimo = bool((equipo or {}).get("ultimo_partido") or (equipo or {}).get("ultimo_partido_torneo") or "ultimo partido" in texto_equipo)
        if es_eliminada(equipo) and ultimo:
            detalle["ajuste_por_signo"][signo] += 6.5; detalle["ajuste_por_signo"]["X"] += 1.0; detalle["casos_aplicados"].append("C")
            sumar_alerta(detalle, "ultimo_partido_orgullo", "Motivacion: eliminado en ultimo partido; factor orgullo activo.")
    for signo in ("1", "2"):
        ctx = liga_ctx[signo]
        if ctx.get("descenso"):
            detalle["ajuste_por_signo"][signo] += 10.0; detalle["casos_aplicados"].append("E"); sumar_alerta(detalle, "presion_descenso", "Motivacion liga: equipo en zona o a tres puntos del descenso; se juega la vida.")
        if ctx.get("europa_ascenso"):
            detalle["ajuste_por_signo"][signo] += 6.5; detalle["casos_aplicados"].append("F"); sumar_alerta(detalle, "presion_europea_o_ascenso", "Motivacion liga: equipo en pelea europea/ascenso o a tres puntos de entrar.")
        if ctx.get("sin_objetivos"):
            detalle["ajuste_por_signo"][signo] -= 6.5; detalle["ajuste_por_signo"]["X"] += 3.25; detalle["casos_aplicados"].append("G"); sumar_alerta(detalle, "equipo_sin_objetivos", "Motivacion liga: equipo salvado y sin objetivos en tramo final; baja intensidad esperada.")
    if partido_es_derbi(partido):
        detalle["ajuste_por_signo"]["X"] += 10.0
        if top in {"1", "2"}:
            detalle["ajuste_por_signo"][top] -= 5.0; detalle["ajuste_por_signo"]["2" if top == "1" else "1"] += 5.0
        detalle["casos_aplicados"].append("H"); sumar_alerta(detalle, "derbi_todo_puede_pasar", "Motivacion: derbi/rivalidad historica; la forma reciente pierde peso y sube empate/sorpresa.")
    mercado = detalle["mercado_losilla"]
    signo_mercado, valor_mercado = max(mercado.items(), key=lambda item: item[1]) if mercado else ("", 0)
    if valor_mercado > 80 and detalle["alertas"] and int(partido.get("num") or partido.get("numero") or 0) <= 14:
        detalle["sorpresa_potencial"] = True; detalle["nivel_sorpresa"] = "alto"; detalle["forzar_cobertura"] = "TRIPLE" if len(detalle["alertas"]) >= 2 else "DOBLE"; detalle["casos_aplicados"].append("D")
        detalle["lecturas"].append(f"Mercado Losilla muy sesgado ({signo_mercado} {valor_mercado:.1f}%) con alerta motivacional: sorpresa potencial alta.")
    detalle["activo"] = bool(detalle["alertas"] or any(abs(v) > 0 for v in detalle["ajuste_por_signo"].values()))
    detalle["clasificacion_losilla"] = {
        "local": liga_ctx["1"],
        "visitante": liga_ctx["2"],
        # Auditoria 26/11/2026: sin tablas, los casos E/F/G (descenso,
        # Europa/ascenso, sin objetivos) no pueden dispararse; antes eso era
        # indistinguible de "no hay nada en juego".
        "fuente_vacia": not any(isinstance(tabla, list) and tabla for _, tabla in ligas_losilla(fuente_losilla)),
    }
    detalle = reforzar_ajuste_por_memoria_sorpresas(partido, detalle)
    return detalle



def categoria_sorpresa_desde_alertas_motor(detalle):
    alertas = set((detalle or {}).get("alertas") or [])
    if "derbi_todo_puede_pasar" in alertas:
        return "derbi"
    if alertas & {"equipo_sin_objetivos", "ambos_clasificados_sin_tension"}:
        return "partido_sin_presion"
    if alertas:
        return "motivacion_competitiva"
    return "desconocido"


def reforzar_ajuste_por_memoria_sorpresas(partido, detalle):
    if not detalle or not detalle.get("activo"):
        return detalle
    memoria = cargar_json(SORPRESAS_MERCADO, {"sorpresas": []})
    sorpresas = memoria.get("sorpresas") or []
    categoria = categoria_sorpresa_desde_alertas_motor(detalle)
    alertas = set(detalle.get("alertas") or [])
    if not alertas:
        return detalle
    coincidencias = [
        s for s in sorpresas
        if s.get("categoria_sorpresa") == categoria
        and (s.get("alerta_motivacion_detectada") in alertas or bool(alertas & set(s.get("alertas_motivacion_detectadas") or [])))
    ]
    if len(coincidencias) < 3:
        return detalle
    detalle["ajuste_por_signo"] = {
        signo: round(float(delta or 0) * 1.20, 2)
        for signo, delta in (detalle.get("ajuste_por_signo") or {}).items()
    }
    detalle["refuerzo_memoria_sorpresas_mercado"] = {
        "activo": True,
        "factor": 1.20,
        "coincidencias": len(coincidencias),
        "categoria_sorpresa": categoria,
        "alertas_match": sorted(alertas),
    }
    detalle.setdefault("lecturas", []).append(
        f"Memoria sorpresas mercado: {len(coincidencias)} casos previos con categoria {categoria}; se refuerza motivacion un 20%."
    )
    return detalle

def aplicar_ajuste_motivacion_competitiva(probs, ajuste):
    if not ajuste or not ajuste.get("activo"):
        return probs
    ajustadas = dict(probs)
    for signo, delta in (ajuste.get("ajuste_por_signo") or {}).items():
        if signo in ajustadas:
            ajustadas[signo] = float(ajustadas.get(signo) or 0) + float(delta or 0)
    return normalizar_probs(ajustadas)


def marcador_mas_probable_pleno_losilla(fuente_losilla):
    pleno = (((fuente_losilla or {}).get("probabilidades") or {}).get("pleno_al_15") or {})
    local = pleno.get("probabilidades_goles_local") or {}; visitante = pleno.get("probabilidades_goles_visitante") or {}
    if not local or not visitante:
        return {}
    return {"local": max(local.items(), key=lambda item: float(item[1] or 0))[0], "visitante": max(visitante.items(), key=lambda item: float(item[1] or 0))[0], "fuente": "fuente_losilla.pleno_al_15"}


def ajustar_pleno15_motivacion(pleno15, fuente_losilla, ajuste_pleno):
    salida = dict(pleno15 or {})
    marcador = marcador_mas_probable_pleno_losilla(fuente_losilla)
    if marcador:
        salida["marcador_probable_losilla"] = marcador; salida["pronostico_marcador"] = f"{marcador['local']}-{marcador['visitante']}"
    if ajuste_pleno and ajuste_pleno.get("activo"):
        salida["ajuste_motivacion"] = ajuste_pleno; salida["pronostico_marcador_ajustado"] = salida.get("pronostico_marcador"); salida["lectura_motivacion_pleno15"] = "Marcador del Pleno al 15 revisado por alertas de motivacion."
    return salida

def ajustar_por_motivacion(probs, local_comp, visitante_comp):
    probs = dict(probs)
    riesgo_extra = 0
    lecturas = []
    motivacion_local = valor_motivacion(local_comp)
    motivacion_visitante = valor_motivacion(visitante_comp)
    diferencia = motivacion_local - motivacion_visitante

    if diferencia:
        ajuste = max(min(diferencia * 2.2, 6), -6)
        probs["1"] += ajuste
        probs["2"] -= ajuste
        riesgo_extra += min(abs(diferencia) * 3, 8)
        if diferencia > 0:
            lecturas.append(
                f"Motivacion: el local compite con mas urgencia ({objetivos_texto(local_comp)})."
            )
        else:
            lecturas.append(
                f"Motivacion: el visitante compite con mas urgencia ({objetivos_texto(visitante_comp)})."
            )

    if motivacion_local >= 2 and motivacion_visitante >= 2:
        probs["X"] += 2
        riesgo_extra += 3
        lecturas.append("Motivacion: choque de alta presion para ambos; sube el riesgo de empate o resultado cerrado.")

    if objetivo_descenso(local_comp):
        probs["1"] += 1.5
        riesgo_extra += 2
        lecturas.append("Contexto competitivo local: partido condicionado por permanencia/descenso.")
    if objetivo_descenso(visitante_comp):
        probs["2"] += 1.5
        riesgo_extra += 2
        lecturas.append("Contexto competitivo visitante: partido condicionado por permanencia/descenso.")

    return normalizar_probs(probs), riesgo_extra, lecturas



def texto_competitivo_motor(equipo):
    objetivos = " ".join(
        f"{o.get('objetivo', '')} {o.get('estado', '')} {o.get('lectura', '')}"
        for o in (equipo or {}).get("objetivos", [])
    )
    return f"{objetivos} {(equipo or {}).get('situacion_competitiva', '')} {(equipo or {}).get('motivacion_competitiva', '')}".lower()


# Principio de Marc (28/08/2026): la permanencia, el titulo o cualquier otro
# objetivo de la tabla solo se juegan DE VERDAD a falta de unas 10 jornadas
# -antes de eso, un "riesgo_descenso"/"motivacion maxima" con calendario_competitivo
# calculado sobre 30+ partidos restantes es matematicamente correcto pero no
# representa presion competitiva real todavia (con 36 partidos por jugar,
# literalmente cualquier equipo "necesita X puntos para salvarse sin depender
# de nadie" -no es señal, es la aritmetica de una temporada que acaba de
# empezar). Bug real confirmado: Levante (pj=2, 1 punto) salia marcado
# "riesgo_descenso" con "motivacion maxima" en la Jornada 3, y eso disparaba
# ajustar_por_patrones_aprendidos() con un movimiento de ~30 puntos en la
# probabilidad de Betis sin dejar ningun rastro visible en la web.
JORNADAS_RESTANTES_PARA_OBJETIVOS_REALES = 10


def objetivos_en_juego_de_verdad(equipo):
    restantes = (equipo or {}).get("partidos_restantes")
    try:
        restantes = int(restantes)
    except (TypeError, ValueError):
        return True  # sin dato de calendario, no bloquear -mejor mantener el comportamiento anterior que perder la señal por completo.
    return restantes <= JORNADAS_RESTANTES_PARA_OBJETIVOS_REALES


def objetivo_cerrado_motor(equipo):
    if not equipo or not objetivos_en_juego_de_verdad(equipo):
        return False
    if equipo.get("objetivos_vivos"):
        return False
    texto = texto_competitivo_motor(equipo)
    return any(
        clave in texto
        for clave in (
            "asegurado_matematicamente",
            "campeon_matematico",
            "salvado_matematicamente",
            "descendido_matematicamente",
            "sin_opciones_matematicas",
            "no se juega nada",
        )
    )


def necesidad_viva_motor(equipo):
    if not equipo or not objetivos_en_juego_de_verdad(equipo) or objetivo_cerrado_motor(equipo):
        return False
    texto = texto_competitivo_motor(equipo)
    motivacion = str(equipo.get("motivacion_competitiva") or equipo.get("motivacion") or "").lower()
    return bool(equipo.get("objetivos_vivos")) or motivacion in {"alta", "maxima", "máxima"} or any(
        clave in texto
        for clave in (
            "riesgo_descenso",
            "en_descenso_con_opciones",
            "permanencia_por_cerrar",
            "defiende_plaza",
            "aspira_matematicamente",
            "aspira_por_desempate",
            "descenso",
            "permanencia",
            "playoff",
            "ascenso",
            "conference",
            "europa",
            "champions",
        )
    )


def descenso_vivo_motor(equipo):
    return necesidad_viva_motor(equipo) and any(c in texto_competitivo_motor(equipo) for c in ("descenso", "permanencia", "salvarse"))


def tasa_patron(patrones, clave):
    try:
        return float((patrones.get("patrones") or {}).get(clave, {}).get("tasa_sorpresa") or 0)
    except Exception:
        return 0.0


def ajustar_por_patrones_aprendidos(probs, patrones, local_comp, visitante_comp):
    probs = dict(probs)
    riesgo_extra = 0.0
    lecturas = []
    local_cerrado = objetivo_cerrado_motor(local_comp)
    visitante_cerrado = objetivo_cerrado_motor(visitante_comp)
    local_necesita = necesidad_viva_motor(local_comp)
    visitante_necesita = necesidad_viva_motor(visitante_comp)
    local_descenso = descenso_vivo_motor(local_comp)
    visitante_descenso = descenso_vivo_motor(visitante_comp)
    top = signo_top(probs)

    if visitante_cerrado and local_necesita:
        tasa = tasa_patron(patrones, "necesitado_local_vs_visitante_objetivo_cerrado")
        probs["1"] += 16 + tasa * 0.16
        probs["X"] += 11 + tasa * 0.09
        probs["2"] -= 12
        riesgo_extra += 24 + tasa * 0.38
        lecturas.append(f"Aprendizaje competitivo: cuando el local necesita y el visitante tiene objetivo cerrado, el fijo visitante se rompe con frecuencia ({tasa:.1f}% en la memoria).")

    if local_cerrado and visitante_necesita:
        tasa = tasa_patron(patrones, "visitante_necesitado_vs_local_objetivo_cerrado")
        probs["2"] += 16 + tasa * 0.16
        probs["X"] += 11 + tasa * 0.09
        probs["1"] -= 12
        riesgo_extra += 24 + tasa * 0.38
        lecturas.append(f"Aprendizaje competitivo: cuando el visitante necesita y el local tiene objetivo cerrado, el 1 fijo no debe ser tranquilo ({tasa:.1f}% de rupturas en memoria).")

    if visitante_descenso and top == "1":
        tasa = tasa_patron(patrones, "visitante_descenso_vs_local_favorito")
        probs["X"] += 16 + tasa * 0.12
        probs["2"] += 18 + tasa * 0.16
        probs["1"] -= 20
        riesgo_extra += 75 + tasa * 0.40
        lecturas.append(f"Aprendizaje de descenso: un visitante que se juega permanencia contra favorito local debe subir a zona prioritaria de cobertura; patron historico {tasa:.1f}%.")

    if local_descenso and top == "2":
        tasa = tasa_patron(patrones, "local_descenso_vs_visitante_favorito")
        probs["X"] += 16 + tasa * 0.12
        probs["1"] += 18 + tasa * 0.16
        probs["2"] -= 20
        riesgo_extra += 75 + tasa * 0.40
        lecturas.append(f"Aprendizaje de descenso: un local que se juega permanencia contra favorito visitante debe subir a zona prioritaria de cobertura; patron historico {tasa:.1f}%.")

    if (local_necesita and visitante_cerrado) or (visitante_necesita and local_cerrado):
        tasa = tasa_patron(patrones, "equipo_necesitado_vs_equipo_sin_objetivo")
        riesgo_extra += 22 + tasa * 0.34
        lecturas.append(f"Patron general aprendido: necesidad contra objetivo cerrado aumenta sorpresa y exige desconfiar del fijo limpio ({tasa:.1f}%).")

    if local_necesita and visitante_necesita:
        probs["X"] += 7
        riesgo_extra += 20
        lecturas.append("Choque de necesidades vivas: el empate y la cobertura amplia ganan valor frente al fijo limpio.")

    return normalizar_probs(probs), round(riesgo_extra, 2), lecturas

def signo_top(probs):
    return sorted(probs.items(), key=lambda x: x[1], reverse=True)[0][0]


# --- X de autor (19/10/2026, peticion de Marc: "la maquina nunca pone una X
# fija... no ha aprendido a tomar esas decisiones") -------------------------
# Politica de decision del FIJO, backtesteada ANTES de desplegar sobre los 250
# partidos aprendidos (prerregistro exprés del 18/10, reglas R1/R2/R3 en el
# chat + DECISION_LOG): jugar X FIJA cuando (a) la X esta a <=3 puntos del
# signo maximo Y (b) hay un equipo empatador en el partido. Resultado: empata
# en aciertos totales con el argmax puro (137/250 ambas) y sus X fijas
# aciertan el 50% (2/4) frente al ~24% base de la X -valentia sin coste
# medible, con la X de autor trazada para que el Laboratorio y la calibracion
# por signo la examinen jornada a jornada. Solo aplica al FIJO (dobles y
# triples ya cubren la X por su propio criterio).
X_AUTOR_MARGEN_MAX = 3.0
X_AUTOR_EMPATADOR_PCT = 32.0
X_AUTOR_EMPATADOR_ROL_PCT = 40.0

_estudio_x_autor_cache = None


def _empatadores_estudio():
    global _estudio_x_autor_cache
    if _estudio_x_autor_cache is None:
        datos = cargar_json_generico(DATA / "memoria_ia" / "equipos_x_fiabilidad.json") or {}
        _estudio_x_autor_cache = {
            str(f.get("equipo") or ""): f
            for f in datos.get("equipos_empatadores") or []
        }
    return _estudio_x_autor_cache


def x_de_autor(probs, local, visitante, estudio=None):
    """Devuelve la traza de la X de autor si la politica aplica, o None."""
    try:
        tope = max(float(v) for v in probs.values())
        px = float(probs.get("X") or 0)
    except (TypeError, ValueError):
        return None
    if signo_top(probs) == "X" or tope - px > X_AUTOR_MARGEN_MAX:
        return None
    from modelo_dixon_coles import clave_equipo  # mismo normalizador que el estudio
    empatadores = estudio if estudio is not None else _empatadores_estudio()
    for nombre, rol in ((local, "casa"), (visitante, "fuera")):
        f = empatadores.get(clave_equipo(nombre))
        if not f:
            continue
        pct = f.get("x_pct")
        rol_pct = f.get(f"x_{rol}_pct")
        if (pct is not None and float(pct) >= X_AUTOR_EMPATADOR_PCT) or (
                rol_pct is not None and float(rol_pct) >= X_AUTOR_EMPATADOR_ROL_PCT):
            return {
                "activo": True,
                "equipo": nombre,
                "razon": (
                    f"X DE AUTOR: la X esta a {tope - px:.1f} pts del maximo y "
                    f"{nombre} es equipo empatador ({pct if pct is not None else rol_pct}% de X). "
                    "Politica backtesteada 18/10/2026: mismas totales que el favorito puro, "
                    "X fijas al 50% historico."
                ),
            }
    return None


COBERTURA_AUTOR_X_MIN = 28.0
COBERTURA_AUTOR_X_2627_PCT = 40.0
COBERTURA_AUTOR_PJ_2627_MIN = 8
COBERTURA_AUTOR_BONUS_DOBLE = 90.0


def cobertura_de_autor(probs, local, visitante, estudio=None):
    """COBERTURA DE AUTOR (auditoria 16/11/2026): si en el partido hay un
    equipo empatador (>=32% de X historico, >=40% en su rol casa/fuera, o
    >=40% esta temporada con >=8 partidos) y la X del motor esta viva
    (>=28%), el partido pide cobertura y esa cobertura debe INCLUIR la X.
    Motivo: la X es el 22% de los signos pero el 33% de nuestros fallos, y en
    J20-J21 cuatro de nueve fallos fueron X de equipos de esta lista jugadas
    a fijo (Celta, Cadiz, Mallorca...). Sube la prioridad de doble y fuerza el
    segundo signo del doble a la X. Devuelve la traza o None."""
    try:
        px = float((probs or {}).get("X") or 0)
    except (TypeError, ValueError):
        return None
    if px < COBERTURA_AUTOR_X_MIN or signo_top(probs) == "X":
        return None
    from modelo_dixon_coles import clave_equipo  # mismo normalizador que el estudio
    empatadores = estudio if estudio is not None else _empatadores_estudio()
    for nombre, rol in ((local, "casa"), (visitante, "fuera")):
        f = empatadores.get(clave_equipo(nombre))
        if not f:
            continue
        pct = f.get("x_pct")
        rol_pct = f.get(f"x_{rol}_pct")
        pct_2627 = f.get("x_2627_pct")
        pj_2627 = int(f.get("pj_2627") or 0)
        motivo = None
        if pct is not None and float(pct) >= X_AUTOR_EMPATADOR_PCT:
            motivo = f"{float(pct):.1f}% de X historico"
        elif rol_pct is not None and float(rol_pct) >= X_AUTOR_EMPATADOR_ROL_PCT:
            motivo = f"{float(rol_pct):.1f}% de X como {'local' if rol == 'casa' else 'visitante'}"
        elif pct_2627 is not None and pj_2627 >= COBERTURA_AUTOR_PJ_2627_MIN and float(pct_2627) >= COBERTURA_AUTOR_X_2627_PCT:
            motivo = f"{float(pct_2627):.1f}% de X esta temporada ({pj_2627} pj)"
        if motivo:
            return {
                "activo": True,
                "equipo": nombre,
                "x_motor": round(px, 1),
                "razon": (
                    f"COBERTURA DE AUTOR: {nombre} es empatador ({motivo}) y la X del motor "
                    f"esta viva ({px:.0f}%): si se cubre, se cubre con la X."
                ),
            }
    return None


LIGA_F_CLASIFICACION = DATA / "liga_f" / "clasificacion.json"
LIGA_F_PESO_MODELO = 0.8
LIGA_F_PJ_MIN = 3
_liga_f_cache = None


def _liga_f_equipos():
    """Clasificacion de Liga F (actualizar_liga_f.py, Wikipedia) indexada por
    nombre canonico "(F)". Auditoria 16/11/2026: los partidos (F) iban con
    calidad "baja" y el favorito en casa por defecto; 4 de los 9 fallos de
    J20-J21 fueron de Liga F."""
    global _liga_f_cache
    if _liga_f_cache is None:
        datos = cargar_json_generico(LIGA_F_CLASIFICACION) or {}
        indice = {}
        for e in datos.get("equipos") or []:
            if e.get("equipo"):
                indice[e["equipo"]] = e
        _liga_f_cache = indice
    return _liga_f_cache


def _equipo_liga_f(nombre, equipos=None):
    equipos = equipos if equipos is not None else _liga_f_equipos()
    if not equipos or not nombre:
        return None
    if nombre in equipos:
        return equipos[nombre]
    try:
        from actualizar_liga_f import nombre_canonico_liga_f
        canonico = nombre_canonico_liga_f(nombre)
    except Exception:
        canonico = None
    return equipos.get(canonico) if canonico else None


def _fuerza_liga_f(equipo, rol):
    bloque = (equipo or {}).get(rol) or {}
    pj_rol = float(bloque.get("pj") or 0)
    pj = float(equipo.get("pj") or 0)
    ppg_global = float(equipo.get("ppg") or (float(equipo.get("puntos") or 0) / pj if pj else 0))
    ppg_rol = (3 * float(bloque.get("g") or 0) + float(bloque.get("e") or 0)) / pj_rol if pj_rol else ppg_global
    # con pocos partidos en el rol, el rol pesa menos que el global
    w_rol = min(pj_rol / 5.0, 1.0)
    base = w_rol * ppg_rol + (1 - w_rol) * ppg_global
    forma = equipo.get("forma_5_puntos")
    forma_ppg = float(forma) / 5.0 if forma is not None else base
    return 0.7 * base + 0.3 * forma_ppg


def ajustar_por_liga_f(probs, partido, equipos=None):
    """Mezcla el prior del motor con un modelo de fuerza casa/fuera + forma de
    la Liga F real (clasificacion y resultados de Wikipedia). Solo cuando los
    dos equipos son "(F)" y estan en la tabla con >= LIGA_F_PJ_MIN partidos."""
    local = partido.get("local") or ""
    visitante = partido.get("visitante") or ""
    inactivo = {"activo": False, "motivo": "sin datos de Liga F para ambos equipos"}
    if not (es_equipo_liga_f(local) and es_equipo_liga_f(visitante)):
        return probs, {"activo": False, "motivo": "no es partido de Liga F"}
    el = _equipo_liga_f(local, equipos)
    ev = _equipo_liga_f(visitante, equipos)
    if not el or not ev or float(el.get("pj") or 0) < LIGA_F_PJ_MIN or float(ev.get("pj") or 0) < LIGA_F_PJ_MIN:
        return probs, inactivo
    fl = _fuerza_liga_f(el, "casa")
    fv = _fuerza_liga_f(ev, "fuera")
    diff = fl - fv  # en puntos por partido, aprox. [-3, 3]
    # X decreciente con el desequilibrio; el resto se reparte con una logistica
    # con ventaja de campo (+0,25). Calibrado a ojo sobre la Liga F 26/27 (el
    # lider gana ~85% en casa; un colista en casa contra el lider, ~15%).
    px = min(max(30.0 - 6.0 * abs(diff), 12.0), 32.0)
    cuota_local = 1.0 / (1.0 + math.exp(-(1.3 * diff + 0.25)))
    p1 = (100.0 - px) * cuota_local
    p2 = (100.0 - px) * (1.0 - cuota_local)
    modelo = {"1": p1, "X": px, "2": p2}
    w = LIGA_F_PESO_MODELO
    mezcla = {s: round(w * modelo[s] + (1 - w) * float(probs.get(s) or 0), 1) for s in ("1", "X", "2")}
    suma = sum(mezcla.values()) or 100.0
    mezcla = {s: round(100.0 * v / suma, 1) for s, v in mezcla.items()}
    return mezcla, {
        "activo": True,
        "fuente": "data/liga_f/clasificacion.json (Wikipedia, actualizar_liga_f.py)",
        "local": {"equipo": el.get("equipo"), "pj": el.get("pj"), "puntos": el.get("puntos"), "casa": el.get("casa"), "forma_5": el.get("forma_5"), "fuerza": round(fl, 2)},
        "visitante": {"equipo": ev.get("equipo"), "pj": ev.get("pj"), "puntos": ev.get("puntos"), "fuera": ev.get("fuera"), "forma_5": ev.get("forma_5"), "fuerza": round(fv, 2)},
        "diferencial_ppg": round(diff, 2),
        "probs_modelo": {s: round(v, 1) for s, v in modelo.items()},
        "peso_modelo": w,
        "lectura": (
            f"Liga F real: {el.get('equipo')} {el.get('puntos')} pts ({el.get('pj')} pj, forma {el.get('forma_5') or '?'}) "
            f"vs {ev.get('equipo')} {ev.get('puntos')} pts ({ev.get('pj')} pj, forma {ev.get('forma_5') or '?'}); "
            f"fuerza casa/fuera {fl:.2f} vs {fv:.2f} ppg."
        ),
    }


def capas_profesionales_relevantes(datos_partido):
    capas = (datos_partido or {}).get("capas_disponibles") or {}
    return {
        "cuotas": bool(capas.get("cuotas")),
        "bajas_estructuradas": bool(capas.get("bajas_estructuradas")),
        "alineaciones_probables": bool(capas.get("alineaciones_probables")),
        "calendario_oficial": bool(capas.get("calendario_oficial")),
        "clasificacion_oficial": bool(capas.get("clasificacion_oficial")),
    }


def resumen_datos_profesionales_partido(datos_partido):
    if not datos_partido:
        return {"activo": False}
    cuotas = datos_partido.get("cuotas") or {}
    bajas = datos_partido.get("bajas") or {}
    alineaciones = datos_partido.get("alineaciones") or {}
    capas = capas_profesionales_relevantes(datos_partido)
    return {
        "activo": any(capas.values()),
        "capas": capas,
        "cuotas": {
            "disponibles": capas["cuotas"],
            "probabilidades_implicitas": cuotas.get("probabilidades_implicitas", {}),
            "overround": cuotas.get("overround"),
            "fuente": cuotas.get("fuente") or cuotas.get("proveedor"),
            "actualizado_en": cuotas.get("actualizado_en"),
        },
        "bajas": {
            lado: {
                "impacto_total": (bajas.get(lado) or {}).get("impacto_total", 0),
                "titulares_afectados": (bajas.get(lado) or {}).get("titulares_afectados", 0),
                "lesiones": len((bajas.get(lado) or {}).get("lesiones", [])),
                "sanciones": len((bajas.get(lado) or {}).get("sanciones", [])),
                "dudas": len((bajas.get(lado) or {}).get("dudas", [])),
            }
            for lado in ("local", "visitante")
        },
        "alineaciones": {
            lado: {
                "confirmada": (alineaciones.get(lado) or {}).get("confirmada", False),
                "confianza": (alineaciones.get(lado) or {}).get("confianza", 0),
                "titulares_probables": len((alineaciones.get(lado) or {}).get("titulares_probables", [])),
                "dudas": len((alineaciones.get(lado) or {}).get("dudas", [])),
            }
            for lado in ("local", "visitante")
        },
    }


PESO_MERCADO_LOSILLA_POR_CALIDAD = {
    "profesional": 0.15,
    "alta": 0.20,
    "media": 0.35,
    "media_baja": 0.45,
    "baja": 0.65,
}
PESO_MERCADO_LOSILLA_DEFECTO = 0.18
# Con pocas jornadas disputadas, la estadistica propia es ruido aunque la
# etiqueta de calidad diga "alta": en la J4 26/27 (pj=3) el motor fallo los
# 4 partidos de riesgo siendo MAS extremo que el mercado en la misma
# direccion (prob. media al signo real: motor 23.5% vs mercado 35.3%,
# autopsia 2026-09-06). El mercado ya descuenta calendario y contexto que
# 3 partidos de tabla no pueden contener, asi que hasta que ambos equipos
# lleguen a PJ_MINIMO_CONFIANZA_ESTADISTICA el peso del mercado tiene un
# suelo alto aunque la calidad del dato propio sea alta.
PJ_MINIMO_CONFIANZA_ESTADISTICA = 6
PESO_MERCADO_SUELO_POCAS_JORNADAS = 0.45
# Decision de Marc 26/11/2026 ("soluciona los 2 casos"), DECISION_LOG
# 2026-11-26: EL MERCADO MANDA EN LA PROBABILIDAD. Medido sobre 376 partidos
# con mercado (J74-76 y J1-J24, mezcla_benter.construir_dataset): log-loss
# del publicado con la tabla de arriba 0,9760; con peso fijo del mercado 0,85
# 0,9465 (0,80 -> 0,9473; 0,90 -> 0,9465; 1,00 -> 0,9495); el optimo por
# calidad es 0,80 (baja y alta) y 1,00 (media_baja). Acierto del signo top
# apenas cambia (205 -> 208): la ganancia es el NUMERO, que es lo que coloca
# dobles y triples. El motor sigue aportando las capas posteriores
# (lesiones, revulsivo, motivacion, calibracion) y la estructura del boleto.
# La tabla por calidad y el suelo se conservan como minimo historico.
PESO_MERCADO_MANDA = 0.85


def ajustar_por_mercado_losilla(probs, mercado, calidad_datos=None, pj_minimo=None):
    """Integra el consenso publico de eduardolosilla.es (promedio de
    tecnicos/quinielista/LAE/real) como señal de mercado independiente.

    El peso ya no es fijo: depende de "calidad_datos" (el mismo valor que
    calcula trazabilidad_datos_partido -profesional/alta/media/media_baja/
    baja). Si el motor tiene poco o nada propio (fallback puro, calidad
    "baja"), el consenso de mercado pesa mucho mas (0.65) que si el motor
    ya tiene estadistica real de ambos equipos (calidad "alta", 0.20): con
    un prior propio de baja calidad, un peso fijo del 18% no bastaba para
    corregir nada -verificado con datos reales de la jornada 73 (2026-07-17):
    los 4 indicadores de Losilla coincidian en 77-93% para el favorito del
    partido 1 y el motor publicaba igualmente un 43%, practicamente sin
    moverse de su prior de fallback. Si "calidad_datos" no se pasa (o no es
    un valor reconocido), se usa el peso fijo anterior (0.18) como red de
    seguridad para no romper llamadas existentes.

    Ya verificamos con datos reales (jornada 72, DECISION_LOG.md
    2026-07-13/14) que este consenso acierta un 71.4% en ligas donde el
    motor no tiene datos propios, frente al ~35% practicamente plano que da
    el motor sin señal real ahi -de ahi que a menor calidad de dato propio,
    mayor deba ser el peso del mercado.
    """
    total = sum(float((mercado or {}).get(s) or 0) for s in ("1", "X", "2"))
    if total <= 0:
        return probs, 0.0, []

    p = dict(probs)
    peso = PESO_MERCADO_LOSILLA_POR_CALIDAD.get(calidad_datos, PESO_MERCADO_LOSILLA_DEFECTO)
    mercado_manda = False
    if peso < PESO_MERCADO_MANDA:  # decision 26/11/2026: el mercado manda en la probabilidad
        peso = PESO_MERCADO_MANDA
        mercado_manda = True
    suelo_pocas_jornadas = False
    if pj_minimo is not None and float(pj_minimo) < PJ_MINIMO_CONFIANZA_ESTADISTICA:
        if peso < PESO_MERCADO_SUELO_POCAS_JORNADAS:
            peso = PESO_MERCADO_SUELO_POCAS_JORNADAS
            suelo_pocas_jornadas = True
    top_motor = signo_top(p)
    top_mercado = signo_top(mercado)
    p = {
        signo: float(p.get(signo, 0)) * (1 - peso) + float(mercado.get(signo, 0)) * peso
        for signo in ("1", "X", "2")
    }
    riesgo_extra = 0.0
    lecturas = []
    if top_motor != top_mercado:
        riesgo_extra += 6.0
        lecturas.append(
            f"Mercado Losilla: el consenso publico ({top_mercado}) no coincide con el favorito del motor ({top_motor})."
        )
    detalle_peso = f"calidad_datos={calidad_datos or 'desconocida'}"
    if mercado_manda:
        detalle_peso += ", el mercado manda (decision 26/11/2026: log-loss 0,9465 vs 0,9760 del peso por calidad)"
    if suelo_pocas_jornadas:
        detalle_peso += (
            f", suelo por inicio de temporada: pj={int(float(pj_minimo))} < "
            f"{PJ_MINIMO_CONFIANZA_ESTADISTICA}, la tabla aun es ruido (leccion J4 26/27)"
        )
    lecturas.append(f"Mercado Losilla: consenso publico integrado con peso {peso:.2f} ({detalle_peso}).")
    return normalizar_probs(p), round(riesgo_extra, 2), lecturas


def traza_laboratorio_x(probs, mercado, nombre_local, nombre_visitante):
    """Laboratorio 26/11/2026 (informe 'Algoritmos contra nuestros fallos'):
    calibracion de la X por franja del favorito (backtest walk-forward
    DESPLEGAR, pero se publica en TRAZA una tanda de jornadas antes de mandar
    en signo_final) y prior europeo (NO_DESPLEGAR: no-op). NUNCA toca probs:
    devuelve solo la traza para que el cuaderno mida que habria pasado. Un
    fallo suyo jamas tumba el motor."""
    try:
        from calibracion_x import calibrar_x_con_traza
        from prior_europeo import ajustar_por_competicion_europea
        from columna_valiente import es_espanol, equipos_espanoles
        espanoles = equipos_espanoles()
        es_extranjero = not (es_espanol(nombre_local, espanoles) and es_espanol(nombre_visitante, espanoles))
        competicion = "europea" if es_extranjero else "domestica"
        calibrada, traza_cal = calibrar_x_con_traza(dict(probs), competicion=competicion)
        _, traza_prior = ajustar_por_competicion_europea(dict(calibrada), mercado=mercado, es_extranjero=es_extranjero)
        return {
            "modo": "sombra",
            "calibracion_x": {**(traza_cal or {}), "signo_top_calibrado": signo_top(calibrada),
                              "probs_calibradas": {s: round(float(calibrada.get(s, 0)), 2) for s in ("1", "X", "2")}},
            "prior_europeo": traza_prior or {},
            "es_extranjero": es_extranjero,
        }
    except Exception as exc:  # pragma: no cover - red de seguridad
        return {"modo": "sombra", "error": str(exc)[:160]}


def buscar_lesiones_equipo(fuente_lesiones, nombre):
    """Busca las bajas de un equipo en fuente_lesiones_laliga.json por
    nombre difuso (mismo matcher que buscar_equipo_losilla). Esta fuente
    solo cubre LaLiga/Hypermotion -si el equipo no aparece (otra liga o
    seleccion), no hay ajuste, sin necesidad de una comprobacion de
    competicion aparte."""
    equipos = (fuente_lesiones or {}).get("equipos") or {}
    mejor, _ = mejor_coincidencia_nombre(list(equipos.items()), nombre)
    return mejor if mejor else []


def ajustar_por_lesiones_laliga(probs, lesiones_local, lesiones_visitante):
    """Ajuste pequeño y acotado por bajas reales de LaLiga (FutbolFantasy,
    ver DECISION_LOG.md 2026-07-18). Señal gruesa a proposito: contamos
    jugadores en categoria "lesionado" por equipo, sin poder pesar por
    titularidad/importancia real (no tenemos plantilla ni onces
    probables) -por eso el desplazamiento es pequeño y con tope, no una
    correccion fuerte.
    """
    contar = lambda lesiones: sum(1 for j in (lesiones or []) if (j or {}).get("categoria") == "lesionado")
    bajas_local = contar(lesiones_local)
    bajas_visitante = contar(lesiones_visitante)
    diferencia = bajas_visitante - bajas_local
    if diferencia == 0:
        return probs, 0.0, []

    p = dict(probs)
    peso_por_baja = 1.5
    tope = 6.0
    desplazamiento = max(min(diferencia * peso_por_baja, tope), -tope)
    p["1"] = float(p.get("1", 0)) + desplazamiento
    p["2"] = float(p.get("2", 0)) - desplazamiento
    lado_favorecido = "local" if desplazamiento > 0 else "visitante"
    riesgo_extra = round(min(abs(diferencia) * 2.0, 8.0), 2)
    lecturas = [
        f"Lesiones LaLiga (FutbolFantasy): {bajas_local} baja(s) confirmada(s) en el local, "
        f"{bajas_visitante} en el visitante -favorece ligeramente al {lado_favorecido}. "
        f"Señal gruesa: cuenta bajas, no pesa la importancia real del jugador."
    ]
    return normalizar_probs(p), riesgo_extra, lecturas


# Revulsivo de entrenador nuevo (06/10/2026, aprobado por Marc: "es necesaria
# esa info, en casa o fuera... todo cuenta"). Cuantificado en el estudio de 70
# ceses reales 23/24-25/26 (data/memoria_ia/efecto_revulsivo.json): el mercado
# ya descuenta el rebote del cambio de banquillo SALVO en el debut FUERA de
# casa (infravalorado: +0,26 pts sobre cuotas, 36% de victoria) -en casa esta
# SOBREvalorado (-0,48: la presion de la grada propia aplasta al vestuario
# fragil, mecanismo de Marc). Fuente de ceses de la temporada en curso:
# data/memoria_ia/ceses_actuales.json, mantenida a mano en los analisis
# semanales. El efecto se aplica al debut (factor 1.0) y al 2o partido
# (factor 0.5) tras el evento mas reciente (cese o nombramiento definitivo).
EFECTO_REVULSIVO_DEBUT_FUERA = 5.0
EFECTO_REVULSIVO_DEBUT_CASA = 3.5
# Freno del meta-aprendizaje (15/10/2026): la re-estimacion automatica de los
# efectos (bloque reestimacion_2627 de efecto_revulsivo.json, escrita por
# aprendizaje_modulos.py solo con >=10 casos nuevos 26/27 por lado) queda
# SIEMPRE acotada a +-8 puntos. El clamp se re-aplica aqui por si el JSON
# llegara corrupto.
EFECTO_REVULSIVO_MAX_PTS = 8.0
EFECTO_REVULSIVO_PATH = DATA / "memoria_ia" / "efecto_revulsivo.json"
CESES_ACTUALES_PATH = DATA / "memoria_ia" / "ceses_actuales.json"
_CAL_REVULSIVO_CACHE = None
_EFECTOS_REVULSIVO_CACHE = None


def _efectos_revulsivo(datos=None):
    """(efecto_debut_fuera, efecto_debut_casa) vivos: los del estudio base
    (+5 boost fuera, 3,5 de recorte en casa) salvo re-estimacion del
    meta-aprendizaje con >=10 casos nuevos 26/27, acotada a +-8 pts.
    `datos` permite inyectar el JSON en tests; sin el, cache por proceso."""
    global _EFECTOS_REVULSIVO_CACHE
    if datos is None and _EFECTOS_REVULSIVO_CACHE is not None:
        return _EFECTOS_REVULSIVO_CACHE
    contenido = datos if datos is not None else cargar_json_generico(EFECTO_REVULSIVO_PATH)
    bloque = (contenido or {}).get("reestimacion_2627") or {}
    fuera, casa = EFECTO_REVULSIVO_DEBUT_FUERA, EFECTO_REVULSIVO_DEBUT_CASA
    for campo, defecto in (("debut_fuera_pts", fuera), ("debut_casa_pts", casa)):
        valor = bloque.get(campo)
        if isinstance(valor, (int, float)):
            acotado = max(-EFECTO_REVULSIVO_MAX_PTS, min(EFECTO_REVULSIVO_MAX_PTS, float(valor)))
            if campo == "debut_fuera_pts":
                fuera = acotado
            else:
                casa = acotado
    resultado = (fuera, casa)
    if datos is None:
        _EFECTOS_REVULSIVO_CACHE = resultado
    return resultado


def _norm_revulsivo(texto):
    import unicodedata as _ud
    texto = str(texto or "").lower()
    texto = _ud.normalize("NFD", texto)
    texto = "".join(c for c in texto if _ud.category(c) != "Mn")
    texto = re.sub(r"\b(cd|cf|fc|ud|sd|rc|rcd|ca|ce|ad|cp|real|club|deportivo|de|la|el|los|las|balompie|futbol)\b", " ", texto)
    return re.sub(r"[^a-z0-9]+", " ", texto).strip()


def _partidos_oficiales_entre(nombre_equipo, desde, hasta):
    """Cuantos partidos de liga con resultado jugo el equipo en (desde, hasta).
    Lee los calendarios de 1a y 2a (cacheados por proceso). None si el equipo
    no aparece en ningun calendario (p.ej. un club extranjero)."""
    global _CAL_REVULSIVO_CACHE
    if _CAL_REVULSIVO_CACHE is None:
        partidos = []
        for archivo in (DATA / "calendario_primera.json", DATA / "calendario_segunda.json"):
            try:
                data = json.loads(archivo.read_text(encoding="utf-8"))
            except Exception:
                continue
            for jornada in data.get("jornadas", []):
                for p in jornada.get("partidos", []):
                    partidos.append(p)
        _CAL_REVULSIVO_CACHE = partidos
    clave = _norm_revulsivo(nombre_equipo)
    visto = False
    jugados = 0
    for p in _CAL_REVULSIVO_CACHE:
        es_local = _norm_revulsivo(p.get("local")) == clave
        es_visitante = _norm_revulsivo(p.get("visitante")) == clave
        if not (es_local or es_visitante):
            continue
        visto = True
        if not re.match(r"^\s*\d+\s*-\s*\d+\s*$", str(p.get("resultado") or "")):
            continue
        try:
            fecha = datetime.strptime(str(p.get("fecha") or "")[:10], "%Y-%m-%d").date()
        except ValueError:
            continue
        if desde < fecha < hasta:
            jugados += 1
    return jugados if visto else None


def ajustar_por_revulsivo(probs, partido, ceses=None, contador=None):
    """Aplica el efecto revulsivo medido cuando uno de los dos equipos juega
    el debut o 2o partido tras un cambio de banquillo a mitad de temporada.
    Devuelve (probs, riesgo_extra, lecturas, traza)."""
    if ceses is None:
        ceses = (cargar_json_generico(CESES_ACTUALES_PATH) or {}).get("ceses") or []
    if not ceses:
        return probs, 0.0, [], {"activo": False}
    try:
        fecha_partido = datetime.strptime(str(partido.get("fecha") or "")[:10], "%Y-%m-%d").date()
    except ValueError:
        return probs, 0.0, [], {"activo": False}
    contador = contador or _partidos_oficiales_entre
    p = dict(probs)
    lecturas = []
    riesgo = 0.0
    traza = {"activo": False}
    eventos = []
    for lado, signo_equipo, signo_rival in (("local", "1", "2"), ("visitante", "2", "1")):
        nombre = partido.get(lado) or ""
        clave = _norm_revulsivo(nombre)
        for cese in ceses:
            if _norm_revulsivo(cese.get("equipo")) != clave:
                continue
            evento = None
            for campo in ("fecha_nuevo", "fecha_cese"):
                try:
                    candidata = datetime.strptime(str(cese.get(campo) or "")[:10], "%Y-%m-%d").date()
                except ValueError:
                    continue
                if candidata <= fecha_partido and (evento is None or candidata > evento):
                    evento = candidata
            if evento is None:
                continue
            jugados = contador(nombre, evento, fecha_partido)
            if jugados is None or jugados >= 2:
                continue
            factor = 1.0 if jugados == 0 else 0.5
            tecnico = cese.get("nuevo") or cese.get("interino") or "tecnico nuevo"
            etapa = "debut" if jugados == 0 else "2o partido"
            efecto_fuera, efecto_casa = _efectos_revulsivo()
            if lado == "visitante":
                ajuste = efecto_fuera * factor
                p[signo_equipo] = float(p.get(signo_equipo, 0)) + ajuste
                p[signo_rival] = float(p.get(signo_rival, 0)) - ajuste * 0.7
                p["X"] = float(p.get("X", 0)) - ajuste * 0.3
                lecturas.append(
                    f"Revulsivo: {nombre} juega el {etapa} de {tecnico} FUERA de casa -escenario "
                    f"infravalorado por el mercado (+0,26 sobre cuotas y 36% de victoria en 70 ceses 23/24-25/26)."
                )
            else:
                ajuste = efecto_casa * factor
                p[signo_equipo] = float(p.get(signo_equipo, 0)) - ajuste
                p[signo_rival] = float(p.get(signo_rival, 0)) + ajuste * 0.6
                p["X"] = float(p.get("X", 0)) + ajuste * 0.4
                lecturas.append(
                    f"Revulsivo: {nombre} juega el {etapa} de {tecnico} EN CASA -el mercado SOBREvalora "
                    f"el empuje de la grada propia (-0,48 medido): se recorta su signo."
                )
            riesgo += 6.0 * factor
            traza = {
                "activo": True,
                "equipo": nombre,
                "lado": lado,
                "etapa": etapa,
                "tecnico": tecnico,
                "partidos_desde_evento": jugados,
                "efecto_pts": round(ajuste, 2),
                "efecto_reestimado": (efecto_fuera, efecto_casa) != (
                    EFECTO_REVULSIVO_DEBUT_FUERA, EFECTO_REVULSIVO_DEBUT_CASA),
            }
            eventos.append(dict(traza))
    if not lecturas:
        return probs, 0.0, [], {"activo": False}
    # Auditoria 26/11/2026: con dos debuts en el mismo partido la traza solo
    # guardaba el ultimo equipo. Los campos de siempre describen el ULTIMO
    # evento (compatibilidad); "eventos" los trae todos y "doble" avisa a
    # quien mide el modulo de que el partido mezcla dos efectos.
    traza["eventos"] = eventos
    traza["doble"] = len({e["lado"] for e in eventos}) > 1
    return normalizar_probs(p), riesgo, lecturas, traza


def cargar_json_generico(path):
    try:
        return json.loads(Path(path).read_text(encoding="utf-8"))
    except Exception:
        return {}


def ajustar_por_datos_profesionales(probs, datos_partido):
    if not datos_partido:
        return probs, 0.0, [], resumen_datos_profesionales_partido(None)

    p = dict(probs)
    riesgo_extra = 0.0
    lecturas = []
    cuotas = datos_partido.get("cuotas") or {}
    mercado = cuotas.get("probabilidades_implicitas") or {}
    if all(signo in mercado for signo in ("1", "X", "2")):
        try:
            overround = float(cuotas.get("overround") or 0)
        except (TypeError, ValueError):
            overround = 0.0
        peso = 0.30 if overround <= 8 else 0.22 if overround <= 14 else 0.14
        top_motor = signo_top(p)
        top_mercado = signo_top(mercado)
        p = {
            signo: float(p.get(signo, 0)) * (1 - peso) + float(mercado.get(signo, 0)) * peso
            for signo in ("1", "X", "2")
        }
        if top_motor != top_mercado:
            riesgo_extra += 9.0
            lecturas.append(
                f"Cuotas mercado: el favorito de mercado ({top_mercado}) no coincide con el motor ({top_motor})."
            )
        lecturas.append(f"Cuotas mercado: probabilidades 1X2 integradas con peso {peso:.2f}.")

    bajas = datos_partido.get("bajas") or {}
    impacto_local = float((bajas.get("local") or {}).get("impacto_total") or 0)
    impacto_visitante = float((bajas.get("visitante") or {}).get("impacto_total") or 0)
    if impacto_local:
        ajuste = min(impacto_local * 0.85, 5.0)
        p["1"] -= ajuste
        p["X"] += ajuste * 0.45
        p["2"] += ajuste * 0.55
        riesgo_extra += min(impacto_local * 1.5, 10.0)
        lecturas.append(f"Bajas local: impacto estructurado {impacto_local:.1f}; baja la confianza en el 1.")
    if impacto_visitante:
        ajuste = min(impacto_visitante * 0.85, 5.0)
        p["2"] -= ajuste
        p["X"] += ajuste * 0.45
        p["1"] += ajuste * 0.55
        riesgo_extra += min(impacto_visitante * 1.5, 10.0)
        lecturas.append(f"Bajas visitante: impacto estructurado {impacto_visitante:.1f}; baja la confianza en el 2.")

    alineaciones = datos_partido.get("alineaciones") or {}
    for lado, signo in (("local", "1"), ("visitante", "2")):
        alineacion = alineaciones.get(lado) or {}
        dudas = len(alineacion.get("dudas") or [])
        titulares = len(alineacion.get("titulares_probables") or [])
        confianza = float(alineacion.get("confianza") or 0)
        if dudas or (titulares and titulares < 10) or (confianza and confianza < 0.70):
            ajuste = 1.4 + min(dudas * 0.35, 1.2)
            rival = "2" if signo == "1" else "1"
            p[signo] -= ajuste
            p["X"] += ajuste * 0.55
            p[rival] += ajuste * 0.45
            riesgo_extra += 3.5 + dudas
            lecturas.append(
                f"Alineacion {lado}: once probable con dudas o baja confianza; sube la cobertura."
            )

    return normalizar_probs(p), round(riesgo_extra, 2), lecturas, resumen_datos_profesionales_partido(datos_partido)


def ajuste_motor_aprendizaje(aprendizaje):
    ajuste = aprendizaje.get("ajuste_motor") if isinstance(aprendizaje, dict) else {}
    return ajuste if isinstance(ajuste, dict) else {}


def aprendizaje_propio_activo(aprendizaje):
    ajuste = ajuste_motor_aprendizaje(aprendizaje)
    try:
        partidos_base = int(ajuste.get("partidos_base") or aprendizaje.get("partidos_revisados") or 0)
    except Exception:
        partidos_base = 0
    return partidos_base >= 28 and str(ajuste.get("muestra") or "").lower() != "baja"


def valor_ajuste(ajuste, clave, defecto=0.0):
    try:
        return float(ajuste.get(clave, defecto) or defecto)
    except (TypeError, ValueError):
        return defecto


def tendencia_empate_media(local, visitante):
    valores = []
    for equipo in (local, visitante):
        try:
            valores.append(float((equipo or {}).get("tendencias", {}).get("empates_pct") or 0))
        except (TypeError, ValueError):
            continue
    return sum(valores) / len(valores) if valores else 0.0


def ajustar_por_aprendizaje_propio(probs, local, visitante, aprendizaje):
    if not aprendizaje_propio_activo(aprendizaje):
        return probs, 0.0, []

    ajuste = ajuste_motor_aprendizaje(aprendizaje)
    probs = dict(probs)
    orden = sorted(probs.values(), reverse=True)
    margen = orden[0] - orden[1] if len(orden) > 1 else 0.0
    top_prob = orden[0] if orden else 0.0
    tercera = orden[2] if len(orden) > 2 else 0.0
    empate_medio = tendencia_empate_media(local, visitante)
    hay_memoria_estadistica = bool(local or visitante)
    riesgo_extra = 0.0
    lecturas = []

    boost_empate = valor_ajuste(ajuste, "boost_empate_zona_riesgo")
    if boost_empate and hay_memoria_estadistica and (probs.get("X", 0) >= 24 or margen <= 14 or empate_medio >= 26):
        incremento = min(boost_empate, 6.0)
        probs["X"] = probs.get("X", 0) + incremento
        riesgo_extra += incremento * 1.2
        lecturas.append(
            "Aprendizaje propio: el historial dejo empates sin cubrir; se refuerza la X en zona de riesgo."
        )
    elif boost_empate and not hay_memoria_estadistica:
        riesgo_extra += min(boost_empate, 6.0)
        lecturas.append(
            "Aprendizaje propio: hay sesgo de empates no cubiertos, pero sin memoria de equipos no se altera el porcentaje; solo sube el riesgo."
        )

    umbral_fijo = valor_ajuste(ajuste, "umbral_fijo_seguro", 54.0)
    riesgo_fijo = valor_ajuste(ajuste, "riesgo_extra_fijo_fragil")
    if riesgo_fijo and (top_prob < umbral_fijo or margen < 14):
        riesgo_extra += riesgo_fijo
        lecturas.append(
            f"Aprendizaje propio: los fijos fallados obligan a desconfiar de favoritos por debajo de {umbral_fijo:.0f}%."
        )

    riesgo_triple = valor_ajuste(ajuste, "riesgo_extra_triple_insuficiente")
    if riesgo_triple and tercera >= 17:
        riesgo_extra += riesgo_triple
        lecturas.append(
            "Aprendizaje propio: hubo dobles insuficientes; el tercer signo vivo sube prioridad de triple."
        )

    return normalizar_probs(probs), round(riesgo_extra, 2), lecturas


def doble_top(probs):
    top2 = sorted(probs.items(), key=lambda x: x[1], reverse=True)[:2]
    signos = {s for s, _ in top2}
    return "".join(s for s in ("1", "X", "2") if s in signos)


def signos_jugados(partido):
    texto = str(partido.get("signo_final") or partido.get("signo_base") or "")
    signos = "".join(s for s in ("1", "X", "2") if s in texto)
    if signos:
        return signos
    probs = partido.get("probabilidades") or {}
    return signo_top(probs) if probs else "1"


def probabilidad_signo(partido, signo):
    try:
        return float((partido.get("probabilidades") or {}).get(signo) or 0)
    except (TypeError, ValueError):
        return 0.0


def probabilidad_cubierta(partido):
    signos = signos_jugados(partido)
    return min(100.0, sum(probabilidad_signo(partido, signo) for signo in signos))


def prioridad_elige8(partido):
    """Prioriza por probabilidad REAL de que el resultado caiga dentro de
    lo jugado -mismo criterio validado a mano por Marc en la jornada 73
    (feedback_metodo_prediccion_manual.md, regla 1: "sumar el % real de
    los signos marcados y ordenar por ese numero, no asumir que 'tiene
    doble' = 'es mas seguro'") y ya descrito como regla_activa en
    aprendizaje_elige8.json: "TRIPLE=100%, DOBLE=suma de probabilidades
    de sus dos signos, FIJO=probabilidad de su unico signo".

    Antes de este fix existia ademas un valor artificial gigante
    (10000/20000/30000 segun fijo/doble/triple) que hacia ganar SIEMPRE
    al tipo de cobertura, sin importar la probabilidad real: un doble
    flojo cubriendo una sorpresa poco probable (ej. el propio caso de
    Marc: "1X sobre un 76% de favorito") le ganaba siempre a un fijo
    solido en otro partido -justo lo que esa regla dice que hay que
    evitar, y ademas mas caro (apuestas_elige8_partidos multiplica el
    coste del Elige8 por cada doble/triple incluido). Se quita: ahora
    manda probabilidad_cubierta de verdad, sin bono artificial por tipo.
    """
    return probabilidad_cubierta(partido) - penalizacion_elige8_partido(partido)


def penalizacion_elige8_partido(partido):
    """Parte cualitativa del criterio Elige8, separada para poder exportarla
    al frontend: la web recalcula el Elige8 en el navegador cuando Marc
    cambia dobles/triples, y sin esta penalizacion ignoraba los avisos
    (incertidumbre, sorpresa, necesidad) igual que paso en la J4 26/27."""
    incertidumbre_partido = float(partido.get("incertidumbre") or 0)
    sorpresa = float(partido.get("probabilidad_sorpresa") or 0)
    riesgo_necesidad = 1 if partido.get("riesgo_necesidad_real") or partido.get("riesgo_necesidad") else 0
    return min(25, incertidumbre_partido * 0.05) + min(15, sorpresa * 0.05) + riesgo_necesidad


def incertidumbre(probs, local, visitante, diff, riesgo_contexto=0):
    orden = sorted(probs.values(), reverse=True)
    margen = orden[0] - orden[1]
    puntos = 100 - margen + probs["X"] * 0.35
    if abs(diff) < 8:
        puntos += 8
    if local and local.get("racha_actual", {}).get("sin_ganar", 0) >= 3:
        puntos += 4
    if visitante and visitante.get("racha_actual", {}).get("sin_perder", 0) >= 3:
        puntos += 4
    puntos += riesgo_contexto
    return round(puntos, 2)


def explicar(
    partido,
    probs,
    signo,
    local,
    visitante,
    diff,
    tipo,
    contexto_local=None,
    contexto_visitante=None,
    lecturas_contexto=None,
    local_comp=None,
    visitante_comp=None,
    lecturas_motivacion=None,
    prob_sorpresa=None,
    indice_sorpresa=None,
):
    razones = []
    razones.append(f"Probabilidades IA: 1={probs['1']}%, X={probs['X']}%, 2={probs['2']}%.")
    if local:
        t = local.get("tendencias", {})
        razones.append(
            f"{partido.get('local')} llega con {local.get('pts', 0)} puntos, "
            f"{dinamica_texto(local)} y "
            f"{t.get('goles_favor_por_partido', 0)} goles a favor por partido."
        )
    if visitante:
        t = visitante.get("tendencias", {})
        razones.append(
            f"{partido.get('visitante')} llega con {visitante.get('pts', 0)} puntos, "
            f"{dinamica_texto(visitante)} y "
            f"{t.get('goles_contra_por_partido', 0)} goles encajados por partido."
        )
    if not local or not visitante:
        faltan = []
        if not local:
            faltan.append(partido.get("local"))
        if not visitante:
            faltan.append(partido.get("visitante"))
        razones.append(
            "Aviso de datos: no hay estadistica historica completa para "
            f"{', '.join(str(x) for x in faltan if x)}; los porcentajes se apoyan en "
            "patron general del boleto, posicion quinielistica y contexto/noticias disponibles."
        )
    if abs(diff) < 8:
        if local and visitante:
            razones.append("El partido queda equilibrado por fuerza reciente, asi que sube el riesgo de empate o sorpresa.")
        else:
            razones.append(
                "Al no existir diferencial estadistico fiable entre ambos equipos, el partido se trata como abierto "
                "y sube el peso de empate o sorpresa."
            )
    if tipo == "TRIPLE":
        razones.append("Se protege con triple porque es de los partidos con mas incertidumbre del boleto.")
    elif tipo == "DOBLE":
        razones.append("Se protege con doble porque el segundo signo tiene peso suficiente para cubrir una desviacion razonable.")
    else:
        razones.append("Se deja como fijo porque el signo principal tiene mejor relacion entre probabilidad y riesgo.")
    lecturas_contexto = lecturas_contexto or []
    if contexto_local:
        razones.append(contexto_local.get("resumen", ""))
    if contexto_visitante:
        razones.append(contexto_visitante.get("resumen", ""))
    razones.extend(lecturas_contexto)
    lecturas_motivacion = lecturas_motivacion or []
    razones.extend(lecturas_motivacion)
    if local_comp or visitante_comp:
        razones.append(
            f"Objetivos: {partido.get('local')} ({objetivos_texto(local_comp)}) frente a "
            f"{partido.get('visitante')} ({objetivos_texto(visitante_comp)})."
        )
    if prob_sorpresa is not None:
        razones.append(f"Riesgo de azar/sorpresa estimado: {prob_sorpresa}%.")
    if indice_sorpresa:
        cobertura = indice_sorpresa.get("cobertura_sugerida", "FIJO")
        motivos = ", ".join(indice_sorpresa.get("motivos", [])[:3])
        favorito = indice_sorpresa.get("favorito_nombre") or "sin favorito claro"
        razones.append(
            f"Indice de sorpresa quinielistica: {indice_sorpresa.get('indice', 0)}/100; "
            f"favorito a vigilar: {favorito}; cobertura sugerida por sorpresa: {cobertura}. {motivos}."
        )
    razones.append(f"Decision final: {signo}.")
    return " ".join(razones)


def probabilidad_sorpresa(probs, incertidumbre_puntos):
    top = max(float(v) for v in probs.values())
    base = 100 - top
    extra = max(min((float(incertidumbre_puntos) - 90) * 0.25, 12), 0)
    return round(max(min(base + extra, 70), 18), 1)


def riesgo_necesidad_real(local_comp, visitante_comp):
    return (
        necesidad_viva_motor(local_comp)
        or necesidad_viva_motor(visitante_comp)
        or descenso_vivo_motor(local_comp)
        or descenso_vivo_motor(visitante_comp)
    )


def trazabilidad_datos_partido(
    local,
    visitante,
    contexto_local,
    contexto_visitante,
    local_comp,
    visitante_comp,
    datos_profesionales=None,
):
    # "alta" calidad significa "fuerza real calculada con partidos oficiales
    # de ESTA temporada" -no solo "el equipo existe en aprendizaje_global".
    # Con pj=0 (Real Madrid, Barca, Atletico y Athletic todavia sin jugar su
    # J1 real por el descanso del Mundial) calcular_probabilidades() usa
    # fuerza_pretemporada() como respaldo, pero esto seguia marcando "alta"
    # solo por encontrar al equipo -Marc detecto el efecto real (el % sale
    # desvirtuado) sin que el sistema avisara de que la calidad era menor.
    memoria_local = bool(local) and float((local or {}).get("pj") or 0) > 0
    memoria_visitante = bool(visitante) and float((visitante or {}).get("pj") or 0) > 0
    noticias_local = bool((contexto_local or {}).get("noticias"))
    noticias_visitante = bool((contexto_visitante or {}).get("noticias"))
    competitivo_local = bool(local_comp)
    competitivo_visitante = bool(visitante_comp)
    capas_profesionales = capas_profesionales_relevantes(datos_profesionales)
    profesional_predictivo = any(
        capas_profesionales.get(clave)
        for clave in ("cuotas", "bajas_estructuradas", "alineaciones_probables", "clasificacion_oficial")
    )

    if profesional_predictivo and memoria_local and memoria_visitante:
        origen = "estadistica_equipos+datos_profesionales"
        calidad = "profesional"
    elif memoria_local and memoria_visitante:
        origen = "estadistica_equipos"
        calidad = "alta"
    elif profesional_predictivo:
        origen = "datos_profesionales_con_fallback"
        calidad = "media"
    elif noticias_local or noticias_visitante or competitivo_local or competitivo_visitante:
        origen = "fallback_posicion_con_contexto"
        calidad = "media_baja"
    else:
        origen = "fallback_posicion"
        calidad = "baja"

    return {
        "origen_probabilidades": origen,
        "calidad_datos": calidad,
        "memoria_estadistica": {
            "local": memoria_local,
            "visitante": memoria_visitante,
        },
        "noticias_recientes": {
            "local": noticias_local,
            "visitante": noticias_visitante,
        },
        "contexto_competitivo": {
            "local": competitivo_local,
            "visitante": competitivo_visitante,
        },
        "datos_profesionales": capas_profesionales,
    }


def racha_valor(equipo, clave):
    try:
        return float((equipo or {}).get("racha_actual", {}).get(clave) or 0)
    except Exception:
        return 0.0


def tendencia_valor(equipo, clave):
    try:
        return float((equipo or {}).get("tendencias", {}).get(clave) or 0)
    except Exception:
        return 0.0


def goles_por_partido(equipo, clave):
    try:
        tendencias = (equipo or {}).get("tendencias", {})
        if clave in tendencias:
            return float(tendencias.get(clave) or 0)
        pj = max(float((equipo or {}).get("pj") or 1), 1.0)
        campo = "gf" if "favor" in clave else "gc"
        return float((equipo or {}).get(campo) or 0) / pj
    except Exception:
        return 0.0


def signos_ordenados(probs):
    return sorted(
        ((signo, float((probs or {}).get(signo) or 0)) for signo in ("1", "X", "2")),
        key=lambda item: item[1],
        reverse=True,
    )


def equipo_memoria_por_signo(partido, signo):
    if signo == "1":
        return partido.get("_local")
    if signo == "2":
        return partido.get("_visitante")
    return None


def contexto_competitivo_por_signo(partido, signo):
    if signo == "1":
        return partido.get("contexto_competitivo_local")
    if signo == "2":
        return partido.get("contexto_competitivo_visitante")
    return None


def nombre_por_signo(partido, signo):
    if signo == "1":
        return partido.get("local", "")
    if signo == "2":
        return partido.get("visitante", "")
    return "Empate"


def clamp(valor, minimo=0.0, maximo=100.0):
    return max(min(float(valor), maximo), minimo)


def clave_par_equipos_h2h(a, b):
    return "__".join(sorted([normalizar(a), normalizar(b)]))


def historial_h2h_partido(partido, historial_h2h):
    if not historial_h2h:
        return None
    clave = clave_par_equipos_h2h(partido.get("local", ""), partido.get("visitante", ""))
    return (historial_h2h.get("enfrentamientos") or {}).get(clave)


def tier_por_posicion(equipo, corte=10):
    """Mitad alta (1-10) contra el resto de la tabla -clase pura por posicion,
    sin mirar objetivos. Un equipo del top 10 puede no tener nada "en juego"
    y aun asi ser claramente mejor que uno de la segunda mitad de la tabla."""
    if not equipo:
        return None
    posicion = equipo.get("posicion")
    if not isinstance(posicion, int) or posicion <= 0:
        return None
    return "top10" if posicion <= corte else "resto"


def indice_sorpresa_quinielistica(partido, patrones=None, historial_h2h=None):
    probs = partido.get("probabilidades", {})
    orden = signos_ordenados(probs)
    if not orden:
        return {
            "indice": 0.0,
            "categoria": "sin_datos",
            "favorito": None,
            "favorito_nombre": "",
            "favorito_atacable": False,
            "signo_sorpresa_principal": "",
            "signos_contra_favorito": [],
            "cobertura_sugerida": "FIJO",
            "motivos": ["Sin probabilidades suficientes para medir sorpresa."],
        }

    top, top_prob = orden[0]
    segundo, segundo_prob = orden[1] if len(orden) > 1 else ("", 0.0)
    tercero, tercera_prob = orden[2] if len(orden) > 2 else ("", 0.0)
    margen = top_prob - segundo_prob
    inc = float(partido.get("incertidumbre") or 0)
    sorpresa = float(partido.get("probabilidad_sorpresa") or 0)
    x_prob = float(probs.get("X") or 0)
    patrones = patrones or {}

    local_comp = partido.get("contexto_competitivo_local")
    visitante_comp = partido.get("contexto_competitivo_visitante")
    local_necesita = necesidad_viva_motor(local_comp)
    visitante_necesita = necesidad_viva_motor(visitante_comp)
    local_cerrado = objetivo_cerrado_motor(local_comp)
    visitante_cerrado = objetivo_cerrado_motor(visitante_comp)
    local_descenso = descenso_vivo_motor(local_comp)
    visitante_descenso = descenso_vivo_motor(visitante_comp)

    favorito_signo = top if top in {"1", "2"} else None
    favorito_comp = contexto_competitivo_por_signo(partido, favorito_signo)
    rival_signo = "2" if favorito_signo == "1" else "1" if favorito_signo == "2" else None
    rival_comp = contexto_competitivo_por_signo(partido, rival_signo)
    favorito_memoria = equipo_memoria_por_signo(partido, favorito_signo)
    rival_memoria = equipo_memoria_por_signo(partido, rival_signo)

    favorito_necesita = necesidad_viva_motor(favorito_comp)
    rival_necesita = necesidad_viva_motor(rival_comp)
    favorito_cerrado = objetivo_cerrado_motor(favorito_comp)
    rival_descenso = descenso_vivo_motor(rival_comp)

    score = 0.0
    motivos = []

    score += clamp((inc - 85) * 0.45, 0, 42)
    score += clamp((sorpresa - 35) * 0.55, 0, 24)

    if margen <= 4:
        score += 20
        motivos.append("margen minimo entre primer y segundo signo")
    elif margen <= 8:
        score += 16
        motivos.append("margen corto entre favorito y alternativa")
    elif margen <= 12:
        score += 11
        motivos.append("favorito con ventaja moderada, no dominante")
    elif margen <= 18:
        score += 6

    if top_prob < 45:
        score += 16
        motivos.append("ningun signo supera claramente el 45%")
    elif top_prob < 50:
        score += 10
        motivos.append("favorito por debajo del 50%")
    elif top_prob < 55:
        score += 5

    if x_prob >= 33:
        score += 10
        motivos.append("empate con peso alto")
    elif x_prob >= 29:
        score += 5

    if tercera_prob >= 23:
        score += 14
        motivos.append("tercer signo vivo: partido candidato a triple")
    elif tercera_prob >= 18:
        score += 8

    if favorito_signo is None:
        score += 10
        motivos.append("el signo base es X: no hay favorito limpio")

    if favorito_cerrado and rival_necesita:
        score += 30
        motivos.append("favorito con objetivo cerrado ante rival que necesita puntuar")
    if rival_descenso:
        score += 26
        motivos.append("rival del favorito con urgencia de descenso/permanencia")
    if rival_necesita and not favorito_necesita:
        score += 12
        motivos.append("la necesidad competitiva esta mas del lado del no favorito")
    if favorito_necesita and rival_necesita and margen <= 12:
        score += 10
        motivos.append("ambos tienen necesidad viva y el margen es estrecho")

    if favorito_signo == "1":
        if visitante_descenso:
            tasa = tasa_patron(patrones, "visitante_descenso_vs_local_favorito")
            score += tasa * 0.28
        if visitante_necesita and local_cerrado:
            tasa = tasa_patron(patrones, "visitante_necesitado_vs_local_objetivo_cerrado")
            score += tasa * 0.22
            score += tasa_patron(patrones, "equipo_necesitado_vs_equipo_sin_objetivo") * 0.14
    elif favorito_signo == "2":
        if local_descenso:
            tasa = tasa_patron(patrones, "local_descenso_vs_visitante_favorito")
            score += tasa * 0.28
        if local_necesita and visitante_cerrado:
            tasa = tasa_patron(patrones, "necesitado_local_vs_visitante_objetivo_cerrado")
            score += tasa * 0.22
            score += tasa_patron(patrones, "equipo_necesitado_vs_equipo_sin_objetivo") * 0.14

    temporada_no_iniciada = (
        (local_comp or {}).get("situacion_competitiva") == "temporada_no_iniciada"
        or (visitante_comp or {}).get("situacion_competitiva") == "temporada_no_iniciada"
    )
    h2h = historial_h2h_partido(partido, historial_h2h)
    if (
        not temporada_no_iniciada
        and h2h
        and h2h.get("casos_con_cuotas", 0) >= 2
        and h2h.get("tasa_sorpresa_historica") is not None
    ):
        tasa_h2h = h2h["tasa_sorpresa_historica"]
        score += tasa_h2h * 0.20
        motivos.append(
            f"Historial de enfrentamientos directos entre estos dos equipos: {tasa_h2h:.1f}% "
            f"de sorpresas en {h2h['casos_con_cuotas']} cruces con cuotas conocidas de las ultimas 3 temporadas."
        )

    local_tier = tier_por_posicion(local_comp)
    visitante_tier = tier_por_posicion(visitante_comp)
    tier_favorito_signo = None
    if local_tier == "top10" and visitante_tier == "resto":
        tier_favorito_signo = "1"
        tasa = tasa_patron(patrones, "top10_local_vs_resto_visitante")
        score += tasa * 0.20
        motivos.append(f"Local del top 10 frente a un visitante de la segunda mitad de la tabla: {tasa:.1f}% de sorpresas historicas.")
    elif visitante_tier == "top10" and local_tier == "resto":
        tier_favorito_signo = "2"
        tasa = tasa_patron(patrones, "top10_visitante_vs_resto_local")
        score += tasa * 0.20
        motivos.append(f"Visitante del top 10 frente a un local de la segunda mitad de la tabla: {tasa:.1f}% de sorpresas historicas.")

    # Matiz pedido por Marc tras el fallo real de la jornada 74 (Brommapojkarna-Hammarby,
    # 2026-07-26): la brecha de tabla (top10 vs resto) de arriba NO basta por si sola para
    # tratar un partido como favorito claro. Version corregida tras un primer intento fallido
    # (el propio test lo detecto antes de llegar a produccion): al principio se comparaba
    # "direccion tabla vs direccion mercado Losilla", pero el caso real tenia tabla Y mercado
    # de acuerdo (ambos favorecian al equipo del top 10, 58.25% para "2") -lo que de verdad
    # bajaba la confianza era que la probabilidad FINAL del propio motor para ese favorito
    # (ya mezclada con el resto de señales) seguia corta (49.2%, por debajo del umbral),
    # no que el mercado señalara a otro signo. Por eso aqui se usa `probs` (la probabilidad
    # final del motor para ESE signo concreto), no una comparacion de direccion con el mercado.
    UMBRAL_MARGEN_ESTRECHO_BRECHA_TABLA = 55.0  # mismo umbral que aprender_patrones_competitivos.py
    if tier_favorito_signo:
        prob_favorito_tabla = float(probs.get(tier_favorito_signo) or 0)
        if prob_favorito_tabla > 0 and prob_favorito_tabla < UMBRAL_MARGEN_ESTRECHO_BRECHA_TABLA:
            tasa_brecha = tasa_patron(patrones, "brecha_tabla_margen_estrecho_mercado")
            score += tasa_brecha * 0.22
            motivos.append(
                f"Brecha de tabla (top10 vs resto) sin margen real amplio -favorito de tabla '{tier_favorito_signo}' "
                f"solo al {prob_favorito_tabla:.1f}% (por debajo del {UMBRAL_MARGEN_ESTRECHO_BRECHA_TABLA:.0f}%): "
                f"{tasa_brecha:.1f}% de sorpresas historicas cuando esto pasa."
            )

    if racha_valor(favorito_memoria, "sin_ganar") >= 3:
        score += 10
        motivos.append("favorito con racha reciente sin ganar")
    if racha_valor(rival_memoria, "sin_perder") >= 3:
        score += 8
        motivos.append("rival del favorito llega sin perder")

    # Regla 11 (feedback_metodo_prediccion_manual.md): "el equipo que llega
    # con racha de derrotas esta mas necesitado y por eso rebota" es un mito,
    # verificado con datos reales de 3 temporadas (2.526 partidos) tras el
    # caso Kristiansund 1-2 Start (jornada 74). Si el RIVAL del favorito (el
    # que podria dar la sorpresa) llega con >=3 derrotas seguidas sin
    # puntuar, esa racha NO aumenta el riesgo de sorpresa -al contrario, la
    # tasa real de rebote es mucho mas baja de lo que la intuicion de
    # "necesidad" sugiere (~16-34% segun patrones_competitivos.json), asi
    # que se resta riesgo en vez de sumarlo.
    UMBRAL_RACHA_DERROTAS_SIN_PUNTUAR = 3
    derrotas_rival = racha_valor(rival_memoria, "derrotas")
    if derrotas_rival >= UMBRAL_RACHA_DERROTAS_SIN_PUNTUAR and favorito_signo in {"1", "2"}:
        clave_racha = (
            "racha_perdedora_visitante_no_rebota" if favorito_signo == "1"
            else "racha_perdedora_local_no_rebota"
        )
        tasa_rebote = tasa_patron(patrones, clave_racha)
        alivio = tasa_rebote * 0.15
        if alivio > 0:
            score = max(0.0, score - alivio)
            motivos.append(
                f"El no favorito llega con {int(derrotas_rival)} derrotas seguidas sin puntuar: "
                f"historicamente solo remonta el {tasa_rebote:.1f}% de las veces (la mala racha "
                "tiende a continuar, no hay 'rebote' real por necesidad)."
            )
    if goles_por_partido(favorito_memoria, "goles_contra_por_partido") >= 1.35:
        score += 6
        motivos.append("favorito encaja demasiado para ser fijo limpio")
    if goles_por_partido(rival_memoria, "goles_favor_por_partido") >= 1.30:
        score += 5
    if tendencia_valor(rival_memoria, "forma_5_pts") - tendencia_valor(favorito_memoria, "forma_5_pts") >= 3:
        score += 9
        motivos.append("el no favorito llega con mejor forma reciente")

    indice = round(clamp(score), 1)
    if indice >= 75:
        categoria = "favorito_muy_atacable" if favorito_signo else "partido_muy_abierto"
    elif indice >= 60:
        categoria = "favorito_atacable" if favorito_signo else "partido_abierto"
    elif indice >= 45:
        categoria = "sorpresa_vigilada"
    else:
        categoria = "riesgo_controlado"

    cobertura = "FIJO"
    if indice >= 76 and tercera_prob >= 18 and (margen <= 10 or x_prob >= 30 or favorito_signo is None):
        cobertura = "TRIPLE"
    elif indice >= 55 or margen <= 8 or sorpresa >= 60:
        cobertura = "DOBLE"

    signos_contra = [signo for signo, _ in orden if signo != top]
    if tercero and tercero not in signos_contra:
        signos_contra.append(tercero)

    if not motivos:
        motivos.append("sin senales fuertes de ruptura del favorito")

    return {
        "indice": indice,
        "categoria": categoria,
        "favorito": favorito_signo,
        "favorito_nombre": nombre_por_signo(partido, favorito_signo),
        "favorito_atacable": bool(favorito_signo and indice >= 60),
        "signo_sorpresa_principal": segundo,
        "signos_contra_favorito": signos_contra[:2],
        "cobertura_sugerida": cobertura,
        "motivos": motivos[:6],
    }


MOTIVOS_CONTEXTUALES_CLAVE = (
    "descenso", "necesita", "necesitado", "objetivo cerrado", "sin objetivos", "motivacional",
    "enfrentamientos directos", "segunda mitad de la tabla",
)


def evaluar_riesgo_millonario(indice_sorpresa):
    """Distingue un partido "candidato a quiniela millonaria" de uno que
    simplemente esta reñido por ruido estadistico. La cobertura conservadora
    (DOBLE/TRIPLE) ya evita el riesgo de un toss-up; lo que pide una quiniela
    "a por el bote" es lo contrario: jugar el signo contrario al favorito
    como FIJO, pero solo cuando indice_sorpresa_quinielistica cita al menos
    un motivo basado en evidencia real (descenso, necesidad competitiva,
    patrones aprendidos de sorpresas historicas) -no basta con que el margen
    entre signos sea corto o que el empate pese mucho, porque eso no es
    evidencia de que el favorito vaya a fallar, es solo incertidumbre pura."""
    motivos = indice_sorpresa.get("motivos") or []
    motivos_contextuales = [
        m for m in motivos if any(clave in m for clave in MOTIVOS_CONTEXTUALES_CLAVE)
    ]
    candidato = bool(indice_sorpresa.get("favorito_atacable")) and bool(motivos_contextuales)
    signo_alternativo = indice_sorpresa.get("signo_sorpresa_principal") if candidato else ""

    return {
        "candidato": candidato,
        "signo_favorito": indice_sorpresa.get("favorito"),
        "signo_alternativo": signo_alternativo,
        "indice_sorpresa": indice_sorpresa.get("indice"),
        "motivos_contextuales": motivos_contextuales,
        "justificacion": (
            f"Evidencia contextual real, no solo estadistica: {'; '.join(motivos_contextuales)}."
            if candidato else
            "Sin evidencia contextual suficiente -ir contra el favorito aqui seria azar puro, no una apuesta informada."
        ),
    }


def construir_boleto_millonario(evaluados):
    """A partir de los partidos ya evaluados por predecir() (cada uno con su
    "riesgo_millonario" ya calculado), construye el boleto alternativo "a por
    el bote": mantiene el signo_final normal en todos los partidos salvo en
    los marcados como candidatos, donde juega el signo contrario al favorito
    como FIJO. Pensado para jugarse EN VEZ DEL boleto conservador en los
    partidos que cambian, no además -jugar ambos signos en el mismo partido
    no aporta nada a la busqueda de un boleto raro/unico."""
    partidos = []
    cambios = []
    for partido in evaluados:
        riesgo = partido.get("riesgo_millonario") or {}
        num = partido.get("num") or partido.get("numero")
        if riesgo.get("candidato") and riesgo.get("signo_alternativo"):
            signo = riesgo["signo_alternativo"]
            cambios.append({
                "num": num,
                "local": partido.get("local"),
                "visitante": partido.get("visitante"),
                "signo_conservador": partido.get("signo_final"),
                "signo_millonario": signo,
                "justificacion": riesgo.get("justificacion"),
            })
        else:
            signo = partido.get("signo_final")
        partidos.append({
            "num": num,
            "local": partido.get("local"),
            "visitante": partido.get("visitante"),
            "signo": signo,
            "es_cambio_millonario": bool(riesgo.get("candidato") and riesgo.get("signo_alternativo")),
        })

    return {
        "partidos": partidos,
        "cambios_respecto_a_conservadora": cambios,
        "total_cambios": len(cambios),
        "resumen": (
            f"{len(cambios)} partido(s) con evidencia contextual real para ir a por la sorpresa."
            if cambios else
            "Ningun partido con evidencia contextual suficiente esta jornada -la conservadora y la millonaria coinciden."
        ),
    }


def indice_sorpresa_partido(partido):
    datos = partido.get("_indice_sorpresa_quinielistica") or partido.get("indice_sorpresa_detalle")
    if isinstance(datos, dict):
        return float(datos.get("indice") or 0)
    return float(partido.get("indice_sorpresa_quinielistica") or 0)


# ---------------------------------------------------------------------------
# Fijos calibrados (17/10/2026): la tabla real por bandas del favorito
# (rps_calibracion.calibracion_favorito de metricas_probabilisticas.json)
# midio que el motor es INFRAconfiado en favoritos (su banda 40-50 acierta el
# 56%, la 50-60 el 64,6%), y los fallos recurrentes del boleto se concentran
# justo en fijos de esa franja. Las probabilidades PUBLICADAS no se tocan (el
# RPS y la recomendacion conservadora las miden tal cual): la correccion solo
# alimenta la DECISION de cobertura (prioridad_cobertura/doble/triple y los
# campos prioridad_cobertura_* que consume computeAssignments en la web) via
# la clave interna _probs_cobertura.
# El flag se enciende SOLO si pasa el backtest prerregistrado de colocacion
# (backtest_fijos_calibrados.py, umbral escrito antes de mirar resultados en
# DECISION_LOG.md 2026-10-17) -mismo patron que los vetos v2 de La Valiente.
# RESULTADO 17/10/2026: 9 jornadas evaluables (J5-J13 26/27), 88 signos
# cubiertos acertados vs 87 de la colocacion cruda (+1 neto, ninguna jornada
# empeora, desvio de reconstruccion <=0,01) -> cumple el umbral y se activa.
USAR_CALIBRACION_EN_COBERTURA = True
CALIBRACION_COBERTURA_N_MINIMO = 30  # mismo freno de muestra que ajustar_por_calibracion


def puntos_calibracion_favorito(bandas):
    """(centro_de_banda, correccion) de las bandas con muestra suficiente
    (n>=CALIBRACION_COBERTURA_N_MINIMO), ordenados por centro. La correccion
    es acierto_real_pct - prob_media: cuanto se queda corto (o se pasa) el
    motor cuando dice ese numero."""
    puntos = []
    for datos in (bandas or {}).values():
        try:
            n = int((datos or {}).get("n") or 0)
            centro = float(datos["prob_media"])
            real = float(datos["acierto_real_pct"])
        except (TypeError, ValueError, KeyError):
            continue
        if n >= CALIBRACION_COBERTURA_N_MINIMO:
            puntos.append((centro, real - centro))
    return sorted(puntos)


def prob_calibrada_favorito(p_cruda, puntos):
    """Mapea la probabilidad cruda del favorito a su tasa real de acierto
    interpolando ENTRE centros de banda (nada de escalones: un 49,9% y un
    50,1% no pueden recibir correcciones que salten 8 puntos). Fuera de los
    centros medidos la correccion decae linealmente a 0 en una banda (10 pts)
    y mas alla queda la identidad; sin bandas validas, identidad."""
    try:
        p = float(p_cruda)
    except (TypeError, ValueError):
        return p_cruda
    if not puntos:
        return p
    anclas = [(puntos[0][0] - 10.0, 0.0)] + list(puntos) + [(puntos[-1][0] + 10.0, 0.0)]
    if p <= anclas[0][0] or p >= anclas[-1][0]:
        return p
    for (x0, c0), (x1, c1) in zip(anclas, anclas[1:]):
        if x0 <= p <= x1:
            correccion = c0 if x1 <= x0 else c0 + (p - x0) * (c1 - c0) / (x1 - x0)
            return round(min(max(p + correccion, 1.0), 99.0), 2)
    return p


def probs_calibradas_cobertura(probs, puntos):
    """Copia de las probabilidades con el favorito llevado a su tasa real de
    banda y los otros dos signos reescalados proporcionalmente (el orden
    2o/3o no cambia, asi el doble cubre los mismos signos). SOLO alimenta la
    decision de cobertura: jamas sustituye a las publicadas."""
    top = signo_top(probs)
    try:
        p_top = float(probs.get(top, 0.0))
    except (TypeError, ValueError):
        return dict(probs)
    p_cal = prob_calibrada_favorito(p_top, puntos)
    if abs(p_cal - p_top) < 1e-9 or p_top >= 100.0:
        return dict(probs)
    factor = (100.0 - p_cal) / (100.0 - p_top)
    return {
        s: round(p_cal if s == top else float(probs.get(s, 0.0) or 0.0) * factor, 2)
        for s in ("1", "X", "2")
    }


def probs_para_cobertura(partido):
    """Probabilidades que alimentan la DECISION de cobertura: las calibradas
    si estan calculadas (_probs_cobertura), si no las publicadas."""
    return partido.get("_probs_cobertura") or partido.get("probabilidades", {})


def aplicar_calibracion_cobertura(evaluados, metricas=None):
    """Marca _probs_cobertura en cada partido evaluado cuando el flag esta
    activo y la tabla tiene muestra. Devuelve el bloque de trazabilidad que
    se publica junto a criterio_cobertura."""
    if not USAR_CALIBRACION_EN_COBERTURA:
        return {
            "activa": False,
            "motivo": "flag desactivado: el backtest prerregistrado de colocacion no lo ha aprobado (DECISION_LOG 2026-10-17)",
        }
    datos = metricas if metricas is not None else cargar_json(METRICAS_PROBABILISTICAS, {})
    bandas = ((datos.get("rps_calibracion") or {}).get("calibracion_favorito") or {})
    puntos = puntos_calibracion_favorito(bandas)
    if not puntos:
        return {"activa": False, "motivo": f"sin bandas con n>={CALIBRACION_COBERTURA_N_MINIMO}"}
    for partido in evaluados:
        partido["_probs_cobertura"] = probs_calibradas_cobertura(partido.get("probabilidades", {}), puntos)
    return {
        "activa": True,
        "bandas_usadas": len(puntos),
        "lectura": "Colocacion de dobles/triples decidida con el favorito corregido a su tasa real de banda; probabilidades publicadas intactas.",
    }


# Colocacion de dobles/triples: cuanto pesa que el mercado Losilla no este
# de acuerdo con el favorito del motor. Los 4 fallos de la autopsia J4 26/27
# (y los 3 casos de aviso predictivo del Elige8) compartian esa firma: el
# motor era mas extremo que el mercado en la misma direccion. La
# incertidumbre propia del motor no capta ese desacuerdo -esta es la señal
# externa que faltaba en prioridad_cobertura. Valor elegido por backtest
# sobre J1-J4 (ver DECISION_LOG.md 2026-09-06).
PESO_PRIORIDAD_DESACUERDO_MERCADO = 80.0


def prioridad_cobertura(partido):
    probs = probs_para_cobertura(partido)
    valores = sorted(probs.values(), reverse=True)
    margen = valores[0] - valores[1] if len(valores) > 1 else 0
    local_comp = partido.get("contexto_competitivo_local")
    visitante_comp = partido.get("contexto_competitivo_visitante")
    local_necesita = necesidad_viva_motor(local_comp)
    visitante_necesita = necesidad_viva_motor(visitante_comp)
    local_cerrado = objetivo_cerrado_motor(local_comp)
    visitante_cerrado = objetivo_cerrado_motor(visitante_comp)
    local_descenso = descenso_vivo_motor(local_comp)
    visitante_descenso = descenso_vivo_motor(visitante_comp)
    top = signo_top(probs)
    score = float(partido.get("incertidumbre", 0))
    indice = indice_sorpresa_partido(partido)
    score += indice * 1.25
    detalle_indice = partido.get("_indice_sorpresa_quinielistica") or {}
    if detalle_indice.get("favorito_atacable"):
        score += 35

    mercado = partido.get("mercado_losilla") or {}
    if sum(float(mercado.get(s) or 0) for s in ("1", "X", "2")) > 0:
        top_mercado = signo_top(mercado)
        if top_mercado and top_mercado != top:
            # brecha: cuanta mas probabilidad da el mercado a SU favorito que
            # al del motor, mas grave es el desacuerdo (0-100 pts de escala)
            brecha = max(float(mercado.get(top_mercado) or 0) - float(mercado.get(top) or 0), 0.0)
            score += PESO_PRIORIDAD_DESACUERDO_MERCADO + brecha * 0.8

    if partido.get("riesgo_necesidad_real"):
        score += 25
    if local_descenso or visitante_descenso:
        score += 70
    if local_descenso and visitante_descenso:
        score += 40
    if (visitante_descenso and top == "1") or (local_descenso and top == "2"):
        score += 85
    if (local_necesita and visitante_cerrado) or (visitante_necesita and local_cerrado):
        score += 75
    if local_necesita and visitante_necesita:
        score += 45
    if margen < 8:
        score += 28
    elif margen < 16:
        score += 18
    return score


def tercera_probabilidad(partido):
    valores = sorted((partido.get("probabilidades") or {}).values(), reverse=True)
    return valores[2] if len(valores) > 2 else 0


def prioridad_triple(partido):
    probs = probs_para_cobertura(partido)
    valores = sorted(probs.values(), reverse=True)
    tercera = valores[2] if len(valores) > 2 else 0
    local_comp = partido.get("contexto_competitivo_local")
    visitante_comp = partido.get("contexto_competitivo_visitante")
    local_necesita = necesidad_viva_motor(local_comp)
    visitante_necesita = necesidad_viva_motor(visitante_comp)
    local_cerrado = objetivo_cerrado_motor(local_comp)
    visitante_cerrado = objetivo_cerrado_motor(visitante_comp)
    local_descenso = descenso_vivo_motor(local_comp)
    visitante_descenso = descenso_vivo_motor(visitante_comp)
    top = signo_top(probs)
    score = prioridad_cobertura(partido)
    if partido.get("forzar_cobertura_motivacion") == "TRIPLE":
        score += 180
    elif partido.get("forzar_cobertura_motivacion") == "DOBLE":
        score += 85
    detalle_indice = partido.get("_indice_sorpresa_quinielistica") or {}
    indice = indice_sorpresa_partido(partido)

    if tercera >= 18:
        score += 85
    elif tercera >= 14:
        score += 40
    elif tercera < 8:
        score -= 70
    else:
        score -= 35

    duelo_necesidades = local_necesita and visitante_necesita
    necesitado_vs_cerrado = (local_necesita and visitante_cerrado) or (visitante_necesita and local_cerrado)
    ambos_cerrados = local_cerrado and visitante_cerrado
    margen = valores[0] - valores[1] if len(valores) > 1 else 0

    if top == "X" and tercera >= 18:
        score += 25
    if detalle_indice.get("cobertura_sugerida") == "TRIPLE":
        score += 95 + indice * 0.55
    elif detalle_indice.get("cobertura_sugerida") == "DOBLE":
        score -= 20
    if duelo_necesidades:
        score += 95
    if (local_descenso or visitante_descenso) and duelo_necesidades:
        score += 60
    if necesitado_vs_cerrado:
        score -= 55
        if tercera >= 22 and margen <= 10:
            score += 25
    if ambos_cerrados:
        score -= 35
    return score


def prioridad_doble(partido):
    probs = probs_para_cobertura(partido)
    valores = sorted(probs.values(), reverse=True)
    margen = valores[0] - valores[1] if len(valores) > 1 else 0
    tercera = valores[2] if len(valores) > 2 else 0
    top = signo_top(probs)
    score = prioridad_cobertura(partido)
    if partido.get("forzar_cobertura_motivacion") in {"DOBLE", "TRIPLE"}:
        score += 120
    detalle_indice = partido.get("_indice_sorpresa_quinielistica") or {}
    indice = indice_sorpresa_partido(partido)

    local_comp = partido.get("contexto_competitivo_local")
    visitante_comp = partido.get("contexto_competitivo_visitante")
    local_necesita = necesidad_viva_motor(local_comp)
    visitante_necesita = necesidad_viva_motor(visitante_comp)
    local_cerrado = objetivo_cerrado_motor(local_comp)
    visitante_cerrado = objetivo_cerrado_motor(visitante_comp)
    duelo_necesidades = local_necesita and visitante_necesita
    necesitado_vs_cerrado = (local_necesita and visitante_cerrado) or (visitante_necesita and local_cerrado)

    if tercera < 10:
        score += 45
    elif tercera >= 22:
        score -= 50
    if detalle_indice.get("cobertura_sugerida") == "DOBLE":
        score += 80 + indice * 0.45
    elif detalle_indice.get("cobertura_sugerida") == "TRIPLE":
        score -= 30
    if margen < 12:
        score += 30
    if necesitado_vs_cerrado:
        score += 55
    if duelo_necesidades and margen < 14:
        score += 25
    if top == "X":
        score += 8
    if cobertura_de_autor(probs, partido.get("local"), partido.get("visitante")):
        score += COBERTURA_AUTOR_BONUS_DOBLE
    return score


def margen_probabilidades(probs):
    valores = sorted([float(v) for v in (probs or {}).values()], reverse=True)
    if len(valores) < 2:
        return 0.0
    return round(valores[0] - valores[1], 2)


def probabilidad_top(probs):
    valores = [float(v) for v in (probs or {}).values()]
    return round(max(valores), 2) if valores else 0.0


def tercera_probabilidad_valor(probs):
    valores = sorted([float(v) for v in (probs or {}).values()], reverse=True)
    return round(valores[2], 2) if len(valores) > 2 else 0.0


def perfil_riesgo_boleto(evaluados):
    riesgos = []
    for partido in evaluados:
        probs = partido.get("probabilidades", {})
        margen = margen_probabilidades(probs)
        top = probabilidad_top(probs)
        tercera = tercera_probabilidad_valor(probs)
        inc = float(partido.get("incertidumbre") or 0)
        sorpresa = float(partido.get("probabilidad_sorpresa") or 0)
        x_prob = float(probs.get("X") or 0)
        indice = partido.get("_indice_sorpresa_quinielistica") or indice_sorpresa_quinielistica(partido)
        indice_valor = float(indice.get("indice") or 0)
        if (
            inc >= 115
            or sorpresa >= 55
            or margen < 8
            or top < 45
            or x_prob >= 33
            or indice_valor >= 45
            or indice.get("cobertura_sugerida") != "FIJO"
        ):
            riesgos.append({
                "num": partido.get("num"),
                "partido": f"{partido.get('local', '')} - {partido.get('visitante', '')}",
                "incertidumbre": round(inc, 2),
                "probabilidad_sorpresa": round(sorpresa, 2),
                "probabilidad_top": top,
                "margen": margen,
                "tercera_probabilidad": tercera,
                "prioridad_cobertura": round(prioridad_cobertura(partido), 2),
                "indice_sorpresa_quinielistica": indice_valor,
                "categoria_sorpresa": indice.get("categoria"),
                "favorito": indice.get("favorito"),
                "favorito_nombre": indice.get("favorito_nombre"),
                "favorito_atacable": bool(indice.get("favorito_atacable")),
                "signos_contra_favorito": indice.get("signos_contra_favorito", []),
                "cobertura_sorpresa_sugerida": indice.get("cobertura_sugerida"),
                "motivo_sorpresa": "; ".join(indice.get("motivos", [])[:3]),
            })
    return sorted(
        riesgos,
        key=lambda p: (
            p["indice_sorpresa_quinielistica"],
            p["prioridad_cobertura"],
            p["incertidumbre"],
        ),
        reverse=True,
    )


def riesgos_no_cubiertos_por_presupuesto(partidos):
    riesgos = []
    for partido in partidos:
        tipo = str(partido.get("tipo") or "").upper()
        if tipo != "FIJO":
            continue
        indice = float(partido.get("indice_sorpresa_quinielistica") or 0)
        sugerida = str(partido.get("cobertura_sorpresa_sugerida") or "FIJO").upper()
        calidad = str(partido.get("calidad_datos") or "").lower()
        tercera = float(partido.get("tercera_probabilidad") or 0)
        if sugerida == "FIJO" and indice < 60 and not (calidad == "baja" and tercera >= 18):
            continue
        riesgos.append({
            "num": partido.get("num"),
            "partido": f"{partido.get('local', '')} - {partido.get('visitante', '')}",
            "tipo_final": tipo,
            "signo_final": partido.get("signo_final"),
            "cobertura_sorpresa_sugerida": sugerida,
            "indice_sorpresa_quinielistica": indice,
            "tercera_probabilidad": tercera,
            "probabilidad_sorpresa": partido.get("probabilidad_sorpresa"),
            "calidad_datos": partido.get("calidad_datos"),
            "motivo": "Riesgo detectado, pero no cubierto por el limite de dobles/triples del boleto.",
        })
    return sorted(
        riesgos,
        key=lambda item: (
            item["indice_sorpresa_quinielistica"],
            float(item.get("probabilidad_sorpresa") or 0),
            item["tercera_probabilidad"],
        ),
        reverse=True,
    )


def cobertura_automatica(evaluados, aprendizaje=None):
    riesgos = perfil_riesgo_boleto(evaluados)
    muy_abiertos = [
        p for p in evaluados
        if (
            tercera_probabilidad_valor(p.get("probabilidades", {})) >= 20
            and (float(p.get("incertidumbre") or 0) >= 118 or margen_probabilidades(p.get("probabilidades", {})) < 6)
        )
        or (p.get("_indice_sorpresa_quinielistica") or {}).get("cobertura_sugerida") == "TRIPLE"
    ]
    ataques_favorito = [
        p for p in evaluados
        if (p.get("_indice_sorpresa_quinielistica") or {}).get("favorito_atacable")
    ]
    if not riesgos:
        return 0, 0, "Sin riesgos claros: se conserva boleto sencillo."

    triples = 0
    if muy_abiertos and len(riesgos) >= 4:
        triples = 1
    if len(muy_abiertos) >= 5 and len(riesgos) >= 8:
        triples = 2

    base_dobles = max(len(riesgos), len(ataques_favorito))
    if base_dobles >= 9:
        dobles = 5
    elif base_dobles >= 6:
        dobles = 4
    elif base_dobles >= 3:
        dobles = 3
    else:
        dobles = min(2, base_dobles)

    detalle_aprendizaje = ""
    if aprendizaje_propio_activo(aprendizaje or {}):
        ajuste = ajuste_motor_aprendizaje(aprendizaje or {})
        min_dobles = int(ajuste.get("min_dobles_auto") or 0)
        min_triples = int(ajuste.get("min_triples_auto") or 0)
        if min_dobles and len(riesgos) >= min_dobles:
            dobles = max(dobles, min_dobles)
        if min_triples and muy_abiertos:
            triples = max(triples, min_triples)
        if min_dobles or min_triples:
            detalle_aprendizaje = (
                f" Aprendizaje propio aplicado: minimo {min_dobles} dobles y "
                f"{min_triples} triples por errores historicos."
            )

    # Mantiene una propuesta jugable por defecto y evita que la IA publique 14 fijos
    # cuando su propio perfil de riesgo detecta una jornada abierta.
    dobles = min(dobles, 5)
    triples = min(triples, 2)
    if triples and dobles + triples > 6:
        dobles = 6 - triples

    detalle = (
        f"Cobertura automatica: {len(riesgos)} partidos de riesgo detectados; "
        f"{len(ataques_favorito)} favoritos atacables por indice de sorpresa; "
        f"se recomiendan {dobles} dobles y {triples} triples.{detalle_aprendizaje}"
    )
    return dobles, triples, detalle


def multiplicador_signos(signos):
    total = 1
    for signo in signos or []:
        limpios = "".join(s for s in ("1", "X", "2") if s in str(signo or "").upper())
        total *= max(len(limpios), 1)
    return total


def apuestas_elige8_partidos(partidos):
    signos = [
        partido.get("signo_final") or partido.get("signo_base") or "1"
        for partido in (partidos or [])
        if partido.get("elige8")
    ]
    return multiplicador_signos(signos) if signos else 0


def coste(dobles, triples, elige8, partidos=None):
    apuestas = 2 ** dobles * 3 ** triples
    importe_quiniela = max(apuestas * PRECIO_APUESTA, IMPORTE_MINIMO)
    apuestas_elige8 = apuestas_elige8_partidos(partidos) if elige8 else 0
    if elige8 and not apuestas_elige8:
        apuestas_elige8 = apuestas
    importe_elige8 = apuestas_elige8 * PRECIO_ELIGE8 if elige8 else 0.0
    return {
        "apuestas": apuestas,
        "apuestas_elige8": apuestas_elige8,
        "importe_quiniela": round(importe_quiniela, 2),
        "importe_elige8": round(importe_elige8, 2),
        "importe_total": round(importe_quiniela + importe_elige8, 2),
    }


def resumen_cobertura_capas(partidos, jornada=None, jornada_fuente_mercado=None):
    """Cuenta en cuantos partidos han entrado de verdad las dos capas que
    mas pesan: el mercado Losilla (PESO_MERCADO_MANDA) y Dixon-Coles
    (PESO_DIXON_COLES). Auditoria 26/11/2026: cualquiera de las dos podia
    faltar en TODA la jornada (fuente de otra jornada, fallo de
    entrenamiento) y la prediccion se publicaba igual, sin un solo
    indicador. Devuelve tambien las alertas listas para alertas_boleto."""
    partidos = list(partidos or [])
    total = len(partidos)
    sin_mercado = []
    solo_por_numero = []
    dc_activos = 0
    errores_dc = []
    for p in partidos:
        mercado = p.get("mercado_losilla") or {}
        try:
            suma = sum(float(mercado.get(s) or 0) for s in ("1", "X", "2"))
        except (TypeError, ValueError):
            suma = 0.0
        if suma <= 0:
            sin_mercado.append(p.get("num"))
        elif ((p.get("trazabilidad_datos") or {}).get("mercado_losilla_emparejamiento") or {}).get("emparejamiento") == "solo_por_numero":
            solo_por_numero.append(p.get("num"))
        dc = ((p.get("trazabilidad_datos") or {}).get("dixon_coles") or {})
        if dc.get("activo"):
            dc_activos += 1
        elif str(dc.get("motivo") or "").startswith("error_entrenamiento"):
            errores_dc.append(str(dc.get("motivo")))
    alertas = []
    if total and sin_mercado:
        alertas.append({
            "nivel": "alta",
            "titulo": "Falta la capa de mercado",
            "detalle": (
                f"{len(sin_mercado)} de {total} partidos sin mercado Losilla (partidos {sin_mercado}); "
                f"fuente de la jornada {jornada_fuente_mercado}, prediccion de la jornada {jornada}. "
                "En esos partidos la probabilidad publicada es 100% del motor, no 'el mercado manda'."
            ),
        })
    if solo_por_numero:
        alertas.append({
            "nivel": "media",
            "titulo": "Mercado emparejado solo por numero",
            "detalle": (
                f"Partidos {solo_por_numero}: los nombres de la fuente Losilla no casan con los de la jornada "
                "y el mercado se ha tomado por numero de partido. Comprobar que son el mismo partido."
            ),
        })
    if errores_dc:
        alertas.append({
            "nivel": "alta",
            "titulo": "Dixon-Coles no ha entrenado",
            "detalle": f"La capa Dixon-Coles (peso {PESO_DIXON_COLES}) falta en {len(errores_dc)} partidos: {errores_dc[0]}",
        })
    return {
        "mercado": {
            "partidos": total,
            "partidos_con_mercado": total - len(sin_mercado),
            "partidos_sin_mercado": sin_mercado,
            "emparejados_solo_por_numero": solo_por_numero,
            "jornada_fuente": jornada_fuente_mercado,
            "jornada_prediccion": jornada,
            "completa": bool(total) and not sin_mercado,
            "peso_mercado": PESO_MERCADO_MANDA,
        },
        "dixon_coles": {
            "partidos": total,
            "partidos_activos": dc_activos,
            "error_entrenamiento": errores_dc[0] if errores_dc else None,
            "peso": PESO_DIXON_COLES,
        },
        "alertas": alertas,
    }


def marcar_sorpresa_potencial(indice_sorpresa, forzar_cobertura=""):
    """Sube el indice de sorpresa a 60 como minimo por la alerta
    motivacional (mercado Losilla por encima del 80%). Usa el vocabulario de
    indice_sorpresa_quinielistica: "favorito_atacable" solo si HAY favorito
    (signo top 1 o 2); si el signo top es la X, "partido_abierto"."""
    indice_sorpresa["indice"] = max(float(indice_sorpresa.get("indice") or 0), 60.0)
    hay_favorito = indice_sorpresa.get("favorito") in {"1", "2"}
    indice_sorpresa["categoria"] = "favorito_atacable" if hay_favorito else "partido_abierto"
    indice_sorpresa["favorito_atacable"] = hay_favorito
    indice_sorpresa["cobertura_sugerida"] = forzar_cobertura or "DOBLE"
    indice_sorpresa.setdefault("motivos", []).append("alerta motivacional con mercado Losilla superior al 80%")
    return indice_sorpresa


def reparto_del_motor(partidos):
    """Reparto de dobles y triples TAL Y COMO LO DECIDE EL MOTOR, en un bloque
    aparte que ningun paso posterior reescribe. Auditoria 26/11/2026: tras
    el motor, alinear_boleto_con_analisis.py y la web rehacen el reparto
    con otros criterios y no quedaba forma de saber cual era el del motor.
    Contrato por partido en `partidos[]`:
      - tipo: FIJO | DOBLE | TRIPLE
      - signo_final: signos jugados ("1", "X", "2", "1X", "X2", "12", "1X2")
      - cobertura_autor.activo: el motor pide cubrir la X de ese partido;
        cobertura_autor.cubierta: True SOLO si tipo es DOBLE y signo_final
        contiene la X; False si se pidio y quedo como FIJO por presupuesto
      - x_de_autor.activo: FIJO jugado a la X (signo_final == "X")
    Quien cambie tipo o signo_final despues debe recalcular
    cobertura_autor.cubierta y x_de_autor.activo con esas mismas reglas."""
    filas = []
    for p in partidos or []:
        autor = p.get("cobertura_autor") or {}
        filas.append({
            "num": p.get("num"),
            "tipo": p.get("tipo"),
            "signo_final": p.get("signo_final"),
            "signo_base": p.get("signo_base"),
            "cobertura_autor_pedida": bool(autor.get("activo")),
            "cobertura_autor_cubierta": bool(autor.get("cubierta")),
            "x_de_autor": bool((p.get("x_de_autor") or {}).get("activo")),
        })
    return {
        "origen": "motor_prediccion_quiniela.predecir",
        "nota": "Reparto original del motor; los pasos posteriores no deben reescribir este bloque.",
        "triples": [f["num"] for f in filas if f["tipo"] == "TRIPLE"],
        "dobles": {str(f["num"]): f["signo_final"] for f in filas if f["tipo"] == "DOBLE"},
        "x_de_autor": [f["num"] for f in filas if f["x_de_autor"]],
        "cobertura_autor_cubierta": [f["num"] for f in filas if f["cobertura_autor_cubierta"]],
        "cobertura_autor_sin_cubrir": [f["num"] for f in filas if f["cobertura_autor_pedida"] and not f["cobertura_autor_cubierta"]],
        "partidos": filas,
    }


def guardar_salida_prediccion(salida, validar=False):
    jornada = salida.get("jornada")
    destino = (JUGADAS if validar else PREDICCIONES) / f"jornada_{jornada}.json"
    guardar_json(destino, salida)
    if validar:
        guardar_json(JUGADAS / "ultima_validada.json", salida)
    else:
        guardar_json(PREDICCIONES / "ultima_prediccion.json", salida)
    return destino


def temporada_de_jornada(data, jornada=None, defecto=""):
    """Temporada 'YYYY/YYYY' de un fichero de jornada por su FECHA real
    (cronologia_jornadas). Auditoria 26/11/2026: la prediccion bloqueada
    llevaba '2025/2026' cableado en plena 26/27."""
    try:
        from cronologia_jornadas import fecha_real_jornada, temporada_de_fecha
        numero = jornada if jornada is not None else (data or {}).get("jornada")
        try:
            numero = int(numero) if numero is not None else None
        except (TypeError, ValueError):
            numero = None
        etiqueta = temporada_de_fecha(fecha_real_jornada(data or {}), numero)
        if etiqueta:
            return str(etiqueta).replace("_", "/")
    except Exception as exc:
        print(f"AVISO temporada_de_jornada: {type(exc).__name__}: {exc}")
    return defecto


def partido_bloqueado(partido):
    return {
        "num": partido.get("num"),
        "local": partido.get("local"),
        "visitante": partido.get("visitante"),
        "fecha": partido.get("fecha"),
        "hora": partido.get("hora"),
        "resultado": partido.get("resultado", "Pendiente"),
        "signo_oficial": partido.get("signo_oficial", "Pendiente"),
        "signo_nuestro": partido.get("signo_nuestro", "No jugada"),
        "estado_prediccion": "bloqueada_por_compuerta_maestra",
        "signo_base": "",
        "signo_final": "",
        "pronostico_ia": "SIN PREDICCION",
        "elige8": False,
        "lectura": "Partido cargado oficialmente. Prediccion retenida por la compuerta maestra.",
    }


def prediccion_bloqueada_por_compuerta(jornada, data, compuerta, validar=False):
    partidos = [partido_bloqueado(p) for p in data.get("partidos", []) if int(p.get("num", 0) or 0) <= 14]
    pleno15 = data.get("pleno15")
    pleno_bloqueado = None
    if pleno15:
        pleno_bloqueado = partido_bloqueado(pleno15)
        pleno_bloqueado["lectura"] = "Pleno al 15 cargado oficialmente. Prediccion retenida por la compuerta maestra."
    salida = {
        "version": "1.4",
        "generado_en": datetime.now(timezone.utc).isoformat(),
        "jornada": jornada,
        "fecha": data.get("fecha") or data.get("fecha_texto"),
        "fuente": data.get("fuente"),
        "temporada_base": temporada_de_jornada(data, jornada),
        "temporada": data.get("temporada") or temporada_de_jornada(data, jornada),
        "competicion": data.get("competicion", "quiniela"),
        "estado": compuerta.get("estado", "bloqueada"),
        "prediccion_disponible": False,
        "aprendizaje_pendiente": compuerta.get("estado") == "aprendiendo" or not compuerta.get("aprendizaje_aplicado_anterior"),
        "prediccion_permitida": False,
        "publicar_solo_boleto": True,
        "publicar_prediccion": False,
        "compuerta_maestra": compuerta,
        "partidos": partidos,
        "boleto_millonario": construir_boleto_millonario(partidos),
        "pleno15": pleno_bloqueado,
        "configuracion": {
            "dobles": 0,
            "triples": 0,
            "elige8": False,
            "elige8_modo": "bloqueado",
            "elige8_modos_disponibles": ["economico", "maxima_seguridad"],
            "cobertura_auto": False,
        },
        "coste": {
            "apuestas": 0,
            "apuestas_elige8": 0,
            "importe_quiniela": 0,
            "importe_elige8": 0,
            "importe_total": 0,
        },
        "mensaje": compuerta.get("motivo") or "Prediccion bloqueada por compuerta maestra.",
        "motivo_bloqueo": compuerta.get("motivo") or "Compuerta maestra activa.",
        "resumen": {
            "fijos": 0,
            "dobles": 0,
            "triples": 0,
            "elige8_seleccionados": 0,
            "partidos_cargados": len(partidos),
            "pleno15_cargado": bool(pleno_bloqueado),
            "total_casillas": len(partidos) + (1 if pleno_bloqueado else 0),
            "prediccion": "BLOQUEADA_POR_COMPUERTA_MAESTRA",
        },
    }
    destino = guardar_salida_prediccion(salida, validar=validar)
    print(destino)
    return salida


def explicabilidad_partido(partido, signo, tipo):
    probs = partido.get("probabilidades") or {}
    orden = sorted(("1", "X", "2"), key=lambda s: float(probs.get(s) or 0), reverse=True)
    principal = orden[0] if orden else signo
    alternativa = orden[1] if len(orden) > 1 else ""
    prob_principal = float(probs.get(principal) or 0)
    prob_alternativa = float(probs.get(alternativa) or 0) if alternativa else 0.0
    margen = margen_probabilidades(probs)
    riesgo = partido.get("categoria_sorpresa") or "riesgo_no_clasificado"
    sorpresa = float(partido.get("probabilidad_sorpresa") or 0)
    if tipo == "TRIPLE":
        motivo = "Triple porque los tres signos siguen vivos o la sorpresa exige cobertura total."
    elif tipo == "DOBLE":
        motivo = "Doble porque el favorito no tiene margen suficiente para quedar como fijo limpio."
    else:
        motivo = "Fijo por mayor probabilidad relativa dentro del presupuesto disponible."
    return {
        "hipotesis_principal": f"{principal} como signo dominante ({prob_principal:.1f}%).",
        "hipotesis_alternativa": f"{alternativa} como alternativa ({prob_alternativa:.1f}%)." if alternativa else "",
        "motivo_fijo_doble_triple": motivo,
        "riesgo_de_sorpresa": {
            "categoria": riesgo,
            "probabilidad": sorpresa,
            "favorito_atacable": bool(partido.get("favorito_atacable")),
        },
        "justificacion_final": (
            f"Decision {tipo} {signo}: margen {margen:.1f} puntos, "
            f"indice sorpresa {partido.get('indice_sorpresa_quinielistica', 0)}."
        ),
    }


def signo_del_motor_por_tipo(partido, tipo):
    """El signo que juega el motor en un partido segun le toque FIJO, DOBLE o TRIPLE.
    Son las MISMAS reglas que aplica predecir() al repartir (doble con los dos signos mas
    probables, cobertura de autor, X de autor y signo base), escritas sin tocar el
    partido. No decide nada nuevo: solo permite preguntar "y si le tocara otro tipo"."""
    probs = partido["probabilidades"]
    if tipo == "TRIPLE":
        return "1X2"
    if tipo == "DOBLE":
        signo = doble_top(probs)
        if cobertura_de_autor(probs, partido.get("local"), partido.get("visitante")) and "X" not in signo:
            signo = "".join(s for s in ("1", "X", "2") if s in {signo_top(probs), "X"})
        return signo
    if x_de_autor(probs, partido.get("local"), partido.get("visitante")):
        return "X"
    return partido["signo_base"]


def boletos_del_motor_por_estructura(evaluados, max_triples=7, max_dobles=10):
    """El boleto del motor para cada numero de triples y dobles (excepcion funcional del
    1/01/2027: el generador de la portada solo podia cargar el boleto precalculado).
    Es el reparto de predecir() con la cobertura "indicada manualmente": los triples van
    a los partidos con mas prioridad_triple, los dobles a los de mas prioridad_doble entre
    los que quedan, y cada signo sale de signo_del_motor_por_tipo. Ni probabilidades ni
    prioridades ni reglas cambian; tampoco se toca ningun partido.
    P14_motor es la probabilidad de 14 de ese boleto con las probabilidades finales del
    propio motor (partidos independientes): una estimacion SUYA, no la de las cuotas.
    Devuelve {"1T+3D": {"signos": "1X2 1 2 ...", "P14_motor": 0.0031}, ...}."""
    if len(evaluados) != 14:
        return {}
    por_triple = sorted(evaluados, key=prioridad_triple, reverse=True)
    por_doble = sorted(evaluados, key=prioridad_doble, reverse=True)
    orden = sorted(evaluados, key=lambda p: p["num"])
    signos_tipo, cubre = {}, {}
    for p in orden:
        probs = p["probabilidades"]
        total = sum(float(probs.get(s) or 0) for s in ("1", "X", "2"))
        if total <= 0:
            return {}
        signos_tipo[p["num"]] = {tipo: signo_del_motor_por_tipo(p, tipo) for tipo in ("FIJO", "DOBLE", "TRIPLE")}
        cubre[p["num"]] = {tipo: sum(float(probs.get(s) or 0) for s in signo) / total
                           for tipo, signo in signos_tipo[p["num"]].items()}
    tabla = {}
    for t in range(min(max_triples, 14) + 1):
        triples_set = {p["num"] for p in por_triple[:t]}
        resto = [p["num"] for p in por_doble if p["num"] not in triples_set]
        for d in range(min(max_dobles, len(resto)) + 1):
            dobles_set = set(resto[:d])
            tipos = ["TRIPLE" if p["num"] in triples_set else "DOBLE" if p["num"] in dobles_set else "FIJO" for p in orden]
            signos = [signos_tipo[p["num"]][tipo] for p, tipo in zip(orden, tipos)]
            # La clave dice lo que hay de verdad: un doble siempre lleva dos signos.
            if sum(1 for s in signos if len(s) == 3) != t or sum(1 for s in signos if len(s) == 2) != d:
                continue
            p14 = 1.0
            for p, tipo in zip(orden, tipos):
                p14 *= cubre[p["num"]][tipo]
            tabla[f"{t}T+{d}D"] = {"signos": " ".join(signos), "P14_motor": round(p14, 6)}
    return tabla


def bloque_boletos_por_estructura(tabla, partidos, cobertura_auto):
    """Lo que se publica de boletos_del_motor_por_estructura. Si la fila de la estructura
    que el motor ha jugado de verdad no es identica a su boleto (no deberia pasar nunca),
    la tabla NO se publica: antes sin tabla que con una que no sea la del motor."""
    original = [str(p.get("signo_final") or "") for p in sorted(partidos, key=lambda p: p["num"])]
    clave = f"{sum(1 for s in original if len(s) == 3)}T+{sum(1 for s in original if len(s) == 2)}D"
    base = {"original": clave, "signos_del_original": " ".join(original),
            "estructura_del_original": "la elige el motor" if cobertura_auto else "indicada a mano"}
    if not tabla:
        return {**base, "estado": "no_disponible", "motivo": "no hay 14 partidos con probabilidades", "tabla": {}}
    fila = tabla.get(clave)
    if fila is not None and fila["signos"] != " ".join(original):
        return {**base, "estado": "no_disponible", "tabla": {},
                "motivo": "la fila de la estructura original no coincide con el boleto del motor"}
    return {**base, "estado": "ok", "coincide_con_el_original": fila is not None,
            "nota": ("El boleto del motor para cada numero de triples y dobles, con sus mismas prioridades de "
                     "cobertura y sus mismas reglas de signo. P14_motor es su propia estimacion (probabilidades "
                     "finales del motor), no la de las cuotas."),
            "tabla": tabla}


def predecir(jornada=None, dobles=None, triples=None, elige8=False, validar=False):
    memoria = cargar_json(MEMORIA, {})
    aprendizaje = cargar_json(APRENDIZAJE_PROPIO, {})
    pesos_dinamicos = normalizar_pesos_dinamicos(cargar_json(PESOS_DINAMICOS, {}))
    contexto = cargar_json(CONTEXTO_EQUIPOS, {})
    datos_profesionales = cargar_json(DATOS_PROFESIONALES, {})
    contexto_competitivo = cargar_json(CONTEXTO_COMPETITIVO, {})
    patrones_competitivos = cargar_json(PATRONES_COMPETITIVOS, {})
    historial_h2h = cargar_json(HISTORIAL_ENFRENTAMIENTOS, {})
    perfiles_autonomos = cargar_json(PERFILES_EQUIPOS, {})
    clasificaciones_mundial = cargar_json(CLASIFICACIONES_MUNDIAL, {})
    fuente_losilla = cargar_json(FUENTE_LOSILLA, {})
    calibracion = cargar_json(CALIBRACION_PROBABILIDADES, {})
    fuente_lesiones_laliga = cargar_json(FUENTE_LESIONES_LALIGA, {})
    fuente_lesiones_respaldo = cargar_json(FUENTE_LESIONES_RESPALDO, {})
    modelo_runtime = preparar_modelo_predictivo_runtime(ROOT)
    jornada = jornada or detectar_jornada_activa()
    jornada_fuente_mercado = ((fuente_losilla or {}).get("probabilidades") or {}).get("jornada")
    fuente_losilla = fuente_losilla_para_jornada(fuente_losilla, jornada)
    data = cargar_json(JORNADAS / f"jornada_{jornada}.json", {})
    partidos_base = [p for p in data.get("partidos", []) if int(p.get("num", 0)) <= 14]
    fuente_losilla = fuente_losilla_con_jornada(fuente_losilla, data.get("partidos", []))
    if not partidos_base:
        raise SystemExit(f"No hay partidos para jornada {jornada}")

    compuerta = estado_compuerta(jornada, DATA)
    if not compuerta.get("prediccion_permitida"):
        return prediccion_bloqueada_por_compuerta(jornada, data, compuerta, validar=validar)

    evaluados = []
    for partido in partidos_base:
        probs, local, visitante, diff = calcular_probabilidades(memoria, partido)
        probs, ajuste_liga_f = ajustar_por_liga_f(probs, partido)
        probs, ajuste_dixon_coles = ajustar_por_dixon_coles(probs, partido)
        probs, ajuste_modelo_entrenado = ajustar_por_modelo_entrenado(probs, partido, modelo_runtime)
        contexto_local = buscar_contexto_equipo(contexto, partido.get("local", ""))
        contexto_visitante = buscar_contexto_equipo(contexto, partido.get("visitante", ""))
        probs, riesgo_contexto, lecturas_contexto = ajustar_por_contexto(probs, contexto_local, contexto_visitante)
        probs, riesgo_perfiles, lecturas_perfiles, perfil_local, perfil_visitante = ajustar_por_perfiles_autonomos(
            probs, perfiles_autonomos, partido.get("local", ""), partido.get("visitante", "")
        )
        local_comp = buscar_contexto_competitivo(contexto_competitivo, partido.get("local", ""))
        visitante_comp = buscar_contexto_competitivo(contexto_competitivo, partido.get("visitante", ""))
        probs, riesgo_motivacion, lecturas_motivacion = ajustar_por_motivacion(probs, local_comp, visitante_comp)
        probs, riesgo_patrones, lecturas_patrones = ajustar_por_patrones_aprendidos(
            probs, patrones_competitivos, local_comp, visitante_comp
        )
        lecturas_motivacion.extend(lecturas_perfiles)
        lecturas_motivacion.extend(lecturas_patrones)
        probs, riesgo_aprendizaje, lecturas_aprendizaje = ajustar_por_aprendizaje_propio(
            probs, local, visitante, aprendizaje
        )
        lecturas_motivacion.extend(lecturas_aprendizaje)
        probs, riesgo_pesos_dinamicos, lecturas_pesos_dinamicos = ajustar_por_pesos_dinamicos(
            probs, pesos_dinamicos, local_comp, visitante_comp, contexto_local, contexto_visitante
        )
        lecturas_motivacion.extend(lecturas_pesos_dinamicos)
        datos_profesionales_partido = buscar_datos_profesionales_partido(datos_profesionales, jornada, partido)
        probs, riesgo_datos_profesionales, lecturas_datos_profesionales, resumen_profesional = ajustar_por_datos_profesionales(
            probs,
            datos_profesionales_partido,
        )
        lecturas_motivacion.extend(lecturas_datos_profesionales)
        # trazabilidad se calcula aqui (antes de ajustar_por_mercado_losilla,
        # no despues) porque su calidad_datos decide el peso que se le da al
        # mercado Losilla frente al prior propio del motor -con un prior de
        # "baja" calidad (fallback puro), el mercado debe pesar mucho mas que
        # con uno de "alta" calidad (estadistica real de ambos equipos).
        trazabilidad = trazabilidad_datos_partido(
            local,
            visitante,
            contexto_local,
            contexto_visitante,
            local_comp,
            visitante_comp,
            datos_profesionales_partido,
        )
        trazabilidad["liga_f"] = ajuste_liga_f
        if ajuste_liga_f.get("activo") and trazabilidad.get("calidad_datos") in ("baja", "media_baja"):
            trazabilidad["calidad_datos"] = "media_baja"
            trazabilidad["origen_probabilidades"] = f"{trazabilidad['origen_probabilidades']}+liga_f_wikipedia"
        trazabilidad["modelo_entrenado"] = ajuste_modelo_entrenado
        if ajuste_modelo_entrenado.get("activo"):
            trazabilidad["origen_probabilidades"] = f"{trazabilidad['origen_probabilidades']}+modelo_entrenado"
        trazabilidad["dixon_coles"] = ajuste_dixon_coles
        if ajuste_dixon_coles.get("activo"):
            trazabilidad["origen_probabilidades"] = f"{trazabilidad['origen_probabilidades']}+dixon_coles"
        traza_mercado = {}
        mercado_losilla_partido = mercado_losilla_signos(fuente_losilla, partido, traza_mercado)
        trazabilidad["mercado_losilla_emparejamiento"] = traza_mercado
        pj_minimo_partido = min(
            float((local or {}).get("pj") or 0),
            float((visitante or {}).get("pj") or 0),
        )
        probs, riesgo_mercado_losilla, lecturas_mercado_losilla = ajustar_por_mercado_losilla(
            probs, mercado_losilla_partido, calidad_datos=trazabilidad["calidad_datos"],
            pj_minimo=pj_minimo_partido,
        )
        lecturas_motivacion.extend(lecturas_mercado_losilla)
        # Laboratorio 26/11/2026: traza en sombra (no cambia probs) de la
        # calibracion de la X y del prior europeo, medidas sobre la P ya
        # mezclada con Losilla. Ver DECISION_LOG 2026-11-26.
        trazabilidad["laboratorio_x"] = traza_laboratorio_x(
            probs, mercado_losilla_partido, partido.get("local", ""), partido.get("visitante", ""))
        # jornadaperfecta.com es respaldo -solo se consulta cuando la
        # fuente principal (FutbolFantasy) no tiene datos de ese equipo
        # concreto (buscar_lesiones_equipo devuelve [] si no lo encuentra).
        lesiones_laliga_local = buscar_lesiones_equipo(fuente_lesiones_laliga, partido.get("local", "")) or \
            buscar_lesiones_equipo(fuente_lesiones_respaldo, partido.get("local", ""))
        lesiones_laliga_visitante = buscar_lesiones_equipo(fuente_lesiones_laliga, partido.get("visitante", "")) or \
            buscar_lesiones_equipo(fuente_lesiones_respaldo, partido.get("visitante", ""))
        probs, riesgo_lesiones_laliga, lecturas_lesiones_laliga = ajustar_por_lesiones_laliga(
            probs, lesiones_laliga_local, lesiones_laliga_visitante
        )
        lecturas_motivacion.extend(lecturas_lesiones_laliga)
        probs, riesgo_revulsivo, lecturas_revulsivo, ajuste_revulsivo = ajustar_por_revulsivo(probs, partido)
        lecturas_motivacion.extend(lecturas_revulsivo)
        ajuste_motivacion_competitiva = calcular_ajuste_motivacion({**partido, "probabilidades": probs}, clasificaciones_mundial, fuente_losilla)
        probs = aplicar_ajuste_motivacion_competitiva(probs, ajuste_motivacion_competitiva)
        riesgo_motivacion_competitiva = 0.0
        if ajuste_motivacion_competitiva.get("activo"):
            riesgo_motivacion_competitiva = min(sum(abs(v) for v in ajuste_motivacion_competitiva.get("ajuste_por_signo", {}).values()), 35.0)
            lecturas_motivacion.extend(ajuste_motivacion_competitiva.get("lecturas", []))
        # Ultima capa: correccion por calibracion medida (ver
        # ajustar_por_calibracion). Va la ULTIMA a proposito: corrige el
        # numero final que se publica, que es el que la calibracion midio.
        probs, ajuste_calibracion = ajustar_por_calibracion(probs, calibracion)
        if ajuste_calibracion.get("activo"):
            lecturas_motivacion.append(ajuste_calibracion.get("lectura"))
        inc = incertidumbre(
            probs,
            local,
            visitante,
            diff,
            riesgo_contexto
            + riesgo_perfiles
            + riesgo_motivacion
            + riesgo_patrones
            + riesgo_aprendizaje
            + riesgo_pesos_dinamicos
            + riesgo_datos_profesionales
            + riesgo_mercado_losilla
            + riesgo_lesiones_laliga
            + riesgo_motivacion_competitiva,
        )
        sorpresa = probabilidad_sorpresa(probs, inc)
        evaluado = {
            **partido,
            "probabilidades": probs,
            "signo_base": signo_top(probs),
            "incertidumbre": inc,
            "probabilidad_sorpresa": sorpresa,
            "riesgo_necesidad_real": riesgo_necesidad_real(local_comp, visitante_comp),
            "contexto_local": contexto_local,
            "contexto_visitante": contexto_visitante,
            "lecturas_contexto": lecturas_contexto,
            "perfil_autonomo_local": resumen_perfil_autonomo(perfil_local),
            "perfil_autonomo_visitante": resumen_perfil_autonomo(perfil_visitante),
            "ajuste_perfiles_autonomos": {
                "activo": bool(lecturas_perfiles),
                "riesgo_extra": riesgo_perfiles,
                "lecturas": lecturas_perfiles,
            },
            "ajuste_patrones": {
                "activo": bool(lecturas_patrones),
                "riesgo_extra": riesgo_patrones,
                "lecturas": lecturas_patrones,
            },
            "ajuste_calibracion": ajuste_calibracion,
            "contexto_competitivo_local": local_comp,
            "contexto_competitivo_visitante": visitante_comp,
            "lecturas_motivacion": lecturas_motivacion,
            "ajuste_modelo_entrenado": ajuste_modelo_entrenado,
            "ajuste_aprendizaje": {
                "activo": bool(lecturas_aprendizaje),
                "riesgo_extra": riesgo_aprendizaje,
                "lecturas": lecturas_aprendizaje,
            },
            "ajuste_pesos_dinamicos": {
                "activo": bool(lecturas_pesos_dinamicos),
                "riesgo_extra": riesgo_pesos_dinamicos,
                "lecturas": lecturas_pesos_dinamicos,
            },
            "datos_profesionales": resumen_profesional,
            "ajuste_datos_profesionales": {
                "activo": bool(lecturas_datos_profesionales),
                "riesgo_extra": riesgo_datos_profesionales,
                "lecturas": lecturas_datos_profesionales,
            },
            "mercado_losilla": mercado_losilla_partido,
            "ajuste_mercado_losilla": {
                "activo": bool(lecturas_mercado_losilla),
                "riesgo_extra": riesgo_mercado_losilla,
                "lecturas": lecturas_mercado_losilla,
            },
            "lesiones_laliga_local": lesiones_laliga_local,
            "lesiones_laliga_visitante": lesiones_laliga_visitante,
            "ajuste_revulsivo": {**ajuste_revulsivo, "riesgo_extra": riesgo_revulsivo, "lecturas": lecturas_revulsivo},
            "ajuste_liga_f": ajuste_liga_f,
            "ajuste_lesiones_laliga": {
                "activo": bool(lecturas_lesiones_laliga),
                "riesgo_extra": riesgo_lesiones_laliga,
                "lecturas": lecturas_lesiones_laliga,
            },
            "ajuste_motivacion": ajuste_motivacion_competitiva,
            "alertas_motivacion": ajuste_motivacion_competitiva.get("alertas", []),
            "sorpresa_potencial": bool(ajuste_motivacion_competitiva.get("sorpresa_potencial")),
            "nivel_sorpresa": ajuste_motivacion_competitiva.get("nivel_sorpresa", ""),
            "forzar_cobertura_motivacion": ajuste_motivacion_competitiva.get("forzar_cobertura", ""),
            "trazabilidad_datos": trazabilidad,
            "_local": local,
            "_visitante": visitante,
            "_diff": diff,
        }
        indice_sorpresa = indice_sorpresa_quinielistica(evaluado, patrones_competitivos, historial_h2h)
        if ajuste_motivacion_competitiva.get("sorpresa_potencial"):
            # Auditoria 26/11/2026: "alta" no existe en el vocabulario de
            # indice_sorpresa_quinielistica, y favorito_atacable se ponia a
            # True aunque no hubiera favorito (signo top X).
            marcar_sorpresa_potencial(indice_sorpresa, ajuste_motivacion_competitiva.get("forzar_cobertura"))
        evaluado["_indice_sorpresa_quinielistica"] = indice_sorpresa
        evaluado["indice_sorpresa_quinielistica"] = indice_sorpresa["indice"]
        evaluado["categoria_sorpresa"] = indice_sorpresa["categoria"]
        evaluado["favorito_atacable"] = indice_sorpresa["favorito_atacable"]
        evaluado["riesgo_millonario"] = evaluar_riesgo_millonario(indice_sorpresa)
        evaluados.append(evaluado)

    # Fijos calibrados: corrige el favorito a su tasa real de banda SOLO para
    # decidir cobertura (prioridad_*). Va antes de cobertura_automatica para
    # que todo el reparto de dobles/triples vea las mismas probabilidades.
    calibracion_cobertura = aplicar_calibracion_cobertura(evaluados)

    cobertura_auto = dobles is None and triples is None
    criterio_cobertura = "Cobertura indicada manualmente."
    if cobertura_auto:
        dobles, triples, criterio_cobertura = cobertura_automatica(evaluados, aprendizaje)
    else:
        dobles = int(dobles or 0)
        triples = int(triples or 0)

    por_triple = sorted(evaluados, key=prioridad_triple, reverse=True)
    triples_set = {p["num"] for p in por_triple[:triples]}
    por_doble = sorted(
        [p for p in evaluados if p["num"] not in triples_set],
        key=prioridad_doble,
        reverse=True,
    )
    dobles_set = {p["num"] for p in por_doble[:dobles]}
    # Solo lectura: el mismo reparto para cada estructura (generador de la portada).
    try:
        tabla_por_estructura = boletos_del_motor_por_estructura(evaluados)
    except Exception as exc:
        print(f"AVISO boletos_del_motor_por_estructura: {type(exc).__name__}: {exc}")
        tabla_por_estructura = {}

    partidos = []
    for partido in sorted(evaluados, key=lambda p: p["num"]):
        if partido["num"] in triples_set:
            signo = "1X2"
            tipo = "TRIPLE"
        elif partido["num"] in dobles_set:
            signo = doble_top(partido["probabilidades"])
            tipo = "DOBLE"
            autor_doble = cobertura_de_autor(
                partido["probabilidades"], partido.get("local"), partido.get("visitante")
            )
            if autor_doble:
                if "X" not in signo:
                    signo = "".join(
                        s for s in ("1", "X", "2")
                        if s in {signo_top(partido["probabilidades"]), "X"}
                    )
                partido["_cobertura_autor"] = {**autor_doble, "cubierta": True}
        else:
            signo = partido["signo_base"]
            tipo = "FIJO"
            autor_fijo = cobertura_de_autor(
                partido["probabilidades"], partido.get("local"), partido.get("visitante")
            )
            if autor_fijo:
                # Pedida y no cubierta por presupuesto: queda trazada para la web
                partido["_cobertura_autor"] = {**autor_fijo, "cubierta": False}
            # X de autor (19/10/2026): en el fijo, la maquina se atreve con la
            # X cuando esta pegada al maximo Y hay empatador -politica
            # backtesteada, trazada abajo para la web y el Laboratorio.
            autor = x_de_autor(
                partido["probabilidades"], partido.get("local"), partido.get("visitante")
            )
            if autor:
                signo = "X"
                partido["_x_de_autor"] = autor

        explicacion = explicabilidad_partido(partido, signo, tipo)
        razonamiento = explicar(
            partido,
            partido["probabilidades"],
            signo,
            partido["_local"],
            partido["_visitante"],
            partido["_diff"],
            tipo,
            partido.get("contexto_local"),
            partido.get("contexto_visitante"),
            partido.get("lecturas_contexto"),
            partido.get("contexto_competitivo_local"),
            partido.get("contexto_competitivo_visitante"),
            partido.get("lecturas_motivacion"),
            partido.get("probabilidad_sorpresa"),
            partido.get("_indice_sorpresa_quinielistica"),
        )
        partidos.append({
            "num": partido["num"],
            "local": partido.get("local"),
            "visitante": partido.get("visitante"),
            "resultado": partido.get("resultado"),
            "signo_oficial": partido.get("signo_oficial"),
            "probabilidades": partido["probabilidades"],
            "confianza_signos": niveles_confianza_signos(partido["probabilidades"]),
            "signo_base": partido["signo_base"],
            "signo_final": signo,
            "tipo": tipo,
            "x_de_autor": partido.get("_x_de_autor") or {"activo": False},
            "cobertura_autor": partido.get("_cobertura_autor") or {"activo": False},
            "incertidumbre": partido["incertidumbre"],
            "probabilidad_sorpresa": partido["probabilidad_sorpresa"],
            # Puntuaciones REALES de colocacion, exportadas para que la web
            # reparta dobles/triples/Elige8 con el criterio completo del motor
            # (sorpresa, contexto, desacuerdo de mercado...) cuando Marc
            # cambia los contadores en el navegador -antes la web usaba solo
            # probabilidad_top y perdia todo eso (peticion de Marc 06/09/2026).
            "prioridad_cobertura_triple": round(prioridad_triple(partido), 2),
            "prioridad_cobertura_doble": round(prioridad_doble(partido), 2),
            "penalizacion_elige8": round(penalizacion_elige8_partido(partido), 2),
            "probabilidad_top": probabilidad_top(partido["probabilidades"]),
            "margen_probabilidad": margen_probabilidades(partido["probabilidades"]),
            "tercera_probabilidad": tercera_probabilidad_valor(partido["probabilidades"]),
            "riesgo_necesidad_real": partido["riesgo_necesidad_real"],
            "indice_sorpresa_quinielistica": partido["indice_sorpresa_quinielistica"],
            "surprise_score": partido["indice_sorpresa_quinielistica"],
            "categoria_sorpresa": partido["categoria_sorpresa"],
            "favorito_atacable": partido["favorito_atacable"],
            "favorito": partido["_indice_sorpresa_quinielistica"].get("favorito"),
            "favorito_nombre": partido["_indice_sorpresa_quinielistica"].get("favorito_nombre"),
            "signo_sorpresa_principal": partido["_indice_sorpresa_quinielistica"].get("signo_sorpresa_principal"),
            "signos_contra_favorito": partido["_indice_sorpresa_quinielistica"].get("signos_contra_favorito", []),
            "cobertura_sorpresa_sugerida": partido["_indice_sorpresa_quinielistica"].get("cobertura_sugerida"),
            "motivos_sorpresa": partido["_indice_sorpresa_quinielistica"].get("motivos", []),
            "riesgo_millonario": partido["riesgo_millonario"],
            "origen_probabilidades": partido["trazabilidad_datos"]["origen_probabilidades"],
            "calidad_datos": partido["trazabilidad_datos"]["calidad_datos"],
            "trazabilidad_datos": partido["trazabilidad_datos"],
            "perfil_autonomo_local": partido["perfil_autonomo_local"],
            "perfil_autonomo_visitante": partido["perfil_autonomo_visitante"],
            "ajuste_perfiles_autonomos": partido["ajuste_perfiles_autonomos"],
            "ajuste_patrones": partido["ajuste_patrones"],
            "ajuste_calibracion": partido.get("ajuste_calibracion", {}),
            "ajuste_modelo_entrenado": partido["ajuste_modelo_entrenado"],
            "ajuste_aprendizaje": partido["ajuste_aprendizaje"],
            "ajuste_pesos_dinamicos": partido["ajuste_pesos_dinamicos"],
            "datos_profesionales": partido["datos_profesionales"],
            "ajuste_datos_profesionales": partido["ajuste_datos_profesionales"],
            "mercado_losilla": partido["mercado_losilla"],
            "ajuste_mercado_losilla": partido["ajuste_mercado_losilla"],
            "lesiones_laliga_local": partido["lesiones_laliga_local"],
            "lesiones_laliga_visitante": partido["lesiones_laliga_visitante"],
            "ajuste_revulsivo": partido["ajuste_revulsivo"],
            "ajuste_liga_f": partido.get("ajuste_liga_f") or {"activo": False},
            "ajuste_lesiones_laliga": partido["ajuste_lesiones_laliga"],
            "ajuste_motivacion": partido["ajuste_motivacion"],
            "alertas_motivacion": partido["alertas_motivacion"],
            "sorpresa_potencial": partido["sorpresa_potencial"],
            "nivel_sorpresa": partido["nivel_sorpresa"],
            "forzar_cobertura_motivacion": partido["forzar_cobertura_motivacion"],
            "elige8": False,
            "razonamiento": razonamiento,
            "explicabilidad_ia": explicacion,
            "hipotesis_principal": explicacion["hipotesis_principal"],
            "hipotesis_alternativa": explicacion["hipotesis_alternativa"],
            "motivo_fijo_doble_triple": explicacion["motivo_fijo_doble_triple"],
            "riesgo_de_sorpresa": explicacion["riesgo_de_sorpresa"],
            "justificacion_final": explicacion["justificacion_final"],
        })

    if elige8:
        elige8_set = {p["num"] for p in sorted(partidos, key=prioridad_elige8, reverse=True)[:8]}
        for partido in partidos:
            partido["elige8"] = partido["num"] in elige8_set

    riesgos_sin_cubrir = riesgos_no_cubiertos_por_presupuesto(partidos)
    ataques_favorito_prioritarios = [
        {
            "num": p["num"],
            "partido": f"{p['local']} - {p['visitante']}",
            "favorito": p["favorito"],
            "favorito_nombre": p["favorito_nombre"],
            "indice_sorpresa_quinielistica": p["indice_sorpresa_quinielistica"],
            "signo_sorpresa_principal": p["signo_sorpresa_principal"],
            "signos_contra_favorito": p["signos_contra_favorito"],
            "cobertura_sorpresa_sugerida": p["cobertura_sorpresa_sugerida"],
            "tipo_final": p["tipo"],
            "signo_final": p["signo_final"],
            "motivo_sorpresa": "; ".join(p["motivos_sorpresa"][:3]),
        }
        for p in sorted(partidos, key=lambda item: item["indice_sorpresa_quinielistica"], reverse=True)
        if p["favorito_atacable"]
    ][:8]
    ranking_incertidumbre_coberturas = [
        {
            "num": p["num"],
            "partido": f"{p['local']} - {p['visitante']}",
            "tipo_final": p["tipo"],
            "incertidumbre": p["incertidumbre"],
            "probabilidad_sorpresa": p["probabilidad_sorpresa"],
            "surprise_score": p["surprise_score"],
            "margen_probabilidad": p["margen_probabilidad"],
        }
        for p in sorted(
            partidos,
            key=lambda item: (
                float(item.get("incertidumbre") or 0),
                float(item.get("surprise_score") or 0),
                -float(item.get("margen_probabilidad") or 0),
            ),
            reverse=True,
        )
    ]
    ranking_elige8_confianza_real = [
        {
            "num": p["num"],
            "partido": f"{p['local']} - {p['visitante']}",
            "signo_final": p["signo_final"],
            "probabilidad_top": p["probabilidad_top"],
            "margen_probabilidad": p["margen_probabilidad"],
            "surprise_score": p["surprise_score"],
            "elige8": p["elige8"],
        }
        for p in sorted(partidos, key=prioridad_elige8, reverse=True)
    ][:8]
    pleno15_base = data.get("pleno15") or {}
    ajuste_pleno15 = calcular_ajuste_motivacion({**pleno15_base, "num": 15, "probabilidades": {"1": 33.3, "X": 33.3, "2": 33.3}}, clasificaciones_mundial, fuente_losilla)
    pleno15_ajustado = ajustar_pleno15_motivacion(pleno15_base, fuente_losilla, ajuste_pleno15)
    resumen_profesional_boleto = {
        "estado_global": datos_profesionales.get("estado_global"),
        "temporada_objetivo": datos_profesionales.get("temporada_objetivo"),
        "generado_en": datos_profesionales.get("generado_en"),
        "resumen_fuente": datos_profesionales.get("resumen", {}),
        "partidos_con_cuotas": sum(
            1 for p in partidos if ((p.get("datos_profesionales") or {}).get("capas") or {}).get("cuotas")
        ),
        "partidos_con_bajas_estructuradas": sum(
            1
            for p in partidos
            if ((p.get("datos_profesionales") or {}).get("capas") or {}).get("bajas_estructuradas")
        ),
        "partidos_con_alineaciones": sum(
            1
            for p in partidos
            if ((p.get("datos_profesionales") or {}).get("capas") or {}).get("alineaciones_probables")
        ),
        "partidos_con_clasificacion_oficial": sum(
            1
            for p in partidos
            if ((p.get("datos_profesionales") or {}).get("capas") or {}).get("clasificacion_oficial")
        ),
    }

    salida = {
        "version": "1.4",
        "generado_en": datetime.now(timezone.utc).isoformat(),
        "jornada": jornada,
        "temporada_base": memoria.get("temporada") or temporada_de_jornada(data, jornada),
        "estado": "publicada" if validar else "lista_para_publicar",
        "prediccion_disponible": True,
        "prediccion_permitida": True,
        "publicar_solo_boleto": False,
        "publicar_prediccion": True,
        "compuerta_maestra": compuerta,
        "configuracion": {
            "dobles": dobles,
            "triples": triples,
            "elige8": elige8,
            "elige8_modo": "economico" if elige8 else "desactivado",
            "elige8_modos_disponibles": ["economico", "maxima_seguridad"],
            "cobertura_auto": cobertura_auto,
        },
        "coste": coste(dobles, triples, elige8, partidos),
        "partidos": partidos,
        "boleto_millonario": construir_boleto_millonario(partidos),
        "criterio_cobertura": criterio_cobertura,
        "calibracion_cobertura": calibracion_cobertura,
        "ataques_favorito_prioritarios": ataques_favorito_prioritarios,
        "ranking_incertidumbre_coberturas": ranking_incertidumbre_coberturas[:8],
        "ranking_elige8_confianza_real": ranking_elige8_confianza_real,
        "riesgos_detectados": perfil_riesgo_boleto(evaluados)[:8],
        "riesgos_no_cubiertos_por_presupuesto": riesgos_sin_cubrir[:8],
        "alertas_boleto": [
            {
                "nivel": "media",
                "titulo": "Riesgos no cubiertos por presupuesto",
                "detalle": (
                    f"{len(riesgos_sin_cubrir)} partidos quedan como FIJO pese a tener senales de sorpresa "
                    "o datos insuficientes para tratarlos como seguros."
                ),
            }
        ] if riesgos_sin_cubrir else [],
        "contexto_equipos": {
            "generado_en": contexto.get("generado_en"),
            "fuentes": contexto.get("fuentes", []),
        },
        "contexto_competitivo": {
            "generado_en": contexto_competitivo.get("generado_en"),
            "reglas": contexto_competitivo.get("reglas", {}),
        },
        "aprendizaje_motor": {
            "activo": aprendizaje_propio_activo(aprendizaje),
            "precision": aprendizaje.get("precision"),
            "partidos_revisados": aprendizaje.get("partidos_revisados"),
            "fallos_por_tipo": aprendizaje.get("fallos_por_tipo", {}),
            "ajuste_motor": ajuste_motor_aprendizaje(aprendizaje),
            "pesos_dinamicos": {
                "generado_en": pesos_dinamicos.get("generado_en"),
                "pesos": pesos_dinamicos.get("pesos", {}),
                "ajustes": pesos_dinamicos.get("ajustes", []),
            },
        },
        "modelo_predictivo": {
            "activo": bool(modelo_runtime.get("activo")),
            "motivo": modelo_runtime.get("motivo"),
            "manifest": modelo_runtime.get("manifest", {}),
        },
        "datos_profesionales": resumen_profesional_boleto,
        "pleno15": pleno15_ajustado,
        "resumen": {
            "fijos": sum(1 for p in partidos if p["tipo"] == "FIJO"),
            "dobles": sum(1 for p in partidos if p["tipo"] == "DOBLE"),
            "triples": sum(1 for p in partidos if p["tipo"] == "TRIPLE"),
            "elige8_seleccionados": sum(1 for p in partidos if p["elige8"]),
            "favoritos_atacables": sum(1 for p in partidos if p["favorito_atacable"]),
            "indice_sorpresa_max": max((p["indice_sorpresa_quinielistica"] for p in partidos), default=0),
            "riesgos_no_cubiertos_por_presupuesto": len(riesgos_sin_cubrir),
            "calidad_datos": {
                "alta": sum(1 for p in partidos if p.get("calidad_datos") == "alta"),
                "media_baja": sum(1 for p in partidos if p.get("calidad_datos") == "media_baja"),
                "baja": sum(1 for p in partidos if p.get("calidad_datos") == "baja"),
            },
            "partidos_sin_memoria_estadistica": sum(
                1
                for p in partidos
                if not all((p.get("trazabilidad_datos") or {}).get("memoria_estadistica", {}).values())
            ),
        },
    }

    cobertura_capas = resumen_cobertura_capas(partidos, jornada, jornada_fuente_mercado)
    salida["cobertura_capas"] = cobertura_capas
    salida["cobertura_mercado"] = cobertura_capas["mercado"]
    if cobertura_capas["alertas"]:
        salida["alertas_boleto"] = list(salida.get("alertas_boleto") or []) + cobertura_capas["alertas"]
        for alerta in cobertura_capas["alertas"]:
            print(f"ALERTA motor [{alerta['nivel']}] {alerta['titulo']}: {alerta['detalle']}")
    salida["reparto_motor"] = reparto_del_motor(partidos)
    salida["boletos_motor_por_estructura"] = bloque_boletos_por_estructura(tabla_por_estructura, partidos, cobertura_auto)

    # Auditoria 26/11/2026: el motor YA NO escribe el snapshot pre-cierre.
    # Aqui la salida es CRUDA (sin alinear_boleto, bloques en sombra, Elige 8
    # ni calibracion): si el primer partido empezaba entre este paso y el
    # final de la cadena, esa foto cruda quedaba inmutable y
    # congelar_bloques_sombra la imponia como "lo que se dijo al cierre"
    # (retirando todos los bloques en sombra). El UNICO escritor de
    # data/backtesting/pre_cierre es guardar_snapshot_prediccion.py, al
    # final de la cadena, con la prediccion ya completa.
    salida["snapshot_pre_cierre"] = {
        "creado": False,
        "motivo": "El motor no escribe el snapshot pre-cierre: lo escribe guardar_snapshot_prediccion.py al final de la cadena.",
    }
    destino = guardar_salida_prediccion(salida, validar=validar)
    print(destino)
    print(
        "AVISO motor: el snapshot pre-cierre NO se ha actualizado. Si has lanzado el motor suelto "
        "(fuera de actualizar_todo.py), ejecuta despues guardar_snapshot_prediccion.py."
    )
    return salida


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--jornada", type=int, default=None)
    parser.add_argument("--dobles", type=int, default=None)
    parser.add_argument("--triples", type=int, default=None)
    parser.add_argument("--elige8", action="store_true")
    parser.add_argument("--validar", action="store_true")
    args = parser.parse_args()
    predecir(args.jornada, args.dobles, args.triples, args.elige8, args.validar)


if __name__ == "__main__":
    main()
