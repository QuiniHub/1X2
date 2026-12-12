"""Quien falta antes del cierre (Marc, 11/12/2026): sancionados de LaLiga, titulares de
futbol femenino y el bloque 'disponibilidad' que la foto pre-cierre guarda con la prediccion."""
import sys
import unittest
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import actualizar_fuente_sanciones_laliga as san
import actualizar_ultima_hora as uh
import congelar_bloques_sombra as cbs
import publicar_disponibilidad as disp

PAGINA = """<html><head><title>Sancionados - Jornada 16 - LaLiga 2026/27</title></head><body>
<section class="mod sancionados col-12"><div><header class="title"><span><a href="#"> Getafe </a></span></header>
 <div class="elemento sancionado"><div class="datos"><a class="jugador" href="https://x/terrats"> Ramón Terrats </a>
  <span class="sancion"> Acumulación de tarjetas <div class="tarjetascontainer"><span>1r ciclo</span></div></span></div>
  <div class="links-c sancion-noticia"><a class="lesion link" href="https://x/noticia"><span class="label">Noticia</span></a></div></div>
 <div class="elemento sancionado"><div class="datos"><a class="jugador" href="https://x/boselli">Sebastián Boselli</a>
  <span class="sancion">Doble amarilla</span></div></div>
</div></section>
<section class="mod sancionados"><header class="title"><a>Athletic</a></header></section>
</body></html>"""


class SancionadosTests(unittest.TestCase):
    def test_extrae_equipo_jugador_motivo_y_jornada(self):
        equipos, jornada = san.extraer_sancionados(PAGINA)
        self.assertEqual(jornada, 16)
        self.assertEqual(list(equipos), ["Getafe"])                     # un equipo sin jugadores no se lista
        self.assertEqual([(f["jugador"], f["motivo"]) for f in equipos["Getafe"]],
                         [("Ramón Terrats", "Acumulación de tarjetas"), ("Sebastián Boselli", "Doble amarilla")])
        self.assertEqual(equipos["Getafe"][0]["noticia_url"], "https://x/noticia")

    def test_una_pagina_que_no_es_la_de_sancionados_no_cuenta_como_cero_sancionados(self):
        with self.assertRaises(ValueError):
            san.extraer_sancionados("<html><head><title>403 Forbidden</title></head><body></body></html>")

    def test_si_falla_una_division_se_conserva_lo_anterior_de_esa(self):
        anterior = {"divisiones": {"segunda": {"estado": "ok", "jornada_liga": 17}},
                    "equipos": {"Mallorca": [{"jugador": "Soumahoro", "motivo": "Roja directa", "division": "segunda"}],
                                "Rayo": [{"jugador": "Viejo", "motivo": "x", "division": "primera"}]}}

        def pedir(url):
            if "laliga2" in url:
                raise RuntimeError("caida")
            return PAGINA
        datos = san.construir(anterior, pedir, datetime(2026, 12, 11, 19, 0, tzinfo=timezone.utc))
        self.assertEqual(sorted(datos["equipos"]), ["Getafe", "Mallorca"])  # primera nueva (sin el Rayo viejo), segunda conservada
        self.assertEqual(datos["divisiones"]["primera"]["jornada_liga"], 16)
        self.assertIn("se conserva lo anterior", datos["divisiones"]["segunda"]["estado"])
        self.assertEqual(len(datos["avisos"]), 1)

    def test_no_pisa_la_jornada_en_juego_con_la_siguiente(self):
        """12/12/2026: con la J16 empezada el viernes, la fuente ya mostraba la J17 (un solo
        sancionado) y habria borrado los de la jornada que se esta jugando."""
        anterior = {"divisiones": {"primera": {"estado": "ok", "jornada_liga": 15, "leido_en": "antes"}},
                    "equipos": {"Athletic": [{"jugador": "Gerenabarrena", "motivo": "amarillas", "division": "primera"}]}}
        ahora = datetime(2026, 12, 12, 9, 0, tzinfo=timezone.utc)
        datos = san.construir(anterior, lambda url: PAGINA, ahora, pendiente=lambda d, n: True)   # PAGINA es la jornada 16
        self.assertEqual(datos["divisiones"]["primera"]["jornada_liga"], 15)
        self.assertEqual(datos["divisiones"]["primera"]["fuente_ya_en_jornada"], 16)
        self.assertIn("Athletic", datos["equipos"])
        # la misma pagina sirve para segunda (sin dato previo): Getafe solo entra por ahi
        self.assertEqual({f["division"] for f in datos["equipos"]["Getafe"]}, {"segunda"})
        # terminada la jornada guardada, entra la nueva
        datos = san.construir(anterior, lambda url: PAGINA, ahora, pendiente=lambda d, n: False)
        self.assertEqual(datos["divisiones"]["primera"]["jornada_liga"], 16)
        self.assertEqual(sorted(datos["equipos"]), ["Getafe"])
        self.assertNotIn("fuente_ya_en_jornada", datos["divisiones"]["primera"])

    def test_cliente_identificado(self):
        self.assertEqual(san.CABECERAS["User-Agent"], "quiniela-ia-pipeline/1.0 (python-requests)")


class TitularesFemeninoTests(unittest.TestCase):
    AHORA = datetime(2026, 12, 11, 20, 0, tzinfo=timezone.utc)

    def _n(self, titulo, seccion=None):
        n = {"titulo": titulo, "url": "https://x/" + titulo[:12].replace(" ", "-"), "fuente": "AS", "fecha": "2026-12-11T10:00:00+00:00"}
        return {**n, "seccion": seccion} if seccion else n

    def test_cada_titular_solo_vale_para_los_equipos_de_su_seccion(self):
        partidos = [{"num": 5, "local": "Club Atletico de Madrid", "visitante": "Valencia CF"},
                    {"num": 11, "local": "Valencia (F)", "visitante": "Barcelona (F)"},
                    {"num": 13, "local": "Real Sociedad (F)", "visitante": "At. Madrid (F)"}]
        noticias = [self._n("El Valencia pierde a su portero por lesion"),
                    self._n("El Valencia recupera a su capitana para recibir al Barça", "femenino"),
                    self._n("El Atlético viaja a San Sebastián con dos bajas", "femenino"),
                    self._n("El juvenil del Valencia gana", "femenino")]
        r = uh.emparejar(noticias, partidos, self.AHORA)
        self.assertEqual([f["titulo"] for f in r["5"]], ["El Valencia pierde a su portero por lesion"])
        self.assertEqual([f["titulo"] for f in r["11"]], ["El Valencia recupera a su capitana para recibir al Barça"])
        self.assertEqual(r["11"][0]["equipos"], ["Valencia (F)", "Barcelona (F)"])
        self.assertEqual([f["equipos"] for f in r["13"]], [["At. Madrid (F)"]])

    def test_los_canales_femeninos_solo_se_leen_si_hay_partidos_femeninos(self):
        pedidos = []

        def pedir(url):
            pedidos.append(url)
            return b"<rss><channel></channel></rss>"
        uh.construir({"jornada": 1, "partidos": [{"num": 1, "local": "Getafe CF", "visitante": "Girona FC"}]}, None, self.AHORA, pedir)
        self.assertEqual(len(pedidos), len(uh.CANALES))
        pedidos.clear()
        r = uh.construir({"jornada": 1, "partidos": [{"num": 1, "local": "Valencia (F)", "visitante": "Sevilla (F)"}]}, None, self.AHORA, pedir)
        self.assertEqual(len(pedidos), len(uh.CANALES) + len(uh.CANALES_FEMENINO))
        self.assertEqual([c.get("seccion") for c in r["canales"]][-2:], ["femenino", "femenino"])
        self.assertEqual(uh.frases_de("Valencia (F)"), [])              # contra los canales masculinos, nada
        self.assertIn("atletico", uh.frases_de_femenino("At. Madrid (F)"))


class BloqueDisponibilidadTests(unittest.TestCase):
    LESION = {"jugador": "Uno", "categoria": "lesionado", "lesion": "Rotura", "probabilidad_disponibilidad": 0.0}
    DUDA = {"jugador": "Dos", "categoria": "duda", "lesion": "Golpe"}

    def _bloque(self, jornada=None):
        pred = {"jornada": 29, "partidos": [
            {"num": 7, "local": "Real Sociedad de Futbol", "visitante": "Getafe CF",
             "lesiones_laliga_local": [self.LESION], "lesiones_laliga_visitante": [self.LESION, self.DUDA]},
            {"num": 13, "local": "Real Sociedad (F)", "visitante": "At. Madrid (F)"},
            {"num": 3, "local": "Real Madrid CF", "visitante": "Bodo/Glimt", "lesiones_laliga_local": [self.LESION],
             "lesiones_laliga_visitante": []}],
            "pleno15": {"num": 15, "local": "Real Madrid CF", "visitante": "CA Osasuna"}}
        sanciones = {"fuente": "ff", "actualizado_en": "2026-12-11T18:51:16+00:00",
                     "divisiones": {"primera": {"estado": "ok", "jornada_liga": 16}},
                     "equipos": {"Getafe": [{"jugador": "Terrats", "motivo": "Acumulación de tarjetas", "division": "primera"}],
                                 "Real Madrid": [{"jugador": "Tchouaméni", "motivo": "Roja directa", "division": "primera"}]}}
        lesiones = {"fuente": "ff", "actualizado_en": "2026-12-11T18:42:01+00:00",
                    "equipos": {"Real Madrid": [self.LESION], "Osasuna": [self.DUDA], "Getafe": [self.LESION], "Real Sociedad": [self.LESION]}}
        ultima = {"jornada": 29, "generado_en": "2026-12-11T18:42:56+00:00", "canales": [{"estado": "ok"}],
                  "partidos": {"7": [{"titulo": "T", "url": "https://x", "fuente": "AS", "fecha": "f", "equipos": ["Getafe CF"], "temas": ["bajas"]}]}}
        jornada = jornada or {"partidos": [
            {"num": 7, "local": "Real Sociedad de Futbol", "visitante": "Getafe CF", "competicion_resuelta": "primera_division"},
            {"num": 13, "local": "Real Sociedad (F)", "visitante": "At. Madrid (F)", "competicion_resuelta": "liga_f"},
            {"num": 3, "local": "Real Madrid CF", "visitante": "Bodo/Glimt", "competicion_resuelta": "champions_league"}],
            "pleno15": {"num": 15, "local": "Real Madrid CF", "visitante": "CA Osasuna", "competicion_resuelta": "primera_division"}}
        return disp.construir_bloque(pred, sanciones, ultima, lesiones, jornada, datetime(2026, 12, 11, 19, 0, tzinfo=timezone.utc))

    def test_liga_lleva_lesionados_sancionados_y_titulares(self):
        p = self._bloque()["partidos"]["7"]
        self.assertEqual(p["visitante"]["fuente_bajas"], "futbolfantasy")
        self.assertEqual([s["jugador"] for s in p["visitante"]["sancionados"]], ["Terrats"])
        self.assertEqual((p["visitante"]["bajas_seguras"], p["visitante"]["dudas_n"]), (2, 1))   # 1 lesionado + 1 sancionado
        self.assertEqual((p["local"]["bajas_seguras"], p["local"]["sancionados"]), (1, []))
        self.assertEqual(p["titulares"][0]["temas"], ["bajas"])

    def test_sin_fuente_es_desconocido_y_no_cero_bajas(self):
        b = self._bloque()
        self.assertEqual(b["partidos"]["13"]["local"], {"equipo": "Real Sociedad (F)", "fuente_bajas": "sin_fuente"})
        self.assertNotIn("bajas_seguras", b["partidos"]["13"]["visitante"])
        self.assertEqual((b["partidos_con_fuente_de_bajas"], b["partidos_sin_fuente_de_bajas"]), (2, 2))

    def test_las_sanciones_de_liga_no_se_aplican_fuera_de_la_liga(self):
        p = self._bloque()["partidos"]["3"]
        self.assertEqual(p["local"]["sanciones"], "sin_fuente")          # Tchouaméni esta sancionado en LIGA, no en Europa
        self.assertNotIn("sancionados", p["local"])
        self.assertEqual(p["local"]["bajas_seguras"], 1)
        self.assertEqual(p["visitante"]["fuente_bajas"], "sin_fuente")
        pleno = self._bloque()["partidos"]["15"]
        self.assertEqual([s["jugador"] for s in pleno["local"]["sancionados"]], ["Tchouaméni"])
        self.assertEqual(pleno["visitante"]["dudas_n"], 1)               # sin lesiones en el pleno: se buscan en la fuente

    def test_fichero_de_otra_temporada_no_presta_la_competicion(self):
        otra = {"partidos": [{"num": 7, "local": "Elche CF", "visitante": "Sevilla FC", "competicion_resuelta": "primera_division"}]}
        p = self._bloque(otra)["partidos"]["7"]
        self.assertIsNone(p["competicion"])
        self.assertEqual(p["visitante"]["sanciones"], "sin_fuente")

    def test_lleva_la_pregunta_escrita_antes_y_se_congela_con_la_foto(self):
        b = self._bloque()
        self.assertEqual(b["pregunta_prerregistrada"]["escrita_el"], "2026-12-11")
        self.assertEqual(b["fuentes"]["sanciones"]["jornada_liga"], {"primera": 16})
        self.assertIn("disponibilidad", cbs.BLOQUES_SOMBRA)
        texto = (ROOT / "actualizar_todo.py").read_text(encoding="utf-8")
        self.assertLess(texto.index('"actualizar_fuente_sanciones_laliga.py"'), texto.index('"publicar_disponibilidad.py"'))
        self.assertLess(texto.index('"actualizar_ultima_hora.py"'), texto.index('"publicar_disponibilidad.py"'))
        self.assertLess(texto.index('"publicar_disponibilidad.py"'), texto.index('"guardar_snapshot_prediccion.py"'))


if __name__ == "__main__":
    unittest.main()
