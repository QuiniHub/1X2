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
- Cada titular dice de que habla ('ambito', 22/12/2026): 'partido' si nombra a los dos
  equipos, 'equipo' si nombra a uno solo y 'otro_equipo' si ademas nombra a un equipo que
  no juega este partido (casi siempre la cronica de su ultimo encuentro; a veces un
  fichaje). Esos van al final y con el nombre del tercero en 'otros': la auditoria de
  Codex vio "Chelsea - Aston Villa" en la ficha del Aston Villa - Leeds y parecia una
  noticia de ese partido.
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
CLASIFICACIONES = ROOT / "data" / "clasificaciones_oficiales.json"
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
             "sociedad", "santander", "gijon", "coruna", "vallecano", "uniao", "escaldes", "town"}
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
    # "Villa" tambien es un apellido y una palabra corriente; "Dundee" a secas es el otro equipo.
    "aston villa": ["aston villa"], "dundee united": ["dundee united"],
}
# (frase buscada, palabra que pegada a ella, delante o detras, la descarta): "Leeds United"
# no es el Manchester United ni "Hull City" el Manchester City. Hasta el 22/12/2026 solo se
# tachaba la palabra de detras, asi que las parejas inglesas no hacian nada.
CHOQUES = [("real madrid", "television"), ("real madrid", "tv"), ("inter", "miami"), ("inter", "escaldes"), ("atletico", "baleares"), ("atletico", "mineiro"),
           ("sporting", "gijon"), ("united", "leeds"), ("united", "newcastle"), ("united", "dundee"), ("united", "sheffield"),
           ("united", "west ham"), ("city", "leicester"), ("city", "hull"), ("city", "coventry"), ("city", "stoke"),
           ("city", "norwich"), ("city", "swansea"), ("city", "cardiff"), ("city", "bristol"), ("city", "birmingham"),
           ("dundee", "united"), ("rangers", "park")]
AMBITOS = ("partido", "equipo", "otro_equipo")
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


def frase_que_nombra(titulo_norm, frases, titulo=""):
    """La frase con la que el titular nombra al equipo, o None."""
    for f in frases:
        # Se tacha solo la expresion que choca ("real madrid television", "inter miami",
        # "sporting de gijon") y se mira si el equipo sigue nombrado en el resto: asi un
        # titular sobre el Real Madrid con declaraciones a Real Madrid Television no se pierde.
        t = f" {titulo_norm} "
        for a, b in CHOQUES:
            if a == f:
                t = t.replace(f" {a} {b} ", " | ").replace(f" {a} de {b} ", " | ").replace(f" {b} {a} ", " | ")
        if f" {f} " not in t:
            continue
        if f in PALABRAS_CORRIENTES and not re.search("[a-záéíóúñ,] " + f.capitalize() + "(?![a-záéíóúñ])", str(titulo)):
            continue
        return f
    return None


def nombra(titulo_norm, frases, titulo=""):
    return frase_que_nombra(titulo_norm, frases, titulo) is not None


def _frases_por_seccion(equipo):
    return es_femenino(equipo), (frases_de_femenino(equipo) if es_femenino(equipo) else frases_de(equipo))


def otros_nombrados(titulo_norm, titulo, propios, resto, femenina):
    """Equipos conocidos, ajenos al partido, que el titular tambien nombra. Antes se tacha
    como nombra a los del partido: "Sporting de Portugal" no es tambien el Sporting de Gijon."""
    t = f" {titulo_norm} "
    usadas = sorted({f for _, ef, fr in propios if ef == femenina for f in fr if f" {f} " in t}, key=len, reverse=True)
    for f in usadas:
        t = t.replace(f" {f} ", " | ")
    t = t.strip()
    return [e for e, ef, fr in resto if ef == femenina and nombra(t, fr, titulo)]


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


def emparejar(noticias, partidos, ahora, ventana_horas=VENTANA_HORAS, conocidos=()):
    """{num: [titulares]} con lo publicado dentro de la ventana que nombra a un equipo del partido.
    'conocidos': mas equipos (los de la clasificacion) para reconocer al rival de otro partido."""
    limite = (ahora - timedelta(hours=ventana_horas)).isoformat(timespec="seconds")
    tope = ahora.astimezone(timezone.utc).isoformat(timespec="seconds")  # nada fechado en el futuro
    por_partido, vistos = {}, set()
    todos = {}
    for e in [x for p in partidos for x in (p.get("local"), p.get("visitante")) if x] + [x for x in conocidos if x]:
        todos.setdefault(normalizar(e), (e, *_frases_por_seccion(e)))
    for p in partidos:
        equipos = [(e, *_frases_por_seccion(e)) for e in (p.get("local"), p.get("visitante")) if e]
        propias = {f for _, _, fr in equipos for f in fr}
        # Un "conocido" que se nombra igual que un equipo del partido es el mismo equipo
        # con otro nombre ("FC Barcelona" y "Barcelona"), no un rival.
        resto = [x for clave, x in todos.items() if x[2] and not propias.intersection(x[2])]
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
            otros = otros_nombrados(tn, n["titulo"], equipos, resto, femenina)
            ambito = "partido" if len(quien) == 2 else ("otro_equipo" if otros else "equipo")
            filas.append({**n, "equipos": quien, "temas": temas_de(tn), "ambito": ambito, "otros": otros})
        filas = sorted(filas, key=lambda x: x["fecha"], reverse=True)
        filas = [f for f in filas if f["temas"]] + [f for f in filas if not f["temas"]]
        filas = sorted(filas, key=lambda x: AMBITOS.index(x["ambito"]))  # estable: conserva el orden de arriba
        if filas:
            por_partido[str(p.get("num"))] = filas[:MAX_POR_PARTIDO]
    return por_partido


def construir(prediccion, anterior=None, ahora=None, pedir=None, conocidos=()):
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
                 "puede colarse alguno de otro equipo. 'ambito' dice si el titular habla de este partido, "
                 "solo de uno de sus equipos o si nombra ademas a un tercero. No pesan en ninguna probabilidad."),
        "canales": canales,
        "partidos": emparejar(list(unicas.values()), partidos, ahora, conocidos=conocidos),
    }


def equipos_de_la_clasificacion(ruta=None):
    """Nombres de los equipos de Primera y Segunda, para reconocer al rival de otro partido."""
    try:
        datos = json.loads(Path(ruta or CLASIFICACIONES).read_text(encoding="utf-8"))
    except Exception:
        return []
    return [str(f.get("equipo")) for liga in ("primera", "segunda") for f in datos.get(liga) or []
            if isinstance(f, dict) and f.get("equipo")]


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
    datos = construir(prediccion, anterior, conocidos=equipos_de_la_clasificacion())
    if not any(c["estado"] == "ok" for c in datos["canales"]) and anterior:
        print("Ultima hora: ningun canal ha respondido; se conserva el fichero anterior.")
        return 0
    SALIDA.write_text(json.dumps(datos, ensure_ascii=False, indent=1) + "\n", encoding="utf-8", newline="\n")
    print(f"Ultima hora J{datos['jornada']}: {sum(len(v) for v in datos['partidos'].values())} titulares en "
          f"{len(datos['partidos'])} partidos; canales ok {sum(c['estado'] == 'ok' for c in datos['canales'])} de {len(datos['canales'])}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
