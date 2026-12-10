"""Capturas fechadas del mercado por jornada (auditoria externa del 09/12/2026).

Hasta ahora solo se guardaba la ULTIMA lectura de Losilla por jornada, sin
saber si era de antes o de despues del cierre, y con el "mercado" ya mezclado
(media de tecnicos, quinielista, LAE y real). Este modulo guarda, sin mezclar
y con su hora, cada lectura distinta:

    data/memoria_ia/capturas_mercado/<temporada>/jornada_<N>.json
    {"jornada": N, "temporada": "2026_2027",
     "capturas": [{"capturado_en": ISO-UTC,
                   "partidos": [{"num", "local", "visitante",
                                 "real": {1,X,2},        # cuotas (Betfair/casas, segun Losilla)
                                 "lae": {1,X,2},         # lo que juega la masa en LAE
                                 "quinielista": {1,X,2}, # lo que juegan los usuarios de Losilla
                                 "tecnicos": {1,X,2}}]}]}

Solo se anade una captura si algun porcentaje cambio respecto a la ultima.
Es un registro: no lo lee el motor. Sirve para medir contra cuotas puras al
mismo corte (captura_al_corte) y para ver el movimiento antes del cierre.
"""
import json
import math
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent
DIRECTORIO = ROOT / "data" / "memoria_ia" / "capturas_mercado"
FUENTES = ("real", "lae", "quinielista", "tecnicos")
SIGNOS = ("1", "X", "2")


def temporada_de(momento):
    """'2026_2027' para cualquier fecha entre el 1 de agosto de 2026 y el 31 de julio de 2027."""
    inicio = momento.year if momento.month >= 8 else momento.year - 1
    return f"{inicio}_{inicio + 1}"


def _parsear(iso):
    try:
        d = datetime.fromisoformat(str(iso).replace("Z", "+00:00"))
    except (TypeError, ValueError):
        return None
    return d if d.tzinfo else d.replace(tzinfo=timezone.utc)


def _terna(valor):
    if not isinstance(valor, dict):
        return None
    try:
        t = {s: float(valor[s]) for s in SIGNOS}
    except (KeyError, TypeError, ValueError):
        return None
    # porcentajes finitos, no negativos y que sumen ~100 (Losilla redondea a enteros)
    if not all(math.isfinite(v) and v >= 0 for v in t.values()) or not 90 <= sum(t.values()) <= 110:
        return None
    return t


def partidos_de_captura(probabilidades):
    """Extrae de un bloque 'probabilidades' de fuente_losilla las ternas sin mezclar."""
    salida = []
    bloque = probabilidades or {}
    for p in bloque.get("partidos_1x2") or bloque.get("partidos") or []:
        detalle = p.get("fuentes_detalle") or {}
        fila = {f: _terna(detalle.get(f)) for f in FUENTES}
        if not any(fila.values()):
            continue
        try:
            num = int(p.get("numero"))
        except (TypeError, ValueError):
            continue
        if not 1 <= num <= 14:
            continue
        salida.append({"num": num, "local": p.get("local"), "visitante": p.get("visitante"),
                       **{f: v for f, v in fila.items() if v}})
    return sorted(salida, key=lambda x: x["num"])


def ruta(temporada, jornada, directorio=None):
    return Path(directorio or DIRECTORIO) / temporada / f"jornada_{int(jornada)}.json"


def registrar_captura(probabilidades, ahora=None, directorio=None):
    """Anade la lectura actual si cambio. Devuelve 'nueva', 'sin_cambios' o 'sin_datos'."""
    partidos = partidos_de_captura(probabilidades)
    try:
        jornada = int((probabilidades or {}).get("jornada"))
    except (TypeError, ValueError):
        return "sin_datos"
    if not partidos:
        return "sin_datos"
    ahora = ahora or _parsear((probabilidades or {}).get("extraido_en")) or datetime.now(timezone.utc)
    if ahora.tzinfo is None:
        ahora = ahora.replace(tzinfo=timezone.utc)
    destino = ruta(temporada_de(ahora), jornada, directorio)
    datos = {"jornada": jornada, "temporada": temporada_de(ahora), "capturas": []}
    if destino.exists():
        try:
            previo = json.loads(destino.read_text(encoding="utf-8"))
            if isinstance(previo, dict) and isinstance(previo.get("capturas"), list):
                datos = previo
        except (OSError, ValueError):
            pass  # fichero ilegible: se empieza de nuevo antes que perder la captura
    if datos["capturas"] and datos["capturas"][-1].get("partidos") == partidos:
        return "sin_cambios"
    datos["capturas"].append({"capturado_en": ahora.astimezone(timezone.utc).isoformat(),
                              "partidos": partidos})
    destino.parent.mkdir(parents=True, exist_ok=True)
    destino.write_text(json.dumps(datos, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    return "nueva"


def captura_al_corte(temporada, jornada, corte, directorio=None):
    """Ultima captura con hora ANTERIOR O IGUAL al corte (datetime o ISO). None si no hay."""
    corte = corte if isinstance(corte, datetime) else _parsear(corte)
    if corte is not None and corte.tzinfo is None:
        corte = corte.replace(tzinfo=timezone.utc)
    destino = ruta(temporada, jornada, directorio)
    if corte is None or not destino.exists():
        return None
    try:
        capturas = json.loads(destino.read_text(encoding="utf-8")).get("capturas") or []
    except (OSError, ValueError):
        return None
    elegibles = [c for c in capturas if (_parsear(c.get("capturado_en")) or corte.max.replace(tzinfo=timezone.utc)) <= corte]
    return max(elegibles, key=lambda c: _parsear(c["capturado_en"])) if elegibles else None


def ternas_al_corte(temporada, jornada, corte, fuente="real", directorio=None, validar=None):
    """Por partido, la ultima terna de UNA fuente anterior o igual al corte, con su hora.

    A diferencia de captura_al_corte, una lectura posterior que no traiga esa fuente
    no tapa la ultima valida. Devuelve {num: {"terna": {...}, "capturado_en": ISO}}.

    'validar(num, local, visitante)' (opcional): solo cuentan las ternas cuyo partido
    pasa esa comprobacion. Revision de Codex 10/12/2026: una lectura parcial posterior
    con otro rival en la casilla 1 pisaba la terna buena y cambiaba el boleto.
    """
    corte = corte if isinstance(corte, datetime) else _parsear(corte)
    destino = ruta(temporada, jornada, directorio)
    if corte is None or not destino.exists():
        return {}
    if corte.tzinfo is None:
        corte = corte.replace(tzinfo=timezone.utc)
    try:
        capturas = json.loads(destino.read_text(encoding="utf-8")).get("capturas") or []
    except (OSError, ValueError):
        return {}
    salida = {}
    for c in sorted(capturas, key=lambda c: str(c.get("capturado_en"))):
        hora = _parsear(c.get("capturado_en"))
        if hora is None or hora > corte:
            continue
        for p in c.get("partidos") or []:
            if p.get(fuente) and (validar is None or validar(p.get("num"), p.get("local"), p.get("visitante"))):
                salida[p["num"]] = {"terna": p[fuente], "capturado_en": c["capturado_en"],
                                    "local": p.get("local"), "visitante": p.get("visitante")}
    return salida
