"""Tests del revisor de boleto (27/11/2026): cada regla de reglas_boleto.json
se aplica de verdad a un boleto."""
import sys
import unittest
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import revisar_boleto as rb

REGLAS = rb.cargar_reglas()


def _pred(mercados, sorpresa=None):
    partidos = []
    for k in range(1, 15):
        m = mercados.get(k, {"1": 60, "X": 25, "2": 15})
        partidos.append({"num": k, "local": f"L{k}", "visitante": f"V{k}", "probabilidades": m, "mercado_losilla": m})
    pred = {"jornada": 99, "partidos": partidos}
    if sorpresa:
        pred["sorpresa_nombrada"] = {"estado": "ok", "num": sorpresa[0], "signo": sorpresa[1]}
    return pred


def _rev(signos, pred, **kw):
    kw.setdefault("fechas", {})
    kw.setdefault("europea", False)
    kw.setdefault("calendario", [])
    return rb.revisar(signos, pred, reglas=REGLAS, **kw)


def _ids(res):
    return [a["regla"] for a in res["avisos"]]


class ReglasTests(unittest.TestCase):
    def test_fichero_de_reglas_cargado(self):
        for clave in ("R01_doble_1x_por_costumbre", "R02_favorito_mercado_fuera", "R03_cubrir_lo_que_se_nombra",
                      "R04_fijo_local_racha_casa", "R07_presupuesto_y_bote"):
            self.assertIn(clave, REGLAS)

    def test_favorito_del_mercado_fuera(self):
        pred = _pred({7: {"1": 32, "X": 30, "2": 38}})
        res = _rev("1 1 1 1 1 1 1X 1 1 1 1 1 1 1", pred)
        self.assertIn("R02_favorito_mercado_fuera", _ids(res))
        res2 = _rev("1 1 1 1 1 1 X2 1 1 1 1 1 1 1", pred)
        self.assertNotIn("R02_favorito_mercado_fuera", _ids(res2))

    def test_doble_1x_que_deberia_ser_12_y_todos_1x(self):
        pred = _pred({8: {"1": 47, "X": 28, "2": 25}, 5: {"1": 50, "X": 35, "2": 15}})
        res = _rev("1 1 1 1 1X 1 1 1X 1 1 1 1 1 1", pred)
        mensajes = [a for a in res["avisos"] if a["regla"] == "R01_doble_1x_por_costumbre"]
        self.assertTrue(any(a.get("partido") == 8 for a in mensajes))       # 12 cubre mas con el 2 corregido
        self.assertFalse(any(a.get("partido") == 5 for a in mensajes))      # aqui la X manda
        self.assertTrue(any(a.get("partido") is None for a in mensajes))    # todos los dobles son 1X

    def test_sorpresa_nombrada_sin_cubrir(self):
        pred = _pred({}, sorpresa=(9, "X"))
        self.assertIn("R03_cubrir_lo_que_se_nombra", _ids(_rev("1 1 1 1 1 1 1 1 1 1 1 1 1 1", pred)))
        self.assertNotIn("R03_cubrir_lo_que_se_nombra", _ids(_rev("1 1 1 1 1 1 1 1 1X 1 1 1 1 1", pred)))
        res = _rev("1 1 1 1 1 1 1 1 1X 1 1 1 1 1", pred, sorpresas_extra=[(8, "2")])
        self.assertIn("R03_cubrir_lo_que_se_nombra", _ids(res))

    def test_doble_del_sabado(self):
        pred = _pred({11: {"1": 50, "X": 30, "2": 20}})
        res = _rev("1 1 1 1 1 1 1 1 1 1 1X 1 1 1", pred, fechas={11: date(2026, 11, 28)})
        self.assertIn("R06_dobles_del_sabado", _ids(res))
        res2 = _rev("1 1 1 1 1 1 1 1 1 1 1X 1 1 1", pred, fechas={11: date(2026, 11, 29)})
        self.assertNotIn("R06_dobles_del_sabado", _ids(res2))

    def test_local_en_racha_en_casa_cubierto_de_mas(self):
        cal = [{"fecha": date(2026, 10, d), "kl": rb_clave("L1"), "kv": "x", "gl": 2, "gv": 0} for d in (1, 8, 15, 22, 29)]
        pred = _pred({1: {"1": 70, "X": 19, "2": 11}})
        res = _rev("1X 1 1 1 1 1 1 1 1 1 1 1 1 1", pred, fechas={1: date(2026, 11, 28)}, calendario=cal)
        self.assertIn("R04_fijo_local_racha_casa", _ids(res))

    def test_presupuesto_y_bote(self):
        pred = _pred({})
        res = _rev("1X2 1X2 1X2 1 1 1 1 1 1 1 1 1 1 1", pred, presupuesto=18)
        self.assertIn("R07_presupuesto_y_bote", _ids(res))
        self.assertEqual(res["apuestas"], 27)
        res2 = _rev("1X2 1X2 1X2 1X 1X 1X 1 1 1 1 1 1 1 1", pred, apuestas=24, presupuesto=18)
        self.assertNotIn("R07_presupuesto_y_bote", _ids(res2))

    def test_elige8_en_europa(self):
        self.assertIn("R08_elige8_europa", _ids(_rev("1 1 1 1 1 1 1 1 1 1 1 1 1 1", _pred({}), elige8=True, europea=True)))

    def test_primer_partido_primera_sabado_sin_triple(self):
        pred = _pred({1: {"1": 69, "X": 19, "2": 12}, 5: {"1": 45, "X": 30, "2": 25}})
        fechas = {1: date(2026, 11, 28), 2: date(2026, 11, 28), 5: date(2026, 11, 29)}
        horas = {1: "14:00", 2: "16:15", 5: "14:00"}
        comps = {1: "primera_division", 2: "primera_division", 5: "primera_division"}
        res = _rev("1 1 1 1 1X 1 1 1 1 1 1 1 1 1", pred, fechas=fechas, horas=horas, competiciones=comps)
        avs = [a for a in res["avisos"] if a["regla"] == "R11_primer_partido_primera_sabado"]
        self.assertEqual([a["partido"] for a in avs], [1])
        self.assertIn("P5", avs[0]["sugerencia"])
        self.assertEqual(avs[0]["severidad"], "media")  # decision de Marc 09/12/2026: revisar, no obligar
        self.assertIn("Con las mismas columnas", avs[0]["sugerencia"])
        res2 = _rev("1X2 1 1 1 1 1 1 1 1 1 1 1 1 1", pred, fechas=fechas, horas=horas, competiciones=comps)
        self.assertNotIn("R11_primer_partido_primera_sabado", _ids(res2))

    def test_fijo_abierto_en_segunda_del_sabado(self):
        pred = _pred({3: {"1": 45, "X": 30, "2": 25}})
        kw = dict(fechas={3: date(2026, 11, 28)}, horas={3: "16:15"}, competiciones={3: "segunda_division"})
        self.assertIn("R12_segunda_sabado", _ids(_rev("1 1 1 1 1 1 1 1 1 1 1 1 1 1", pred, **kw)))
        self.assertNotIn("R12_segunda_sabado", _ids(_rev("1 1 1X 1 1 1 1 1 1 1 1 1 1 1", pred, **kw)))

    def test_fijo_poco_probable_avisa_igual_con_un_1_una_x_o_un_2(self):
        # 23/12/2026: la regla era 'X fija'. Con la misma probabilidad el riesgo es el mismo
        # para cualquier signo, asi que el aviso no depende de que el signo sea la X.
        pred = _pred({3: {"1": 38, "X": 31, "2": 31}, 4: {"1": 31, "X": 38, "2": 31}, 5: {"1": 31, "X": 31, "2": 38}})
        res = _rev("1 1 1 X 2 1 1 1 1 1 1 1 1 1", pred)
        avs = [a for a in res["avisos"] if a["regla"] == "R13_fijo_poco_probable"]
        self.assertEqual([a["partido"] for a in avs], [3, 4, 5])
        self.assertEqual(len({a["severidad"] for a in avs}), 1)
        self.assertIn("fijo al X con el 38 %", avs[1]["mensaje"])
        self.assertIn("Deja fuera el 62 %", avs[0]["mensaje"])

    def test_una_x_fija_probable_no_avisa_y_un_doble_tampoco(self):
        pred = _pred({3: {"1": 25, "X": 50, "2": 25}, 4: {"1": 38, "X": 31, "2": 31}})
        self.assertNotIn("R13_fijo_poco_probable", _ids(_rev("1 1 X 1X 1 1 1 1 1 1 1 1 1 1", pred)))

    def test_la_regla_vieja_de_la_x_fija_ya_no_existe(self):
        self.assertNotIn("R13_x_fija", rb.cargar_reglas())
        self.assertIn("R13_fijo_poco_probable", rb.cargar_reglas())

    def test_reducida_con_bote(self):
        pred = _pred({})
        boleto = "1X2 1X2 1X2 1X 1X 1X 1 1 1 1 1 1 1 1"
        self.assertIn("R14_reducida_con_bote", _ids(_rev(boleto, pred, apuestas=24, bote=1500000)))
        self.assertNotIn("R14_reducida_con_bote", _ids(_rev(boleto, pred, bote=1500000)))
        self.assertNotIn("R14_reducida_con_bote", _ids(_rev(boleto, pred, apuestas=24, bote=300000)))
        self.assertNotIn("R14_reducida_con_bote", _ids(_rev(boleto, pred, apuestas=24)))

    def test_empates_esperados_fuera_del_boleto(self):
        # 14 partidos con la X al 30 %: con tres X cubiertas quedan 3,3 empates esperados fuera
        pred = _pred({k: {"1": 45, "X": 30, "2": 25} for k in range(1, 15)})
        self.assertIn("R09_x_cubiertas", _ids(_rev("1X 1X 1X 1 1 1 1 1 1 1 1 1 1 1", pred)))
        # con ocho casillas cubriendo la X quedan 1,8 fuera: no avisa
        self.assertNotIn("R09_x_cubiertas", _ids(_rev("1X 1X 1X 1X 1X 1X 1X 1X 1 1 1 1 1 1", pred)))

    def test_empates_sin_probabilidades_no_inventa(self):
        # sin mercado ni prediccion no se presenta un 33 % uniforme como estimacion
        res = _rev("1 1 1 1 1 1 1 1 1 1 1 1 1 1", {"partidos": [{"num": k} for k in range(1, 15)]})
        r09 = [a for a in res["avisos"] if a["regla"] == "R09_x_cubiertas"]
        self.assertEqual(len(r09), 1)
        self.assertEqual(r09[0]["severidad"], "baja")
        self.assertIn("0 de 14", r09[0]["mensaje"])

    def test_intercambio_al_mismo_precio(self):
        probs = {k: {"1": 70, "X": 20, "2": 10} for k in range(1, 15)}
        probs[7] = {"1": 50, "X": 35, "2": 15}
        partidos = {k: {"num": k, "mercado_losilla": v} for k, v in probs.items()}
        signos = rb.normalizar_signos("1X 1 1 1 1 1 1 1 1 1 1 1 1 1")
        c = rb.cambio_mismo_precio(signos, partidos, 7, "X")
        self.assertEqual((c["donante"], c["signo_que_sale"]), (1, "X"))
        self.assertGreater(c["p14_despues"], c["p14_antes"])  # X al 35 % vale mas que X al 20 %
        vuelta = rb.cambio_mismo_precio(c["signos"], partidos, 1, "X")
        self.assertLess(vuelta["p14_despues"], vuelta["p14_antes"])
        self.assertIsNone(rb.cambio_mismo_precio(rb.normalizar_signos("1 1 1 1 1 1 1 1 1 1 1 1 1 1"), partidos, 7, "X"))
        q = rb.prob_13_o_mas(rb.normalizar_signos("1X2 " * 14), partidos)
        self.assertAlmostEqual(q["p14"], 1.0)

    def test_revision_de_fijos_del_boleto_a_por_14(self):
        import publicar_optimizador_boleto as pob
        partidos = [{"num": k, "local": f"L{k}", "visitante": f"V{k}", "motivos_sorpresa": ["sin senales fuertes de ruptura del favorito"]}
                    for k in range(1, 15)]
        probs = [{"1": 0.7, "X": 0.2, "2": 0.1} for _ in range(14)]
        probs[6] = {"1": 0.45, "X": 0.35, "2": 0.20}
        signos = ["1X"] + ["1"] * 13
        pred = {"sorpresa_nombrada": {"estado": "ok", "num": 7, "signo": "X", "senales": [{"tipo": "empatador", "texto": "empata mucho"}]}}
        filas = pob.revision_de_fijos(pred, partidos, signos, probs)
        self.assertEqual(len(filas), 13)                      # solo los fijos
        self.assertEqual(filas[0]["num"], 7)                  # el que tiene senales, primero
        self.assertEqual(filas[0]["signo_a_cubrir"], "X")
        self.assertEqual(filas[0]["cambio"]["donante"], 1)
        self.assertTrue(filas[0]["cambio"]["mejora_el_14"])   # X al 35 % vale mas que la X al 20 % del doble
        self.assertEqual(filas[-1]["senales"], [])

    def test_los_fijos_traen_la_racha_en_una_jornada_de_liga(self):
        # 11/12/2026 (auditoria de Codex): al reutilizar el nombre 'calendario' para otra cosa,
        # las rachas de los fijos salian vacias en la J29. Con historial de Liga tienen que salir.
        from datetime import date
        from unittest import mock
        import publicar_optimizador_boleto as pob
        from modelo_dixon_coles import clave_equipo
        historial = []
        for dia in range(1, 6):
            for local, visitante in (("Villarreal CF", "Getafe CF"), ("Sevilla FC", "Rayo Vallecano de Madrid")):
                historial.append({"local": local, "visitante": visitante, "fecha": date(2026, 11, dia), "kl": clave_equipo(local),
                                  "kv": clave_equipo(visitante), "gl": 2, "gv": 0, "signo": "1"})
        partidos = [{"num": 1, "local": "Villarreal CF", "visitante": "Rayo Vallecano de Madrid"}] + [
            {"num": k, "local": f"L{k}", "visitante": f"V{k}"} for k in range(2, 15)]
        probs = [{"1": 0.6, "X": 0.25, "2": 0.15} for _ in range(14)]
        fechas = {k: date(2026, 12, 12) for k in range(1, 15)}
        with mock.patch.object(rb, "contexto_jornada", return_value=(fechas, False)), \
                mock.patch("sorpresa_nombrada.cargar_calendarios", return_value=historial):
            filas = pob.revision_de_fijos({"jornada": 29}, partidos, ["1"] * 13 + ["1X2"], probs)
        fila = [f for f in filas if f["num"] == 1][0]
        self.assertIn("Local en casa: 3.0 puntos por partido", fila["forma"])
        self.assertIn("Visitante fuera: 0.0", fila["forma"])

    def test_coste_real_del_elige8(self):
        # J26 real: 24 apuestas (18 EUR) + Elige 8 con dobles/triple dentro = 6 EUR -> 24 EUR
        pred = _pred({})
        boleto = "2 1 12 2 2 1X2 1 2 2 2 2 12 2 12"
        res = _rev(boleto, pred, presupuesto=20, elige8_partidos=[1, 3, 4, 5, 6, 9, 10, 14])
        self.assertEqual(res["elige8_apuestas"], 12)
        self.assertEqual(res["coste_eur"], 24.0)
        self.assertIn("R07_presupuesto_y_bote", _ids(res))
        self.assertEqual(_rev(boleto, pred, elige8=True)["coste_eur"], 18.5)
        self.assertFalse(_rev(boleto, pred, elige8=True)["elige8_coste_exacto"])
        with self.assertRaises(ValueError):
            _rev(boleto, pred, elige8_partidos=[1, 2, 3])
        with self.assertRaises(ValueError):
            _rev(boleto, pred, apuestas=-3)

    def test_signos_mal_formados(self):
        with self.assertRaises(ValueError):
            rb.normalizar_signos("1 1 1")
        self.assertEqual(rb.normalizar_signos("1 x2 21 1 1 1 1 1 1 1 1 1 1 1")[1:3], ["X2", "12"])


def rb_clave(nombre):
    from modelo_dixon_coles import clave_equipo
    return clave_equipo(nombre)


class UnaSolaVaraTests(unittest.TestCase):
    """Codex 23/12/2026, J32 Tottenham-Bournemouth: cuotas reales 43/27/30 y consenso 52/25/23.
    La lista de fijos lo daba por expuesto y R13, que leia el consenso, no avisaba."""
    def _prediccion(self):
        partidos = [{"num": n, "local": f"L{n}", "visitante": f"V{n}", "mercado_losilla": {"1": 60.0, "X": 22.0, "2": 18.0}} for n in range(1, 15)]
        partidos[4].update(local="Tottenham", visitante="Bournemouth", mercado_losilla={"1": 52.0, "X": 25.0, "2": 23.0})
        return {"jornada": 32, "partidos": partidos}

    def _cuotas(self):
        c = [{"1": 0.60, "X": 0.22, "2": 0.18} for _ in range(14)]
        c[4] = {"1": 0.43, "X": 0.27, "2": 0.30}
        return c

    def _r13(self, res):
        return [a for a in res["avisos"] if a["regla"] == "R13_fijo_poco_probable"]

    def test_r13_avisa_con_las_cuotas_reales_y_no_con_el_consenso(self):
        signos = " ".join(["1"] * 14)
        sin = rb.revisar(signos, self._prediccion(), fechas={}, europea=False)
        con = rb.revisar(signos, self._prediccion(), fechas={}, europea=False, probs=self._cuotas(), fuente_probs="cuotas reales de las 10:00")
        self.assertEqual(self._r13(sin), [])
        self.assertEqual([a["partido"] for a in self._r13(con)], [5])
        self.assertIn("43 %", self._r13(con)[0]["mensaje"])
        self.assertEqual((con["vara"], sin["vara"]), ("cuotas reales de las 10:00", "mercado de la prediccion (consenso de Losilla)"))

    def test_la_regla_y_la_lista_de_fijos_dicen_lo_mismo(self):
        import intercambios_boleto as ib
        signos = ["1"] * 14
        con = rb.revisar(" ".join(signos), self._prediccion(), fechas={}, europea=False, probs=self._cuotas(), fuente_probs="cuotas")
        lista = ib.fijos_expuestos(signos, self._cuotas())["lista"]
        self.assertEqual(sorted(a["partido"] for a in self._r13(con)), sorted(f["num"] for f in lista if "signo_poco_probable" in f["riesgos"]))

    def test_el_14_tambien_sale_de_esa_vara_y_la_prediccion_no_se_toca(self):
        import copy
        pred = self._prediccion()
        antes = copy.deepcopy(pred)
        con = rb.revisar(" ".join(["1"] * 14), pred, fechas={}, europea=False, apuestas=1, probs=self._cuotas(), fuente_probs="cuotas")
        self.assertAlmostEqual(con["prob_14"], round(0.60 ** 13 * 0.43 * 100, 3), places=3)
        self.assertEqual(pred, antes)

    def test_una_vara_incompleta_no_se_usa_a_medias(self):
        cuotas = self._cuotas()
        cuotas[7] = None
        res = rb.revisar(" ".join(["1"] * 14), self._prediccion(), fechas={}, europea=False, probs=cuotas, fuente_probs="cuotas")
        self.assertEqual(res["vara"], "mercado de la prediccion (consenso de Losilla)")
        self.assertEqual(self._r13(res), [])


if __name__ == "__main__":
    unittest.main()
