"""Hora de cierre de ventas de cada jornada (10/12/2026).

Marc, 10/12/2026: "tu puedes acceder a Losilla y ver esa info". La pagina de boletos de
Losilla trae en su estado embebido (datosGeneralesQuiniela) cuando cierra la venta para
particulares y para penas DNP, en segundos Unix. Se guarda por jornada porque Losilla
pasa a la jornada siguiente en cuanto cierra y el dato ya no se puede volver a leer.

Para que sirve: es el corte de verdad de "lo que se podia jugar". Hasta ahora el corte
era el primer partido, y las ventas cierran antes (J29: una hora antes). Lo usan la foto
pre-cierre, las cuotas de referencia del boleto de la meta y el marcador.
"""
import json
from datetime import datetime, timedelta, timezone
from pathlib import Path

RUTA = Path(__file__).resolve().parent / "data" / "memoria_ia" / "cierres_ventas.json"
MARGEN_MAXIMO = timedelta(hours=36)  # un cierre a mas de dia y medio del primer partido no es de esa jornada


def _cargar(ruta=None):
    try:
        return json.loads(Path(ruta or RUTA).read_text(encoding="utf-8"))
    except Exception:
        return {}


def _iso(segundos):
    try:
        s = int(segundos)
    except (TypeError, ValueError):
        return None
    return datetime.fromtimestamp(s, timezone.utc).isoformat(timespec="seconds") if s > 0 else None


def temporada_de_losilla(temporada):
    """Losilla llama 2027 a la temporada 2026/2027."""
    try:
        return f"{int(temporada) - 1}_{int(temporada)}"
    except (TypeError, ValueError):
        return None


def registrar_desde_estado(estado, ahora=None, ruta=None):
    """Guarda el cierre de la jornada que anuncia Losilla. Devuelve 'nuevo', 'sin_cambios' o 'sin_datos'."""
    datos = (estado or {}).get("datosGeneralesQuiniela") or {}
    temporada = temporada_de_losilla(datos.get("temporada"))
    particulares = _iso(datos.get("cierreParticulares") or datos.get("fechaFinApuestas"))
    try:
        jornada = int(datos.get("jornada"))
    except (TypeError, ValueError):
        jornada = None
    if not temporada or not jornada or not particulares:
        return "sin_datos"
    todo = _cargar(ruta)
    previo = (todo.get(temporada) or {}).get(str(jornada)) or {}
    nuevo = {"particulares": particulares, "penas_dnp": _iso(datos.get("cierreDnp") or datos.get("fechaFinPenas"))}
    if {k: previo.get(k) for k in nuevo} == nuevo:
        return "sin_cambios"
    ahora = ahora or datetime.now(timezone.utc)
    todo.setdefault(temporada, {})[str(jornada)] = {**nuevo, "leido_en": ahora.isoformat(timespec="seconds"),
                                                    "fuente": "eduardolosilla.es/quiniela/boletos (estado embebido)"}
    destino = Path(ruta or RUTA)
    destino.parent.mkdir(parents=True, exist_ok=True)
    destino.write_text(json.dumps(todo, ensure_ascii=False, indent=1, sort_keys=True) + "\n", encoding="utf-8", newline="\n")
    return "nuevo"


def cierre_de(jornada, inicio, ruta=None):
    """Cierre de ventas para particulares (datetime UTC) de la jornada cuyo primer partido
    es 'inicio', o None. Solo vale si cae ANTES del primer partido y a menos de dia y medio:
    asi no se cuela el cierre de la jornada del mismo numero de otra temporada."""
    if inicio is None:
        return None
    if inicio.tzinfo is None:
        inicio = inicio.replace(tzinfo=timezone.utc)
    local = inicio.astimezone(timezone.utc)
    ano = local.year if local.month >= 7 else local.year - 1
    fila = (_cargar(ruta).get(f"{ano}_{ano + 1}") or {}).get(str(jornada)) or {}
    try:
        cierre = datetime.fromisoformat(str(fila.get("particulares")))
    except (TypeError, ValueError):
        return None
    return cierre if timedelta(0) <= inicio - cierre <= MARGEN_MAXIMO else None


def corte(jornada, inicio, ruta=None):
    """El momento a partir del cual ya no se puede jugar: el cierre de ventas si se conoce,
    y si no el primer partido."""
    return cierre_de(jornada, inicio, ruta) or inicio
