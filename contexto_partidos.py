"""Contexto de los 15 partidos antes del cierre (22/12/2026, a propuesta de Codex).

Para que sirve: aprender cuando merece la pena apartarse de las cuotas. Para eso hace falta
guardar ANTES del cierre, de TODOS los partidos y no solo de los que dan miedo, que se sabia:
tambien los partidos donde no habia ningun motivo para sospechar. Sin ellos no se puede
distinguir una senal util de una falsa alarma.

No duplica lo que ya se guarda; lo junta y le pone direccion:
- cuotas (referencia del boleto de la meta), consenso de Losilla y motor: de la prediccion;
- clasificacion, casa/fuera, descanso, rotaciones y ausencias: de forma_equipos.json;
- bajas y sanciones conocidas: del bloque 'disponibilidad' de la prediccion;
- cambios de entrenador: de ceses_actuales.json;
- observaciones del ojeo: solo cuantas hay (el detalle vive en su fichero).

Cada partido lleva sus SENALES, cada una con los signos a los que favorece y a los que
perjudica, y la lista de lo que NO se sabe.

Tambien guarda, EN SOMBRA, dos boletos con la misma estructura: el de solo cuotas y el
experimental (cuotas movidas un poco por las senales, con reglas escritas de antemano). El
sellado lo pone Marc. aprendizaje_contexto.py los compara cuando la jornada cierra.

Dos cautelas (Codex, 22/12/2026): una ausencia en el ultimo partido no es una baja confirmada
para el proximo (se guardan con nombre distinto, campo 'certeza'), y varias senales que salen
del mismo hecho cuentan como UNA causa (campo 'causa', pesos_de).

LO QUE NO ES: no toca las probabilidades del motor, no cambia el boleto que propone la web y
no impone ninguna regla. Las hipotesis (HIPOTESIS, PASO, TOPE) estan escritas el 22/12/2026,
antes de ver un solo resultado, y no se cambian sin dejar constancia de la fecha.
"""
import json
import sys
import unicodedata
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent
DATA = ROOT / "data"
PREDICCION = DATA / "predicciones" / "ultima_prediccion.json"
FORMA = DATA / "memoria_ia" / "forma_equipos.json"
CESES = DATA / "memoria_ia" / "ceses_actuales.json"
JORNADAS = DATA / "jornadas"
OBSERVACIONES = DATA / "memoria_ia" / "observaciones"
REGISTROS = DATA / "memoria_ia" / "decisiones_boleto"
SALIDA = DATA / "memoria_ia" / "contexto_partidos.json"
FOTOS = DATA / "memoria_ia" / "contexto_pre_cierre"
S = ("1", "X", "2")

VERSION_HIPOTESIS = "2026-12-23.2"
HISTORIAL = [
    ("2026-12-22", "18 senales; en el boleto experimental cada senal movia 3 puntos."),
    ("2026-12-22.2", "Antes de ningun resultado (la J32 se juega el 26/12): cada CAUSA de cada equipo mueve 3 puntos en total, "
                     "repartidos entre sus senales; una baja confirmada por la fuente sustituye a la ausencia vista en el ultimo partido."),
    ("2026-12-23.1", "Antes de ningun resultado (Codex, caso Josh Campbell): la ausencia de un habitual en el ultimo partido de liga deja de "
                     "contar si una observacion del ojeo, posterior a ese partido y anterior al cierre, lo da por disponible. Se guardan las "
                     "dos evidencias con su fuente y su hora, y el partido lleva la contradiccion a la vista."),
    ("2026-12-23.2", "Antes de ningun resultado: el habitual que estuvo en el banquillo del ultimo partido de liga sin llegar a jugar deja de "
                     "contar como ausencia (estaba convocado). En la J32 eran ocho de los veintiocho que se daban por ausentes."),
]
ACUMULACION = 2                         # la misma de alineaciones_equipos: ausentes de una linea para avisar
ESTRUCTURA_DE_REFERENCIA = "1T+3D"      # 24 columnas, 18 EUR: la de la meta
PASO = 0.03                             # lo que mueve cada senal en el boleto experimental
TOPE = 0.08                             # lo maximo que se mueve un signo en un partido
SUELO = 0.02
DIAS_BANQUILLO = 30
# efecto: contra (gana menos de lo que dicen las cuotas), a_favor, no_pierde, empate o sin_direccion
# (se apunta para ver que pasa, sin apostar por ningun lado).
HIPOTESIS = {
    "favorito_en_los_tres_ultimos": ("contra", "El favorito de las cuotas esta entre los tres ultimos de su liga"),
    "invicto_en_su_campo": ("no_pierde", "No ha perdido en su campo (5 partidos o mas)"),
    "sin_ganar_en_su_campo": ("contra", "No ha ganado en su campo (5 partidos o mas)"),
    "empata_mucho_en_su_campo": ("empate", "Empata mas de la mitad de sus partidos en su campo (6 o mas)"),
    "empata_mucho_en_liga": ("empate", "Empata el 45 % o mas de sus partidos de liga (10 o mas)"),
    "cinco_victorias_seguidas": ("a_favor", "Cinco victorias seguidas en liga"),
    "cinco_sin_ganar": ("contra", "Cinco partidos de liga sin ganar"),
    "poco_descanso": ("contra", "Tres dias o menos desde su ultimo partido"),
    "prorroga_reciente": ("contra", "Jugo una prorroga hace cinco dias o menos"),
    "desgaste_entre_semana": ("contra", "Jugo copa o Europa hace cuatro dias o menos con siete o mas habituales de inicio"),
    "roto_entre_semana": ("sin_direccion", "Jugo copa o Europa hace cuatro dias o menos con tres o menos habituales de inicio"),
    "ausencias_de_peso": ("contra", "Habituales que no jugaron el ultimo partido de liga y suman dos titulares o mas"),
    "ausencias_en_una_linea": ("contra", "Dos o mas habituales de una misma linea no jugaron el ultimo partido de liga"),
    "expulsado_probable_sancion": ("sin_direccion", "Un jugador fue expulsado en su ultimo partido de liga"),
    "bajas_conocidas": ("contra", "Tres o mas bajas seguras (lesionados y sancionados) segun la fuente de bajas"),
    "baja_conocida_de_un_habitual": ("contra", "Un habitual figura como lesionado o sancionado en la fuente de bajas"),
    "banquillo_nuevo": ("sin_direccion", "Cambio de entrenador en los ultimos 30 dias"),
    "motor_y_cuotas_discrepan": ("sin_direccion", "El motor y las cuotas no dan el mismo favorito"),
}

# Varias senales pueden salir del mismo hecho (Hull: 'invicto en su campo' y 'empata mucho en su
# campo' son el mismo 3-5-0 en casa). Para que una causa no cuente dos veces, en el boleto
# experimental cada causa de cada equipo mueve UN paso en total, repartido entre sus senales.
CAUSAS = {
    "resultados": ("favorito_en_los_tres_ultimos", "invicto_en_su_campo", "sin_ganar_en_su_campo", "empata_mucho_en_su_campo",
                   "empata_mucho_en_liga", "cinco_victorias_seguidas", "cinco_sin_ganar"),
    "desgaste": ("poco_descanso", "prorroga_reciente", "desgaste_entre_semana", "roto_entre_semana"),
    "ausencias": ("ausencias_de_peso", "ausencias_en_una_linea", "expulsado_probable_sancion", "bajas_conocidas", "baja_conocida_de_un_habitual"),
    "banquillo": ("banquillo_nuevo",),
    "motor": ("motor_y_cuotas_discrepan",),
}
CAUSA_DE = {ident: causa for causa, idents in CAUSAS.items() for ident in idents}
# Que un jugador no jugara el ULTIMO partido no quiere decir que sea baja para ESTE: solo es baja
# confirmada lo que dice la fuente de bajas. Las dos cosas se guardan con nombre distinto.
VISTA = "vista_en_el_ultimo_partido_sin_confirmar_para_este"
CONFIRMADA = "baja_confirmada_por_la_fuente"
HECHO = "hecho_comprobado"
CERTEZA_DE = {"ausencias_de_peso": VISTA, "ausencias_en_una_linea": VISTA, "expulsado_probable_sancion": VISTA,
              "bajas_conocidas": CONFIRMADA, "baja_conocida_de_un_habitual": CONFIRMADA}


# --- Segunda familia (23/12/2026, auditoria J1-J31 de Codex): COMO cae un favorito -------------
# Las 18 de arriba dicen si un favorito puede fallar; estas apuntan a UN signo: el empate o la
# victoria del rival. Son otra familia: no entran en 'senales', no mueven el boleto experimental
# y se miran aparte (aprendizaje_contexto.py), para no tocar la exigencia de las 14 primeras.
# Escritas antes de ver un solo resultado con ellas; los umbrales son para mirar, no los usa el motor.
VERSION_TIPOS = "2026-12-23.1"
MIN_PARTIDOS_DE_LIGA = 8
HIPOTESIS_DE_TIPO = {
    "favorito_marca_poco": ("empate", "El favorito marca un gol o menos por partido en su liga (8 partidos o mas)"),
    "rival_encaja_poco": ("empate", "El rival encaja un gol o menos por partido en su liga (8 o mas)"),
    "favorito_sin_su_goleador": ("empate", "El maximo goleador entre los habituales del favorito (3 goles o mas) no jugo el ultimo partido de liga o es baja"),
    "favorito_sin_su_portero": ("derrota", "El portero habitual del favorito no jugo el ultimo partido de liga o es baja"),
    "favorito_con_bajas_atras": ("derrota", "Dos o mas defensas habituales del favorito no jugaron el ultimo partido de liga o son baja"),
    "favorito_encaja_mucho": ("derrota", "El favorito encaja 1,5 goles o mas por partido en su liga (8 o mas)"),
    "rival_marca_mucho": ("derrota", "El rival marca 1,5 goles o mas por partido en su liga (8 o mas)"),
    "rival_fuerte_en_su_campo": ("derrota", "El favorito juega fuera y el local suma 2 puntos o mas por partido en su campo (5 o mas)"),
}
NO_SE_PUEDE_MIRAR = {
    "capacidad_de_remontada": ("todavia no: el 23/12/2026 se comprobo que ESPN si da gratis el minuto y el equipo de cada gol (lo que se dijo antes, "
                               "que ninguna fuente gratuita lo daba, era falso y no se habia comprobado). Desde ese dia se guarda la cronica "
                               "de cada partido, validada contra el marcador, y cada ficha lleva el 'guion' del equipo; la hipotesis se "
                               "escribira, antes de mirar resultados, cuando haya partidos bastantes guardados ANTES de jugarse"),
    "sorpresa_sin_fragilidad_aparente": "no es una hipotesis: se cuenta al cierre cuantos favoritos caen sin ninguna de estas senales",
}

# --- Pronostico independiente de sorpresas (23/12/2026) ---------------------------------------
# Antes de cada cierre, las mismas preguntas contestadas por tres metodos: las cuotas, el motor y
# el ojeador (lo que el ojeador guarda con 'observar --pronostico'). Siempre SELECCIONES por
# metodo como mucho; quien no ve nada, se abstiene. Definiciones escritas antes de tener datos.
VERSION_PRONOSTICO = "2026-12-23.2"      # .2: mismas condiciones para todos los metodos, un partido por seleccion y cambio conjunto
SELECCIONES = 3
from observaciones_partido import UMBRAL_CON_DUENO, UMBRAL_PROFUNDA, UMBRAL_SEGURO, elegible  # noqa: E402  (las condiciones, en un solo sitio)
PRONOSTICOS = ("x", "sorpresa", "favorito_dudoso", "x_fija", "profunda")
MAXIMO_POR_PRONOSTICO = {"x": SELECCIONES, "sorpresa": SELECCIONES, "favorito_dudoso": 1, "x_fija": 1, "profunda": SELECCIONES}
CONFIANZAS = ("alta", "media", "baja")


def _json(ruta, defecto=None):
    try:
        return json.loads(Path(ruta).read_text(encoding="utf-8"))
    except Exception:
        return defecto


def _signos(efecto, lado):
    propio, rival = ("1", "2") if lado == "local" else ("2", "1")
    return {"contra": (["X", rival], [propio]), "a_favor": ([propio], [rival]), "no_pierde": ([propio, "X"], [rival]),
            "empate": (["X"], ["1", "2"]), "sin_direccion": ([], [])}[efecto]


def _senal(ident, lado, equipo, texto):
    efecto = HIPOTESIS[ident][0]
    a_favor, en_contra = _signos(efecto, lado if lado != "partido" else "local") if efecto != "sin_direccion" else ([], [])
    return {"id": ident, "lado": lado, "equipo": equipo, "causa": CAUSA_DE[ident], "certeza": CERTEZA_DE.get(ident, HECHO),
            "efecto": efecto, "a_favor_de": a_favor, "en_contra_de": en_contra, "texto": texto}


def pesos_de(senales):
    """Cuanto cuenta cada senal en el boleto experimental: cada causa de cada equipo vale 1 en
    total, a partes iguales entre sus senales con direccion. Si de las ausencias hay alguna baja
    confirmada por la fuente, cuentan solo las confirmadas (la ausencia vista en el ultimo
    partido es la misma noticia, peor sabida)."""
    grupos = {}
    for i, s in enumerate(senales):
        if s["a_favor_de"] and s["en_contra_de"]:
            grupos.setdefault((s["lado"], s.get("causa") or s["id"]), []).append(i)
    pesos = [0.0] * len(senales)
    for indices in grupos.values():
        cuentan = [i for i in indices if senales[i].get("certeza") == CONFIRMADA] or indices
        for i in cuentan:
            pesos[i] = 1.0 / len(cuentan)
    return pesos


def causas_de(senales):
    """Las senales agrupadas por equipo y causa: lo que de verdad son avisos distintos."""
    grupos = {}
    for s in senales:
        g = grupos.setdefault((s["lado"], s.get("causa") or s["id"]), {"lado": s["lado"], "equipo": s.get("equipo"), "causa": s.get("causa") or s["id"],
                                                                         "senales": [], "con_direccion": False, "confirmada": False})
        g["senales"].append(s["id"])
        g["con_direccion"] = g["con_direccion"] or bool(s["a_favor_de"])
        g["confirmada"] = g["confirmada"] or s.get("certeza") != VISTA
    return list(grupos.values())


def favorito_de(q):
    """El equipo favorito segun las cuotas: {'signo': '1'|'2', 'p': ...}. La X no es un equipo."""
    if not q:
        return None
    signo = "1" if q["1"] >= q["2"] else "2"
    return {"signo": signo, "p": round(q[signo], 4)}


def senales_de_equipo(ficha, lado, q=None):
    """Senales que salen de la ficha de un equipo. Los umbrales son los de HIPOTESIS."""
    if (ficha or {}).get("estado") != "ok":
        return []
    equipo, donde = ficha.get("equipo"), "en casa" if lado == "local" else "fuera"
    s = lambda ident, texto: _senal(ident, lado, equipo, texto)
    salida, c, b = [], (ficha.get("en_su_campo") or {}).get("balance") or {}, ficha.get("balance") or {}
    fav = favorito_de(q)
    if fav and fav["signo"] == ("1" if lado == "local" else "2") and ficha.get("pos") and ficha.get("de") and ficha["pos"] > ficha["de"] - 3:
        salida.append(s("favorito_en_los_tres_ultimos", f"Favorito de las cuotas ({round(fav['p'] * 100)} %) y {ficha['pos']}.º de {ficha['de']}"))
    if c.get("pj", 0) >= 5 and c.get("p") == 0:
        salida.append(s("invicto_en_su_campo", f"Invicto {donde} ({c['g']}-{c['e']}-{c['p']})"))
    if c.get("pj", 0) >= 5 and c.get("g") == 0:
        salida.append(s("sin_ganar_en_su_campo", f"Sin ganar {donde} ({c['g']}-{c['e']}-{c['p']})"))
    if c.get("pj", 0) >= 6 and c["e"] * 2 > c["pj"]:
        salida.append(s("empata_mucho_en_su_campo", f"Empata mucho {donde}: {c['e']} de {c['pj']}"))
    elif b.get("pj", 0) >= 10 and b["e"] / b["pj"] >= 0.45:
        salida.append(s("empata_mucho_en_liga", f"Empata mucho: {b['e']} de {b['pj']} en liga"))
    ultimos = [u.get("r") for u in (ficha.get("ultimos") or [])[:5]]
    if len(ultimos) == 5 and all(r == "V" for r in ultimos):
        salida.append(s("cinco_victorias_seguidas", "Cinco victorias seguidas en liga"))
    if len(ultimos) == 5 and all(r != "V" for r in ultimos):
        salida.append(s("cinco_sin_ganar", "Cinco partidos de liga sin ganar"))
    descanso = ficha.get("descanso_dias")
    if descanso is not None and descanso <= 3:
        salida.append(s("poco_descanso", f"Solo {descanso} días de descanso"))
    if (ficha.get("ultimo_partido") or {}).get("prorroga") and descanso is not None and descanso <= 5:
        salida.append(s("prorroga_reciente", "Viene de jugar una prórroga"))
    ro = ficha.get("rotacion") or {}
    if ro.get("estado") == "ok":
        ultimo = ro.get("ultimo") or {}
        entre = next((e for e in ro.get("entre_semana") or [] if e.get("fecha") == ultimo.get("fecha") and e.get("estado") == "ok"), None)
        if entre and descanso is not None and descanso <= 4:
            k, n = entre["habituales_de_inicio"], ro.get("habituales")
            if k >= 7:
                salida.append(s("desgaste_entre_semana", f"Hace {descanso} días jugó {entre.get('competicion')} con {k} de sus {n} habituales de inicio"))
            elif k <= 3:
                salida.append(s("roto_entre_semana", f"Hace {descanso} días jugó {entre.get('competicion')} con solo {k} de sus {n} habituales de inicio"))
        au = ro.get("ausencias") or {}
        if (au.get("titulares_equivalentes") or 0) >= 2:
            salida.append(s("ausencias_de_peso", "No jugaron la última de liga (no se sabe si faltarán ahora): " + ", ".join(h["n"] for h in au.get("habituales") or [])))
        if au.get("acumulacion"):
            salida.append(s("ausencias_en_una_linea", "En la última de liga faltaron juntos en: " + ", ".join(au["acumulacion"]) + " (no se sabe si faltarán ahora)"))
        if au.get("expulsados"):
            salida.append(s("expulsado_probable_sancion", "Expulsado en la última de liga (sanción probable, sin confirmar): " + ", ".join(au["expulsados"])))
    return salida


def _clave(nombre):
    texto = unicodedata.normalize("NFKD", str(nombre or "")).encode("ascii", "ignore").decode().lower()
    return {t for t in "".join(c if c.isalnum() else " " for c in texto).split() if len(t) > 1}


def habitual_de(nombre, habituales):
    """El habitual (de 'habituales_detalle') al que corresponde un nombre de la fuente de bajas,
    o None. Solo si casa con uno: 'De Jong' es 'Frenkie de Jong', pero 'Garcia' con dos Garcia no."""
    k = _clave(nombre)
    if not k:
        return None
    candidatos = [h for h in habituales or [] if k <= _clave(h["n"]) or _clave(h["n"]) <= k]
    return candidatos[0] if len(candidatos) == 1 else None


def bajas_de(disponibilidad, num, lado, ficha):
    """Bajas y sanciones conocidas de un equipo, cada una con lo que pesa si es un habitual.
    None si no hay fuente de bajas (no es lo mismo que 'sin bajas')."""
    d = ((((disponibilidad or {}).get("partidos") or {}).get(str(num)) or {}).get(lado)) or {}
    if d.get("fuente_bajas") in (None, "sin_fuente"):
        return None
    habituales = ((ficha or {}).get("rotacion") or {}).get("habituales_detalle")
    filas = []
    for tipo, lista in (("lesionado", d.get("lesionados")), ("sancionado", d.get("sancionados")), ("duda", d.get("dudas"))):
        for x in lista if isinstance(lista, list) else []:
            nombre = x.get("jugador") if isinstance(x, dict) else x
            h = habitual_de(nombre, habituales)
            filas.append({"jugador": nombre, "tipo": tipo, "habitual": bool(h),
                          **({k: h[k] for k in ("linea", "titular", "de", "minutos_pct", "goles", "asistencias")} if h else {})})
    seguras = d.get("bajas_seguras")
    return {"fuente": d.get("fuente_bajas"), "bajas_seguras": seguras if isinstance(seguras, int) else sum(f["tipo"] != "duda" for f in filas),
            "jugadores": filas, "se_sabe_quien_es_habitual": habituales is not None,
            **({"sanciones": d["sanciones"], "sanciones_aviso": d.get("sanciones_aviso")}
               if d.get("sanciones") in ("desactualizado", "sin_confirmar") else {})}


def senales_de_bajas(bajas, lado, equipo):
    if not bajas:
        return []
    salida = []
    if bajas["bajas_seguras"] >= 3:
        salida.append(_senal("bajas_conocidas", lado, equipo, f"{bajas['bajas_seguras']} bajas seguras ({bajas['fuente']})"))
    claves = [f for f in bajas["jugadores"] if f["habitual"] and f["tipo"] != "duda"]
    if claves:
        salida.append(_senal("baja_conocida_de_un_habitual", lado, equipo, "Baja de habitual: " + ", ".join(
            f"{f['jugador']} ({f.get('linea') or 'sin línea'}, titular {f['titular']} de {f['de']})" for f in claves)))
    return salida


def con_disponibilidad(ficha, observaciones, lado):
    """(ficha, contradicciones). Si una observacion del ojeo da por DISPONIBLE a un habitual que no
    jugo el ultimo partido de liga, esa ausencia deja de contar como posible baja: la ficha que
    se devuelve la aparta de la cuenta (y la conserva en 'contradichas'), y cada contradiccion
    guarda las dos evidencias con su fuente y su hora. Solo vale lo observado antes del cierre y
    despues del partido en el que falto; lo demas no corrige nada."""
    au = (((ficha or {}).get("rotacion") or {}).get("ausencias")) or {}
    ausentes = au.get("habituales") or []
    if not ausentes:
        return ficha, []
    dia_ausencia = str((au.get("partido") or {}).get("fecha") or "")[:10]
    contradichas = {}
    for o in observaciones or []:
        if o.get("equipo") != lado or o.get("momento") != "antes_del_cierre" or not o.get("disponibles"):
            continue
        if dia_ausencia and str(o.get("observado_en") or "")[:10] < dia_ausencia:
            continue                                  # dicho antes de que faltara: no es informacion posterior
        for nombre in o["disponibles"]:
            h = habitual_de(nombre, ausentes)
            if h and (h["n"] not in contradichas or str(o.get("observado_en")) > contradichas[h["n"]]["disponibilidad"]["observado_en"]):
                contradichas[h["n"]] = {
                    "jugador": h["n"], "linea": h.get("linea"),
                    "ausencia": {"que": "no jugó el último partido de liga", "partido": au.get("partido"), "fuente": "ESPN (alineaciones)",
                                 "titular": h.get("titular"), "de": h.get("de"), "motivo": au.get("motivo")},
                    "disponibilidad": {"que_se_vio": o.get("que_se_vio"), "fuente": o.get("fuente"), "observado_en": str(o.get("observado_en")),
                                       "registrado_en": o.get("registrado_en"), "observacion": o.get("id")},
                    "lectura": "la ausencia no cuenta como posible baja: una fuente posterior, anterior al cierre, lo da por disponible"}
    if not contradichas:
        return ficha, []
    quedan = [h for h in ausentes if h["n"] not in contradichas]
    por_linea = {}
    for h in quedan:
        if h.get("linea"):
            por_linea[h["linea"]] = por_linea.get(h["linea"], 0) + 1
    corregidas = {**au, "habituales": quedan, "titulares_equivalentes": round(sum(h.get("minutos_pct") or 0 for h in quedan) / 100, 1),
                  "por_linea": por_linea, "acumulacion": sorted(l for l, n in por_linea.items() if n >= ACUMULACION),
                  "contradichas": [h for h in ausentes if h["n"] in contradichas]}
    return {**ficha, "rotacion": {**ficha["rotacion"], "ausencias": corregidas}}, list(contradichas.values())


def _faltan(ficha, bajas):
    """Habituales de un equipo que pueden faltar: [(detalle del habitual, certeza)]. Una baja
    confirmada por la fuente sustituye a la ausencia vista en el ultimo partido."""
    ro = (ficha or {}).get("rotacion") or {}
    vistos = {h.get("n"): (h, VISTA) for h in (ro.get("ausencias") or {}).get("habituales") or []}
    for f in (bajas or {}).get("jugadores") or []:
        if f.get("habitual") and f.get("tipo") != "duda":
            h = habitual_de(f["jugador"], ro.get("habituales_detalle")) or {"n": f["jugador"], "linea": f.get("linea")}
            vistos[h.get("n")] = (h, CONFIRMADA)
    return list(vistos.values())


def tipos_de_sorpresa(q, fichas, bajas=None):
    """Las senales de la SEGUNDA familia para un partido: cada una apunta a un signo (el empate o
    la victoria del rival). Devuelve (senales, mirables): 'mirables' son las hipotesis para las
    que habia datos; una que no se pudo mirar no es una senal ausente."""
    fav = favorito_de(q)
    if not fav:
        return [], []
    lado_f, lado_r = ("local", "visitante") if fav["signo"] == "1" else ("visitante", "local")
    signo_rival = "2" if fav["signo"] == "1" else "1"
    f, r = (fichas or {}).get(lado_f) or {}, (fichas or {}).get(lado_r) or {}
    senales, mirables = [], []
    def mira(ident, hay_datos, cumple, texto, lado, certeza=HECHO):
        if not hay_datos:
            return
        mirables.append(ident)
        if cumple:
            efecto = HIPOTESIS_DE_TIPO[ident][0]
            senales.append({"id": ident, "lado": lado, "equipo": (f if lado == lado_f else r).get("equipo"), "efecto": efecto,
                            "apunta_a": "X" if efecto == "empate" else signo_rival, "certeza": certeza, "texto": texto})
    bf, br = (f.get("balance") or {}) if f.get("estado") == "ok" else {}, (r.get("balance") or {}) if r.get("estado") == "ok" else {}
    liga = lambda b, campo: b.get("pj", 0) >= MIN_PARTIDOS_DE_LIGA and isinstance(b.get(campo), (int, float))
    por = lambda b, campo: b[campo] / b["pj"]
    coma = lambda v: f"{v:.2f}".replace(".", ",")
    mira("favorito_marca_poco", liga(bf, "gf"), liga(bf, "gf") and por(bf, "gf") <= 1.0,
         f"El favorito marca {coma(por(bf, 'gf'))} goles por partido ({bf.get('gf')} en {bf.get('pj')})" if liga(bf, "gf") else "", lado_f)
    mira("rival_encaja_poco", liga(br, "gc"), liga(br, "gc") and por(br, "gc") <= 1.0,
         f"El rival encaja {coma(por(br, 'gc'))} goles por partido ({br.get('gc')} en {br.get('pj')})" if liga(br, "gc") else "", lado_r)
    mira("favorito_encaja_mucho", liga(bf, "gc"), liga(bf, "gc") and por(bf, "gc") >= 1.5,
         f"El favorito encaja {coma(por(bf, 'gc'))} goles por partido ({bf.get('gc')} en {bf.get('pj')})" if liga(bf, "gc") else "", lado_f)
    mira("rival_marca_mucho", liga(br, "gf"), liga(br, "gf") and por(br, "gf") >= 1.5,
         f"El rival marca {coma(por(br, 'gf'))} goles por partido ({br.get('gf')} en {br.get('pj')})" if liga(br, "gf") else "", lado_r)
    casa = ((r.get("en_su_campo") or {}).get("balance") or {}) if r.get("estado") == "ok" else {}
    hay_casa = lado_r == "local" and casa.get("pj", 0) >= 5
    puntos = (3 * casa.get("g", 0) + casa.get("e", 0)) / casa["pj"] if hay_casa else 0
    mira("rival_fuerte_en_su_campo", hay_casa, hay_casa and puntos >= 2.0,
         f"El local suma {coma(puntos)} puntos por partido en su campo ({casa.get('g')}-{casa.get('e')}-{casa.get('p')})" if hay_casa else "", lado_r)
    ro = (f.get("rotacion") or {}) if f.get("estado") == "ok" else {}
    detalle = ro.get("habituales_detalle") or []
    if ro.get("estado") == "ok" and detalle:
        faltan = _faltan(f, (bajas or {}).get(lado_f))
        peor = lambda filas: CONFIRMADA if any(c == CONFIRMADA for _, c in filas) else VISTA
        porteros = [x for x in faltan if x[0].get("linea") == "porteria"]
        mira("favorito_sin_su_portero", any(h.get("linea") == "porteria" for h in detalle), bool(porteros),
             "Puede faltar el portero habitual: " + ", ".join(h["n"] for h, _ in porteros), lado_f, peor(porteros) if porteros else HECHO)
        atras = [x for x in faltan if x[0].get("linea") == "defensa"]
        mira("favorito_con_bajas_atras", any(h.get("linea") == "defensa" for h in detalle), len(atras) >= 2,
             "Pueden faltar defensas habituales: " + ", ".join(h["n"] for h, _ in atras), lado_f, peor(atras) if atras else HECHO)
        goles = sorted((h.get("goles") or 0 for h in detalle), reverse=True)
        unico = bool(goles) and goles[0] >= 3 and (len(goles) == 1 or goles[0] > goles[1])
        goleador = next((h for h in detalle if (h.get("goles") or 0) == goles[0]), None) if unico else None
        falta = [x for x in faltan if goleador and x[0].get("n") == goleador.get("n")]
        mira("favorito_sin_su_goleador", unico, bool(falta),
             f"Puede faltar su maximo goleador entre los habituales: {goleador['n']} ({goles[0]} goles en los partidos mirados)" if goleador else "",
             lado_f, peor(falta) if falta else HECHO)
    return senales, mirables


def _seleccion(partidos, num, signo, metodo, motivo, fuente, hora=None, confianza=None, acierta_si="sale_el_signo"):
    p = partidos[str(num)]
    q, motor = p["cuotas"], p.get("motor") or {}
    return {"num": num, "partido": p["partido"], "signo": signo, "metodo": metodo,
            "probabilidad": q[signo], "probabilidad_del_motor": motor.get(signo),
            # lo que tiene que pasar para que la seleccion acierte, y lo probable que era segun las cuotas
            "acierta_si": acierta_si, "p_de_acertar": round(q[signo] if acierta_si == "sale_el_signo" else 1 - q[signo], 4),
            "motivo": motivo, "fuente": fuente, "hora": hora, "confianza": confianza}


def cambio_conjunto(boleto, probs, filas):
    """Las selecciones de UN metodo cubiertas a la vez y al mismo precio. Los cambios se aplican
    uno detras de otro sobre el boleto que deja el anterior, asi que un mismo signo no se puede
    quitar dos veces ni se quita lo que acaba de entrar. Devuelve el boleto resultante con su
    estructura, columnas, coste y probabilidades recalculados, o None si no hay nada que mover.
    Codex, 23/12/2026 (J32): tres X del motor se pagaban las tres con la misma X del Aston Villa."""
    import intercambios_boleto as ib
    actual, entrados, aplicados, no_caben = list(boleto), set(), [], []
    for f in filas:
        quiere = [f["signo"]] if f["acierta_si"] == "sale_el_signo" else [s for s in S if s != f["signo"]]
        for signo in (s for s in quiere if s not in actual[f["num"] - 1]):
            x = next((x for x in ib.todos(actual, probs)["intercambios"]
                      if (x["entra"]["num"], x["entra"]["signo"]) == (f["num"], signo) and (x["sale"]["num"], x["sale"]["signo"]) not in entrados), None)
            if not x:
                no_caben.append({"num": f["num"], "signo": signo, "motivo": "no queda ningun signo que quitar sin deshacer otro cambio"})
                continue
            actual = list(x["signos"])
            entrados.add((f["num"], signo))
            aplicados.append({"entra": {"num": f["num"], "signo": signo}, "sale": {"num": x["sale"]["num"], "signo": x["sale"]["signo"], "cuota": x["sale"]["cuota"]}})
    if not aplicados:
        return None
    antes, despues = ib.todos(list(boleto), probs), ib.todos(actual, probs)
    columnas = lambda b: __import__("math").prod(len(x) for x in b)
    return {"signos": actual, "estructura": estructura_de(actual), "columnas": columnas(actual), "coste_eur": round(columnas(actual) * 0.75, 2),
            "mismo_coste_que_el_boleto": columnas(actual) == columnas(boleto), "aplicados": aplicados, "no_caben": no_caben,
            "p14": despues["p14_del_boleto"], "p13_mas": despues["p13_mas_del_boleto"],
            "p14_del_boleto": antes["p14_del_boleto"], "p13_mas_del_boleto": antes["p13_mas_del_boleto"]}


def pronostico_de_sorpresas(partidos, observaciones=None, boleto=None, que_boleto=None, ahora=None):
    """Las mismas preguntas, contestadas por las cuotas, el motor, el contexto (solo donde tiene
    algo que decir) y el ojeador, antes del cierre. Todos con las mismas condiciones
    (observaciones_partido.elegible, medidas con las cuotas) y con un partido por seleccion.
    partidos: los del contexto (con 'cuotas' y 'motor'). boleto: 14 signos para decir si cada
    seleccion esta cubierta, que habria que quitar para cubrirla ella sola, y como queda el
    boleto cubriendo a la vez todas las de un metodo. Solo se guarda: nada de aqui toca el motor."""
    nums = [n for n in range(1, 15) if (partidos.get(str(n)) or {}).get("cuotas")]
    if len(nums) < 14:
        return None
    q = {n: partidos[str(n)]["cuotas"] for n in nums}
    motor = {n: partidos[str(n)].get("motor") for n in nums}
    con_motor = all(motor[n] for n in nums)
    equipo = {n: favorito_de(q[n])["signo"] for n in nums}                        # el equipo favorito
    hora = (ahora or datetime.now(timezone.utc)).replace(microsecond=0).isoformat()
    pc = lambda v: f"{round(v * 100)} %"
    causas_contra = lambda n: len({(s["lado"], s.get("causa")) for s in partidos[str(n)].get("senales") or [] if equipo[n] in (s.get("en_contra_de") or [])})
    a_favor = lambda n, g: len({(s["lado"], s.get("causa")) for s in partidos[str(n)].get("senales") or [] if g in (s.get("a_favor_de") or [])})
    vale = lambda categoria, n, s: elegible(categoria, s, q[n])[0]
    # los candidatos de cada pregunta: los mismos para todos los metodos
    candidatos = {"x": [(n, "X") for n in nums],
                  "sorpresa": [(n, s) for n in nums for s in S if vale("sorpresa", n, s)],
                  "favorito_dudoso": [(n, equipo[n]) for n in nums if vale("favorito_dudoso", n, equipo[n])],
                  "x_fija": [(n, "X") for n in nums if vale("x_fija", n, "X")],
                  "profunda": [(n, s) for n in nums for s in S if vale("profunda", n, s)]}
    acierta = lambda categoria: "no_sale_el_signo" if categoria == "favorito_dudoso" else "sale_el_signo"

    def elegir(categoria, metodo, clave, motivo, filtro=None):
        """Los mejores candidatos segun 'clave' (menor = mejor), como mucho uno por partido."""
        filas, usados = [], set()
        for n, s in sorted((c for c in candidatos[categoria] if filtro is None or filtro(*c)), key=lambda c: (clave(*c), c[0])):
            if n in usados:
                continue
            usados.add(n)
            filas.append(_seleccion(partidos, n, s, metodo, motivo(n, s), metodo, hora, acierta_si=acierta(categoria)))
            if len(filas) == MAXIMO_POR_PRONOSTICO[categoria]:
                break
        return filas

    salida = {c: {} for c in PRONOSTICOS}
    salida["x"]["cuotas"] = elegir("x", "cuotas", lambda n, s: -q[n]["X"], lambda n, s: f"empate al {pc(q[n]['X'])} en las cuotas")
    salida["sorpresa"]["cuotas"] = elegir("sorpresa", "cuotas", lambda n, s: -q[n][s],
                                          lambda n, s: f"el {s} al {pc(q[n][s])} en un partido con favorito al {pc(max(q[n].values()))}")
    salida["favorito_dudoso"]["cuotas"] = elegir("favorito_dudoso", "cuotas", lambda n, s: q[n][s],
                                                 lambda n, s: f"el menos claro de los favoritos por encima del 55 % ({pc(q[n][s])})")
    salida["favorito_dudoso"]["contexto"] = elegir("favorito_dudoso", "contexto", lambda n, s: (-causas_contra(n), q[n][s]),
                                                   lambda n, s: f"{causas_contra(n)} causas en contra en el contexto guardado", lambda n, s: causas_contra(n) > 0)
    salida["x_fija"]["cuotas"] = elegir("x_fija", "cuotas", lambda n, s: -q[n]["X"],
                                        lambda n, s: f"la X mas alta ({pc(q[n]['X'])}) entre los partidos donde ningun signo llega al 45 %")
    salida["x_fija"]["contexto"] = elegir("x_fija", "contexto", lambda n, s: (-a_favor(n, "X"), -q[n]["X"]),
                                          lambda n, s: f"{a_favor(n, 'X')} causas a favor del empate en el contexto guardado", lambda n, s: a_favor(n, "X") > 0)
    salida["profunda"]["cuotas"] = elegir("profunda", "cuotas", lambda n, s: -q[n][s], lambda n, s: f"de los signos por debajo del 20 %, el mas alto del partido ({pc(q[n][s])})")
    salida["profunda"]["contexto"] = elegir("profunda", "contexto", lambda n, s: (-a_favor(n, s), -q[n][s]),
                                            lambda n, s: f"{a_favor(n, s)} causas a favor en el contexto guardado", lambda n, s: a_favor(n, s) > 0)
    if con_motor:
        salida["x"]["motor"] = elegir("x", "motor", lambda n, s: -motor[n]["X"], lambda n, s: f"empate al {pc(motor[n]['X'])} segun el motor")
        salida["sorpresa"]["motor"] = elegir("sorpresa", "motor", lambda n, s: -motor[n][s], lambda n, s: f"el motor da el {s} al {pc(motor[n][s])} (cuotas {pc(q[n][s])})")
        salida["favorito_dudoso"]["motor"] = elegir("favorito_dudoso", "motor", lambda n, s: motor[n][s] - q[n][s],
                                                    lambda n, s: f"el motor le da {pc(motor[n][s])} y las cuotas {pc(q[n][s])}", lambda n, s: motor[n][s] < q[n][s])
        salida["x_fija"]["motor"] = elegir("x_fija", "motor", lambda n, s: -motor[n]["X"], lambda n, s: f"la X mas alta segun el motor ({pc(motor[n]['X'])}) donde ningun signo llega al 45 %")
        salida["profunda"]["motor"] = elegir("profunda", "motor", lambda n, s: -(motor[n][s] - q[n][s]),
                                             lambda n, s: f"el motor da el {s} al {pc(motor[n][s])} y las cuotas al {pc(q[n][s])}", lambda n, s: motor[n][s] > q[n][s])
    # el ojeador: lo que guardo antes del cierre, con su confianza y con las MISMAS condiciones
    del_ojeo = sorted((o for o in observaciones or [] if o.get("pronostico") in PRONOSTICOS and o.get("momento") == "antes_del_cierre" and o.get("num") in nums),
                      key=lambda o: (CONFIANZAS.index(o["confianza"]) if o.get("confianza") in CONFIANZAS else len(CONFIANZAS), str(o.get("observado_en")), o.get("id")))
    descartadas = {c: [] for c in PRONOSTICOS}
    for categoria in PRONOSTICOS:
        elegidas, usados = [], set()
        for o in del_ojeo:
            if o["pronostico"] != categoria:
                continue
            n = o["num"]
            signo = "X" if categoria in ("x", "x_fija") else equipo[n] if categoria == "favorito_dudoso" else (o.get("signos_sugeridos") or [None])[0]
            ok, motivo = elegible(categoria, signo, q[n]) if signo in S else (False, "sin un signo concreto")
            if ok and n in usados:
                ok, motivo = False, "ya hay otra seleccion suya en ese partido: una por partido"
            if ok and len(elegidas) == MAXIMO_POR_PRONOSTICO[categoria]:
                ok, motivo = False, f"ya tiene {MAXIMO_POR_PRONOSTICO[categoria]}: las de mas confianza y las mas antiguas van primero"
            if not ok:
                descartadas[categoria].append({"observacion": o.get("id"), "num": n, "signo": signo, "motivo": motivo})
                continue
            usados.add(n)
            elegidas.append({**_seleccion(partidos, n, signo, "ojeador", o.get("que_se_vio"), o.get("fuente"), o.get("observado_en"), o.get("confianza"), acierta(categoria)),
                             "observacion": o.get("id")})
        salida[categoria]["ojeador"] = elegidas
    # cobertura en el boleto: cada seleccion por separado (hipotetico, una a una) y todas las de un metodo a la vez
    conjuntos = {c: {} for c in PRONOSTICOS}
    if boleto and len(boleto) == 14:
        import intercambios_boleto as ib
        probs = [q[n] for n in nums]
        lista = ib.todos(list(boleto), probs)["intercambios"]
        for categoria, metodos in salida.items():
            for metodo, filas in metodos.items():
                for f in filas:
                    quiere = [f["signo"]] if f["acierta_si"] == "sale_el_signo" else [s for s in S if s != f["signo"]]
                    f["cubierto_en_el_boleto"] = all(s in boleto[f["num"] - 1] for s in quiere)
                    falta = next((s for s in quiere if s not in boleto[f["num"] - 1]), None)
                    x = next((x for x in lista if x["entra"]["num"] == f["num"] and x["entra"]["signo"] == falta), None) if falta else None
                    f["signo_sacrificado"] = ({"entraria": falta, "num": x["sale"]["num"], "signo": x["sale"]["signo"], "cuota": x["sale"]["cuota"],
                                               "mejora_el_14": x["mejora_el_14"]} if x else None)
                donantes = [(f["signo_sacrificado"]["num"], f["signo_sacrificado"]["signo"]) for f in filas if f.get("signo_sacrificado")]
                for f in filas:
                    if f.get("signo_sacrificado"):
                        d = (f["signo_sacrificado"]["num"], f["signo_sacrificado"]["signo"])
                        f["signo_sacrificado"]["lo_usa_tambien_otra_seleccion"] = donantes.count(d) > 1
                conjunto = cambio_conjunto(boleto, probs, filas)
                if conjunto:
                    conjuntos[categoria][metodo] = conjunto
    return {"version": VERSION_PRONOSTICO, "guardado_en": hora, "selecciones_por_metodo": SELECCIONES,
            "que_es": ("Las mismas preguntas contestadas antes del cierre por las cuotas, el motor, el contexto y el ojeador, con las mismas condiciones "
                       "y un partido por seleccion. Quien no tiene seleccion se abstiene. Al cierre se comparan con el MISMO numero de selecciones. "
                       "Solo se guarda: no cambia el boleto ni el motor."),
            "definiciones": {"x": "las tres X mas probables, de tres partidos distintos",
                             "sorpresa": "tres partidos con dueno (signo mas probable al 45 % o mas) y, de cada uno, un signo que no es el favorito",
                             "favorito_dudoso": "el favorito al 55 % o mas que mas dudas da: acierta si NO gana",
                             "x_fija": "la X fija mas defendible entre los partidos donde ningun signo llega al 45 %",
                             "profunda": "hasta tres partidos y, de cada uno, un signo por debajo del 20 % en las cuotas"},
            "sobre_los_cambios": ("'signo_sacrificado' es lo que costaria cubrir ESA seleccion sola: hipotetico y no sumable, porque varias pueden pedir el mismo "
                                  "signo. 'conjuntos' es el boleto que cubre a la vez todas las de un metodo, al mismo precio: eso si se podria jugar."),
            "boleto_de_referencia": que_boleto if boleto else None, "boleto": list(boleto) if boleto else None,
            "categorias": {c: {"metodos": salida[c], "abstenciones": sorted(m for m, filas in salida[c].items() if not filas),
                               "selecciones_como_mucho": MAXIMO_POR_PRONOSTICO[c], "descartadas_del_ojeador": descartadas[c],
                               "conjuntos": conjuntos[c]} for c in PRONOSTICOS}}

def entrenador_de(ceses, equipo, fecha):
    """El cambio de banquillo de 'equipo' en los DIAS_BANQUILLO dias anteriores a 'fecha', o None."""
    import cronologia_jornadas as cj
    try:
        dia = date.fromisoformat(str(fecha)[:10])
    except ValueError:
        return None
    for c in (ceses or {}).get("ceses") or []:
        if not cj.mismo_equipo(c.get("equipo"), equipo):
            continue
        for campo in ("fecha_nuevo", "fecha_cese"):
            try:
                d = date.fromisoformat(str(c.get(campo))[:10])
            except ValueError:
                continue
            if timedelta(0) <= dia - d <= timedelta(days=DIAS_BANQUILLO):
                return {"fecha_cese": c.get("fecha_cese"), "saliente": c.get("saliente"), "nuevo": c.get("nuevo") or c.get("interino"),
                        "interino": bool(c.get("interino") and not c.get("nuevo")), "dias": (dia - d).days}
    return None


def desconocido_de(equipo, ficha, bajas):
    salida = []
    if (ficha or {}).get("estado") != "ok":
        return [f"{equipo}: clasificación, forma y rotaciones (sin ficha)", f"{equipo}: bajas y sanciones (sin fuente)"]
    ro, co = ficha.get("rotacion") or {}, ficha.get("contraste") or {}
    if ro.get("estado") != "ok":
        salida.append(f"{equipo}: rotaciones (datos insuficientes)")
    else:
        sin = ((ro.get("minutos") or {}).get("14") or {}).get("apariciones_sin_minuto")
        if sin:
            salida.append(f"{equipo}: minutos jugados en {sin} apariciones")
        if (ro.get("ausencias") or {}).get("habituales"):
            salida.append(f"{equipo}: por qué no jugaron sus habituales ausentes (lesión, sanción o descanso)")
    if co.get("estado") == "difiere":
        salida.append(f"{equipo}: sus resultados (no coinciden con la segunda fuente)")
    elif co.get("estado") not in ("coincide", "fecha_distinta"):
        salida.append(f"{equipo}: sus resultados (sin contrastar con una segunda fuente)")
    if bajas is None:
        salida.append(f"{equipo}: bajas y sanciones (sin fuente)")
    elif bajas.get("sanciones") == "desactualizado":
        salida.append(f"{equipo}: sancionados (sin dato válido: {bajas.get('sanciones_aviso') or 'sin detalle'})")
    elif bajas.get("sanciones") == "sin_confirmar":
        salida.append(f"{equipo}: sancionados de última hora ({bajas.get('sanciones_aviso') or 'la fuente no responde'})")
    return salida


def _resumen_ficha(ficha):
    if (ficha or {}).get("estado") != "ok":
        return {"estado": (ficha or {}).get("estado") or "sin_fuente"}
    ro, au = ficha.get("rotacion") or {}, (ficha.get("rotacion") or {}).get("ausencias") or {}
    return {"estado": "ok", "liga": ficha.get("liga"), "codigo": ficha.get("codigo"), "nombre_espn": ficha.get("nombre_espn"), "pos": ficha.get("pos"), "de": ficha.get("de"), "pts": ficha.get("pts"),
            "balance": ficha.get("balance"), "en_su_campo": (ficha.get("en_su_campo") or {}).get("balance"),
            "racha": "".join(u.get("r", "") for u in (ficha.get("ultimos") or [])[:5]), "descanso_dias": ficha.get("descanso_dias"),
            "rotacion": {"estado": ro.get("estado"), "habituales": ro.get("habituales"), "alineaciones_de_liga": ro.get("partidos_de_liga"),
                         "entre_semana": ro.get("entre_semana"), "minutos": ro.get("minutos"),
                         "descanso_habituales_dias": ro.get("descanso_habituales_dias"),
                         "ausencias": {k: au.get(k) for k in ("habituales", "en_el_banquillo", "banquillo_conocido", "titulares_equivalentes", "por_linea", "acumulacion", "expulsados", "expulsados_id")
                                       + (("contradichas",) if au.get("contradichas") else ())} if au else None},
            # como se le dan los partidos de liga (quien marca primero, remontadas, goles por tramos): solo se guarda
            "guion": ficha.get("guion"),
            "resultados_contrastados": (ficha.get("contraste") or {}).get("estado")}


def _terna(valores):
    try:
        v = [float(valores[s]) for s in S]
    except (KeyError, TypeError, ValueError):
        return None
    total = sum(v)
    return {s: round(x / total, 4) for s, x in zip(S, v)} if total > 0 else None


def probabilidades_con_contexto(q, senales):
    """Las cuotas movidas PASO por cada CAUSA de cada equipo (pesos_de), con TOPE por signo. Solo
    para el boleto experimental en sombra: no son las probabilidades de nadie mas."""
    delta = dict.fromkeys(S, 0.0)
    for s, peso in zip(senales, pesos_de(senales)):
        if not peso:
            continue
        for g in s["a_favor_de"]:
            delta[g] += peso * PASO / len(s["a_favor_de"])
        for g in s["en_contra_de"]:
            delta[g] -= peso * PASO / len(s["en_contra_de"])
    p = {g: max(SUELO, q[g] + max(-TOPE, min(TOPE, delta[g]))) for g in S}
    total = sum(p.values())
    return {g: p[g] / total for g in S}


def estructura_de(signos):
    return f"{sum(len(s) == 3 for s in signos)}T+{sum(len(s) == 2 for s in signos)}D"


def boletos_en_sombra(cuotas, con_contexto, estructuras):
    """Para cada estructura, el boleto de solo cuotas y el experimental, los dos medidos con
    las CUOTAS (la misma vara para los dos)."""
    import intercambios_boleto as ib
    import publicar_optimizador_boleto as po
    por_cuotas, por_contexto = po.boletos_por_estructura(cuotas), po.boletos_por_estructura(con_contexto)
    salida = {}
    for e in estructuras:
        if e not in por_cuotas or e not in por_contexto:
            continue
        a, b = por_cuotas[e]["signos"].split(), por_contexto[e]["signos"].split()
        salida[e] = {"solo_cuotas": {"signos": a, "p14": round(ib.p13_p14(a, cuotas)[1], 6)},
                     "experimental": {"signos": b, "p14": round(ib.p13_p14(b, cuotas)[1], 6)},
                     "se_apartan_en": [i + 1 for i, (x, y) in enumerate(zip(a, b)) if x != y]}
    return salida


def construir(prediccion, forma, ceses=None, observaciones=None, registro=None, cuotas=None, fuente_cuotas=None, fechas=None, ahora=None):
    ahora = ahora or datetime.now(timezone.utc)
    jornada = prediccion.get("jornada")
    fichas = (forma or {}).get("partidos") or {} if (forma or {}).get("jornada") == jornada else {}
    lista = sorted((p for p in prediccion.get("partidos") or [] if isinstance(p.get("num"), int) and p["num"] <= 14), key=lambda p: p["num"])
    pleno = prediccion.get("pleno15") or {}
    if pleno.get("local"):
        lista.append({"num": 15, "local": pleno.get("local"), "visitante": pleno.get("visitante")})
    obs = [o for o in (observaciones or {}).get("observaciones") or [] if (observaciones or {}).get("jornada") == jornada]
    partidos, movidas = {}, []
    for p in lista:
        num = p["num"]
        q = (cuotas[num - 1] if cuotas and num <= len(cuotas) else None)
        q = _terna(q) if q else None
        mercado, motor = _terna(p.get("mercado_losilla")), _terna(p.get("probabilidades"))
        f = fichas.get(str(num)) or {}
        fecha = f.get("fecha") or (fechas or {}).get(num)
        senales, desconocido, bajas, banquillos, contradicciones = [], [], {}, {}, []
        for lado in ("local", "visitante"):
            equipo = p.get(lado)
            ficha, contra = con_disponibilidad(f.get(lado), [o for o in obs if o.get("num") == num], lado)
            if contra:
                f = {**f, lado: ficha}             # todo lo que sigue lee la ficha ya corregida
                contradicciones += [{"equipo": equipo, "lado": lado, **c} for c in contra]
            bajas[lado] = bajas_de(prediccion.get("disponibilidad"), num, lado, ficha)
            banquillos[lado] = entrenador_de(ceses, equipo, fecha) if fecha else None
            senales += senales_de_equipo({**ficha, "equipo": equipo} if ficha else ficha, lado, q) + senales_de_bajas(bajas[lado], lado, equipo)
            if banquillos[lado]:
                senales.append(_senal("banquillo_nuevo", lado, equipo, f"Banquillo nuevo hace {banquillos[lado]['dias']} días"
                                      + (" (interino)" if banquillos[lado]["interino"] else "")))
            desconocido += desconocido_de(equipo, ficha, bajas[lado])
        if q and motor and favorito_de(q)["signo"] != favorito_de(motor)["signo"]:
            senales.append(_senal("motor_y_cuotas_discrepan", "partido", None, "El motor y las cuotas no dan el mismo favorito"))
        if not q:
            desconocido.append("cuotas de referencia" if num <= 14 else "cuotas 1X2 del pleno (la referencia no las trae)")
        if not fecha:
            desconocido.append("día del partido")
        for s, peso in zip(senales, pesos_de(senales)):
            s["peso_en_el_experimental"] = round(peso, 4)
        causas = causas_de(senales)
        tipos, mirables = tipos_de_sorpresa(q, {lado: ({**f[lado], "equipo": p.get(lado)} if f.get(lado) else None) for lado in ("local", "visitante")},
                                            bajas) if q else ([], [])
        partidos[str(num)] = {
            "partido": f"{p.get('local')} - {p.get('visitante')}", "local": p.get("local"), "visitante": p.get("visitante"), "fecha": fecha,
            "cuotas": q, "consenso_losilla": mercado, "motor": motor, "favorito": favorito_de(q),
            "equipos": {lado: _resumen_ficha(f.get(lado)) for lado in ("local", "visitante")},
            "bajas": bajas, "banquillo": banquillos, "senales": senales, "causas": causas,
            "balance": {g: {"a_favor": sum(g in s["a_favor_de"] for s in senales), "en_contra": sum(g in s["en_contra_de"] for s in senales)} for g in S},
            "sin_senales": not any(s["a_favor_de"] for s in senales),
            # segunda familia: a que signo apunta la caida del favorito; no entra en 'senales' ni en el experimental
            "tipo_de_sorpresa": tipos, "tipos_que_se_pudieron_mirar": mirables,
            "desconocido": desconocido, "observaciones_del_ojeo": sum(1 for o in obs if o.get("num") == num),
            # ausencias vistas que una fuente posterior desmiente: las dos evidencias, con fuente y hora
            "contradicciones": contradicciones,
        }
        if num <= 14 and q:
            movidas.append(probabilidades_con_contexto(q, senales))
    contexto = {
        "version": 1, "jornada": jornada, "generado_en": ahora.replace(microsecond=0).isoformat(),
        "que_es": ("Lo que se sabia de cada partido antes del cierre, con senales a favor y en contra de cada signo y lo que no "
                   "se sabia. EN SOMBRA: no cambia ninguna probabilidad ni el boleto que propone la web."),
        "fuente_cuotas": fuente_cuotas, "hipotesis_version": VERSION_HIPOTESIS,
        "hipotesis": {k: {"efecto": v[0], "que": v[1]} for k, v in HIPOTESIS.items()},
        "hipotesis_historial": [{"version": v, "que": q} for v, q in HISTORIAL],
        "causas": {c: list(ids) for c, ids in CAUSAS.items()},
        "tipos_de_sorpresa": {"version": VERSION_TIPOS, "escrito_el": "2026-12-23",
                              "que_es": ("Segunda familia de hipotesis: si el favorito cae, ¿por empate o por victoria del rival? Cada senal apunta a UN signo. "
                                         "En observacion: no entran en las senales de arriba, no mueven el boleto experimental y se miran aparte."),
                              "hipotesis": {k: {"apunta_a": v[0], "que": v[1]} for k, v in HIPOTESIS_DE_TIPO.items()},
                              "no_se_puede_mirar": NO_SE_PUEDE_MIRAR},
        "certezas": {"ausencia": VISTA, "baja": CONFIRMADA,
                     "nota": "No haber jugado el ultimo partido no es ser baja para este: solo es baja confirmada lo que dice la fuente de bajas."},
        "experimental": {"paso": PASO, "tope": TOPE, "regla": "cada CAUSA de cada equipo mueve PASO de probabilidad en total (repartido entre sus "
                         "senales con direccion) desde los signos a los que perjudica hacia los que favorece, con TOPE por signo; una baja "
                         "confirmada sustituye a la ausencia vista en el ultimo partido; despues se coloca la misma estructura a por 14"},
        "partidos": partidos,
        "resumen": {"partidos": len(partidos), "con_senales": sum(not p["sin_senales"] for p in partidos.values()),
                    "sin_senales": sum(p["sin_senales"] for p in partidos.values()),
                    "senales": sum(len(p["senales"]) for p in partidos.values()),
                    "causas_distintas": sum(len(p["causas"]) for p in partidos.values()),
                    "senales_de_ausencias_sin_confirmar": sum(s["certeza"] == VISTA for p in partidos.values() for s in p["senales"]),
                    "senales_de_bajas_confirmadas": sum(s["certeza"] == CONFIRMADA for p in partidos.values() for s in p["senales"]),
                    "con_algo_desconocido": sum(bool(p["desconocido"]) for p in partidos.values())},
    }
    if cuotas and len(movidas) == 14:
        ternas = [partidos[str(n)]["cuotas"] for n in range(1, 15)]
        estructuras = [ESTRUCTURA_DE_REFERENCIA]
        signos = ((registro or {}).get("boleto") or {}).get("signos") if (registro or {}).get("jornada") == jornada else None
        if signos and len(signos) == 14 and estructura_de(signos) not in estructuras:
            estructuras.append(estructura_de(signos))
        contexto["boletos"] = {"aviso": "EN SOMBRA: sirven para comparar despues, no son una propuesta de boleto.",
                               "por_estructura": boletos_en_sombra(ternas, movidas, estructuras),
                               "registrado": ({"signos": signos, "estructura": estructura_de(signos), "guardado_en": registro.get("guardado_en")}
                                              if signos and len(signos) == 14 else None)}
        referencia = ((contexto["boletos"]["por_estructura"].get(ESTRUCTURA_DE_REFERENCIA) or {}).get("solo_cuotas") or {}).get("signos")
        boleto, cual = (signos, "registrado") if signos and len(signos) == 14 else (referencia, f"solo_cuotas_{ESTRUCTURA_DE_REFERENCIA}")
        contexto["pronostico_de_sorpresas"] = pronostico_de_sorpresas(partidos, obs, boleto, cual, ahora)
    return contexto


def main():
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    import actualizar_europa as ae
    import actualizar_ligas_extranjeras as le
    import publicar_optimizador_boleto as po
    prediccion = _json(PREDICCION, {}) or {}
    if not prediccion.get("partidos"):
        print("Contexto de los partidos: sin prediccion, no se hace nada.")
        return 0
    jornada = _json(JORNADAS / f"jornada_{prediccion.get('jornada')}.json", {}) or {}
    comp, fechas = le.competiciones_y_fechas(prediccion, jornada)
    temporada = ae.temporada_de(date.fromisoformat(min(fechas.values()))) if fechas else ae.temporada_de(date.today())
    try:
        cuotas, fuente = po.probabilidades_de_referencia(prediccion)
    except Exception as e:
        cuotas, fuente = None, f"sin cuotas ({e})"
    contexto = construir(prediccion, _json(FORMA, {}), _json(CESES, {}),
                         _json(OBSERVACIONES / temporada / f"jornada_{prediccion.get('jornada')}.json", {}),
                         _json(REGISTROS / temporada / f"jornada_{prediccion.get('jornada')}.json", {}), cuotas, fuente, fechas)
    SALIDA.write_text(json.dumps(contexto, ensure_ascii=False, indent=1) + "\n", encoding="utf-8", newline="\n")
    r = contexto["resumen"]
    print(f"Contexto J{contexto['jornada']}: {r['partidos']} partidos, {r['senales']} senales ({r['causas_distintas']} causas distintas) en {r['con_senales']} de ellos, "
          f"{r['sin_senales']} sin ninguna, {r['con_algo_desconocido']} con algo desconocido.")
    print(le.guardar_foto(contexto, jornada if fechas else {}, directorio=FOTOS, que="Contexto pre-cierre"))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
