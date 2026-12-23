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
        datos = san.construir(anterior, pedir, datetime(2026, 12, 11, 19, 0, tzinfo=timezone.utc), toca=None)
        self.assertEqual(sorted(datos["equipos"]), ["Getafe", "Mallorca"])  # primera nueva (sin el Rayo viejo), segunda conservada
        self.assertEqual(datos["divisiones"]["primera"]["jornada_liga"], 16)
        self.assertIn("se conserva lo anterior", datos["divisiones"]["segunda"]["estado"])
        self.assertEqual(len([a for a in datos["avisos"] if "no se pudo leer" in a]), 1)

    def test_no_pisa_la_jornada_en_juego_con_la_siguiente(self):
        """12/12/2026: con la J16 empezada el viernes, la fuente ya mostraba la J17 (un solo
        sancionado) y habria borrado los de la jornada que se esta jugando."""
        anterior = {"divisiones": {"primera": {"estado": "ok", "jornada_liga": 15, "leido_en": "antes"}},
                    "equipos": {"Athletic": [{"jugador": "Gerenabarrena", "motivo": "amarillas", "division": "primera"}]}}
        ahora = datetime(2026, 12, 12, 9, 0, tzinfo=timezone.utc)
        datos = san.construir(anterior, lambda url: PAGINA, ahora, pendiente=lambda d, n: True, toca=None)   # PAGINA es la jornada 16
        self.assertEqual(datos["divisiones"]["primera"]["jornada_liga"], 15)
        self.assertEqual(datos["divisiones"]["primera"]["fuente_ya_en_jornada"], 16)
        self.assertIn("Athletic", datos["equipos"])
        # la misma pagina sirve para segunda (sin dato previo): Getafe solo entra por ahi
        self.assertEqual({f["division"] for f in datos["equipos"]["Getafe"]}, {"segunda"})
        # terminada la jornada guardada, entra la nueva
        datos = san.construir(anterior, lambda url: PAGINA, ahora, pendiente=lambda d, n: False, toca=None)
        self.assertEqual(datos["divisiones"]["primera"]["jornada_liga"], 16)
        self.assertEqual(sorted(datos["equipos"]), ["Getafe"])
        self.assertNotIn("fuente_ya_en_jornada", datos["divisiones"]["primera"])

    def test_cliente_identificado(self):
        self.assertEqual(san.CABECERAS["User-Agent"], "quiniela-ia-pipeline/1.0 (python-requests)")


class Respuesta:
    def __init__(self, codigo, texto):
        self.status_code, self.text = codigo, texto


class SancionesDesactualizadasTests(unittest.TestCase):
    """23/12/2026: la lectura estuvo parada desde el 12/12 y sus sancionados, de dos jornadas
    atras, se seguian publicando. Ahora el dato dice si esta desactualizado y por que."""
    AHORA = datetime(2026, 12, 23, 16, 0, tzinfo=timezone.utc)
    BUENA = {"estado": "ok", "jornada_liga": 16, "leido_en": "2026-12-11T18:51:16+00:00"}
    EQUIPOS = {"Getafe": [{"jugador": "Terrats", "motivo": "amarillas", "division": "primera"}]}

    def _caida(self, url):
        raise san.LecturaFallida("HTTP 403, 0 caracteres, sin contenido")

    def test_si_la_fuente_no_responde_desde_hace_dias_el_dato_esta_desactualizado(self):
        datos = san.construir({"divisiones": {"primera": dict(self.BUENA)}, "equipos": self.EQUIPOS}, self._caida, self.AHORA,
                              pendiente=lambda d, n: False, toca=lambda d: 16)
        p = datos["divisiones"]["primera"]
        self.assertEqual((p["desactualizado"], p["de_otra_jornada"]), (True, False))    # es de la jornada que toca, pero nadie la confirma
        self.assertIn("la fuente no responde; la última lectura buena es de hace 12 días", p["motivo_desactualizado"])
        self.assertIn("2026-12-11 18:51", p["motivo_desactualizado"])
        self.assertIn("primera", datos["desactualizado"])
        self.assertTrue(any("DATO DESACTUALIZADO" in a for a in datos["avisos"]))
        self.assertTrue(any("HTTP 403" in a for a in datos["avisos"]))       # el aviso dice que devolvio el servidor
        self.assertIn("Getafe", datos["equipos"])                           # se conserva, pero marcado
        # sin ninguna lectura previa tambien queda marcado, no como "cero sancionados"
        self.assertEqual((datos["divisiones"]["segunda"]["desactualizado"], datos["divisiones"]["segunda"]["de_otra_jornada"]), (True, True))

    def test_cualquier_fallo_se_dice_con_la_edad_del_dato(self):
        """Marc, 23/12/2026: 'si falla la fuente, se indique claramente que los datos estan
        desactualizados'. No hay umbral de horas: se dice siempre, con la edad de lo guardado."""
        hace_poco = {**self.BUENA, "comprobado_en": "2026-12-23T14:00:00+00:00"}
        datos = san.construir({"divisiones": {"primera": hace_poco}, "equipos": self.EQUIPOS}, self._caida, self.AHORA,
                              pendiente=lambda d, n: False, toca=lambda d: 16)
        p = datos["divisiones"]["primera"]
        self.assertEqual((p["desactualizado"], p["de_otra_jornada"]), (True, False))
        self.assertIn("hace 2 horas (2026-12-23 14:00 UTC)", p["motivo_desactualizado"])
        self.assertEqual((san._hace(0.2), san._hace(1.4), san._hace(47), san._hace(72)), ("menos de una hora", "1 horas", "47 horas", "3 días"))
        # si ademas es de otra jornada, se dicen las dos cosas
        datos = san.construir({"divisiones": {"primera": hace_poco}, "equipos": self.EQUIPOS}, self._caida, self.AHORA,
                              pendiente=lambda d, n: False, toca=lambda d: 18)
        p = datos["divisiones"]["primera"]
        self.assertEqual((p["desactualizado"], p["de_otra_jornada"]), (True, True))
        self.assertIn("la que toca es la 18; la fuente no responde", p["motivo_desactualizado"])

    def test_si_falla_se_anota_que_responde_la_misma_web(self):
        datos = san.construir({}, self._caida, self.AHORA, toca=None, sonda=lambda: "/robots.txt HTTP 502 (107 caracteres)")
        self.assertIn("/robots.txt HTTP 502", datos["diagnostico"])
        self.assertNotIn("diagnostico", san.construir({}, lambda url: PAGINA, self.AHORA, toca=None, sonda=lambda: "x"))

    def test_lo_guardado_de_otra_jornada_de_liga_esta_desactualizado(self):
        """La fuente responde, pero si lo guardado no es de la jornada que toca (ni de una que
        siga en juego), no vale: es el caso de Tchouaméni y Enric Gallego del 18-19/12."""
        datos = san.construir({}, lambda url: PAGINA, self.AHORA, pendiente=lambda d, n: False, toca=lambda d: 18)   # PAGINA: jornada 16
        p = datos["divisiones"]["primera"]
        self.assertEqual((p["estado"], p["jornada_liga"], p["jornada_que_toca"], p["desactualizado"], p["de_otra_jornada"]), ("ok", 16, 18, True, True))
        self.assertIn("jornada 16 de liga y la que toca es la 18", p["motivo_desactualizado"])
        # la misma lectura, si esa es la jornada que toca, vale
        datos = san.construir({}, lambda url: PAGINA, self.AHORA, pendiente=lambda d, n: False, toca=lambda d: 16)
        self.assertFalse(datos["divisiones"]["primera"]["desactualizado"])
        self.assertEqual(datos["desactualizado"], [])
        # y la jornada guardada que sigue en juego vale aunque el calendario ya mire a la siguiente
        datos = san.construir({}, lambda url: PAGINA, self.AHORA, pendiente=lambda d, n: True, toca=lambda d: 17)
        self.assertFalse(datos["divisiones"]["primera"]["desactualizado"])

    def test_la_marca_se_recalcula_y_no_se_hereda(self):
        vieja = {**self.BUENA, "desactualizado": True, "motivo_desactualizado": "viejo"}
        datos = san.construir({"divisiones": {"primera": vieja}}, lambda url: PAGINA, self.AHORA, pendiente=lambda d, n: False, toca=lambda d: 16)
        self.assertFalse(datos["divisiones"]["primera"]["desactualizado"])
        self.assertNotIn("motivo_desactualizado", datos["divisiones"]["primera"])
        self.assertEqual(datos["divisiones"]["primera"]["comprobado_en"], "2026-12-23T16:00:00+00:00")

    def test_un_aplazado_no_deja_la_jornada_en_juego_para_siempre(self):
        cal = {"jornadas": [{"jornada": 16, "partidos": [
            {"local": "A", "visitante": "B", "fecha": "2026-12-13", "estado": "Jugado"},
            {"local": "C", "visitante": "D", "fecha": "2026-12-14", "estado": "Pendiente"}]}]}
        self.assertTrue(san.jornada_en_juego("primera", 16, datetime(2026, 12, 13).date(), cal))     # el lunes aun no se ha jugado
        self.assertFalse(san.jornada_en_juego("primera", 16, datetime(2026, 12, 23).date(), cal))    # aplazado: ya no la sostiene
        self.assertFalse(san.jornada_en_juego("primera", 17, datetime(2026, 12, 13).date(), cal))

    def test_la_jornada_que_toca_es_la_primera_con_media_jornada_por_jugar(self):
        def jornada(n, jugados, total=10):
            return {"jornada": n, "partidos": [{"estado": "Jugado" if i < jugados else "Pendiente"} for i in range(total)]}
        self.assertEqual(san.jornada_que_toca("primera", {"jornadas": [jornada(16, 10), jornada(17, 9), jornada(18, 0)]}), 18)   # un aplazado no cuenta
        self.assertEqual(san.jornada_que_toca("primera", {"jornadas": [jornada(16, 10), jornada(17, 4), jornada(18, 0)]}), 17)
        self.assertIsNone(san.jornada_que_toca("primera", {}))

    def test_el_fallo_dice_que_devolvio_el_servidor(self):
        llamadas = []

        def get(url, **k):
            llamadas.append(k["headers"]["User-Agent"])
            return Respuesta(403, "")
        with self.assertRaises(san.LecturaFallida) as fallo:
            san.pedir_pagina("https://x", get=get, dormir=lambda s: None)
        self.assertIn("HTTP 403", str(fallo.exception))
        self.assertIn("sin contenido", str(fallo.exception))
        self.assertEqual(llamadas, ["quiniela-ia-pipeline/1.0 (python-requests)"] * 2)      # un reintento, mismo cliente
        self.assertEqual(san.pedir_pagina("https://x", get=lambda url, **k: Respuesta(200, PAGINA), dormir=lambda s: None), PAGINA)

    def test_el_fichero_publicado_lleva_la_marca_en_las_dos_divisiones(self):
        import json
        datos = json.loads((ROOT / "data" / "memoria_ia" / "fuente_sanciones_laliga.json").read_text(encoding="utf-8"))
        for division in ("primera", "segunda"):
            bloque = datos["divisiones"][division]
            self.assertIn(bloque["desactualizado"], (True, False))
            self.assertIn(bloque["de_otra_jornada"], (True, False))
            if bloque["desactualizado"]:
                self.assertTrue(bloque["motivo_desactualizado"])
                self.assertIn(division, datos["desactualizado"])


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

    def _con_sanciones(self, bloque_primera, calendarios=None):
        pred = {"jornada": 29, "partidos": [{"num": 7, "local": "Real Sociedad de Futbol", "visitante": "Getafe CF",
                                             "lesiones_laliga_local": [self.LESION], "lesiones_laliga_visitante": [self.LESION]}]}
        sanciones = {"fuente": "ff", "divisiones": {"primera": bloque_primera},
                     "equipos": {"Getafe": [{"jugador": "Terrats", "motivo": "amarillas", "division": "primera"}]}}
        jornada = {"partidos": [{"num": 7, "local": "Real Sociedad de Futbol", "visitante": "Getafe CF", "competicion_resuelta": "primera_division"}]}
        return disp.construir_bloque(pred, sanciones, {}, {"equipos": {}}, jornada, datetime(2026, 12, 23, 16, 0, tzinfo=timezone.utc), calendarios)

    CAL18 = {"primera": {"jornadas": [{"jornada": 18, "partidos": [{"local": "Real Sociedad de Futbol", "visitante": "Getafe CF"}]}]}}

    def test_sancionados_de_otra_jornada_no_se_publican_ni_se_cuentan(self):
        """23/12/2026: 'desactualizado' es desconocido. No se lista al sancionado viejo ni se
        suma a las bajas seguras, y el bloque dice en que partidos pasa y por que."""
        viejo = {"estado": "fallo: LecturaFallida; se conserva lo anterior", "jornada_liga": 16, "desactualizado": True, "de_otra_jornada": True,
                 "motivo_desactualizado": "lo guardado es de la jornada 16 de liga y la que toca es la 18; la fuente no responde"}
        for calendarios in (None, self.CAL18):          # sin calendario manda la marca del fichero; con calendario, el partido
            b = self._con_sanciones(viejo, calendarios)
            v = b["partidos"]["7"]["visitante"]
            self.assertNotIn("sancionados", v)
            self.assertEqual((v["sanciones"], v["bajas_seguras"]), ("desactualizado", 1))
            self.assertIn("jornada 16", v["sanciones_aviso"])
            self.assertEqual(list(b["partidos_con_sanciones_desactualizadas"]), ["7"])
            self.assertEqual(b["partidos_con_sanciones_sin_confirmar"], {})
        self.assertIn("jornada 16", b["fuentes"]["sanciones"]["desactualizado"]["primera"])
        # un fichero antiguo, sin la marca, con la lectura fallida y sin calendario que lo respalde: tampoco
        b = self._con_sanciones({"estado": "fallo: ValueError; se conserva lo anterior", "jornada_liga": 16})
        self.assertEqual(b["partidos"]["7"]["visitante"]["sanciones"], "desactualizado")

    def test_sancionados_de_la_jornada_correcta_sin_confirmar_se_publican_con_aviso(self):
        """La fuente ha dejado de responder, pero lo guardado es de la jornada de liga de este
        partido: se publica y se cuenta, diciendo de cuando es."""
        sin_confirmar = {"estado": "fallo: LecturaFallida; se conserva lo anterior", "jornada_liga": 18, "desactualizado": True, "de_otra_jornada": False,
                         "motivo_desactualizado": "la fuente no responde; la última lectura buena es de hace 3 días (2026-12-20 16:17 UTC)"}
        b = self._con_sanciones(sin_confirmar, self.CAL18)
        v = b["partidos"]["7"]["visitante"]
        self.assertEqual(([s["jugador"] for s in v["sancionados"]], v["bajas_seguras"], v["sanciones"]), (["Terrats"], 2, "sin_confirmar"))
        self.assertIn("hace 3 días", v["sanciones_aviso"])
        self.assertEqual((list(b["partidos_con_sanciones_sin_confirmar"]), b["partidos_con_sanciones_desactualizadas"]), (["7"], {}))
        self.assertIn("hace 3 días", b["fuentes"]["sanciones"]["desactualizado"]["primera"])
        # sin calendario no se puede comprobar que sean de este partido: no se publican
        self.assertEqual(self._con_sanciones(sin_confirmar)["partidos"]["7"]["visitante"]["sanciones"], "desactualizado")

    def test_los_sancionados_tienen_que_ser_de_la_jornada_de_liga_del_partido(self):
        cal = {"primera": {"jornadas": [{"jornada": 18, "partidos": [{"local": "Real Sociedad de Futbol", "visitante": "Getafe CF"}]}]}}
        buena = {"estado": "ok", "jornada_liga": 16, "desactualizado": False}
        b = self._con_sanciones(buena, cal)
        v = b["partidos"]["7"]["visitante"]
        self.assertEqual(v["sanciones"], "desactualizado")
        self.assertIn("jornada 16 de liga y este partido es de la 18", v["sanciones_aviso"])
        self.assertIn("aplazado o adelantado", v["sanciones_aviso"])
        self.assertNotIn("aplazado", disp.aviso_de_sanciones({"divisiones": {"primera": {**buena, "jornada_liga": 17}}}, "primera_division", 18)[0])
        self.assertEqual(disp.aviso_de_sanciones({"divisiones": {"primera": buena}}, "primera_division", 16), (None, True))
        # si coinciden, se publican y cuentan
        b = self._con_sanciones({**buena, "jornada_liga": 18}, cal)
        v = b["partidos"]["7"]["visitante"]
        self.assertEqual(([s["jugador"] for s in v["sancionados"]], v["bajas_seguras"]), (["Terrats"], 2))
        self.assertEqual(b["partidos_con_sanciones_desactualizadas"], {})
        self.assertEqual(b["fuentes"]["sanciones"]["desactualizado"], {})
        self.assertEqual(disp.jornada_de_liga(cal["primera"], "Getafe CF", "Real Sociedad de Futbol"), None)   # la ida no es la vuelta

    def test_la_jornada_de_liga_no_confunde_al_espanyol_con_el_barcelona(self):
        """Caso real de la J31: Valencia-Espanyol (jornada 17) casaba con Valencia-Barcelona (jornada 4)."""
        cal = {"jornadas": [{"jornada": 4, "partidos": [{"local": "Valencia CF", "visitante": "FC Barcelona"}]},
                            {"jornada": 17, "partidos": [{"local": "Valencia CF", "visitante": "RCD Espanyol de Barcelona"}]}]}
        self.assertEqual(disp.jornada_de_liga(cal, "Valencia CF", "RCD Espanyol de Barcelona"), 17)
        self.assertEqual(disp.jornada_de_liga(cal, "Valencia CF", "FC Barcelona"), 4)
        self.assertIsNone(disp.jornada_de_liga(cal, "Valencia", "Barcelona"))          # el flexible deja dos candidatos: no se adivina
        self.assertIsNone(disp.jornada_de_liga(cal, "Valencia CF", "Real Betis Balompie"))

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
