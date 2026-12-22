"""Lista completa de intercambios al mismo precio y propuestas guardadas antes del cierre (22/12/2026).

La J31 es la prueba de funcionamiento: sus cuotas (captura de las 11:34 UTC del 19/12/2026),
sus observaciones y su resultado estan fijados aqui para que el test no dependa del repo."""
import sys
import tempfile
import unittest
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import alternativas_boleto as ab
import decisiones_boleto as db
import intercambios_boleto as ib
import revisar_boleto as rb

J31_CUOTAS = [[66, 19, 15], [43, 29, 28], [30, 26, 44], [83, 10, 7], [60, 22, 18], [26, 27, 47], [53, 26, 21],
              [9, 13, 78], [31, 30, 39], [66, 20, 14], [28, 28, 44], [49, 28, 23], [47, 29, 24], [41, 30, 29]]
J31_OBS = [(2, "X2"), (3, "1"), (6, "X"), (7, "X"), (9, "1"), (11, "1X"), (12, "X"), (13, "X"), (14, "X"), (2, "X2"),
           (3, "1"), (5, "X2"), (6, "X"), (7, "X"), (9, "1X"), (10, "1"), (12, "1X"), (14, "1")]
J31_SELLADO = "1 1X2 12 1 1 2 1 2 1X 1 X2 1X 1 1".split()
J31_OFICIALES = "1 2 2 1 1 2 1 2 1 1 2 1 1 X".split()
J31_PREMIOS = {"14": {"premio_eur": 545.82}, "13": {"premio_eur": 14.26}, "12": {"premio_eur": 4.34},
               "11": {"premio_eur": 0.0}, "10": {"premio_eur": 0.0}}
CORTE = datetime(2026, 12, 19, 12, 0, tzinfo=timezone.utc)
ANTES = datetime(2026, 12, 19, 11, 51, tzinfo=timezone.utc)
DESPUES = datetime(2026, 12, 22, 9, 0, tzinfo=timezone.utc)


def _probs():
    return [{s: v / sum(t) for s, v in zip("1X2", t)} for t in J31_CUOTAS]


def _obs(momento="antes_del_cierre"):
    return [{"id": f"P{n}-{i}", "num": n, "tipo": "lectura_de_futbol", "signos_sugeridos": list(s), "que_se_vio": f"visto {i}",
             "fuente": "prueba", "momento": momento} for i, (n, s) in enumerate(J31_OBS)]


class ListaJ31Tests(unittest.TestCase):
    def setUp(self):
        self.lista = ib.todos(J31_SELLADO, _probs(), [1, 2, 3, 4, 5, 6, 7, 8], _obs())

    def test_reproduce_los_156_intercambios_y_los_diez_que_suben_el_14(self):
        self.assertEqual((self.lista["total"], self.lista["mejoran_el_14"]), (156, 10))
        self.assertAlmostEqual(self.lista["p14_del_boleto"], 0.002033, places=6)
        primero = self.lista["intercambios"][0]
        self.assertEqual((primero["entra"]["num"], primero["entra"]["signo"], primero["sale"]["num"], primero["sale"]["signo"]), (9, "2", 2, "2"))
        self.assertAlmostEqual(primero["p14"], 0.002399, places=6)

    def test_los_tres_que_daban_el_14_estan_entre_los_que_lo_subian(self):
        con_14 = [(i + 1, x["entra"]["num"], x["entra"]["signo"], x["sale"]["num"], x["sale"]["signo"])
                  for i, x in enumerate(self.lista["intercambios"])
                  if x["mejora_el_14"] and sum(o in s for o, s in zip(J31_OFICIALES, x["signos"])) == 14]
        self.assertEqual(con_14, [(3, 14, "X", 12, "X"), (5, 14, "X", 11, "X"), (7, 14, "X", 3, "1")])
        # y el primero de la lista se quedaba en 12
        self.assertEqual(sum(o in s for o, s in zip(J31_OFICIALES, self.lista["intercambios"][0]["signos"])), 12)

    def test_cada_intercambio_conserva_las_columnas(self):
        for x in self.lista["intercambios"]:
            columnas = 1
            for s in x["signos"]:
                columnas *= len(s)
            self.assertEqual(columnas, 48)

    def test_candidato_es_mejora_mas_observacion_a_favor_y_se_ve_lo_que_va_en_contra(self):
        tercero = self.lista["intercambios"][2]                    # X de Tenerife por la X del Sabadell
        self.assertTrue(tercero["candidato_a_revision"])
        self.assertEqual([o["signos_sugeridos"] for o in tercero["a_favor"]], [["X"]])
        self.assertEqual(len(tercero["en_contra"]), 2)             # dos observaciones sugerian la X del Sabadell
        primero = self.lista["intercambios"][0]                    # sube el 14, pero nadie vio el 2 del Girona
        self.assertFalse(primero["candidato_a_revision"])
        self.assertEqual(primero["a_favor"], [])
        peores = [x for x in self.lista["intercambios"] if not x["mejora_el_14"]]
        self.assertFalse(any(x["candidato_a_revision"] for x in peores))

    def test_las_observaciones_historicas_no_cuentan(self):
        lista = ib.todos(J31_SELLADO, _probs(), None, _obs("historica"))
        self.assertEqual(lista["candidatos_a_revision"], 0)
        self.assertNotIn("elige8", lista["intercambios"][0])

    def test_avisa_si_el_cambio_mueve_el_coste_del_elige8(self):
        primero = self.lista["intercambios"][0]                    # quita un signo del triple de P2, que esta en el Elige 8
        self.assertEqual(primero["elige8"], {"coste_antes_eur": 3.0, "coste_despues_eur": 2.0, "cambia_el_coste": True})
        tercero = self.lista["intercambios"][2]                    # P14 y P12 no estan entre los 8
        self.assertFalse(tercero["elige8"]["cambia_el_coste"])

    def test_recomendaciones_y_su_evaluacion(self):
        bloque = ib.bloque_para_el_registro(J31_SELLADO, _probs(), [1, 2, 3, 4, 5, 6, 7, 8], _obs())
        self.assertEqual(len(bloque["primeros"]), 10)
        self.assertEqual(len(bloque["todos_en_corto"]), 156)
        recs = bloque["recomendaciones"]
        self.assertEqual((recs["mejor_intercambio_matematico"]["entra"]["num"], recs["x_del_ojeador"]["entra"]["num"],
                          recs["proteger_favorito_debil"]["entra"]["num"]), (9, 14, 14))
        ev = ib.evaluar(bloque, J31_SELLADO, J31_OFICIALES)
        self.assertEqual(ev["aciertos_del_boleto"], 13)
        self.assertEqual({k: v["aciertos"] for k, v in ev["recomendaciones"].items()},
                         {"mejor_intercambio_matematico": 12, "x_del_ojeador": 14, "proteger_favorito_debil": 14})
        self.assertEqual(ev["de_los_que_mejoraban_el_14"], {"total": 10, "gana": 3, "pierde": 1, "igual": 6, "habrian_dado_14": 3})
        self.assertEqual(ev["de_todos"]["total"], 156)

    def test_el_resumen_no_decide_con_menos_de_veinte_jornadas(self):
        bloque = ib.bloque_para_el_registro(J31_SELLADO, _probs(), None, _obs())
        ev = ib.evaluar(bloque, J31_SELLADO, J31_OFICIALES)
        r = ib.resumen([ev, None])["estrategias"]
        self.assertEqual((r["x_del_ojeador"]["jornadas"], r["x_del_ojeador"]["ganan"], r["x_del_ojeador"]["catorces"]), (1, 1, 1))
        self.assertEqual(r["mejor_intercambio_matematico"]["pierden"], 1)
        self.assertTrue(r["x_del_ojeador"]["estado"].startswith("midiendo"))

    def test_sin_intercambio_que_cumpla_la_estrategia_no_recomienda_nada(self):
        # todo fijo salvo un doble: no hay triple del que quitar ni X observada
        signos = ["1"] * 13 + ["1X"]
        probs = [{"1": 0.8, "X": 0.12, "2": 0.08}] * 14
        lista = ib.todos(signos, probs)
        recs = ib.recomendaciones(lista, signos, probs)
        self.assertEqual(recs["x_del_ojeador"], None)
        self.assertEqual(recs["proteger_favorito_debil"], None)   # ningun favorito por debajo del 45 %


class MismaVaraTests(unittest.TestCase):
    """El fallo de la J31: se elegia el donante con una vara y se valoraba con otra."""

    def _partidos(self):
        # el mercado de la prediccion dice que en P12 la X es el signo mas flojo y en P11 no; las cuotas, al reves
        partidos = {n: {"num": n, "local": f"L{n}", "visitante": f"V{n}", "mercado_losilla": dict(zip("1X2", t))}
                    for n, t in enumerate(J31_CUOTAS, 1)}
        partidos[11]["mercado_losilla"] = {"1": 20.0, "X": 22.0, "2": 58.0}
        partidos[12]["mercado_losilla"] = {"1": 42.0, "X": 33.0, "2": 25.0}
        return partidos

    def test_con_probs_se_elige_y_se_valora_con_ellas(self):
        c = rb.cambio_mismo_precio(J31_SELLADO, self._partidos(), 14, "X", probs=_probs())
        self.assertEqual((c["donante"], c["signo_que_sale"]), (12, "X"))
        self.assertAlmostEqual(c["p14_despues"], 0.00224, places=5)
        self.assertEqual(c["p_signo_que_entra"], 30.0)

    def test_sin_probs_sigue_usando_el_mercado_de_la_prediccion(self):
        c = rb.cambio_mismo_precio(J31_SELLADO, self._partidos(), 14, "X")
        self.assertEqual(c["donante"], 11)

    def test_el_registro_guarda_el_donante_de_la_vara_con_que_valora(self):
        pred = {"jornada": 31, "generado_en": "2026-12-19T11:57:00+00:00", "partidos": list(self._partidos().values())}
        reg = db.construir_registro(" ".join(J31_SELLADO), pred, {}, [1, 2, 3, 4, 5, 6, 7, 8], "1-1", CORTE, ANTES,
                                    cuotas=_probs(), observaciones=_obs())
        cambio = [d for d in reg["dejados_fuera"] if d["num"] == 14 and d["dejado_fuera"] == "X"][0]["cambio_mismo_precio"]
        self.assertEqual((cambio["donante"], cambio["p14_despues"]), (12, 0.00224))
        self.assertEqual((reg["intercambios"]["total"], reg["intercambios"]["mejoran_el_14"]), (156, 10))
        ev = db.evaluar(reg, J31_OFICIALES)
        self.assertTrue(ev["intercambios"]["recomendaciones"]["x_del_ojeador"]["catorce"])


class AlternativasTests(unittest.TestCase):
    WEB = "1 1X 12 1 1 2 1 2 1X2 1 X2 1 1 1X".split()
    TRES_TRIPLES = "1 1X2 12 1 1 2 1 2 1X2 1 2 1 1 1X2".split()

    def _alt(self, signos, autor, **k):
        return ab.construir(signos, autor, _probs(), k.pop("ahora", ANTES), CORTE, referencia=k.pop("referencia", self.WEB), **k)

    def test_guarda_autor_hora_precio_probabilidades_y_motivo(self):
        a = self._alt(J31_SELLADO, "Marc", motivo="Sabadell empata en casa", recomendada=True)
        self.assertEqual((a["autor"], a["columnas"], a["coste_eur"], a["triples"], a["dobles"], a["momento"]),
                         ("marc", 48, 36.0, 1, 4, "antes_del_cierre"))
        self.assertAlmostEqual(a["p14"], 0.002033, places=6)
        self.assertAlmostEqual(a["referencia_cuotas"]["p14"], 0.002644, places=5)
        self.assertEqual(a["motivo"], "Sabadell empata en casa")

    def test_despues_del_cierre_solo_como_historica_y_con_evidencia(self):
        with self.assertRaises(ValueError):
            self._alt(J31_SELLADO, "marc", ahora=DESPUES)
        with self.assertRaises(ValueError):
            self._alt(J31_SELLADO, "marc", ahora=DESPUES, historica=True)
        a = self._alt(J31_SELLADO, "marc", ahora=DESPUES, historica=True, evidencia="resguardo del 19/12")
        self.assertEqual(a["momento"], "historica")

    def test_una_recomendada_por_autor_y_la_guardada_antes_no_se_toca_despues(self):
        datos = ab.anadir(None, self._alt(self.WEB, "fable", recomendada=True), "2026_2027", 31, CORTE, ["a - b"] * 14)
        datos = ab.anadir(datos, self._alt(J31_SELLADO, "fable", recomendada=True), "2026_2027", 31, CORTE, ["a - b"] * 14)
        datos = ab.anadir(datos, self._alt(J31_SELLADO, "marc", recomendada=True), "2026_2027", 31, CORTE, ["a - b"] * 14)
        marcas = [(a["autor"], a["recomendada"]) for a in datos["alternativas"]]
        self.assertEqual(marcas, [("fable", False), ("fable", True), ("marc", True)])
        self.assertIn("dejo_de_ser_recomendada_en", datos["alternativas"][0])
        # repetir autor y signos no duplica
        datos = ab.anadir(datos, self._alt(J31_SELLADO, "marc", recomendada=True, motivo="otro"), "2026_2027", 31, CORTE, ["a - b"] * 14)
        self.assertEqual(len(datos["alternativas"]), 3)
        # y despues del cierre no se puede retocar una guardada antes
        tardia = self._alt(self.WEB, "fable", ahora=DESPUES, historica=True, evidencia="x", recomendada=True)
        with self.assertRaises(ValueError):
            ab.anadir(datos, tardia, "2026_2027", 31, CORTE, ["a - b"] * 14)

    def test_evalua_aciertos_columnas_y_premio_sin_pleno(self):
        datos = ab.anadir(None, self._alt(J31_SELLADO, "marc", recomendada=True), "2026_2027", 31, CORTE, ["a - b"] * 14)
        datos = ab.anadir(datos, self._alt(self.TRES_TRIPLES, "web", referencia=self.TRES_TRIPLES), "2026_2027", 31, CORTE, ["a - b"] * 14)
        datos = ab.anadir(datos, self._alt(self.WEB, "codex", ahora=DESPUES, historica=True, evidencia="x", recomendada=True),
                          "2026_2027", 31, CORTE, ["a - b"] * 14)
        ev = ab.evaluar(datos, J31_OFICIALES, J31_PREMIOS, sellado=J31_SELLADO)
        por_autor = {f["autor"]: f for f in ev["alternativas"]}
        m = por_autor["marc"]
        self.assertEqual((m["aciertos"], m["columnas_de_13"], m["columnas_de_12"], m["premio_eur"], m["neto_eur"]), (13, 1, 6, 40.3, 4.3))
        self.assertEqual((m["aciertos_solo_cuotas"], m["saldo_frente_a_cuotas"], m["es_el_sellado"], m["mide"]), (13, 0, True, True))
        w = por_autor["web"]
        self.assertEqual((w["aciertos"], w["columnas_de_14"], w["columnas_de_13"], w["columnas_de_12"], w["premio_eur"]), (14, 1, 7, 18, 723.76))
        self.assertFalse(w["mide"])                      # no era la recomendada de la web
        self.assertFalse(por_autor["codex"]["mide"])     # recomendada, pero guardada despues del cierre
        self.assertEqual(ev["alternativas"][0]["autor"], "web")          # ordenadas por aciertos
        r = ab.resumen([ev])
        self.assertEqual(list(r["por_autor"]), ["marc"])
        self.assertEqual((r["por_autor"]["marc"]["jornadas"], r["por_autor"]["marc"]["treces_o_mas"], r["historicas_que_no_miden"]), (1, 1, 1))

    def test_sin_escrutinio_no_hay_premio(self):
        datos = ab.anadir(None, self._alt(J31_SELLADO, "marc"), "2026_2027", 31, CORTE, ["a - b"] * 14)
        self.assertIsNone(ab.evaluar(datos, J31_OFICIALES)["alternativas"][0]["premio_eur"])

    def test_el_marcador_lee_las_propuestas_de_un_directorio(self):
        with tempfile.TemporaryDirectory() as tmp:
            self.assertEqual(db.marcador_de_alternativas({}, tmp)["jornadas"], [])


class CapturaTests(unittest.TestCase):
    def test_sin_captura_anterior_no_inventa_cuotas(self):
        ternas, motivo = db.cuotas_de_captura("1999_2000", 1, CORTE)
        self.assertIsNone(ternas)
        self.assertIn("sin captura", motivo)


if __name__ == "__main__":
    unittest.main()
