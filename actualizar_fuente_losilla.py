"""Scraper principal de EduardoLosilla.es y La Bruja de Oro para alimentar la memoria IA.

Extrae, de forma defensiva, probabilidades, cuotas, escrutinio y
clasificaciones publicadas en fuentes externas. En probabilidades incluye los
14 partidos 1/X/2 y el Pleno al 15 con porcentajes de goles 0/1/2/M para cada
equipo. Si una web falla o cambia su HTML, el script no detiene el flujo:
conserva el ultimo dato local valido en data/memoria_ia/fuente_losilla.json y
deja avisos en la salida.

El escrutinio se guarda como historico acumulado bajo claves jornada_XX para
no perder jornadas anteriores.
"""

import json
import re
import unicodedata
from datetime import datetime, timezone
from pathlib import Path

import requests
from bs4 import BeautifulSoup


ROOT = Path(__file__).resolve().parent
SALIDA = ROOT / "data" / "memoria_ia" / "fuente_losilla.json"

BASE = "https://www.eduardolosilla.es"
URL_BOLETOS = f"{BASE}/quiniela/boletos"
URL_CUOTAS = f"{BASE}/quiniela/ayudas/cuotas"
URL_CLASIFICACION = f"{BASE}/quiniela/ayudas/clasificacion"
URL_ESCRUTINIO = f"{BASE}/quiniela/ayudas/escrutinio/jornada_{{jornada}}"
URL_BRUJA_PREMIOS = "https://www.labrujadeoro.es/quiniela-premios.htm"

TIMEOUT = 10
HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0 Safari/537.36"
    ),
    "Accept-Language": "es-ES,es;q=0.9,en;q=0.8",
}

LABELS_NO_EQUIPO = {
    "0",
    "1",
    "x",
    "2",
    "m",
    "prob",
    "probabilidad",
    "probabilidades",
    "porcentaje",
    "porcentajes",
    "% prob",
    "local",
    "visitante",
    "equipo",
    "equipos",
    "partido",
    "pleno",
    "pleno al 15",
    "goles",
}

CATEGORIAS_ESCRUTINIO = ("15", "14", "13", "12", "11", "10", "elige8")
NOMBRES_CATEGORIA = {
    "15": "Pleno al 15",
    "14": "14 Aciertos",
    "13": "13 Aciertos",
    "12": "12 Aciertos",
    "11": "11 Aciertos",
    "10": "10 Aciertos",
    "elige8": "Elige 8 (8 Ac)",
}
CLAVES_PREMIO = {
    "15": "premio_pleno_al_15",
    "14": "premio_14",
    "13": "premio_13",
    "12": "premio_12",
    "11": "premio_11",
    "10": "premio_10",
    "elige8": "premio_elige8",
}


def ahora_iso():
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def cargar_json(path, defecto=None):
    if defecto is None:
        defecto = {}
    path = Path(path)
    if not path.exists():
        return defecto
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except Exception:
        return defecto


def guardar_json(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def normalizar_texto(texto):
    texto = str(texto or "").replace("\xa0", " ")
    texto = unicodedata.normalize("NFKC", texto)
    return " ".join(texto.split())


def normalizar_clave(texto):
    texto = normalizar_texto(texto).lower()
    texto = unicodedata.normalize("NFD", texto)
    texto = "".join(c for c in texto if unicodedata.category(c) != "Mn")
    texto = re.sub(r"[^a-z0-9%]+", " ", texto)
    return " ".join(texto.split()).strip()


def numero(valor):
    if valor is None:
        return None
    texto = normalizar_texto(valor)
    texto = texto.replace("%", "").replace("€", "")
    texto = re.sub(r"[^0-9,.-]", "", texto)
    if "," in texto:
        texto = texto.replace(".", "").replace(",", ".")
    elif texto.count(".") > 1:
        texto = texto.replace(".", "")
    texto = texto.strip()
    if not texto or texto in {"-", ".", "-."}:
        return None
    try:
        return float(texto)
    except ValueError:
        return None


def entero(valor):
    n = numero(valor)
    return int(n) if n is not None else None


# Cabeceras de la ultima respuesta de cada URL (23/12/2026): la pagina pasa por una cache de
# Cloudflare (10 minutos, y hasta 24 horas si el origen falla). Se guardan con la captura para
# poder saber, cuando la columna de cuotas salta, si la respuesta venia de cache y de cuando era.
CABECERAS_DE_LA_RESPUESTA = {}
CABECERAS_QUE_SE_GUARDAN = ("date", "age", "cf-cache-status", "etag", "cf-ray")


def descargar(url):
    respuesta = requests.get(url, headers=HEADERS, timeout=TIMEOUT)
    respuesta.raise_for_status()
    try:
        CABECERAS_DE_LA_RESPUESTA[url] = {k.lower(): str(v)[:80] for k, v in respuesta.headers.items()
                                          if k.lower() in CABECERAS_QUE_SE_GUARDAN}
    except Exception:
        CABECERAS_DE_LA_RESPUESTA.pop(url, None)
    if not respuesta.encoding or respuesta.encoding.lower() == "iso-8859-1":
        respuesta.encoding = respuesta.apparent_encoding or "utf-8"
    return respuesta.text


def soup_de(html):
    soup = BeautifulSoup(html, "html.parser")
    for tag in soup(["script", "style", "noscript"]):
        tag.decompose()
    return soup


ESTADO_EMBEBIDO_PATRON = re.compile(
    r'<script id="eduardo-losilla-state"[^>]*>(.*?)</script>', re.S
)


def extraer_estado_embebido(html):
    """eduardolosilla.es es una SPA de Angular: la parrilla de partidos y los
    porcentajes de la pagina de boletos se pintan enteramente en cliente, asi
    que un scraper de HTML estatico nunca ve esas filas. Pero el propio
    servidor incrusta el estado inicial (equipos, jornada, porcentajes
    jugados/LAE/probables...) en un <script id="eduardo-losilla-state"> como
    JSON, con un escapado minimo propio (&q; -> ", &l; -> <, &g; -> >,
    &a; -> &) en vez de las entidades HTML estandar. Leer este bloque
    directamente es mucho mas fiable que raspar el DOM renderizado.
    """
    if not html:
        return None
    m = ESTADO_EMBEBIDO_PATRON.search(html)
    if not m:
        return None
    bruto = m.group(1)
    decodificado = (
        bruto.replace("&q;", '"').replace("&l;", "<").replace("&g;", ">").replace("&a;", "&")
    )
    try:
        return json.loads(decodificado)
    except (json.JSONDecodeError, ValueError):
        return None


def jornada_y_temporada_activas(estado):
    datos = (estado or {}).get("datosGeneralesQuiniela") or {}
    jornada = entero(datos.get("jornada"))
    temporada = entero(datos.get("temporada"))
    if not jornada or not temporada:
        return None, None
    return jornada, temporada


URL_API = "https://api.eduardolosilla.es"
_RESPALDO_API = {}


def descargar_json(url, parametros=None):
    respuesta = requests.get(url, params=parametros, headers=HEADERS, timeout=TIMEOUT)
    respuesta.raise_for_status()
    return respuesta.json()


def estado_desde_api():
    """Respaldo del estado embebido (28/12/2026). Desde el 27/12/2026 la pagina de boletos
    incrusta el bloque vacio ('{}') y es el navegador quien pide los datos a
    api.eduardolosilla.es: el lector se quedo sin jornada, sin porcentajes y sin capturas
    de la J33 aunque Losilla ya los publicaba. Se piden las tres mismas respuestas que pide
    la pagina y se devuelven con las claves que tenia el estado embebido, para que el resto
    del lector no cambie. Una sola lectura por ejecucion."""
    if "estado" in _RESPALDO_API:
        return _RESPALDO_API["estado"]
    generales = descargar_json(f"{URL_API}/datosGeneralesJornada")
    estado = None
    if isinstance(generales, dict):
        jornada, temporada = entero(generales.get("jornada")), entero(generales.get("temporada"))
        if jornada and temporada:
            estado = {"datosGeneralesQuiniela": generales}
            for clave, ruta, parametros in (
                (f"jornada_{jornada}_{temporada}", "/jornada", {"jornada": jornada, "temporada": temporada}),
                (f"probabilidades_{jornada}_{temporada}", "/probabilidades",
                 {"num_jornada": jornada, "num_temporada": temporada}),
            ):
                try:
                    bloque = descargar_json(f"{URL_API}{ruta}", parametros)
                except Exception as exc:
                    print(f"  API de Losilla {ruta}: no disponible ({type(exc).__name__})")
                    continue
                if isinstance(bloque, dict):
                    estado[clave] = bloque
    _RESPALDO_API["estado"] = estado
    return estado


def estado_de_la_pagina(html):
    """El estado embebido de la pagina; si llega sin jornada, el respaldo de la API."""
    estado = extraer_estado_embebido(html)
    if jornada_y_temporada_activas(estado)[0]:
        return estado
    try:
        respaldo = estado_desde_api()
    except Exception as exc:
        print(f"  Respaldo de la API de Losilla: no disponible ({type(exc).__name__})")
        respaldo = None
    if respaldo:
        print("  Estado embebido vacio: datos leidos de la API de Losilla")
    return respaldo or estado


def leido_de_la_api(estado):
    return bool(estado) and estado is _RESPALDO_API.get("estado")


def partidos_de_jornada_embebida(estado, jornada, temporada):
    bloque = (estado or {}).get(f"jornada_{jornada}_{temporada}") or {}
    equipos = {}
    for partido in bloque.get("partidos") or []:
        num = entero(partido.get("num") if partido.get("num") is not None else partido.get("numero"))
        local = normalizar_texto(partido.get("local") or "")
        visitante = normalizar_texto(partido.get("visitante") or "")
        if num and local and visitante:
            equipos[num] = (local, visitante)
    return equipos


def texto_soup(soup):
    return normalizar_texto(soup.get_text(" "))


def celdas_fila(fila):
    return [normalizar_texto(c.get_text(" ")) for c in fila.find_all(["th", "td"])]


def todas_las_filas(soup):
    filas = []
    for tr in soup.find_all("tr"):
        celdas = celdas_fila(tr)
        if celdas:
            filas.append(celdas)
    return filas


def porcentajes_en_texto(texto):
    valores = [numero(x) for x in re.findall(r"\d{1,3}(?:[,.]\d+)?\s*%", texto)]
    return [v for v in valores if v is not None and 0 <= v <= 100]


def separar_partido(texto):
    texto = normalizar_texto(texto)
    texto = re.sub(r"^\d{1,2}[.)ºª]?\s+", "", texto)
    texto = re.sub(r"^Pleno\s+al\s+15\s*[:.-]?\s*", "", texto, flags=re.I)
    partes = re.split(r"\s+(?:-|–|—|vs\.?|contra)\s+", texto, maxsplit=1, flags=re.I)
    if len(partes) != 2:
        return None, None
    local = normalizar_texto(partes[0])
    visitante = normalizar_texto(partes[1])
    visitante = re.sub(r"\s+\d+(?:[,.]\d+|%)?.*$", "", visitante).strip()
    if not local or not visitante:
        return None, None
    return local, visitante


def extraer_jornada(texto):
    patrones = (
        r"\bJORNADA\s*(?:N[ºO.]?\s*)?(\d{1,3})\b",
        r"\bJ\.\s*(\d{1,3})\b",
    )
    jornadas = []
    for patron in patrones:
        jornadas.extend(int(x) for x in re.findall(patron, texto or "", flags=re.I))
    return max(jornadas) if jornadas else None


def clave_jornada(jornada):
    try:
        return f"jornada_{int(jornada):02d}"
    except (TypeError, ValueError):
        return None


def numero_partido_en_fila(celdas):
    if not celdas:
        return None
    candidatos = celdas[:2]
    for celda in candidatos:
        m = re.match(r"^\s*(1[0-5]|[1-9])(?:[.)ºª]|\s|$)", celda)
        if m:
            return int(m.group(1))
    return None


def limpiar_candidato_equipo(texto):
    texto = normalizar_texto(texto)
    texto = re.sub(r"^\d{1,2}[.)ºª]?\s*", "", texto)
    texto = re.sub(r"^Pleno\s+al\s+15\s*[:.-]?\s*", "", texto, flags=re.I)
    texto = re.split(r"\d{1,3}(?:[,.]\d+)?\s*%", texto, maxsplit=1)[0]
    texto = normalizar_texto(texto)
    clave = normalizar_clave(texto)
    if not texto or clave in LABELS_NO_EQUIPO:
        return ""
    if re.fullmatch(r"[\d,.% €+\-/]+", texto):
        return ""
    if len(texto) > 60:
        return ""
    return texto


def extraer_equipos_de_celdas(celdas):
    for celda in celdas:
        local, visitante = separar_partido(celda)
        if local and visitante:
            return local, visitante

    candidatos = []
    for celda in celdas:
        candidato = limpiar_candidato_equipo(celda)
        if candidato and normalizar_clave(candidato) not in {normalizar_clave(c) for c in candidatos}:
            candidatos.append(candidato)
    if len(candidatos) >= 2:
        return candidatos[0], candidatos[1]
    return None, None


def extraer_partidos_desde_texto(texto):
    partidos = []
    patron = re.compile(
        r"(?:^|\s)(?P<num>\d{1,2})\s+"
        r"(?P<local>[A-ZÁÉÍÓÚÜÑ0-9 .]+?)\s*[-–—]\s*"
        r"(?P<visitante>[A-ZÁÉÍÓÚÜÑ0-9 .]+?)(?=\s+\d{1,2}\s+[A-ZÁÉÍÓÚÜÑ]|\s+15\s+|$)"
    )
    for m in patron.finditer(texto):
        num = int(m.group("num"))
        if 1 <= num <= 15:
            partidos.append(
                {
                    "numero": num,
                    "local": normalizar_texto(m.group("local")),
                    "visitante": normalizar_texto(m.group("visitante")),
                }
            )
    return partidos[:15]


def construir_partido_1x2(numero_partido, local, visitante, porcentajes):
    return {
        "numero": numero_partido,
        "tipo": "1X2",
        "local": local,
        "visitante": visitante,
        "probabilidad_1": porcentajes[0],
        "probabilidad_X": porcentajes[1],
        "probabilidad_2": porcentajes[2],
        "probabilidades_signo": {
            "1": porcentajes[0],
            "X": porcentajes[1],
            "2": porcentajes[2],
        },
    }


def construir_pleno_al_15(local, visitante, porcentajes, fuente):
    valores = list(porcentajes or [])[:8]
    while len(valores) < 8:
        valores.append(None)
    return {
        "numero": 15,
        "tipo": "pleno_al_15",
        "local": local,
        "visitante": visitante,
        "probabilidad_local_0": valores[0],
        "probabilidad_local_1": valores[1],
        "probabilidad_local_2": valores[2],
        "probabilidad_local_M": valores[3],
        "probabilidad_visitante_0": valores[4],
        "probabilidad_visitante_1": valores[5],
        "probabilidad_visitante_2": valores[6],
        "probabilidad_visitante_M": valores[7],
        "probabilidades_goles_local": {
            "0": valores[0],
            "1": valores[1],
            "2": valores[2],
            "M": valores[3],
        },
        "probabilidades_goles_visitante": {
            "0": valores[4],
            "1": valores[5],
            "2": valores[6],
            "M": valores[7],
        },
        "fuente_parseo": fuente,
    }


def partido_por_numero(partidos, numero_partido):
    for partido in partidos:
        if partido.get("numero") == numero_partido:
            return partido
    return None


def extraer_pleno_desde_texto(texto, partidos_texto):
    partido_15 = partido_por_numero(partidos_texto, 15) or {}
    local = partido_15.get("local")
    visitante = partido_15.get("visitante")

    marcadores = [m.start() for m in re.finditer(r"Pleno\s+al\s+15|Partido\s+15", texto, flags=re.I)]
    for inicio in marcadores:
        fragmento = texto[inicio : inicio + 1200]
        porcentajes = porcentajes_en_texto(fragmento)
        frag_local, frag_visitante = separar_partido(fragmento[:250])
        if frag_local and frag_visitante:
            local, visitante = frag_local, frag_visitante
        if local and visitante and len(porcentajes) >= 8:
            return construir_pleno_al_15(local, visitante, porcentajes[:8], "texto_pleno")

    porcentajes_todos = porcentajes_en_texto(texto)
    offset_pleno = 14 * 3
    if local and visitante and len(porcentajes_todos) >= offset_pleno + 8:
        return construir_pleno_al_15(
            local,
            visitante,
            porcentajes_todos[offset_pleno : offset_pleno + 8],
            "texto_offset_14x3",
        )
    if local and visitante:
        return construir_pleno_al_15(local, visitante, [], "solo_equipos_texto")
    return None


FUENTES_PROBABILIDAD_LOSILLA = ("tecnicos", "quinielista", "lae", "real")


def _promediar(valores):
    """Media aritmetica de los valores no-None. None si no hay ninguno."""
    presentes = [float(v) for v in valores if v is not None]
    return sum(presentes) / len(presentes) if presentes else None


def _filas_por_fuente(estado, jornada, temporada):
    """Devuelve {fuente: {numero_partido: fila}} para las 4 tablas
    independientes (tecnicos/quinielista/lae/real) que trae el bloque de
    estado embebido -antes solo se leia "quinielista" y las otras 3 se
    tiraban, pese a estar ahi mismo, en la misma peticion."""
    bloque = (estado.get(f"probabilidades_{jornada}_{temporada}") or {}).get("partidos") or {}
    por_fuente = {}
    for fuente in FUENTES_PROBABILIDAD_LOSILLA:
        filas_fuente = {}
        for fila in bloque.get(fuente) or []:
            numero_partido = entero(fila.get("numero"))
            if numero_partido:
                filas_fuente[numero_partido] = fila
        if filas_fuente:
            por_fuente[fuente] = filas_fuente
    return por_fuente


def _iso_de_epoca(valor):
    try:
        segundos = float(valor)
    except (TypeError, ValueError):
        return None
    if not 1_000_000_000 < segundos < 4_000_000_000:
        return None
    return datetime.fromtimestamp(segundos, timezone.utc).isoformat()


def origen_de_las_probabilidades(estado, jornada, temporada):
    """Cuando modifico Losilla cada columna y la columna de cuotas con decimales.

    El bloque trae 'fechaModificacion' con una hora propia para 'betfair' (la columna
    'real'), 'lae' y 'quinielista'. Hasta el 23/12/2026 se tiraba, y por eso no se pudo
    fechar la columna de cuotas de las capturas que saltaban. Solo se guarda: no entra
    en ninguna probabilidad."""
    bloque = (estado or {}).get(f"probabilidades_{jornada}_{temporada}") or {}
    fechas = bloque.get("fechaModificacion") or {}
    modificado = {k: _iso_de_epoca(v) for k, v in fechas.items() if _iso_de_epoca(v)} if isinstance(fechas, dict) else {}
    decimales = {}
    for fila in ((bloque.get("partidos") or {}).get("real") or []):
        numero_partido = entero(fila.get("numero"))
        terna = [numero(fila.get(c)) for c in ("porc_1_dec", "porc_X_dec", "porc_2_dec")]
        if numero_partido and 1 <= numero_partido <= 14 and all(v is not None for v in terna):
            decimales[str(numero_partido)] = terna
    return {"modificado": modificado, "real_decimales": decimales}


def extraer_probabilidades_desde_estado(estado):
    """Lee jornada, equipos y porcentajes 1/X/2 y del Pleno al 15
    directamente del JSON de estado embebido -sin depender del HTML
    renderizado por Angular en cliente. Devuelve None si el bloque no tiene
    la forma esperada, para que el llamador pueda caer al scraping de HTML
    como respaldo.

    El estado embebido trae 4 tablas independientes por partido (tecnicos,
    quinielista, lae, real). Se promedian aritmeticamente las que traigan
    dato para cada partido concreto -no todas las tablas tienen por que
    cubrir siempre los 14 partidos- en vez de usar solo una y descartar las
    otras 3, que suelen coincidir en lo esencial y dan una señal de mercado
    mas robusta que una sola fuente aislada.

    NOTA (auditoria 26/11, hallazgo 57; documentado, SIN cambio de calculo):
    dos de las cuatro tablas no son pronosticos sino lo que juega la MASA
    ('lae' = % apostado en LAE, 'quinielista' = % de los usuarios de la web).
    Por tanto la mitad de esta 'probabilidad' es masa, y cualquier comparacion
    probabilidad-vs-masa hecha con ella (EV+, valor, "la masa sobrejuega") es
    en parte circular. Cada partido guarda el desglose en 'fuentes_detalle'
    para poder separar tecnicos+real de lae+quinielista. Separarlas cambia la
    prediccion publicada: es una decision de modelado pendiente de Marc.
    """
    jornada, temporada = jornada_y_temporada_activas(estado)
    if not jornada:
        return None
    equipos = partidos_de_jornada_embebida(estado, jornada, temporada)
    if not equipos:
        return None
    filas_por_fuente = _filas_por_fuente(estado, jornada, temporada)
    if not filas_por_fuente:
        return None

    partidos_1x2 = []
    pleno_al_15 = None
    for numero_partido, (local, visitante) in equipos.items():
        filas = {
            fuente: filas_fuente[numero_partido]
            for fuente, filas_fuente in filas_por_fuente.items()
            if numero_partido in filas_fuente
        }
        if not filas:
            continue

        if numero_partido == 15:
            claves = (
                "porc_15L_0", "porc_15L_1", "porc_15L_2", "porc_15L_M",
                "porc_15V_0", "porc_15V_1", "porc_15V_2", "porc_15V_M",
            )
            valores = [_promediar(fila.get(clave) for fila in filas.values()) for clave in claves]
            fuentes_detalle = {
                fuente: {clave: fila.get(clave) for clave in claves} for fuente, fila in filas.items()
            }
            if all(v is not None for v in valores):
                pleno_al_15 = construir_pleno_al_15(local, visitante, valores, "estado_embebido_promedio")
                pleno_al_15["fuentes_detalle"] = fuentes_detalle
            continue

        if 1 <= numero_partido <= 14:
            valores = [_promediar(fila.get(clave) for fila in filas.values()) for clave in ("porc_1", "porc_X", "porc_2")]
            fuentes_detalle = {
                fuente: {"1": fila.get("porc_1"), "X": fila.get("porc_X"), "2": fila.get("porc_2")}
                for fuente, fila in filas.items()
            }
            if all(v is not None for v in valores):
                partido = construir_partido_1x2(numero_partido, local, visitante, valores)
                partido["fuentes_detalle"] = fuentes_detalle
                partidos_1x2.append(partido)

    if not partidos_1x2 and not pleno_al_15:
        return None

    partidos_1x2 = sorted(partidos_1x2, key=lambda p: p["numero"])[:14]
    partidos = partidos_1x2 + ([pleno_al_15] if pleno_al_15 else [])
    return {
        "url": URL_BOLETOS,
        "jornada": jornada,
        "partidos": partidos,
        "partidos_1x2": partidos_1x2,
        "pleno_al_15": pleno_al_15,
        "extraido_en": ahora_iso(),
        "origen": origen_de_las_probabilidades(estado, jornada, temporada),
    }


def extraer_probabilidades():
    html = descargar(URL_BOLETOS)
    estado = estado_de_la_pagina(html)
    try:  # hora de cierre de ventas de la jornada anunciada (cierre_ventas.py)
        import cierre_ventas
        print(f"  Cierre de ventas: {cierre_ventas.registrar_desde_estado(estado)}")
    except Exception as exc:
        print(f"  Cierre de ventas: no se pudo registrar ({type(exc).__name__})")
    try:  # horas de los partidos: las de Losilla corrigen las del calendario de la jornada
        import horarios_losilla
        for c in horarios_losilla.corregir_jornada(estado):
            print(f"  Hora corregida con Losilla: P{c['num']} {c['partido']}: {c['antes']} -> {c['ahora']}")
    except Exception as exc:
        print(f"  Horas de Losilla: no se pudieron contrastar ({type(exc).__name__})")
    desde_estado = extraer_probabilidades_desde_estado(estado)
    if desde_estado:
        if leido_de_la_api(estado):  # las cabeceras de la pagina no fechan lo leido de la API
            desde_estado.setdefault("origen", {})["lectura"] = "api"
        elif CABECERAS_DE_LA_RESPUESTA.get(URL_BOLETOS):
            desde_estado.setdefault("origen", {})["respuesta"] = dict(CABECERAS_DE_LA_RESPUESTA[URL_BOLETOS])
        return desde_estado

    soup = soup_de(html)
    texto = texto_soup(soup)
    jornada = extraer_jornada(texto)
    partidos_texto = extraer_partidos_desde_texto(texto)
    partidos_1x2 = []
    pleno_al_15 = None

    for celdas in todas_las_filas(soup):
        fila = " ".join(celdas)
        if "% PROB" in fila.upper():
            continue
        porcentajes = [numero(c) for c in celdas if "%" in c]
        porcentajes = [p for p in porcentajes if p is not None and 0 <= p <= 100]
        if len(porcentajes) < 3:
            porcentajes = porcentajes_en_texto(fila)
        if len(porcentajes) < 3:
            continue

        numero_fila = numero_partido_en_fila(celdas)
        local, visitante = extraer_equipos_de_celdas(celdas)
        if not (local and visitante):
            esperado = numero_fila or (len(partidos_1x2) + 1)
            partido_base = partido_por_numero(partidos_texto, esperado) or {}
            local = partido_base.get("local")
            visitante = partido_base.get("visitante")
        if not (local and visitante):
            continue

        es_pleno = (
            numero_fila == 15
            or "PLENO" in fila.upper()
            or (len(partidos_1x2) >= 14 and len(porcentajes) >= 8)
        )
        if es_pleno and len(porcentajes) >= 8:
            pleno_al_15 = construir_pleno_al_15(local, visitante, porcentajes[:8], "fila_html")
            continue

        if len(partidos_1x2) < 14:
            numero_partido = numero_fila or len(partidos_1x2) + 1
            if 1 <= numero_partido <= 14:
                partidos_1x2.append(construir_partido_1x2(numero_partido, local, visitante, porcentajes[:3]))

    if not partidos_1x2:
        porcentajes = porcentajes_en_texto(texto)
        for idx, partido in enumerate(partidos_texto[:14]):
            offs = idx * 3
            if len(porcentajes) >= offs + 3:
                partidos_1x2.append(
                    construir_partido_1x2(
                        partido.get("numero") or idx + 1,
                        partido.get("local"),
                        partido.get("visitante"),
                        porcentajes[offs : offs + 3],
                    )
                )

    if not pleno_al_15:
        pleno_al_15 = extraer_pleno_desde_texto(texto, partidos_texto)

    if not partidos_1x2 and not pleno_al_15:
        return None

    partidos = partidos_1x2[:14]
    if pleno_al_15:
        partidos = partidos + [pleno_al_15]

    return {
        "url": URL_BOLETOS,
        "jornada": jornada,
        "partidos": partidos,
        "partidos_1x2": partidos_1x2[:14],
        "pleno_al_15": pleno_al_15,
        "extraido_en": ahora_iso(),
    }


def extraer_cuotas():
    html = descargar(URL_CUOTAS)
    estado = estado_de_la_pagina(html)
    jornada_embebida, temporada_embebida = jornada_y_temporada_activas(estado)
    equipos_embebidos = (
        partidos_de_jornada_embebida(estado, jornada_embebida, temporada_embebida)
        if jornada_embebida
        else {}
    )

    soup = soup_de(html)
    texto = texto_soup(soup)
    # extraer_jornada() hace max() sobre TODAS las apariciones de "JORNADA N"
    # en el texto de la pagina, incluido el selector de temporada (que lista
    # todas las jornadas del año) -acaba devolviendo el numero total de
    # jornadas de la temporada, no la que se esta mostrando. El estado
    # embebido trae la jornada real sin ambiguedad; solo se cae al regex
    # viejo si ese bloque no esta disponible.
    jornada = jornada_embebida or extraer_jornada(texto)
    partidos_texto = extraer_partidos_desde_texto(texto)
    partidos = []

    for celdas in todas_las_filas(soup):
        local, visitante = extraer_equipos_de_celdas(celdas)
        valores = [numero(c) for c in celdas]
        valores = [v for v in valores if v is not None and 1.0 <= v <= 99.0]
        if local and visitante and len(valores) >= 3:
            numero_partido = len(partidos) + 1
            local, visitante = equipos_embebidos.get(numero_partido, (local, visitante))
            partidos.append(
                {
                    "numero": numero_partido,
                    "local": local,
                    "visitante": visitante,
                    "cuota_media_1": valores[-3],
                    "cuota_media_X": valores[-2],
                    "cuota_media_2": valores[-1],
                }
            )
        if len(partidos) >= 14:
            break

    if not partidos and equipos_embebidos:
        for numero_partido in sorted(equipos_embebidos):
            if numero_partido > 14:
                continue
            local, visitante = equipos_embebidos[numero_partido]
            partidos.append(
                {
                    "numero": numero_partido,
                    "local": local,
                    "visitante": visitante,
                    "cuota_media_1": None,
                    "cuota_media_X": None,
                    "cuota_media_2": None,
                }
            )
    elif not partidos and partidos_texto:
        for partido in partidos_texto[:14]:
            partidos.append({**partido, "cuota_media_1": None, "cuota_media_X": None, "cuota_media_2": None})

    if not partidos:
        return None
    return {"url": URL_CUOTAS, "jornada": jornada, "partidos": partidos[:14], "extraido_en": ahora_iso()}


MAX_CANDIDATOS_ESCRUTINIO = 3


def jornada_en_texto_referencia(texto):
    """Jornada activa dentro de un texto de referencia.

    Los textos que llegan son json.dumps() de lo extraido, donde la jornada
    aparece como '"jornada": 25' y no como 'JORNADA 25' (auditoria 26/11,
    hallazgo 58: por eso nunca se encontraba y se barrian 90 URLs).
    """
    texto = texto or ""
    encontrados = [int(x) for x in re.findall(r'"jornada"\s*:\s*(\d{1,3})\b', texto)]
    if encontrados:
        return max(encontrados)
    return extraer_jornada(texto)


def candidatos_jornada_cerrada(*textos):
    """Jornadas cuyo escrutinio se intenta leer: la anterior a la activa y,
    como mucho, dos mas hacia atras. Si no se conoce la jornada activa NO se
    pide nada (antes: barrido 90, 89, ... 1 = hasta 90 peticiones por ciclo)."""
    max_jornada = None
    for texto in textos:
        jornada = jornada_en_texto_referencia(texto)
        if jornada is not None:
            max_jornada = max(max_jornada or jornada, jornada)
    if not max_jornada or max_jornada <= 1:
        # Sin jornada activa conocida, o jornada 1 (la anterior es de otra
        # temporada y su numero no es max-1): no se adivina.
        return []
    inicio = max_jornada - 1
    return list(range(inicio, max(0, inicio - MAX_CANDIDATOS_ESCRUTINIO), -1))


def categoria_desde_texto(texto):
    clave = normalizar_clave(texto)
    if "elige" in clave and "8" in clave:
        return "elige8"
    if "pleno" in clave and "15" in clave:
        return "15"
    if "especial" in clave and "15" in clave:
        return "15"
    for categoria in ("14", "13", "12", "11", "10"):
        if re.search(rf"\b{categoria}\b", clave) and (("acierto" in clave) or ("ac" in clave)):
            return categoria
    return None


def primer_importe(celdas):
    candidatos = []
    for celda in celdas:
        if "€" in celda or re.search(r"\d+\s*(?:euros?|eur)\b", celda, flags=re.I):
            valor = numero(celda)
            if valor is not None:
                candidatos.append(valor)
    if candidatos:
        return candidatos[-1]

    for celda in reversed(celdas):
        valor = numero(celda)
        if valor is not None and ("," in celda or "." in celda):
            return valor
    return None


def primer_acertantes(celdas):
    for celda in celdas:
        if "€" in celda:
            continue
        valor = entero(celda)
        if valor is not None:
            return valor
    return None


def escrutinio_plausible(categorias):
    """Rechaza escrutinios "placebo" (auditoria 16/11/2026): J5-J31 tenian
    acertantes == numero de la categoria (13 acertantes de 13, 12 de 12...) y
    7,5 EUR en todas las categorias: la pagina de una jornada sin escrutinio
    devolvia una plantilla y el extractor la daba por buena."""
    normales = [c for c in ("14", "13", "12", "11", "10") if categorias.get(c)]
    if len(normales) < 3:
        return True
    eco = sum(
        1 for c in normales
        if str((categorias.get(c) or {}).get("acertantes")) == c
    )
    if eco >= 3:
        return False
    premios = [float((categorias.get(c) or {}).get("premio_euros") or 0) for c in normales]
    positivos = [p for p in premios if p > 0]
    if len(positivos) >= 3 and len(set(positivos)) == 1:
        return False
    # el premio por acertante no puede crecer al bajar de categoria
    for alta, baja in zip(normales, normales[1:]):
        pa = float((categorias.get(alta) or {}).get("premio_euros") or 0)
        pb = float((categorias.get(baja) or {}).get("premio_euros") or 0)
        if pa > 0 and pb > 0 and pb > pa:
            return False
    # los acertantes no pueden bajar al bajar de categoria (12 ac=334 y
    # 11 ac=2 es basura del regex de respaldo; hallazgo 58)
    acertantes = []
    for c in normales:
        valor = (categorias.get(c) or {}).get("acertantes")
        try:
            valor = int(valor)
        except (TypeError, ValueError):
            continue
        acertantes.append(valor)
    for alta, baja in zip(acertantes, acertantes[1:]):
        if alta > 0 and baja < alta:
            return False
    return True


def construir_registro_escrutinio(jornada, categorias, url, fuente):
    clave = clave_jornada(jornada)
    if not clave or not categorias:
        return None
    if not escrutinio_plausible(categorias):
        print(f"AVISO escrutinio jornada {jornada}: datos no plausibles (plantilla/placebo), se descarta.")
        return None

    normalizadas = {}
    for categoria in CATEGORIAS_ESCRUTINIO:
        datos = categorias.get(categoria) or {}
        premio = datos.get("premio_euros")
        normalizadas[categoria] = {
            "nombre": NOMBRES_CATEGORIA[categoria],
            "acertantes": datos.get("acertantes"),
            "premio_euros": float(premio) if premio is not None else 0.0,
        }

    registro = {
        "url": url,
        "fuente": fuente,
        "jornada": int(jornada),
        "clave": clave,
        "categorias": normalizadas,
        "extraido_en": ahora_iso(),
    }
    for categoria, nombre_clave in CLAVES_PREMIO.items():
        registro[nombre_clave] = normalizadas.get(categoria, {}).get("premio_euros", 0.0)
    return registro


def extraer_escrutinio_bruja():
    html = descargar(URL_BRUJA_PREMIOS)
    soup = soup_de(html)
    texto = texto_soup(soup)
    jornada = extraer_jornada(texto)
    categorias = {}

    for celdas in todas_las_filas(soup):
        fila = " ".join(celdas)
        categoria = categoria_desde_texto(fila)
        if not categoria:
            continue

        premio = primer_importe(celdas[1:]) if len(celdas) > 1 else primer_importe(celdas)
        acertantes = primer_acertantes(celdas[1:]) if len(celdas) > 1 else None
        if premio is None and "bote" in normalizar_clave(fila):
            premio = 0.0

        categorias[categoria] = {
            "acertantes": acertantes,
            "premio_euros": premio if premio is not None else 0.0,
        }

    if len(categorias) < 3:
        for categoria, etiqueta in NOMBRES_CATEGORIA.items():
            variantes = [etiqueta]
            if categoria == "15":
                variantes += ["Pleno al quince", "Categoria especial"]
            elif categoria == "elige8":
                variantes += ["Elige8", "8 Aciertos Elige 8", "8 Ac."]
            for variante in variantes:
                patron = re.compile(
                    rf"{re.escape(variante)}.{{0,120}}?(\d[\d.,]*)\s*(?:€|euros?|eur)",
                    flags=re.I,
                )
                m = patron.search(texto)
                if m:
                    categorias.setdefault(categoria, {"acertantes": None, "premio_euros": numero(m.group(1)) or 0.0})
                    break

    return construir_registro_escrutinio(jornada, categorias, URL_BRUJA_PREMIOS, "labrujadeoro.es")


def extraer_escrutinio_desde_texto(texto, jornada, url):
    limpio = normalizar_texto(texto)
    categorias = {}

    for categoria in ("15", "14", "13", "12", "11", "10"):
        etiqueta = "Pleno al 15" if categoria == "15" else f"{categoria} Aciertos"
        patrones = [
            rf"(?:{categoria}\s+aciertos|acertantes\s+de\s+{categoria}|premio\s+{categoria}|{re.escape(etiqueta)}).{{0,80}}?(\d[\d.]*)\D+(\d[\d.,]*)\s*€",
            rf"{categoria}\s+(\d[\d.]*)\s+(\d[\d.,]*)\s*€",
        ]
        for patron in patrones:
            m = re.search(patron, limpio, flags=re.I)
            if m:
                categorias[categoria] = {"acertantes": entero(m.group(1)), "premio_euros": numero(m.group(2))}
                break

    m_elige8 = re.search(r"(?:elige\s*8|8\s*ac\.?).{0,100}?(\d[\d.,]*)\s*€", limpio, flags=re.I)
    if m_elige8:
        categorias["elige8"] = {"acertantes": None, "premio_euros": numero(m_elige8.group(1)) or 0.0}

    if not categorias:
        return None
    return construir_registro_escrutinio(jornada, categorias, url, "eduardolosilla.es")


def extraer_escrutinio_losilla(textos_referencia):
    for jornada in candidatos_jornada_cerrada(*textos_referencia):
        url = URL_ESCRUTINIO.format(jornada=jornada)
        try:
            html = descargar(url)
            soup = soup_de(html)
            resultado = extraer_escrutinio_desde_texto(texto_soup(soup), jornada, url)
            if resultado:
                return resultado
        except Exception as exc:
            print(f"AVISO Losilla escrutinio jornada {jornada}: {exc}")
    return None


def extraer_escrutinio(textos_referencia):
    try:
        resultado = extraer_escrutinio_bruja()
        if resultado:
            return resultado
    except Exception as exc:
        print(f"AVISO Bruja de Oro escrutinio: {exc}")

    return extraer_escrutinio_losilla(textos_referencia)


def parsear_linea_clasificacion(linea):
    m = re.match(
        r"^\s*(?P<pos>\d{1,2})[ºª.]?\s+"
        r"(?P<equipo>.+?)\s+"
        r"(?P<pts>\d+)\s+(?P<pj>\d+)\s+(?P<g>\d+)\s+"
        r"(?P<e>\d+)\s+(?P<p>\d+)\s+(?P<gf>\d+)\s+(?P<gc>\d+)\s*$",
        linea,
        flags=re.I,
    )
    if not m:
        return None
    gf = int(m.group("gf"))
    gc = int(m.group("gc"))
    return {
        "posicion": int(m.group("pos")),
        "equipo": normalizar_texto(m.group("equipo")),
        "PJ": int(m.group("pj")),
        "G": int(m.group("g")),
        "E": int(m.group("e")),
        "P": int(m.group("p")),
        "GF": gf,
        "GC": gc,
        "DG": gf - gc,
        "Pts": int(m.group("pts")),
    }


def nombre_liga_desde_heading(texto):
    texto = normalizar_texto(texto)
    texto = re.sub(r"^Clasificaci[oó]n\s+(?:de\s+)?", "", texto, flags=re.I)
    return texto or "General"


def extraer_clasificaciones():
    html = descargar(URL_CLASIFICACION)
    soup = soup_de(html)
    clasificaciones = {}

    for tabla in soup.find_all("table"):
        anterior = tabla.find_previous(["h1", "h2", "h3", "h4"])
        titulo = nombre_liga_desde_heading(anterior.get_text(" ")) if anterior else f"Liga {len(clasificaciones) + 1}"
        filas = []
        for tr in tabla.find_all("tr"):
            fila = parsear_linea_clasificacion(normalizar_texto(" ".join(celdas_fila(tr))))
            if fila:
                filas.append(fila)
        if filas:
            clasificaciones[titulo] = filas

    if not clasificaciones:
        texto = texto_soup(soup)
        liga_actual = "1ª División"
        filas = []
        for linea in re.split(r"(?=(?:\d{1,2}[ºª.]\s+))", texto):
            if "Clasificación de" in linea:
                liga_actual = nombre_liga_desde_heading(linea.split("Clasificación de", 1)[-1].split(" TODAS", 1)[0])
            fila = parsear_linea_clasificacion(normalizar_texto(linea))
            if fila:
                filas.append(fila)
        if filas:
            clasificaciones[liga_actual] = filas

    if not clasificaciones:
        return None
    return {"url": URL_CLASIFICACION, "ligas": clasificaciones, "extraido_en": ahora_iso()}


def _entero_o_none(valor):
    try:
        return int(valor)
    except (TypeError, ValueError):
        return None


def _mismo_cruce(a, b):
    """Mismos equipos (local y visitante) en dos registros de partido."""
    if not isinstance(a, dict) or not isinstance(b, dict):
        return False
    la, va = normalizar_clave(a.get("local")), normalizar_clave(a.get("visitante"))
    lb, vb = normalizar_clave(b.get("local")), normalizar_clave(b.get("visitante"))
    return bool(la and va) and la == lb and va == vb


def _partidos_de_bloque(bloque):
    """Partidos de un bloque de probabilidades o de cuotas, por numero."""
    if not isinstance(bloque, dict):
        return {}
    lista = list(bloque.get("partidos_1x2") or bloque.get("partidos") or [])
    pleno = bloque.get("pleno_al_15")
    if isinstance(pleno, dict):
        lista.append({**pleno, "numero": pleno.get("numero") or 15})
    return {p.get("numero"): p for p in lista if isinstance(p, dict) and p.get("numero")}


def misma_jornada_fuente(previo, nuevo):
    """True solo si `previo` y `nuevo` son de la MISMA jornada real.

    Auditoria 26/11 (hallazgo 8): se rellenaba lo que faltaba en la jornada
    nueva con los datos de la anterior (14 partidos de la J25 bajo el numero
    26). Criterio:
      * si ambos traen numero de jornada y difieren -> no;
      * los partidos que traigan ambos con el mismo numero deben ser los
        mismos equipos (el numero de jornada se repite cada temporada);
      * si el nuevo no trae numero de jornada, hace falta al menos un partido
        comun con los mismos equipos para darlo por la misma.
    """
    if not isinstance(previo, dict) or not isinstance(nuevo, dict) or not previo:
        return False
    jp = _entero_o_none(previo.get("jornada"))
    jn = _entero_o_none(nuevo.get("jornada"))
    if jp is not None and jn is not None and jp != jn:
        return False
    previos = _partidos_de_bloque(previo)
    nuevos = _partidos_de_bloque(nuevo)
    comunes = [n for n in nuevos if n in previos]
    if any(not _mismo_cruce(previos[n], nuevos[n]) for n in comunes):
        return False
    if jp is None or jn is None:
        return bool(comunes)
    return True


def fusionar_probabilidades(anterior, nuevo):
    previas = anterior.get("probabilidades", {}) if isinstance(anterior, dict) else {}
    if not nuevo:
        return previas

    if not misma_jornada_fuente(previas, nuevo):
        # Jornada distinta: solo lo nuevo. Lo que falte se queda vacio; jamas
        # se rellena con partidos de otra jornada.
        if previas:
            print(
                "AVISO Losilla: la jornada de la fuente cambia "
                f"({previas.get('jornada')} -> {nuevo.get('jornada')}); no se fusiona con el dato previo."
            )
        previas = {}

    pleno = nuevo.get("pleno_al_15") or previas.get("pleno_al_15")
    partidos_1x2 = nuevo.get("partidos_1x2") or previas.get("partidos_1x2") or []
    if not partidos_1x2 and previas.get("partidos"):
        partidos_1x2 = [p for p in previas.get("partidos", []) if p.get("tipo") != "pleno_al_15"][:14]

    nuevo["partidos_1x2"] = partidos_1x2[:14]
    nuevo["pleno_al_15"] = pleno
    nuevo["partidos"] = nuevo["partidos_1x2"] + ([pleno] if pleno else [])
    return nuevo


def cuota_partido_con_dato(partido):
    if not isinstance(partido, dict):
        return False
    return any(partido.get(k) is not None for k in ("cuota_media_1", "cuota_media_X", "cuota_media_2"))


def fusionar_cuotas(anterior, nuevo):
    """Igual que fusionar_probabilidades: si el scrape nuevo no trae cuotas
    reales para un partido (todo None -Winvictus aun no las ha publicado-),
    se conserva el valor anterior de ESE partido en vez de sobrescribir el
    diccionario entero con nulos. Antes, "cuotas": nuevo or anterior
    reemplazaba TODO el bloque en cuanto el scrape devolvia cualquier cosa
    truthy, aunque fueran solo nombres de equipo sin ninguna cuota real.
    """
    previo = anterior.get("cuotas", {}) if isinstance(anterior, dict) else {}
    if not nuevo:
        return previo
    # Hallazgo 8: la cuota anterior solo vale si es de la MISMA jornada y del
    # MISMO partido (mismos equipos); el numero de partido no basta.
    jp = _entero_o_none(previo.get("jornada")) if isinstance(previo, dict) else None
    jn = _entero_o_none(nuevo.get("jornada"))
    jornada_compatible = jp is None or jn is None or jp == jn
    previos_por_numero = {}
    if jornada_compatible and isinstance(previo, dict):
        previos_por_numero = {p.get("numero"): p for p in (previo.get("partidos") or []) if p.get("numero")}
    partidos = []
    for partido in nuevo.get("partidos") or []:
        if cuota_partido_con_dato(partido):
            partidos.append(partido)
            continue
        anterior_partido = previos_por_numero.get(partido.get("numero"))
        if cuota_partido_con_dato(anterior_partido) and _mismo_cruce(anterior_partido, partido):
            partidos.append(anterior_partido)
        else:
            partidos.append(partido)
    nuevo["partidos"] = partidos
    return nuevo


def normalizar_registro_legacy(registro):
    if not isinstance(registro, dict):
        return None
    jornada = registro.get("jornada")
    clave = clave_jornada(jornada)
    if not clave:
        return None

    categorias = {}
    for categoria, datos in (registro.get("categorias") or {}).items():
        clave_categoria = "elige8" if str(categoria).lower() == "elige8" else str(categoria)
        if clave_categoria in CATEGORIAS_ESCRUTINIO and isinstance(datos, dict):
            categorias[clave_categoria] = {
                "acertantes": datos.get("acertantes"),
                "premio_euros": datos.get("premio_euros", datos.get("premio", 0.0)) or 0.0,
            }

    for categoria, nombre_clave in CLAVES_PREMIO.items():
        if nombre_clave in registro:
            categorias.setdefault(categoria, {"acertantes": None, "premio_euros": registro.get(nombre_clave) or 0.0})

    return construir_registro_escrutinio(
        jornada,
        categorias,
        registro.get("url") or "",
        registro.get("fuente") or "legacy",
    )


def historico_escrutinio(escrutinio):
    if not isinstance(escrutinio, dict) or not escrutinio:
        return {}

    if any(str(k).startswith("jornada_") for k in escrutinio):
        historico = {}
        for clave, registro in escrutinio.items():
            normalizado = normalizar_registro_legacy(registro)
            if normalizado:
                historico[clave_jornada(normalizado["jornada"]) or clave] = normalizado
            elif isinstance(registro, dict):
                historico[str(clave)] = registro
        return historico

    normalizado = normalizar_registro_legacy(escrutinio)
    if normalizado:
        return {clave_jornada(normalizado["jornada"]): normalizado}
    return {}


def categoria_con_dato(categoria):
    if not isinstance(categoria, dict):
        return False
    premio = categoria.get("premio_euros")
    acertantes = categoria.get("acertantes")
    return premio not in (None, "") or acertantes not in (None, "")


def fusionar_registros_escrutinio(previo, nuevo):
    if not isinstance(previo, dict):
        return nuevo
    if not isinstance(nuevo, dict):
        return previo

    fusionado = dict(previo)
    for campo in ("url", "fuente", "jornada", "clave", "extraido_en"):
        if not fusionado.get(campo) and nuevo.get(campo):
            fusionado[campo] = nuevo[campo]

    categorias = dict(fusionado.get("categorias") or {})
    for categoria, datos_nuevos in (nuevo.get("categorias") or {}).items():
        datos_previos = categorias.get(categoria)
        if not categoria_con_dato(datos_previos):
            categorias[categoria] = datos_nuevos
    fusionado["categorias"] = categorias

    for categoria, nombre_clave in CLAVES_PREMIO.items():
        previo_valor = fusionado.get(nombre_clave)
        nuevo_valor = nuevo.get(nombre_clave)
        if previo_valor in (None, "") or (float(previo_valor or 0.0) == 0.0 and float(nuevo_valor or 0.0) > 0.0):
            fusionado[nombre_clave] = nuevo_valor or 0.0

    return fusionado


def fusionar_escrutinio(anterior, nuevo):
    historico = historico_escrutinio(anterior.get("escrutinio", {}) if isinstance(anterior, dict) else {})
    nuevos = historico_escrutinio(nuevo)
    for clave, registro in nuevos.items():
        if clave in historico:
            historico[clave] = fusionar_registros_escrutinio(historico[clave], registro)
        else:
            historico[clave] = registro
    return dict(sorted(historico.items(), key=lambda item: int(re.search(r"\d+", item[0]).group(0)) if re.search(r"\d+", item[0]) else 0))


def archivar_probabilidades_historico(anterior, probabilidades):
    """Conserva una foto de las probabilidades de mercado por jornada.

    `probabilidades` es deliberadamente un valor "actual" (la jornada que
    este activa en eduardolosilla.es en cada scrape) porque el motor de
    prediccion (motor_prediccion_quiniela.py) lo usa para la jornada EN
    CURSO. Pero actualizar_aprendizaje_ia.registrar_sorpresas_mercado()
    necesita esas mismas cuotas mas tarde, cuando esa jornada ya cerro y la
    jornada activa en Losilla ya avanzo a la siguiente -momento en el que
    "probabilidades" ya no es de la jornada que se esta puntuando. Bug real
    (18/08/2026): sorpresas_mercado.json se quedaba sin poder detectar nada
    de la jornada recien cerrada. Se guarda un histórico ligero por jornada
    (mismo patron que `historico_escrutinio`) para que ese consumo posterior
    no dependa de si el scrape llego a tiempo.
    """
    historico = dict((anterior or {}).get("historico_probabilidades") or {})
    clave = clave_jornada((probabilidades or {}).get("jornada"))
    if clave and probabilidades:
        historico[clave] = probabilidades
    return historico


def fusionar_con_anterior(anterior, nuevo, avisos):
    probabilidades = fusionar_probabilidades(anterior, nuevo.get("probabilidades"))
    cuotas = fusionar_cuotas(anterior, nuevo.get("cuotas"))
    salida = {
        "version": "1.2",
        "fuente": "eduardolosilla.es + labrujadeoro.es",
        "actualizado_en": ahora_iso(),
        "avisos": avisos,
        "probabilidades": probabilidades,
        "historico_probabilidades": archivar_probabilidades_historico(anterior, probabilidades),
        "cuotas": cuotas,
        "escrutinio": fusionar_escrutinio(anterior, nuevo.get("escrutinio")),
        "clasificaciones": nuevo.get("clasificaciones") or anterior.get("clasificaciones", {}),
    }
    salida["conserva_datos_previos"] = any(
        not nuevo.get(k) and anterior.get(k)
        for k in ("probabilidades", "cuotas", "escrutinio", "clasificaciones")
    ) or (bool(probabilidades.get("pleno_al_15")) and not (nuevo.get("probabilidades") or {}).get("pleno_al_15"))
    return salida


def cargar_anterior_o_abortar(path):
    """Dato previo. Si el fichero EXISTE pero no se puede leer (truncado o
    corrupto) NO se guarda encima sin mas (hallazgo 248): se aparta una copia
    en <nombre>.corrupto-AAAAMMDD para no perder su contenido y se sigue con
    un previo vacio, de modo que el mercado no se quede parado en cada ciclo
    hasta que alguien lo repare a mano. Devuelve None (abortar) solo si no
    se ha podido hacer la copia."""
    path = Path(path)
    if not path.exists():
        return {}
    motivo = ""
    try:
        datos = json.loads(path.read_text(encoding="utf-8"))
        if isinstance(datos, dict):
            return datos
        motivo = "no es un objeto JSON"
    except Exception as exc:
        motivo = type(exc).__name__
    copia = path.with_name(f"{path.name}.corrupto-{datetime.now(timezone.utc).strftime('%Y%m%d')}")
    try:
        if not copia.exists():
            copia.write_bytes(path.read_bytes())
    except Exception as exc:
        print(f"::warning::Losilla: {path.name} ilegible ({motivo}) y no se pudo apartar ({type(exc).__name__}); no se sobrescribe.")
        return None
    print(
        f"::warning::Losilla: {path.name} existe pero no se puede leer ({motivo}); "
        f"copia en {copia.name} y se sigue sin dato previo (se pierde el historico de escrutinio del fichero)."
    )
    return {}


def main():
    anterior = cargar_anterior_o_abortar(SALIDA)
    if anterior is None:
        return 1
    nuevo = {}
    avisos = []
    textos_referencia = []

    for clave, funcion in (
        ("probabilidades", extraer_probabilidades),
        ("cuotas", extraer_cuotas),
        ("clasificaciones", extraer_clasificaciones),
    ):
        try:
            datos = funcion()
            if datos:
                nuevo[clave] = datos
                textos_referencia.append(json.dumps(datos, ensure_ascii=False))
                print(f"Losilla OK: {clave}")
            else:
                avisos.append(f"Sin datos nuevos para {clave}; se conserva el dato previo.")
        except Exception as exc:
            avisos.append(f"Fallo en {clave}: {type(exc).__name__}: {exc}. Se conserva el dato previo.")
            print(f"AVISO Losilla {clave}: {exc}")

    try:
        datos_escrutinio = extraer_escrutinio(textos_referencia)
        if datos_escrutinio:
            nuevo["escrutinio"] = datos_escrutinio
            print(f"Escrutinio OK: {datos_escrutinio.get('clave')}")
        else:
            avisos.append("Sin datos nuevos para escrutinio; se conserva el dato previo.")
    except Exception as exc:
        avisos.append(f"Fallo en escrutinio: {type(exc).__name__}: {exc}. Se conserva el dato previo.")
        print(f"AVISO escrutinio: {exc}")

    # Copia del bloque recien leido ANTES de fusionar: fusionar_probabilidades() rellena
    # `nuevo` con partidos del ciclo anterior y se fecharian como nuevos (auditoria 09/12).
    probabilidades_crudas = json.loads(json.dumps(nuevo.get("probabilidades") or {}))
    salida = fusionar_con_anterior(anterior, nuevo, avisos)
    guardar_json(SALIDA, salida)
    # Captura fechada y SIN mezclar (cuotas, masa LAE, quinielista y tecnicos por separado).
    # Solo lecturas recien extraidas: un dato conservado de un ciclo anterior no es una captura nueva.
    if probabilidades_crudas.get("partidos_1x2"):
        try:
            import capturas_mercado
            estado_captura = capturas_mercado.registrar_captura(probabilidades_crudas)
            print(f"Captura de mercado: {estado_captura}")
        except Exception as exc:  # un fallo del registro no debe parar el pipeline
            print(f"AVISO captura de mercado: {type(exc).__name__}: {exc}")
    print(f"Fuente Losilla actualizada/conservada en {SALIDA.relative_to(ROOT)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
