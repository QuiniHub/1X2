"""Pruebas del estudio de empates: rasgos sin informacion posterior, medidas de decision y descriptivas."""
import copy
import unittest

import estudio_comportamientos as ec
import estudio_empates as ee


def _guion(resultado, delante=False, detras=False, encajo=False):
    return {"resultado": resultado, "puntos": {"g": 3, "e": 1, "p": 0}[resultado], "encajo_primero": encajo,
            "por_delante": delante, "por_detras": detras, "encajados_80": 0, "cero_cero": False}


def _partido(dia, li, vi, final, q, local, visitante, temporada="2024_2025"):
    return {"temporada": temporada, "codigo": "esp.1", "fecha": dia, "inicio": dia + "T20:00Z", "li": li, "vi": vi, "l": li, "v": vi,
            "final": final, "q": q, "con_guion": True, "guion": {"local": local, "visitante": visitante}}


Q = {"1": 0.5, "X": 0.3, "2": 0.2}


class PrerregistroTests(unittest.TestCase):
    def test_doce_pruebas_y_todas_con_la_x_como_objetivo(self):
        self.assertEqual(len(ee.pruebas_previstas()), 12)
        self.assertEqual(len(set(ee.pruebas_previstas())), 12)
        self.assertIn("empate", ee.prerregistro()["objetivo_de_todas"])

    def test_la_huella_cambia_si_cambia_una_definicion(self):
        a = ee.prerregistro()
        b = copy.deepcopy(ee.prerregistro())
        b["hipotesis"][0]["rasgo"] += " (otra)"
        self.assertEqual(ec._huella(a), ec._huella(ee.prerregistro()))
        self.assertNotEqual(ec._huella(a), ec._huella(b))

    def test_avisa_de_que_los_datos_ya_se_han_usado(self):
        self.assertIn("ya se han mirado", ee.prerregistro()["datos_ya_usados"])


class RasgosTests(unittest.TestCase):
    def test_empata_de_mas_resta_lo_que_daban_las_cuotas(self):
        entradas = [{**_guion("e"), "qx": 0.25}] * 3 + [{**_guion("g", delante=True), "qx": 0.25}] * 2
        r = ee.rasgos_de(entradas)
        self.assertAlmostEqual(r["empata_de_mas"], (3 - 5 * 0.25) / 5)

    def test_sin_partidos_bastantes_no_hay_rasgos(self):
        self.assertIsNone(ee.rasgos_de([{**_guion("e"), "qx": 0.3}] * (ec.MIN_SEDE - 1)))

    def test_las_partes_exigen_el_minimo_de_casos(self):
        entradas = ([{**_guion("e", delante=True), "qx": 0.3}] * 2 + [{**_guion("g", delante=True), "qx": 0.3}]
                    + [{**_guion("p", detras=True, encajo=True), "qx": 0.3}] * 2)
        r = ee.rasgos_de(entradas)
        self.assertAlmostEqual(r["ventaja_en_empate"], 2 / 3)
        self.assertAlmostEqual(r["desperdicia"], 2 / 3)
        self.assertIsNone(r["encaja_primero_y_empata"])       # solo dos partidos encajando primero
        self.assertIsNone(r["rescata_empate"])

    def test_ventaja_perdida_en_derrota_no_cuenta_como_empate(self):
        entradas = [{**_guion("p", delante=True, detras=True), "qx": 0.3}] * 3 + [{**_guion("e", delante=True), "qx": 0.3}] * 2
        r = ee.rasgos_de(entradas)
        self.assertAlmostEqual(r["ventaja_en_empate"], 2 / 5)
        self.assertAlmostEqual(r["desperdicia"], 1.0)


class FilasTests(unittest.TestCase):
    def _temporada(self, ultimo_resultado="e"):
        partidos = [_partido(f"2024-09-{d:02d}", "A", f"R{d}", [1, 1], Q, _guion("e", delante=True), _guion("e", detras=True, encajo=True))
                    for d in range(1, 6)]
        final = {"e": [0, 0], "g": [2, 0]}[ultimo_resultado]
        partidos.append(_partido("2024-10-01", "A", "Z", final, Q, _guion(ultimo_resultado), _guion("e" if ultimo_resultado == "e" else "p")))
        return partidos

    def test_el_partido_no_se_ve_a_si_mismo(self):
        a, _ = ee.filas_de_estudio(self._temporada("e"))
        b, _ = ee.filas_de_estudio(self._temporada("g"))
        self.assertEqual(a["E1|casa"][-1]["x"], b["E1|casa"][-1]["x"])
        self.assertAlmostEqual(a["E1|casa"][-1]["x"], (5 - 5 * 0.3) / 5)
        self.assertEqual((a["E1|casa"][-1]["y"], b["E1|casa"][-1]["y"]), (1, 0))

    def test_dos_partidos_del_mismo_dia_no_se_ven_entre_si(self):
        partidos = self._temporada()[:5]
        partidos += [_partido("2024-10-01", "A", "Z", [0, 0], Q, _guion("e"), _guion("e")),
                     _partido("2024-10-01", "A", "Y", [3, 0], Q, _guion("g", delante=True), _guion("p", detras=True, encajo=True))]
        filas, _ = ee.filas_de_estudio(partidos)
        self.assertEqual(filas["E1|casa"][-1]["x"], filas["E1|casa"][-2]["x"])

    def test_el_objetivo_es_siempre_el_empate_y_la_referencia_la_x_de_las_cuotas(self):
        filas, todos = ee.filas_de_estudio(self._temporada("g"))
        for lote in filas.values():
            for f in lote:
                self.assertEqual(f["p0"], Q["X"])
                self.assertEqual(f["y"], int(f["signo"] == "X"))
        self.assertEqual(len(todos), 6)

    def test_e2_solo_con_favorito_y_e4_necesita_las_dos_caras(self):
        filas, _ = ee.filas_de_estudio(self._temporada())
        self.assertEqual(len(filas["E2|favorito"]), 1)                    # A es favorito en casa y lleva 5 ventajas
        self.assertAlmostEqual(filas["E2|favorito"][0]["x"], 1.0)
        self.assertNotIn("E4|partido", filas)                             # Z no tiene historial fuera
        sin_dueno = [dict(p, q={"1": 0.4, "X": 0.3, "2": 0.3}) for p in self._temporada()]
        self.assertNotIn("E2|favorito", ee.filas_de_estudio(sin_dueno)[0])

    def test_e4_cruza_al_que_desperdicia_con_el_que_rescata(self):
        partidos = []
        for d in range(1, 6):
            partidos.append(_partido(f"2024-09-{d:02d}", "A", f"R{d}", [1, 1], Q, _guion("e", delante=True), _guion("e", detras=True, encajo=True)))
            partidos.append(_partido(f"2024-09-{d:02d}", f"S{d}", "B", [1, 1], Q, _guion("e", delante=True), _guion("e", detras=True, encajo=True)))
        partidos.append(_partido("2024-10-01", "A", "B", [1, 1], Q, _guion("e"), _guion("e")))
        filas, _ = ee.filas_de_estudio(partidos)
        # A desperdicia 5 de 5 y B rescata 5 de 5; al reves no se puede calcular (B nunca fue por delante): queda la unica direccion
        self.assertAlmostEqual(filas["E4|partido"][-1]["x"], 1.0)


class DecisionesTests(unittest.TestCase):
    def test_la_probabilidad_ajustada_suma_uno_y_respeta_la_proporcion(self):
        adj = ee.ajustada(Q, 0.4)
        self.assertAlmostEqual(sum(adj.values()), 1.0)
        self.assertAlmostEqual(adj["1"] / adj["2"], Q["1"] / Q["2"])

    def test_el_doble_son_los_dos_signos_mas_probables(self):
        self.assertEqual(ee.doble_de(Q), "1X")
        self.assertEqual(ee.doble_de({"1": 0.4, "X": 0.25, "2": 0.35}), "12")
        self.assertEqual(ee.doble_de({"1": 0.2, "X": 0.3, "2": 0.5}), "X2")

    def test_binomial(self):
        self.assertAlmostEqual(ee.p_binomial_unilateral(3, 3), 0.125)
        self.assertAlmostEqual(ee.p_binomial_unilateral(0, 4), 1.0)
        self.assertIsNone(ee.p_binomial_unilateral(0, 0))

    def test_cuenta_los_dobles_que_cambian_y_las_x_fijas(self):
        q = {"1": 0.40, "X": 0.27, "2": 0.33}
        fila = lambda signo: {"q": q, "signo": signo}
        predicciones = [{"fila": fila("X"), "p_modelo": 0.34, "p_base": 0.27},     # el modelo pasa de 12 a 1X y acierta
                        {"fila": fila("2"), "p_modelo": 0.34, "p_base": 0.34},     # cambia y falla donde las cuotas acertaban
                        {"fila": fila("1"), "p_modelo": 0.34, "p_base": 0.27},     # cambia y aciertan los dos
                        {"fila": fila("X"), "p_modelo": 0.20, "p_base": 0.27},     # no cambia
                        {"fila": fila("X"), "p_modelo": 0.50, "p_base": 0.27}]     # X fija segun el modelo
        d = ee.decisiones(predicciones)
        self.assertEqual(d["doble"]["partidos_en_que_difieren"], 4)
        self.assertEqual((d["doble"]["solo_acierta_el_modelo"], d["doble"]["solo_aciertan_las_cuotas"]), (2, 1))
        self.assertEqual((d["doble"]["aciertos_con_las_cuotas"], d["doble"]["aciertos_con_el_modelo"]), (2, 3))
        self.assertEqual(d["x_fija_segun_el_modelo"]["partidos"], 1)
        self.assertEqual(d["x_fija_segun_el_modelo"]["x_salieron"], 1)
        # lo anadido despues de ver los resultados va aparte y marcado como no registrado
        sin_rasgo = d["no_registrado_anadido_despues_de_ver_los_resultados"]["doble_de_las_cuotas_recalibradas_sin_el_rasgo"]
        self.assertEqual(sin_rasgo["partidos_en_que_difiere_de_las_cuotas"], 1)          # solo el segundo partido
        self.assertEqual((sin_rasgo["solo_acierta_el_recalibrado"], sin_rasgo["solo_aciertan_las_cuotas"]), (0, 1))
        self.assertEqual(sin_rasgo["el_rasgo_cambia_el_doble_del_recalibrado"], 3)       # primero, tercero y quinto
        self.assertEqual((sin_rasgo["ahi_solo_acierta_el_del_rasgo"], sin_rasgo["ahi_solo_acierta_el_recalibrado"]), (2, 0))


class DescriptivasTests(unittest.TestCase):
    def _partidos(self):
        casa = {"1": 0.6, "X": 0.25, "2": 0.15}
        return ([{"q": casa, "signo": "1"}] * 6 + [{"q": casa, "signo": "X"}] * 3 + [{"q": casa, "signo": "2"}]
                + [{"q": {"1": 0.2, "X": 0.3, "2": 0.5}, "signo": "X"}] * 2 + [{"q": {"1": 0.36, "X": 0.34, "2": 0.30}, "signo": "X"}])

    def test_dos_etapas_usa_el_reparto_implicito_de_las_cuotas(self):
        d = ee.dos_etapas(self._partidos())["favorito_en_casa"]
        self.assertEqual(d["partidos"], 10)
        self.assertEqual(d["etapa_1_falla"]["observado"], 4)
        self.assertAlmostEqual(d["etapa_1_falla"]["previsto_por_las_cuotas"], 4.0)
        etapa = d["etapa_2_entre_los_que_fallan"]
        self.assertEqual((etapa["por_empate"], etapa["por_victoria_del_rival"]), (3, 1))
        self.assertAlmostEqual(etapa["parte_de_empate_implicita"], 0.25 / 0.40)
        self.assertEqual(ee.dos_etapas(self._partidos())["favorito_fuera"]["partidos"], 2)

    def test_dobles_con_las_cuotas(self):
        d = ee.dobles_con_las_cuotas(self._partidos())
        self.assertEqual(d["1X"]["partidos_en_que_lo_eligen_las_cuotas"], 11)
        self.assertEqual(d["1X"]["aciertos"], 10)
        self.assertEqual(d["1X"]["habria_acertado_cada_doble"], {"1X": 10, "X2": 5, "12": 7})
        self.assertEqual(d["X2"]["partidos_en_que_lo_eligen_las_cuotas"], 2)
        self.assertEqual(d["siempre_el_de_las_cuotas"], {"partidos": 13, "aciertos": 12})

    def test_x_fija_con_las_cuotas(self):
        d = ee.x_fija_con_las_cuotas(self._partidos())
        self.assertEqual(d["x_es_el_signo_mas_probable_de_las_cuotas"], {"partidos": 0, "x_salieron": 0})
        self.assertAlmostEqual(d["x_maxima_de_las_cuotas"], 0.34)
        self.assertEqual(sum(q["partidos"] for q in d["por_quintos_de_la_x"]), 13)


if __name__ == "__main__":
    unittest.main()


class SeguimientoProspectivoTests(unittest.TestCase):
    """Lo que queda en observacion: modelo congelado, solo partidos posteriores y una unica mirada."""

    def _filas(self, n, fecha, temporada="2026_2027", desplazamiento=0):
        filas = []
        for i in range(n):
            x = (i % 5) / 4
            filas.append({"x": x, "p0": 0.22 + 0.02 * (i % 4), "y": int((i * 7 + desplazamiento) % 10 < 2 + 2 * x),
                          "fecha": fecha, "temporada": temporada})
        return filas

    def _registro(self):
        modelos = {clave: ee.congelar_modelo(self._filas(200, "2026-11-01")) for clave in ee.EN_OBSERVACION}
        return ee.registro_de_seguimiento(modelos, "2026-12-23T13:00:00+00:00")

    def test_el_modelo_congelado_guarda_parametros_y_no_mide_aciertos(self):
        m = ee.congelar_modelo(self._filas(200, "2026-11-01"))
        self.assertEqual(m["partidos_de_ajuste"], 200)
        self.assertEqual((len(m["cuotas_recalibradas"]), len(m["con_el_rasgo"])), (2, 3))
        self.assertGreater(m["con_el_rasgo"][2], 0)                  # en estos datos inventados el rasgo sube la X
        self.assertFalse({"log_loss", "aciertos", "p_sin_corregir"} & set(m))
        with self.assertRaises(ValueError):
            ee.congelar_modelo([dict(f, x=0.5) for f in self._filas(50, "2026-11-01")])

    def test_evaluar_congelado_no_reajusta_nada(self):
        m = ee.congelar_modelo(self._filas(200, "2026-11-01"))
        sin_rasgo = dict(m, con_el_rasgo=m["cuotas_recalibradas"] + [0.0])
        r = ee.evaluar_congelado(sin_rasgo, self._filas(60, "2027-02-01", desplazamiento=3))
        self.assertEqual(r["mejora_de_log_loss"], 0.0)
        self.assertEqual(r["log_loss"]["cuotas_recalibradas"], r["log_loss"]["con_el_rasgo"])
        self.assertEqual(r["partidos"], 60)

    def test_antes_de_acabar_la_liga_solo_cuenta_partidos(self):
        registro = self._registro()
        filas = {clave: self._filas(30, "2026-12-20") + self._filas(40, "2027-01-10") + self._filas(9, "2027-01-10", temporada="2025_2026")
                 for clave in ee.EN_OBSERVACION}
        estado = ee.estado_del_seguimiento(registro, filas, 300)
        self.assertEqual(set(estado["partidos_nuevos_por_prueba"].values()), {40})        # ni los de antes del corte ni los de otra temporada
        self.assertNotIn("pruebas", estado)
        self.assertIn("faltan 162", estado["estado"])

    def test_con_la_liga_completa_hace_la_unica_mirada_con_holm_sobre_dos(self):
        registro = self._registro()
        filas = {clave: self._filas(120, "2027-03-01", desplazamiento=1) for clave in ee.EN_OBSERVACION}
        estado = ee.estado_del_seguimiento(registro, filas, ee.PARTIDOS_DE_LIGA_DE_SEGUNDA)
        self.assertEqual(set(estado["pruebas"]), set(ee.EN_OBSERVACION))
        for p in estado["pruebas"].values():
            self.assertGreaterEqual(p["p_de_holm"], p["p_sin_corregir"])
            self.assertIn(p["cumple"], (True, False))

    def test_el_registro_deja_escrita_la_veda_y_la_x_fija_sin_penalizacion(self):
        registro = self._registro()
        self.assertIn("No se hacen mas investigaciones retrospectivas", registro["veda"]["que"])
        self.assertIn("exploratoria", registro["exploratorias_sin_estudio_registrado"][0]["estado"])
        self.assertIn("no hay ninguna penalizacion por ser una X", registro["x_fija"])
        self.assertEqual(registro["corte"], "2026-12-23")
