"""Ultima hora por partido (10/12/2026).

Titulares recientes de los canales RSS gratuitos de AS y Mundo Deportivo que nombran a
uno de los equipos de la jornada. Sale en la tarjeta "A por 14" junto a cada partido.

Que es y que no es:
- Es el titular, la hora, el medio y el enlace. No se copia el texto de la noticia.
- El emparejado es por nombre del equipo en el titular: puede colarse algun titular de
  otro equipo de nombre parecido. Por eso se ensena el titular entero y no una conclusion.
- No pesa en ninguna probabilidad. No sustituye al parte medico ni a la convocatoria.
- Los titulares ya vistos se conservan mientras sigan dentro de la ventana, para que uno
  leido por la manana no desaparezca por la tarde cuando el canal ya no lo trae.
"""
import json
import re
import unicodedata
import xml.etree.ElementTree as ET
from datetime import datetime, timedelta, timezone
from email.utils import parsedate_to_datetime
from pathlib import Path

import requests

ROOT = Path(__file__).resolve().parent
PREDICCION = ROOT / "data" / "predicciones" / "ultima_prediccion.json"
SALIDA = ROOT / "data" / "memoria_ia" / "ultima_hora.json"
CABECERAS = {"User-Agent": "quiniela-ia-pipeline/1.0 (python-requests)"}
VENTANA_HORAS = 72
MAX_POR_PARTIDO = 8
_AS = "https://feeds.as.com/mrss-s/pages/as/site/as.com/section/futbol/subsection/"
CANALES = [
    ("AS", _AS + "primera/"), ("AS", _AS + "segunda/"), ("AS", _AS + "champions/"),
    ("AS", _AS + "uefa/"), ("AS", _AS + "copa_del_rey/"),
    ("Mundo Deportivo", "https://www.mundodeportivo.com/rss/futbol.xml"),
]
# Futbol femenino (11/12/2026, Marc: "todo lo que ayude a predecir mas y mejor"): los partidos
# de Liga F de la quiniela no tenian ni un titular, porque los canales de arriba son de
# futbol masculino. Estos dos son solo de femenino y solo se cruzan con los equipos '(F)'.
CANALES_FEMENINO = [
    ("AS", _AS + "femenino/"),
    ("Marca", "https://e00-marca.uecdn.es/rss/futbol/futbol-femenino.xml"),
]
TEMAS = {
    "bajas": ["lesion", "lesionado", "baja ", "bajas", "rotura", "parte medico", "enfermeria", "sancion", "sancionado",
              "expulsion", "se pierde", "descartado", "no viaja", "fuera de la lista"],
    "dudas": ["duda", "tocado", "molestias", "al margen", "no entrena", "pendiente de"],
    "altas": ["recuperado", "vuelve", "regresa", "alta medica", "reaparece", "entra en la lista"],
    "alineacion": ["alineacion", "once", "convocatoria", "rotacion", "rotaciones", "descanso", "suplente"],
    "banquillo": ["destituido", "destitucion", "cese", "cesado", "dimite", "dimision", "ultimatum", "nuevo entrenador",
                  "interino", "en la cuerda floja"],
}
ADORNOS = {"fc", "cf", "cd", "sd", "ud", "rc", "rcd", "ca", "sc", "sk", "fk", "fa", "afc", "club", "de", "del", "la",
           "el", "futbol", "balompie", "1907", "d"}
# Palabras que solas no identifican a un equipo.
GENERICAS = {"real", "madrid", "manchester", "milan", "inter", "sporting", "atletico", "athletic", "racing", "deportivo",
             "union", "city", "united", "borussia", "paris", "saint", "germain", "lisboa", "portugal", "barcelona",
             "sociedad", "santander", "gijon", "coruna", "vallecano", "uniao", "escaldes"}
# Como llama la prensa a algunos equipos (clave: nombre sin adornos).
ALIAS = {
    "atletico madrid": ["atletico de madrid", "atletico", "atleti"], "real madrid": ["real madrid"],
    "barcelona": ["barcelona", "barca"], "real sociedad": ["real sociedad"], "athletic": ["athletic"],
    "inter milan": ["inter de milan", "inter"], "paris saint germain": ["psg", "paris saint germain"],
    "manchester united": ["manchester united", "united"], "manchester city": ["manchester city", "city"],
    "sporting lisboa": ["sporting de portugal", "sporting de lisboa", "sporting cp"],
    "sporting portugal": ["sporting de portugal", "sporting de lisboa", "sporting cp"],
    "b munich": ["bayern"], "b dortmund": ["dortmund"], "real sporting gijon": ["sporting de gijon", "sporting"],
    "real racing santander": ["racing de santander", "racing"], "deportivo coruna": ["deportivo", "depor"],
    "rayo vallecano madrid": ["rayo"], "inter escaldes": ["inter escaldes", "inter d escaldes", "inter club d escaldes"],
    "uniao torreense": ["torreense"], "espanyol barcelona": ["espanyol"], "deportivo alaves": ["alaves"],
    "marseille": ["marsella", "marseille", "olympique de marsella"], "napoles": ["napoles", "napoli"],
}
# (frase buscada, palabra que si aparece en el titular lo descarta para esa frase)
CHOQUES = [("real madrid", "television"), ("real madrid", "tv"), ("inter", "miami"), ("inter", "escaldes"), ("atletico", "baleares"), ("atletico", "mineiro"),
           ("sporting", "gijon"), ("united", "leeds"), ("united", "newcastle"), ("city", "leicester")]
# Nombres de equipo que tambien son una palabra corriente: solo valen escritos con mayuscula
# y sin ser la primera palabra del titular ("creen en De Jong como central" no es el Como).
PALABRAS_CORRIENTES = {"como"}
OTRO_EQUIPO = ("femenino", "femenina", "liga f", "juvenil", "filial", "cadete", "futbol sala", "baloncesto")
OTRO_EQUIPO_FEMENINO = ("juvenil", "filial", "cadete", "futbol sala", "baloncesto")


def normalizar(texto):
    t = str(texto or "").lower().replace("ø", "o")
    t = unicodedata.normalize("NFD", t)
    t = "".join(c for c in t if unicodedata.category(c) != "Mn")
    return " ".join(re.sub(r"[^a-z0-9]+", " ", t).split())


def frases_de(equipo):
    """Frases (normalizadas) con las que la prensa nombra al equipo."""
    # Femeninos ('(F)', sufijo 'W') y filiales: los canales son de futbol masculino de
    # primer equipo y el titular casaria con el homonimo (auditoria de Codex 10/12/2026).
    if re.search(r"\(f\)|\bw$|\bb$|\bii$", str(equipo).strip(), re.I):
        return []
    base = " ".join(x for x in normalizar(str(equipo).replace("Man.", "Manchester ")).split() if x not in ADORNOS)
    if not base:
        return []
    frases = list(ALIAS.get(base, []))
    if not frases:
        frases = [base] + [x for x in base.split() if x not in GENERICAS and len(x) >= 4 and len(base.split()) > 1]
    return list(dict.fromkeys(frases))


def es_femenino(equipo):
    return bool(re.search(r"\(f\)", str(equipo or ""), re.I))


def frases_de_femenino(equipo):
    """Frases para un equipo '(F)': las del nombre sin la marca. Solo se usan contra los
    canales de futbol femenino, asi que no hay cruce con el homonimo masculino."""
    if not es_femenino(equipo):
        return []
    base = re.sub(r"\(f\)", " ", str(equipo), flags=re.I).replace("At.", "Atletico ")
    return frases_de(base)


def nombra(titulo_norm, frases, titulo=""):
    for f in frases:
        # Se tacha solo la expresion que choca ("real madrid television", "inter miami",
        # "sporting de gijon") y se mira si el equipo sigue nombrado en el resto: asi un
        # titular sobre el Real Madrid con declaraciones a Real Madrid Television no se pierde.
        t = f" {titulo_norm} "
        for a, b in CHOQUES:
            if a == f:
                t = t.replace(f" {a} {b} ", " | ").replace(f" {a} de {b} ", " | ")
        if f" {f} " not in t:
            continue
        if f in PALABRAS_CORRIENTES and not re.search("[a-záéíóúñ,] " + f.capitalize() + "(?![a-záéíóúñ])", str(titulo)):
            continue
        return True
    return False


def temas_de(titulo_norm):
    t = f" {titulo_norm} "
    return [tema for tema, claves in TEMAS.items() if any(f" {c}" in t for c in claves)]


def leer_canal(fuente, url, pedir=None):
    """[{titulo, url, fecha (ISO UTC), fuente}] de un canal RSS."""
    texto = pedir(url) if pedir else requests.get(url, headers=CABECERAS, timeout=20).content
    salida = []
    for item in ET.fromstring(texto).iter("item"):
        titulo = " ".join((item.findtext("title") or "").split())
        enlace = (item.findtext("link") or "").strip()
        try:
            fecha = parsedate_to_datetime((item.findtext("pubDate") or "").strip())
        except Exception:
            continue
        if fecha.tzinfo is None:
            fecha = fecha.replace(tzinfo=timezone.utc)
        if titulo and enlace.startswith("http"):
            salida.append({"titulo": titulo, "url": enlace, "fuente": fuente,
                           "fecha": fecha.astimezone(timezone.utc).isoformat(timespec="seconds")})
    return salida


def emparejar(noticias, partidos, ahora, ventana_horas=VENTANA_HORAS):
    """{num: [titulares]} con lo publicado dentro de la ventana que nombra a un equipo del partido."""
    limite = (ahora - timedelta(hours=ventana_horas)).isoformat(timespec="seconds")
    tope = ahora.astimezone(timezone.utc).isoformat(timespec="seconds")  # nada fechado en el futuro
    por_partido, vistos = {}, set()
    for p in partidos:
        equipos = [(e, es_femenino(e), frases_de_femenino(e) if es_femenino(e) else frases_de(e))
                   for e in (p.get("local"), p.get("visitante")) if e]
        filas = []
        for n in noticias:
            tn = normalizar(n["titulo"])
            femenina = n.get("seccion") == "femenino"
            if n["fecha"] < limite or n["fecha"] > tope or any(m in f" {tn} " for m in (OTRO_EQUIPO_FEMENINO if femenina else OTRO_EQUIPO)):
                continue
            # Cada noticia solo vale para equipos de su seccion: la del canal femenino para
            # los '(F)' y el resto para los masculinos.
            quien = [e for e, ef, fr in equipos if ef == femenina and nombra(tn, fr, n["titulo"])]
            if not quien or (p.get("num"), tn) in vistos:
                continue
            vistos.add((p.get("num"), tn))
            filas.append({**n, "equipos": quien, "temas": temas_de(tn)})
        filas = sorted(filas, key=lambda x: x["fecha"], reverse=True)
        filas = [f for f in filas if f["temas"]] + [f for f in filas if not f["temas"]]
        if filas:
            por_partido[str(p.get("num"))] = filas[:MAX_POR_PARTIDO]
    return por_partido


def construir(prediccion, anterior=None, ahora=None, pedir=None):
    ahora = ahora or datetime.now(timezone.utc)
    partidos = [p for p in prediccion.get("partidos") or [] if isinstance(p.get("num"), int)]
    pleno = prediccion.get("pleno15") or prediccion.get("pleno_al_15")
    if isinstance(pleno, dict) and pleno.get("local"):
        partidos = [p for p in partidos if p["num"] <= 14] + [{**pleno, "num": 15}]
    noticias, canales = [], []
    hay_femenino = any(es_femenino(p.get("local")) or es_femenino(p.get("visitante")) for p in partidos)
    lista = [(f, u, None) for f, u in CANALES] + ([(f, u, "femenino") for f, u in CANALES_FEMENINO] if hay_femenino else [])
    for fuente, url, seccion in lista:
        ficha = {"fuente": fuente, "url": url, **({"seccion": seccion} if seccion else {})}
        try:
            leidas = leer_canal(fuente, url, pedir)
            if seccion:
                leidas = [{**x, "seccion": seccion} for x in leidas]
            noticias.extend(leidas)
            canales.append({**ficha, "estado": "ok", "titulares": len(leidas)})
        except Exception as e:
            canales.append({**ficha, "estado": f"fallo: {type(e).__name__}", "titulares": 0})
    if anterior and anterior.get("jornada") == prediccion.get("jornada"):
        for filas in (anterior.get("partidos") or {}).values():
            noticias.extend({k: f[k] for k in ("titulo", "url", "fuente", "fecha", "seccion") if k in f} for f in filas)
    unicas = {n["url"]: n for n in noticias}
    return {
        "jornada": prediccion.get("jornada"),
        "generado_en": ahora.isoformat(timespec="seconds"),
        "ventana_horas": VENTANA_HORAS,
        "nota": ("Titulares de AS y Mundo Deportivo que nombran a un equipo del partido (para los equipos '(F)', "
                 "de los canales de futbol femenino de AS y Marca). Emparejado por nombre: "
                 "puede colarse alguno de otro equipo. No pesan en ninguna probabilidad."),
        "canales": canales,
        "partidos": emparejar(list(unicas.values()), partidos, ahora),
    }


def main():
    try:
        prediccion = json.loads(PREDICCION.read_text(encoding="utf-8"))
    except Exception:
        print("Ultima hora: sin prediccion, no se hace nada.")
        return 0
    try:
        anterior = json.loads(SALIDA.read_text(encoding="utf-8"))
    except Exception:
        anterior = None
    datos = construir(prediccion, anterior)
    if not any(c["estado"] == "ok" for c in datos["canales"]) and anterior:
        print("Ultima hora: ningun canal ha respondido; se conserva el fichero anterior.")
        return 0
    SALIDA.write_text(json.dumps(datos, ensure_ascii=False, indent=1) + "\n", encoding="utf-8", newline="\n")
    print(f"Ultima hora J{datos['jornada']}: {sum(len(v) for v in datos['partidos'].values())} titulares en "
          f"{len(datos['partidos'])} partidos; canales ok {sum(c['estado'] == 'ok' for c in datos['canales'])} de {len(datos['canales'])}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
