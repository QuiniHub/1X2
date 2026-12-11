"""Horas de los partidos segun Losilla (11/12/2026).

La auditoria de Codex del 11/12 encontro Mallorca-Burgos (J29, P10) a las 16:30 en
data/jornadas/jornada_29.json; se juega a las 18:30 (Losilla, AS y ESPN). El calendario
de la jornada sale de otra pagina y nadie contrastaba sus horas. El estado embebido de
la pagina de boletos de Losilla trae la fecha y hora de cada partido en segundos Unix:
con eso se corrige el fichero de la jornada en cada ciclo.

Las horas leidas se guardan en data/memoria_ia/horarios_losilla.json: Losilla pasa a la
jornada siguiente en cuanto cierra la venta y, sin copia, el calendario volveria a pisar
la hora buena para los partidos del domingo.

Solo se toca una casilla si los DOS equipos coinciden con los de Losilla y la diferencia
es de menos de MARGEN_MAXIMO (si es mayor, lo mas probable es que sea otra jornada con el
mismo numero, de otra temporada).
"""
import json
from datetime import datetime, timedelta, timezone
from pathlib import Path

JORNADAS = Path(__file__).resolve().parent / "data" / "jornadas"
RUTA = Path(__file__).resolve().parent / "data" / "memoria_ia" / "horarios_losilla.json"
DIAS_VIGENTE = 4  # se siguen aplicando hasta 4 dias despues del ultimo partido guardado
MARGEN_MAXIMO = timedelta(days=4)

try:
    from zoneinfo import ZoneInfo
    TZ = ZoneInfo("Europe/Madrid")
except Exception:  # pragma: no cover
    TZ = timezone.utc


def _mismo_equipo(a, b):
    try:
        import cronologia_jornadas as cj
        if cj.mismo_equipo(a, b):
            return True
    except Exception:
        pass
    try:
        import ficha_europea as fe
        ka, kb = fe.clave_europea(a), fe.clave_europea(b)
        return bool(ka) and ka == kb
    except Exception:
        return False


def horarios_del_estado(estado):
    """(temporada 'AAAA_AAAA', jornada, {num: {local, visitante, inicio_utc}}) de la jornada
    que anuncia Losilla."""
    generales = (estado or {}).get("datosGeneralesQuiniela") or {}
    jornada, temporada = generales.get("jornada"), generales.get("temporada")
    bloque = (estado or {}).get(f"jornada_{jornada}_{temporada}") or {}
    partidos = {}
    for p in bloque.get("partidos") or []:
        try:
            num, segundos = int(p.get("num")), int(p.get("fecha"))
        except (TypeError, ValueError):
            continue
        if segundos > 0 and p.get("local") and p.get("visitante"):
            partidos[str(num)] = {"local": p["local"], "visitante": p["visitante"],
                                  "inicio_utc": datetime.fromtimestamp(segundos, timezone.utc).isoformat(timespec="seconds")}
    try:
        return f"{int(temporada) - 1}_{int(temporada)}", int(jornada), partidos
    except (TypeError, ValueError):
        return None, None, {}


def _cargar(ruta=None):
    try:
        return json.loads(Path(ruta or RUTA).read_text(encoding="utf-8"))
    except Exception:
        return {}


def registrar_desde_estado(estado, ahora=None, ruta=None):
    """Guarda las horas de la jornada anunciada. Devuelve True si cambio algo."""
    temporada, jornada, partidos = horarios_del_estado(estado)
    if not temporada or not partidos:
        return False
    datos = _cargar(ruta)
    previo = datos.setdefault(temporada, {}).get(str(jornada)) or {}
    if previo.get("partidos") == partidos:
        return False
    datos[temporada][str(jornada)] = {
        "leido_en": (ahora or datetime.now(timezone.utc)).isoformat(timespec="seconds"),
        "fuente": "eduardolosilla.es/quiniela/boletos (estado embebido)", "partidos": partidos}
    destino = Path(ruta or RUTA)
    destino.parent.mkdir(parents=True, exist_ok=True)
    destino.write_text(json.dumps(datos, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return True


def _inicio(partido):
    try:
        return datetime.strptime(f"{str(partido.get('fecha'))[:10]} {str(partido.get('hora') or '')[:5]}",
                                 "%Y-%m-%d %H:%M").replace(tzinfo=TZ)
    except ValueError:
        return None


def _corregir_fichero(ruta_jornada, partidos):
    try:
        datos = json.loads(ruta_jornada.read_text(encoding="utf-8"))
    except Exception:
        return []
    casillas = list(datos.get("partidos") or [])
    if isinstance(datos.get("pleno15"), dict):
        casillas.append(datos["pleno15"])
    cambios = []
    for p in casillas:
        dato = partidos.get(str(p.get("num")))
        if not dato or str(p.get("resultado") or "Pendiente") != "Pendiente":
            continue
        if not (_mismo_equipo(p.get("local"), dato["local"]) and _mismo_equipo(p.get("visitante"), dato["visitante"])):
            continue
        actual, real_local = _inicio(p), datetime.fromisoformat(dato["inicio_utc"]).astimezone(TZ)
        if actual is not None and (actual == real_local or abs(actual - real_local) > MARGEN_MAXIMO):
            continue
        antes = f"{p.get('fecha')} {p.get('hora')}"
        p["fecha"], p["hora"] = real_local.strftime("%Y-%m-%d"), real_local.strftime("%H:%M")
        p["hora_fuente"] = "losilla"
        cambios.append({"num": p.get("num"), "partido": f"{p.get('local')} - {p.get('visitante')}",
                        "antes": antes, "ahora": f"{p['fecha']} {p['hora']}"})
    if cambios:
        ruta_jornada.write_text(json.dumps(datos, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return cambios


def corregir_jornada(estado=None, directorio=None, ruta=None, ahora=None):
    """Guarda las horas que anuncia Losilla (si se le pasa el estado) y pone en los ficheros
    data/jornadas/jornada_N.json la fecha y hora guardadas donde difieren. Se aplican las
    jornadas guardadas cuyo ultimo partido es de hace menos de DIAS_VIGENTE dias.
    Devuelve la lista de cambios [{num, partido, antes, ahora}]."""
    ahora = ahora or datetime.now(timezone.utc)
    if estado:
        registrar_desde_estado(estado, ahora, ruta)
    cambios = []
    for jornadas in _cargar(ruta).values():
        for numero, bloque in (jornadas or {}).items():
            partidos = (bloque or {}).get("partidos") or {}
            try:
                ultimo = max(datetime.fromisoformat(p["inicio_utc"]) for p in partidos.values())
            except (ValueError, KeyError, TypeError):
                continue
            if ultimo < ahora - timedelta(days=DIAS_VIGENTE):
                continue
            cambios += _corregir_fichero(Path(directorio or JORNADAS) / f"jornada_{numero}.json", partidos)
    return cambios
