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
        self.assertEqual(primero["elige8"], {"coste_antes_eur": 3.0, "coste_despues_eur": 2.0, "diferencia_eur": -1.0, "cambia_el_coste": True})
        self.assertTrue(primero["cambia_el_coste_del_elige8"])
        self.assertIn("CAMBIA EL PRECIO DEL ELIGE 8: 3.00 -> 2.00 EUR (-1.00)", ib.texto(primero, 1))
        tercero = self.lista["intercambios"][2]                    # P14 y P12 no estan entre los 8
        self.assertFalse(tercero["cambia_el_coste_del_elige8"])
        self.assertNotIn("ELIGE 8", ib.texto(tercero, 3))
        decimo = self.lista["intercambios"][9]                     # mete la X del Celta (P6), que esta entre los 8: lo encarece
        self.assertEqual((decimo["elige8"]["coste_despues_eur"], decimo["elige8"]["diferencia_eur"]), (6.0, 3.0))

    def test_cuenta_cuantos_intercambios_mueven_el_elige8_y_lo_lleva_a_la_recomendacion(self):
        mueven = [x for x in self.lista["intercambios"] if x["cambia_el_coste_del_elige8"]]
        self.assertEqual(self.lista["cambian_el_coste_del_elige8"], len(mueven))
        # mueve el coste exactamente el que tiene una casilla dentro de los 8 y la otra fuera
        for x in self.lista["intercambios"]:
            self.assertEqual(x["cambia_el_coste_del_elige8"], (x["entra"]["num"] <= 8) != (x["sale"]["num"] <= 8))
        self.assertEqual(self.lista["mejoran_el_14_sin_tocar_el_elige8"],
                         sum(1 for x in self.lista["intercambios"] if x["mejora_el_14"] and not x["cambia_el_coste_del_elige8"]))
        bloque = ib.bloque_para_el_registro(J31_SELLADO, _probs(), [1, 2, 3, 4, 5, 6, 7, 8], _obs())
        rec = bloque["recomendaciones"]["mejor_intercambio_matematico"]
        self.assertTrue(rec["cambia_el_coste_del_elige8"])
        self.assertEqual(bloque["todos_en_corto"][0][5], -1.0)
        ev = ib.evaluar(bloque, J31_SELLADO, J31_OFICIALES)
        self.assertEqual(ev["recomendaciones"]["mejor_intercambio_matematico"]["elige8_diferencia_eur"], -1.0)
        self.assertFalse(ev["recomendaciones"]["x_del_ojeador"]["cambia_el_coste_del_elige8"])

    def test_sin_elige8_no_se_afirma_nada_sobre_su_coste(self):
        lista = ib.todos(J31_SELLADO, _probs(), None, _obs())
        self.assertIsNone(lista["cambian_el_coste_del_elige8"])
        self.assertIsNone(lista["intercambios"][0]["cambia_el_coste_del_elige8"])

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
        self.assertEqual(r["x_del_ojeador"]["estado"], "datos_insuficientes: 1 de 20 jornadas decisivas")
        # tres medidas separadas
        x = r["x_del_ojeador"]
        self.assertEqual((x["aciertos_medios"], x["aciertos_medios_del_sellado"], x["diferencia_media_de_aciertos"]), (14.0, 13.0, 1.0))
        self.assertEqual((x["frecuencia_de_13_o_mas"], x["frecuencia_de_13_o_mas_del_sellado"]), (1.0, 1.0))
        self.assertEqual((x["frecuencia_de_14"], x["frecuencia_de_14_del_sellado"]), (1.0, 0.0))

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


def _ev_estrategia(saldos, base=10):
    """Evaluaciones de jornadas inventadas en las que 'x_del_ojeador' saca ese saldo frente al sellado."""
    return [{"aciertos_del_boleto": base, "recomendaciones": {"x_del_ojeador": {
        "entra": {}, "sale": {}, "aciertos": base + s, "saldo": s, "catorce": base + s == 14, "trece_o_mas": base + s >= 13,
        "mejoraba_el_14": True}}} for s in saldos]


def _ev_autor(saldos, autor="claude", premio=None):
    return [{"alternativas": [{"mide": True, "momento": "antes_del_cierre", "autor": autor, "aciertos": 10 + s, "coste_eur": 36.0,
                               "premio_eur": premio, "aciertos_solo_cuotas": 10, "saldo_frente_a_cuotas": s}]} for s in saldos]


class VeredictoTests(unittest.TestCase):
    """Revision externa del 22/12/2026: 19 jornadas iguales y una ganada decian 'proponerlo' y 'aporta'."""

    def test_binomial_exacta(self):
        self.assertAlmostEqual(ib.p_binomial(15, 20), 0.020695, places=6)
        self.assertAlmostEqual(ib.p_binomial(16, 20), 0.005909, places=6)
        self.assertEqual(ib.p_binomial(1, 1), 0.5)
        self.assertIsNone(ib.p_binomial(0, 0))

    def test_veinte_jornadas_con_diecinueve_iguales_y_una_ganada_son_datos_insuficientes(self):
        e = ib.resumen(_ev_estrategia([1] + [0] * 19))["estrategias"]["x_del_ojeador"]
        self.assertEqual((e["jornadas"], e["ganan"], e["pierden"], e["igual"], e["decisivas"]), (20, 1, 0, 19, 1))
        self.assertEqual(e["estado"], "datos_insuficientes: 1 de 20 jornadas decisivas")
        a = ab.resumen(_ev_autor([1] + [0] * 19))["por_autor"]["claude"]
        self.assertEqual((a["jornadas"], a["igual"], a["decisivas"]), (20, 19, 1))        # las iguales se conservan
        self.assertEqual(a["estado"], "datos_insuficientes: 1 de 20 jornadas decisivas")

    def test_con_veinte_decisivas_hace_falta_pasar_la_binomial_corregida(self):
        estado = lambda saldos: ib.resumen(_ev_estrategia(saldos))["estrategias"]["x_del_ojeador"]
        quince = estado([1] * 15 + [-1] * 5)                 # p = 0,0207 > 0,05 / 3
        self.assertEqual((quince["estado"], quince["alfa_corregida"], quince["comparaciones"]), ("cerrar", 0.0167, 3))
        self.assertEqual(estado([1] * 16 + [-1] * 4)["estado"], "proponerlo_a_marc")       # p = 0,0059
        self.assertEqual(estado([1] * 16 + [-1] * 4 + [0] * 30)["estado"], "proponerlo_a_marc")   # las iguales no cambian nada
        self.assertEqual(estado([1] * 19)["estado"], "datos_insuficientes: 19 de 20 jornadas decisivas")

    def test_sin_saldo_positivo_no_hay_veredicto_favorable(self):
        # gana 16 veces un acierto y pierde 4 veces cuatro: la binomial pasa, el saldo no
        e = ib.resumen(_ev_estrategia([1] * 16 + [-4] * 4))["estrategias"]["x_del_ojeador"]
        self.assertEqual((e["saldo_de_aciertos"], e["estado"]), (0, "cerrar"))
        a = ab.resumen(_ev_autor([1] * 16 + [-4] * 4))["por_autor"]["claude"]
        self.assertEqual((a["saldo_frente_a_cuotas"], a["estado"]), (0, "no_aporta"))

    def test_el_umbral_de_los_autores_se_reparte_entre_los_que_se_miden(self):
        solo = ab.resumen(_ev_autor([1] * 15 + [-1] * 5))["por_autor"]["claude"]
        self.assertEqual((solo["comparaciones"], solo["estado"]), (1, "aporta"))            # p = 0,0207 <= 0,05
        dos = ab.resumen(_ev_autor([1] * 15 + [-1] * 5) + _ev_autor([0] * 3, "marc"))["por_autor"]
        self.assertEqual((dos["claude"]["comparaciones"], dos["claude"]["estado"]), (2, "aporta"))      # 0,0207 <= 0,025
        self.assertTrue(dos["marc"]["estado"].startswith("datos_insuficientes"))
        tres = ab.resumen(_ev_autor([1] * 15 + [-1] * 5) + _ev_autor([0] * 3, "marc") + _ev_autor([0], "codex"))["por_autor"]
        self.assertEqual((tres["claude"]["alfa_corregida"], tres["claude"]["estado"]), (0.0167, "no_aporta"))   # 0,0207 > 0,0167

    def test_trece_y_catorce_van_aparte_de_los_aciertos(self):
        a = ab.resumen(_ev_autor([4, 3, 0, 0]))["por_autor"]["claude"]
        self.assertEqual((a["aciertos_medios"], a["diferencia_media_de_aciertos_frente_a_cuotas"]), (11.75, 1.75))
        self.assertEqual((a["frecuencia_de_13_o_mas"], a["frecuencia_de_13_o_mas_solo_cuotas"]), (0.5, 0.0))
        self.assertEqual((a["frecuencia_de_14"], a["frecuencia_de_14_solo_cuotas"]), (0.25, 0.0))

    def test_premio_desconocido_no_es_cero(self):
        sin = ab.resumen(_ev_autor([0, 0]))["por_autor"]["claude"]
        self.assertEqual((sin["jornadas_con_premio_desconocido"], sin["jornadas_con_premio_confirmado"]), (2, 0))
        self.assertIsNone(sin["neto_confirmado_eur"])
        self.assertNotIn("premio_eur", sin)
        cero = ab.resumen(_ev_autor([0, 0], premio=0.0) + _ev_autor([0]))["por_autor"]["claude"]
        self.assertEqual((cero["jornadas_con_premio_confirmado"], cero["jornadas_con_premio_desconocido"]), (2, 1))
        self.assertEqual((cero["premio_confirmado_eur"], cero["coste_con_premio_confirmado_eur"], cero["neto_confirmado_eur"]), (0.0, 72.0, -72.0))
        self.assertEqual(cero["coste_eur"], 108.0)

    def test_la_alternativa_dice_si_su_premio_esta_confirmado(self):
        probs, corte = _probs(), CORTE
        alt = ab.construir(J31_SELLADO, "marc", probs, ANTES, corte)
        datos = ab.anadir(None, alt, "2026_2027", 31, corte, ["a - b"] * 14)
        self.assertEqual(ab.evaluar(datos, J31_OFICIALES)["alternativas"][0]["premio_estado"], "desconocido")
        self.assertEqual(ab.evaluar(datos, J31_OFICIALES, J31_PREMIOS)["alternativas"][0]["premio_estado"], "confirmado")
        fallona = ab.anadir(None, ab.construir(["2"] * 14, "marc", probs, ANTES, corte), "2026_2027", 31, corte, ["a - b"] * 14)
        f = ab.evaluar(fallona, J31_OFICIALES, J31_PREMIOS)["alternativas"][0]
        self.assertEqual((f["premio_eur"], f["premio_estado"]), (0.0, "confirmado"))       # cero leido del escrutinio


class FijosExpuestosTests(unittest.TestCase):
    """23/12/2026, auditoria J1-J31. La J31 es otra vez la prueba: el sellado tenia UN fijo
    expuesto (Tenerife al 41 %), fue el unico fallo y su proteccion guardada daba el 14."""
    def setUp(self):
        self.bloque = ib.fijos_expuestos(J31_SELLADO, _probs(), {14: [
            {"id": "empata_mucho_en_su_campo", "equipo": "Tenerife", "texto": "Empata mucho en casa: 4 de 5", "a_favor_de": ["X"], "en_contra_de": ["1", "2"]},
            {"id": "invicto_en_su_campo", "equipo": "Tenerife", "texto": "Invicto en casa", "a_favor_de": ["1", "X"], "en_contra_de": ["2"]},
            {"id": "banquillo_nuevo", "equipo": "Oviedo", "texto": "Banquillo nuevo", "a_favor_de": [], "en_contra_de": []}]}, _obs())

    def test_solo_un_fijo_expuesto_y_va_el_primero(self):
        b = self.bloque
        self.assertEqual((b["fijos"], b["expuestos"], b["con_favorito_debil"]), (9, 1, 1))
        self.assertEqual((b["p14_del_boleto"], b["p13_mas_del_boleto"]), (0.002033, 0.019194))
        f = b["lista"][0]
        self.assertEqual((f["num"], f["fijo"], f["prob_fijo"], f["prob_descartados"]), (14, "1", 0.41, 0.59))
        self.assertEqual((f["segundo"], f["diferencia_primero_segundo"]), ({"signo": "X", "prob": 0.3}, 0.11))
        self.assertEqual(f["riesgos"], ["signo_poco_probable", "favorito_debil"])
        self.assertEqual([x["num"] for x in b["lista"][1:3]], [6, 13])         # despues, por probabilidad del signo

    def test_el_riesgo_de_empate_y_el_del_contrario_van_separados(self):
        f = self.bloque["lista"][0]
        self.assertEqual((f["riesgo_de_empate"], f["riesgo_de_victoria_del_contrario"]), (0.3, 0.29))
        self.assertEqual(f["fuera"], {"X": 0.3, "2": 0.29})

    def test_contexto_a_favor_y_en_contra_con_el_signo_al_que_apunta(self):
        f = self.bloque["lista"][0]
        self.assertEqual([x["id"] for x in f["a_favor"]], ["invicto_en_su_campo"])
        self.assertEqual([(x["id"], x["apunta_a"]) for x in f["en_contra"]], [("empata_mucho_en_su_campo", ["X"])])
        self.assertEqual([o["apunta_a"] for o in f["observaciones_en_contra"]], [["X"]])
        self.assertEqual(len(f["observaciones_a_favor"]), 1)

    def test_la_proteccion_dice_de_donde_sale_y_como_quedan_el_14_y_el_13(self):
        px, p2 = self.bloque["lista"][0]["proteccion"]
        self.assertEqual((px["entra"], px["donante"], px["sale"], px["p14_despues"], px["mejora_el_14"]), ("X", 12, "X", 0.00224, True))
        self.assertEqual((p2["entra"], p2["donante"], p2["sale"], p2["p14_despues"]), ("2", 12, "X", 0.002208))
        self.assertGreater(px["p13_mas_despues"], self.bloque["p13_mas_del_boleto"])
        self.assertEqual(px["signos"][13], "1X")
        self.assertEqual(px["signos"][11], "1")

    def test_el_mismo_riesgo_para_un_1_una_x_o_un_2_con_la_misma_probabilidad(self):
        probs = [{"1": 0.7, "X": 0.2, "2": 0.1}] * 11 + [{"1": 0.38, "X": 0.31, "2": 0.31}, {"1": 0.31, "X": 0.38, "2": 0.31}, {"1": 0.31, "X": 0.31, "2": 0.38}]
        lista = ib.fijos_expuestos(["1"] * 11 + ["1", "X", "2"], probs)["lista"][:3]
        self.assertEqual({tuple(f["riesgos"]) for f in lista}, {("signo_poco_probable", "favorito_debil")})
        x = next(f for f in lista if f["fijo"] == "X")
        self.assertIsNone(x["riesgo_de_empate"])
        self.assertIsNone(x["riesgo_de_victoria_del_contrario"])
        self.assertEqual(x["fuera"], {"1": 0.31, "2": 0.31})

    def test_favorito_fuera_es_otro_riesgo(self):
        probs = [{"1": 0.7, "X": 0.2, "2": 0.1}] * 13 + [{"1": 0.5, "X": 0.26, "2": 0.24}]
        f = ib.fijos_expuestos(["1"] * 13 + ["X"], probs)["lista"][0]
        self.assertEqual(f["riesgos"], ["signo_poco_probable", "favorito_fuera"])
        self.assertFalse(f["es_el_favorito"])
        self.assertEqual(f["proteccion"], [])                    # sin dobles ni triples no hay de donde quitar

    def test_al_cierre_cuenta_los_fijos_y_si_la_proteccion_guardada_lo_salvaba(self):
        e = ib.evaluar_fijos(self.bloque, J31_OFICIALES)
        self.assertEqual((e["todos"]["fijos"], e["todos"]["acertados"], e["todos"]["fallados"], e["todos"]["por_empate"]), (9, 8, 1, 1))
        self.assertEqual((e["expuestos"]["fijos"], e["expuestos"]["fallados"]), (1, 1))
        self.assertEqual((e["sin_exposicion"]["fijos"], e["sin_exposicion"]["fallados"]), (8, 0))
        fallo = [d for d in e["detalle"] if not d["acertado"]]
        self.assertEqual([(d["num"], d["salio"]) for d in fallo], [(14, "X")])
        self.assertEqual(fallo[0]["proteccion_que_lo_salvaba"], {"donante": 12, "sale": "X", "costaba_otro_acierto": False, "mejoraba_el_14": True})
        self.assertIsNone(ib.evaluar_fijos(None, J31_OFICIALES))

    def test_el_texto_para_el_chat_nombra_riesgo_y_proteccion(self):
        texto = ib.texto_fijo(self.bloque["lista"][0], {14: "Tenerife - Real Oviedo", 12: "Sabadell - UD Las Palmas"})
        self.assertIn("P14 Tenerife - Real Oviedo: fijo 1 al 41 %, fuera el 59 %", texto)
        self.assertIn("empate 30 %, gana el contrario 29 %", texto)
        self.assertIn("proteger con el X: sale el X de P12 (Sabadell - UD Las Palmas", texto)
        self.assertEqual(ib._primera_frase("Colista (20.º de 20). Otra cosa"), "Colista (20.º de 20)")


class IntuicionesDistintasTests(unittest.TestCase):
    def test_los_tres_intercambios_que_daban_el_14_eran_una_sola_intuicion(self):
        bloque = ib.bloque_para_el_registro(J31_SELLADO, _probs(), [1, 2, 3, 4, 5, 6, 7, 8], _obs())
        ev = ib.evaluar(bloque, J31_SELLADO, J31_OFICIALES)
        self.assertEqual(ev["de_los_que_mejoraban_el_14"]["habrian_dado_14"], 3)            # tres filas de la lista...
        d = ev["intuiciones_distintas"]["de_los_que_mejoraban_el_14"]
        self.assertEqual((d["signos_que_entran"], d["salieron"], d["no_salieron"], d["con_alguna_forma_de_dar_14"]), (5, 1, 4, 1))   # ...una intuicion
        tenerife = next(x for x in d["detalle"] if (x["num"], x["signo"]) == (14, "X"))
        self.assertEqual((tenerife["formas_de_pagarlo"], tenerife["daban_14"], tenerife["salio"]), (3, 3, True))
        self.assertEqual(ev["intuiciones_distintas"]["de_todos"]["signos_que_entran"], 22)


class MismaCapturaTests(unittest.TestCase):
    def test_las_alternativas_guardan_sus_cuotas_y_se_revaloran_con_una_misma_captura(self):
        temprana = [{"1": 0.5, "X": 0.3, "2": 0.2}] * 14
        a = ab.construir(J31_SELLADO, "marc", temprana, ANTES, CORTE, recomendada=True)
        self.assertEqual(a["cuotas"][0], {"1": 0.5, "X": 0.3, "2": 0.2})                    # las originales, tal cual
        datos = ab.anadir(None, a, "2026_2027", 31, CORTE, ["a - b"] * 14)
        datos = ab.anadir(datos, ab.construir(["1"] * 14, "web", _probs(), ANTES, CORTE, recomendada=True), "2026_2027", 31, CORTE, ["a - b"] * 14)
        sin = ab.evaluar(datos, J31_OFICIALES)
        self.assertIsNone(sin["misma_captura"])
        self.assertTrue(all(f["p14_misma_captura"] is None for f in sin["alternativas"]))
        con = ab.evaluar(datos, J31_OFICIALES, probs_comunes=_probs(), fuente_comun="captura de las 11:33")
        self.assertEqual(con["misma_captura"], "captura de las 11:33")
        marc = next(f for f in con["alternativas"] if f["autor"] == "marc")
        self.assertEqual(marc["p14"], a["p14"])                                              # la original no se pisa
        self.assertEqual(marc["p14_misma_captura"], 0.002033)
        self.assertNotEqual(marc["p14"], marc["p14_misma_captura"])


class CapturaTests(unittest.TestCase):
    def test_sin_captura_anterior_no_inventa_cuotas(self):
        ternas, motivo = db.cuotas_de_captura("1999_2000", 1, CORTE)
        self.assertIsNone(ternas)
        self.assertIn("sin captura", motivo)


if __name__ == "__main__":
    unittest.main()
