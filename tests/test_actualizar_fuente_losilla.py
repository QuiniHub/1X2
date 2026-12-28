import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import actualizar_fuente_losilla as afl


def _entidades(texto):
    """Aplica el escapado minimo propio que usa eduardolosilla.es dentro del
    <script id="eduardo-losilla-state">: " -> &q;, < -> &l;, > -> &g;,
    & -> &a; (no son entidades HTML estandar)."""
    return texto.replace("&", "&a;").replace('"', "&q;").replace("<", "&l;").replace(">", "&g;")


def _html_con_estado(estado_json, jornada_texto_extra=""):
    bloque = _entidades(estado_json)
    return (
        "<html><body>"
        f"<div>JORNADA 76 (selector de temporada, no la actual){jornada_texto_extra}</div>"
        f'<script id="eduardo-losilla-state" type="application/json">{bloque}</script>'
        "</body></html>"
    )


ESTADO_JSON = """{
  "datosGeneralesQuiniela": {"jornada": 73, "temporada": 2026},
  "jornada_73_2026": {
    "partidos": [
      {"num": 1, "local": "BODOGLIMT", "visitante": "FREDRIKSTAD"},
      {"num": 2, "local": "HAMKAN", "visitante": "TROMSO"},
      {"num": 15, "local": "GANADOR SF1", "visitante": "GANADOR SF2"}
    ]
  },
  "probabilidades_73_2026": {
    "partidos": {
      "quinielista": [
        {"numero": 1, "porc_1": 92, "porc_X": 6, "porc_2": 2},
        {"numero": 2, "porc_1": 0, "porc_X": 28, "porc_2": 72},
        {"numero": 15, "porc_15L_0": 10, "porc_15L_1": 48, "porc_15L_2": 30, "porc_15L_M": 12,
         "porc_15V_0": 22, "porc_15V_1": 53, "porc_15V_2": 20, "porc_15V_M": 5}
      ]
    }
  }
}"""


class ExtraerEstadoEmbebidoTests(unittest.TestCase):
    def test_decodifica_el_escapado_propio_y_parsea_json(self):
        html = _html_con_estado(ESTADO_JSON)
        estado = afl.extraer_estado_embebido(html)
        self.assertIsInstance(estado, dict)
        self.assertEqual(estado["datosGeneralesQuiniela"]["jornada"], 73)

    def test_ninguna_etiqueta_devuelve_none(self):
        self.assertIsNone(afl.extraer_estado_embebido("<html><body>sin estado</body></html>"))

    def test_json_invalido_devuelve_none(self):
        html = '<script id="eduardo-losilla-state" type="application/json">esto no es json&q;</script>'
        self.assertIsNone(afl.extraer_estado_embebido(html))


class JornadaYEquiposEmbebidosTests(unittest.TestCase):
    def setUp(self):
        self.estado = afl.extraer_estado_embebido(_html_con_estado(ESTADO_JSON))

    def test_jornada_activa_no_se_confunde_con_el_selector_de_temporada(self):
        """Antes, extraer_jornada() hacia max() sobre todo el texto de la
        pagina y devolvia 76 (el total de jornadas de la temporada, que
        aparece en el selector) en vez de la 73 real -aunque el HTML
        tambien contenga el texto "JORNADA 76" en otro sitio."""
        jornada, temporada = afl.jornada_y_temporada_activas(self.estado)
        self.assertEqual(jornada, 73)
        self.assertEqual(temporada, 2026)

    def test_equipos_por_numero_de_partido(self):
        equipos = afl.partidos_de_jornada_embebida(self.estado, 73, 2026)
        self.assertEqual(equipos[1], ("BODOGLIMT", "FREDRIKSTAD"))
        self.assertEqual(equipos[2], ("HAMKAN", "TROMSO"))
        self.assertEqual(equipos[15], ("GANADOR SF1", "GANADOR SF2"))


class ExtraerProbabilidadesDesdeEstadoTests(unittest.TestCase):
    def test_construye_partidos_1x2_y_pleno_al_15(self):
        estado = afl.extraer_estado_embebido(_html_con_estado(ESTADO_JSON))
        resultado = afl.extraer_probabilidades_desde_estado(estado)

        self.assertIsNotNone(resultado)
        self.assertEqual(resultado["jornada"], 73)
        self.assertEqual(len(resultado["partidos_1x2"]), 2)

        p1 = resultado["partidos_1x2"][0]
        self.assertEqual(p1["local"], "BODOGLIMT")
        self.assertEqual(p1["probabilidades_signo"], {"1": 92.0, "X": 6.0, "2": 2.0})

        pleno = resultado["pleno_al_15"]
        self.assertEqual(pleno["local"], "GANADOR SF1")
        self.assertEqual(pleno["probabilidades_goles_visitante"]["M"], 5.0)

    def test_un_porcentaje_real_de_cero_no_se_pierde(self):
        """numero() trata un 0 de tipo str(0 or "") como vacio y lo
        convierte en None -por eso los valores nativos del JSON se
        convierten con float() directo, no con numero()."""
        estado = afl.extraer_estado_embebido(_html_con_estado(ESTADO_JSON))
        resultado = afl.extraer_probabilidades_desde_estado(estado)
        p2 = resultado["partidos_1x2"][1]
        self.assertEqual(p2["probabilidades_signo"]["1"], 0.0)
        self.assertIsNotNone(p2["probabilidades_signo"]["1"])

    def test_sin_estado_devuelve_none(self):
        self.assertIsNone(afl.extraer_probabilidades_desde_estado(None))
        self.assertIsNone(afl.extraer_probabilidades_desde_estado({}))


ESTADO_JSON_4_FUENTES = """{
  "datosGeneralesQuiniela": {"jornada": 73, "temporada": 2026},
  "jornada_73_2026": {
    "partidos": [
      {"num": 1, "local": "BODOGLIMT", "visitante": "FREDRIKSTAD"},
      {"num": 2, "local": "HAMKAN", "visitante": "TROMSO"}
    ]
  },
  "probabilidades_73_2026": {
    "partidos": {
      "tecnicos": [
        {"numero": 1, "porc_1": 78, "porc_X": 16, "porc_2": 6}
      ],
      "quinielista": [
        {"numero": 1, "porc_1": 93, "porc_X": 6, "porc_2": 1},
        {"numero": 2, "porc_1": 22, "porc_X": 30, "porc_2": 48}
      ],
      "lae": [
        {"numero": 1, "porc_1": 77, "porc_X": 13, "porc_2": 10}
      ],
      "real": [
        {"numero": 1, "porc_1": 83, "porc_X": 10, "porc_2": 7}
      ]
    }
  }
}"""


class PromediarFuentesLosillaTests(unittest.TestCase):
    def test_promedia_las_4_fuentes_cuando_todas_traen_el_partido(self):
        """Antes solo se leia "quinielista" (93/6/1) y se tiraban tecnicos
        (78/16/6), lae (77/13/10) y real (83/10/7) aunque estuvieran en la
        misma respuesta -la media real de las 4 es (78+93+77+83)/4=82.75,
        (16+6+13+10)/4=11.25, (6+1+10+7)/4=6.0."""
        estado = afl.extraer_estado_embebido(_html_con_estado(ESTADO_JSON_4_FUENTES))
        resultado = afl.extraer_probabilidades_desde_estado(estado)
        p1 = resultado["partidos_1x2"][0]
        self.assertAlmostEqual(p1["probabilidades_signo"]["1"], 82.75)
        self.assertAlmostEqual(p1["probabilidades_signo"]["X"], 11.25)
        self.assertAlmostEqual(p1["probabilidades_signo"]["2"], 6.0)
        self.assertEqual(set(p1["fuentes_detalle"].keys()), {"tecnicos", "quinielista", "lae", "real"})

    def test_promedia_solo_con_las_fuentes_disponibles_para_ese_partido(self):
        """El partido 2 solo tiene dato en "quinielista" (las otras 3 tablas
        de este fixture no traen el partido 2) -debe usar ese unico valor
        tal cual, sin fallar ni inventar datos de las fuentes ausentes."""
        estado = afl.extraer_estado_embebido(_html_con_estado(ESTADO_JSON_4_FUENTES))
        resultado = afl.extraer_probabilidades_desde_estado(estado)
        p2 = resultado["partidos_1x2"][1]
        self.assertEqual(p2["probabilidades_signo"], {"1": 22.0, "X": 30.0, "2": 48.0})
        self.assertEqual(set(p2["fuentes_detalle"].keys()), {"quinielista"})


def _api_caida(url, parametros=None):
    raise ConnectionError("sin red en las pruebas")


class ExtraerProbabilidadesConMockTests(unittest.TestCase):
    def setUp(self):
        self._original_descargar = afl.descargar
        self._original_descargar_json = afl.descargar_json
        afl.descargar_json = _api_caida
        afl._RESPALDO_API.clear()

    def tearDown(self):
        afl.descargar = self._original_descargar
        afl.descargar_json = self._original_descargar_json
        afl._RESPALDO_API.clear()

    def _api_de_prueba(self):
        import json
        estado = json.loads(ESTADO_JSON)
        self.peticiones = []

        def api(url, parametros=None):
            self.peticiones.append((url, parametros))
            if url.endswith("/datosGeneralesJornada"):
                return estado["datosGeneralesQuiniela"]
            if url.endswith("/jornada"):
                return estado["jornada_73_2026"]
            if url.endswith("/probabilidades"):
                return estado["probabilidades_73_2026"]
            raise AssertionError(url)

        return api

    def test_estado_embebido_vacio_lee_la_api(self):
        """27/12/2026: la pagina incrusta '{}' y los datos solo estan en la API."""
        afl.descargar = lambda url: _html_con_estado("{}")
        afl.descargar_json = self._api_de_prueba()
        resultado = afl.extraer_probabilidades()
        self.assertEqual(resultado["jornada"], 73)
        self.assertEqual(len(resultado["partidos_1x2"]), 2)
        self.assertIsNotNone(resultado["pleno_al_15"])
        self.assertEqual(resultado["origen"]["lectura"], "api")
        self.assertEqual(self.peticiones[1][1], {"jornada": 73, "temporada": 2026})
        self.assertEqual(self.peticiones[2][1], {"num_jornada": 73, "num_temporada": 2026})
        afl.extraer_cuotas()
        self.assertEqual(len(self.peticiones), 3)  # una sola lectura de la API por ejecucion

    def test_con_estado_embebido_no_se_llama_a_la_api(self):
        afl.descargar = lambda url: _html_con_estado(ESTADO_JSON)
        resultado = afl.extraer_probabilidades()
        self.assertEqual(resultado["jornada"], 73)
        self.assertNotIn("lectura", resultado.get("origen") or {})

    def test_estado_vacio_y_api_caida_no_rompe(self):
        afl.descargar = lambda url: _html_con_estado("{}")
        self.assertIsNone(afl.extraer_probabilidades())

    def test_usa_el_estado_embebido_cuando_esta_disponible(self):
        afl.descargar = lambda url: _html_con_estado(ESTADO_JSON)
        resultado = afl.extraer_probabilidades()
        self.assertEqual(resultado["jornada"], 73)
        self.assertEqual(len(resultado["partidos_1x2"]), 2)

    def test_cae_al_scraping_de_html_si_no_hay_estado(self):
        afl.descargar = lambda url: "<html><body>sin estado embebido, sin tablas</body></html>"
        resultado = afl.extraer_probabilidades()
        self.assertIsNone(resultado)


class FusionarCuotasTests(unittest.TestCase):
    def test_conserva_cuotas_previas_si_el_scrape_nuevo_no_trae_valores(self):
        anterior = {
            "cuotas": {
                "partidos": [
                    {"numero": 1, "local": "A", "visitante": "B", "cuota_media_1": 1.5, "cuota_media_X": 3.2, "cuota_media_2": 5.0},
                ]
            }
        }
        nuevo = {
            "partidos": [
                {"numero": 1, "local": "A", "visitante": "B", "cuota_media_1": None, "cuota_media_X": None, "cuota_media_2": None},
            ]
        }

        fusionado = afl.fusionar_cuotas(anterior, nuevo)

        self.assertEqual(fusionado["partidos"][0]["cuota_media_1"], 1.5)

    def test_usa_las_cuotas_nuevas_si_traen_datos_reales(self):
        anterior = {"cuotas": {"partidos": [{"numero": 1, "cuota_media_1": 1.5, "cuota_media_X": 3.2, "cuota_media_2": 5.0}]}}
        nuevo = {"partidos": [{"numero": 1, "cuota_media_1": 1.8, "cuota_media_X": 3.1, "cuota_media_2": 4.2}]}

        fusionado = afl.fusionar_cuotas(anterior, nuevo)

        self.assertEqual(fusionado["partidos"][0]["cuota_media_1"], 1.8)

    def test_sin_scrape_nuevo_conserva_todo_lo_anterior(self):
        anterior = {"cuotas": {"partidos": [{"numero": 1, "cuota_media_1": 1.5}]}}
        self.assertEqual(afl.fusionar_cuotas(anterior, None), anterior["cuotas"])


class ExtraerCuotasJornadaTests(unittest.TestCase):
    def setUp(self):
        self._original_descargar = afl.descargar
        self._original_descargar_json = afl.descargar_json
        afl.descargar_json = _api_caida
        afl._RESPALDO_API.clear()

    def tearDown(self):
        afl.descargar = self._original_descargar
        afl.descargar_json = self._original_descargar_json
        afl._RESPALDO_API.clear()

    def test_usa_la_jornada_del_estado_embebido_no_el_max_del_texto(self):
        afl.descargar = lambda url: _html_con_estado(ESTADO_JSON)
        resultado = afl.extraer_cuotas()
        self.assertIsNotNone(resultado)
        self.assertEqual(resultado["jornada"], 73)


class ArchivarProbabilidadesHistoricoTests(unittest.TestCase):
    """Bug real (18/08/2026): fuente_losilla.json solo guardaba las
    probabilidades de la jornada ACTIVA -en cuanto Losilla pasaba a la
    jornada siguiente, las cuotas de la jornada recien cerrada desaparecian
    para siempre y actualizar_aprendizaje_ia.registrar_sorpresas_mercado()
    se quedaba sin poder detectar sorpresas de esa jornada."""

    def test_archiva_la_jornada_nueva_bajo_su_propia_clave(self):
        probabilidades = {"jornada": 1, "partidos": [{"numero": 1, "probabilidad_1": 44.6}]}
        historico = afl.archivar_probabilidades_historico({}, probabilidades)
        self.assertEqual(historico["jornada_01"]["partidos"][0]["probabilidad_1"], 44.6)

    def test_conserva_la_jornada_vieja_cuando_llega_una_nueva(self):
        anterior = {
            "historico_probabilidades": {
                "jornada_01": {"jornada": 1, "partidos": [{"numero": 1, "probabilidad_1": 44.6}]}
            }
        }
        probabilidades_j2 = {"jornada": 2, "partidos": [{"numero": 1, "probabilidad_1": 58.5}]}

        historico = afl.archivar_probabilidades_historico(anterior, probabilidades_j2)

        self.assertEqual(historico["jornada_01"]["partidos"][0]["probabilidad_1"], 44.6)
        self.assertEqual(historico["jornada_02"]["partidos"][0]["probabilidad_1"], 58.5)

    def test_fusionar_con_anterior_incluye_el_historico(self):
        anterior = {}
        nuevo = {"probabilidades": {"jornada": 1, "partidos": [{"numero": 1, "probabilidad_1": 44.6}]}}
        salida = afl.fusionar_con_anterior(anterior, nuevo, [])
        self.assertIn("jornada_01", salida["historico_probabilidades"])

    def test_sin_jornada_no_archiva_nada(self):
        historico = afl.archivar_probabilidades_historico({}, {"partidos": [{"numero": 1}]})
        self.assertEqual(historico, {})


class OrigenDeLasProbabilidadesTests(unittest.TestCase):
    """23/12/2026: la hora de cada columna y los decimales de las cuotas se guardan con la captura."""

    def test_fechas_y_decimales(self):
        estado = {"probabilidades_32_2027": {
            "fechaModificacion": {"betfair": 1798027037, "lae": 1798007052, "quinielista": "no es una hora"},
            "partidos": {"real": [
                {"numero": 4, "porc_1": 21, "porc_X": 23, "porc_2": 56, "porc_1_dec": 20.93, "porc_X_dec": 23.17, "porc_2_dec": 55.9},
                {"numero": 15, "porc_1_dec": 1, "porc_X_dec": 1, "porc_2_dec": 1},
                {"numero": 5, "porc_1_dec": 43.1, "porc_X_dec": None, "porc_2_dec": 30.2}]}}}
        origen = afl.origen_de_las_probabilidades(estado, 32, 2027)
        self.assertEqual(origen["modificado"], {"betfair": "2026-12-23T11:57:17+00:00", "lae": "2026-12-23T06:24:12+00:00"})
        self.assertEqual(origen["real_decimales"], {"4": [20.93, 23.17, 55.9]})

    def test_sin_bloque_no_rompe(self):
        self.assertEqual(afl.origen_de_las_probabilidades({}, 32, 2027), {"modificado": {}, "real_decimales": {}})
        self.assertEqual(afl.origen_de_las_probabilidades(None, 32, 2027), {"modificado": {}, "real_decimales": {}})


if __name__ == "__main__":
    unittest.main()
