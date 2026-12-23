"""Lo que se vio de cada partido, guardado con su hora aunque el signo quede fuera.

Por que existe (16/12/2026). El 15/12 se anoto antes del cierre que el Sevilla rotaba entero
en Cartagena y el registro del boleto perdio la nota: descarta los signos por debajo del 20 %
ANTES de mirar si tenian nota, y el 1 estaba al 19 %. La X, al 22 %, quedo en la lista pero sin
la rotacion. Salio X. Sin guardar lo que se ve -acierte o no- no se puede medir si sirve.

Que es una observacion: un HECHO del partido (que se vio, a que equipo afecta, de donde sale y
a que hora) y, aparte, los signos que sugiere al ojeador: ninguno, uno o varios. Una rotacion
puede sugerir a la vez el 1 y la X. No depende del porcentaje del signo, de que el boleto ya lo
cubra ni de que haya cuotas.

Estados de una rotacion. 'continuidad_confirmada' es tan necesaria como las otras: sin los
partidos en que el favorito mantuvo su equipo no hay con que comparar.

Momento, que lo decide el reloj y no quien escribe:
  - antes_del_cierre:  antes del corte de la jornada (pudo influir en el boleto);
  - antes_del_partido: boleto ya cerrado, partido sin empezar. Es el caso normal de un once
    oficial, que sale despues del corte en casi todos los partidos de la jornada;
  - historica: reconstruida despues. Se pide a mano, exige decir con que evidencia y no mide.

SOLO ARCHIVO: no toca probabilidades, signos, boletos ni el marcador.
"""
import hashlib
import json
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent
DIR_OBSERVACIONES = ROOT / "data" / "memoria_ia" / "observaciones"
S = ("1", "X", "2")
EQUIPOS = ("local", "visitante", "ambos")
ROTACIONES = ("anunciada", "confirmada_en_el_once", "continuidad_confirmada", "desconocida")
MOMENTOS = ("antes_del_cierre", "antes_del_partido", "historica")


def ruta(temporada, jornada, directorio=None):
    return Path(directorio or DIR_OBSERVACIONES) / str(temporada) / f"jornada_{jornada}.json"


def cargar(temporada, jornada, directorio=None):
    """Observaciones guardadas de la jornada ([] si no hay fichero). Un fichero roto NO se
    toma por vacio: la siguiente escritura borraria lo que hubiera."""
    r = ruta(temporada, jornada, directorio)
    return json.loads(r.read_text(encoding="utf-8"))["observaciones"] if r.exists() else []


def momento_de(ahora, corte, inicio, historica=False):
    """En que momento se guarda. ValueError si el partido ya ha empezado y no se pide como
    historica: una observacion escrita con el resultado a la vista no puede pasar por previa."""
    if historica:
        return "historica"
    if inicio is None:
        raise ValueError("no se sabe a que hora empieza el partido: no se puede acreditar que es previa (usa --historica)")
    if ahora >= inicio:
        raise ValueError("el partido ya ha empezado: solo se puede guardar como --historica")
    return "antes_del_cierre" if corte and ahora < corte else "antes_del_partido"


def _terna(cuotas):
    return {s: round(cuotas[s] * 100, 1) for s in S} if cuotas else None


PRONOSTICOS = ("x", "sorpresa", "favorito_dudoso", "x_fija", "profunda")
CONFIANZAS = ("alta", "media", "baja")
# Condiciones de cada pregunta del pronostico de sorpresas: las MISMAS para las cuotas, el motor,
# el contexto y el ojeador, y siempre medidas con las cuotas (Codex, 23/12/2026: el ojeador podia
# dar como sorpresa el signo favorito y como 'favorito seguro' un equipo al 43 %).
UMBRAL_CON_DUENO = 0.45          # partido con dueno: su signo mas probable llega al 45 %
UMBRAL_SEGURO = 0.55             # favorito aparentemente seguro
UMBRAL_PROFUNDA = 0.20           # sorpresa profunda: un signo por debajo del 20 %


def elegible(pronostico, signo, q):
    """(True, None) si ese signo de ese partido vale para esa pregunta; si no, (False, motivo).
    q: la terna de las cuotas (0-1). signo: 1, X o 2; en 'favorito_dudoso' no se usa."""
    if not q or any(not isinstance(q.get(s), (int, float)) for s in ("1", "X", "2")):
        return False, "sin cuotas para comprobarlo"
    mas = max(("1", "X", "2"), key=lambda s: q[s])
    equipo = "1" if q["1"] >= q["2"] else "2"
    pc = lambda v: f"{round(v * 100)} %"
    if pronostico in ("x", "x_fija") and signo != "X":
        return False, "esa pregunta es de la X"
    if pronostico == "sorpresa":
        if q[mas] < UMBRAL_CON_DUENO:
            return False, f"el partido no tiene dueno (su signo mas probable esta al {pc(q[mas])}, hace falta el 45 %)"
        if signo == mas:
            return False, f"el {signo} es el signo favorito ({pc(q[mas])}): no es una sorpresa"
    if pronostico == "favorito_dudoso" and q[equipo] < UMBRAL_SEGURO:
        return False, f"el favorito esta al {pc(q[equipo])}: no es un favorito aparentemente seguro (hace falta el 55 %)"
    if pronostico == "x_fija" and q[mas] >= UMBRAL_CON_DUENO:
        return False, f"el partido tiene dueno (el {mas} al {pc(q[mas])}): una X fija solo se plantea donde ningun signo llega al 45 %"
    if pronostico == "profunda":
        if signo not in ("1", "X", "2"):
            return False, "hace falta un signo concreto"
        if q[signo] >= UMBRAL_PROFUNDA:
            return False, f"el {signo} esta al {pc(q[signo])}: no es una sorpresa profunda (por debajo del 20 %)"
    return True, None


def construir(partido, que_se_vio, fuente, ahora, corte, inicio, equipo=None, tipo="lectura_de_futbol", rotacion=None,
              signos="", observado_en=None, cuotas=None, fuente_cuotas=None, historica=False, evidencia=None,
              pronostico=None, confianza=None, disponibles=None):
    """Una observacion validada. 'observado_en' es la hora de la fuente o en que se vio (por
    defecto, ahora); 'registrado_en' la pone siempre el reloj. cuotas: terna 0-1 o None."""
    que_se_vio, fuente = str(que_se_vio or "").strip(), str(fuente or "").strip()
    if not que_se_vio or not fuente:
        raise ValueError("una observacion necesita que se vio y de que fuente sale")
    if equipo is not None and equipo not in EQUIPOS:
        raise ValueError(f"equipo debe ser uno de {EQUIPOS}")
    if tipo == "rotacion":
        rotacion = rotacion or "desconocida"        # sin confirmar = desconocida, nunca 'no rota'
        if rotacion not in ROTACIONES:
            raise ValueError(f"la rotacion debe ser una de {ROTACIONES}")
        if equipo is None:
            raise ValueError("una rotacion necesita el equipo que rota (local, visitante o ambos)")
    elif rotacion is not None:
        raise ValueError("el estado de rotacion solo va con el tipo 'rotacion'")
    pedidos = [c for c in str(signos or "").upper() if c not in " ,"]
    if any(c not in S for c in pedidos):
        raise ValueError("los signos sugeridos son 1, X y 2")
    if historica and not str(evidencia or "").strip():
        raise ValueError("una observacion historica necesita decir con que evidencia se reconstruye")
    # 23/12/2026: el pronostico del ojeador (sus tres X, sus tres sorpresas, el favorito que mas
    # duda, la X fija y las sorpresas profundas) es una observacion mas, con su grado de confianza.
    if pronostico is not None:
        if pronostico not in PRONOSTICOS:
            raise ValueError(f"el pronostico debe ser uno de {PRONOSTICOS}")
        if confianza not in CONFIANZAS:
            raise ValueError(f"un pronostico necesita su confianza: {CONFIANZAS}")
        if historica:
            raise ValueError("un pronostico guardado despues no es un pronostico")
        if pronostico in ("x", "x_fija") and pedidos != ["X"]:
            raise ValueError("ese pronostico es de la X: --signos X")
        if pronostico in ("sorpresa", "profunda") and len(pedidos) != 1:
            raise ValueError("ese pronostico es de UN signo concreto")
        if cuotas:        # con las cuotas del momento se comprueba ya; el contexto lo vuelve a mirar al guardar la foto
            vale, motivo = elegible(pronostico, pedidos[0] if pedidos else None, cuotas)
            if not vale:
                raise ValueError(f"no vale como '{pronostico}': {motivo}")
    elif confianza is not None:
        raise ValueError("la confianza solo va con un pronostico")
    # 23/12/2026 (Codex, caso Josh Campbell): un jugador que la fuente confirma DISPONIBLE. Se guarda
    # aparte del texto para que el contexto pueda enfrentarlo a una ausencia vista en un partido anterior.
    disponibles = [str(n).strip() for n in (disponibles or []) if str(n).strip()]
    if disponibles and equipo not in ("local", "visitante"):
        raise ValueError("un jugador disponible necesita su equipo (local o visitante)")
    if disponibles and historica:
        raise ValueError("una disponibilidad reconstruida despues no corrige nada")
    visto = observado_en or ahora
    if not historica and visto > ahora:
        raise ValueError("la hora en que se vio es posterior a la de ahora")
    momento = momento_de(ahora, corte, inicio, historica)
    obs = {
        "num": partido["num"], "partido": f"{partido.get('local')} - {partido.get('visitante')}",
        "equipo": equipo,
        "nombre_equipo": partido.get(equipo) if equipo in ("local", "visitante") else None,
        "tipo": tipo, "rotacion": rotacion, "que_se_vio": que_se_vio, "fuente": fuente,
        "signos_sugeridos": [s for s in S if s in pedidos],
        "observado_en": visto.replace(microsecond=0).isoformat(),
        "registrado_en": ahora.replace(microsecond=0).isoformat(),
        "momento": momento,
        "cuotas": _terna(cuotas), "fuente_cuotas": fuente_cuotas if cuotas else None,
    }
    if historica:
        obs["evidencia"] = str(evidencia).strip()
    if pronostico:
        obs["pronostico"], obs["confianza"] = pronostico, confianza
    if disponibles:
        obs["disponibles"] = disponibles
    clave = [obs[k] for k in ("num", "equipo", "tipo", "rotacion", "que_se_vio", "fuente", "signos_sugeridos")] + [historica]
    if pronostico:
        clave.append(pronostico)                    # las observaciones de antes conservan su identificador
    if disponibles:
        clave.append(disponibles)
    obs["id"] = f"P{obs['num']}-" + hashlib.sha256(json.dumps(clave, ensure_ascii=False).encode("utf-8")).hexdigest()[:8]
    return obs


def guardar(obs, temporada, jornada, corte=None, directorio=None):
    """Anade la observacion; nunca borra ni cambia las anteriores (si una rotacion anunciada se
    confirma, es otra observacion). Devuelve False si la misma ya estaba: vale la primera hora."""
    previas = cargar(temporada, jornada, directorio)
    if any(o["id"] == obs["id"] for o in previas):
        return False
    r = ruta(temporada, jornada, directorio)
    r.parent.mkdir(parents=True, exist_ok=True)
    datos = {"version": "1.0", "temporada": str(temporada), "jornada": jornada,
             "corte_utc": corte.isoformat() if corte else None,
             "aviso": "Solo archivo: no cambia probabilidades ni signos. Las de momento 'historica' se reconstruyeron despues y no miden.",
             "observaciones": previas + [obs]}
    r.write_text(json.dumps(datos, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return True


def relacionar(observaciones, signos, vara, umbral):
    """Las observaciones con lo que el boleto hizo con cada signo sugerido. 'en_la_lista' dice si
    el signo llega al umbral de la lista de alternativas; si no llega, aqui se conserva igual."""
    salida = []
    for o in observaciones:
        jugado, q = signos[o["num"] - 1], vara[o["num"] - 1]
        salida.append({**o, "signos": [{
            "signo": s, "cuota": round(q[s] * 100, 1) if q else None, "cubierto": s in jugado,
            "en_la_lista": bool(q) and s not in jugado and len(jugado) < 3 and q[s] >= umbral} for s in o["signos_sugeridos"]]})
    return salida
