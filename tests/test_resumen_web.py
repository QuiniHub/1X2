# -*- coding: utf-8 -*-
"""resumen_web.py: recuentos para Resultados y Aprendizaje (auditoria funcional de Codex, 23/12/2026).

Lo que se vigila: que un premio desconocido no se cuente como cero, que una jornada no jugada no
entre en el balance aunque el historial de premios tenga una fila suya, que las temporadas no se
mezclen y que el motor y las cuotas se midan sobre los mismos partidos.
"""
import json
import unittest
from pathlib import Path

import resumen_web as rw

ROOT = Path(__file__).resolve().parent.parent


def jugada(n, temporada="2026_2027", **mas):
    return dict({"jornada": n, "temporada": temporada}, **mas)


def fila(n, temporada="2026_2027", jugado=True, **mas):
    base = {"jornada": n, "temporada": temporada, "aciertos": 9, "premio_eur": 0.0, "fuente_premio": "pendiente",
            "aciertos_confirmados": True, "elige8_acertado": False}
    if jugado:
        base.update(fuente_aciertos="quinielas_jugadas", origen_prediccion="data/quinielas_jugadas.json")
    else:
        base.update(origen_prediccion="data/backtesting/pre_cierre/jornada_%d.json" % n)
    return dict(base, **mas)


class PremioTest(unittest.TestCase):

    def test_el_premio_declarado_manda_tambien_si_es_cero(self):
        self.assertEqual(rw.premio_de(jugada(1, premio_eur=0), fila(1, aciertos=12, premio_eur=8.0)), (0.0, "confirmado", None))
        self.assertEqual(rw.premio_de(jugada(1, premio_eur=15.9), None), (15.9, "confirmado", None))

    def test_un_premio_calculado_se_dice_calculado(self):
        self.assertEqual(rw.premio_de(jugada(1), fila(1, aciertos=11, premio_eur=6.52, fuente_premio="multicolumna_loteriaanta")),
                         (6.52, "calculado", None))

    def test_pocos_aciertos_y_elige_8_fallado_es_cero_seguro(self):
        self.assertEqual(rw.premio_de(jugada(1), fila(1, aciertos=9)), (0.0, "sin_premio_por_aciertos", None))

    def test_pendiente_con_diez_o_mas_aciertos_es_desconocido_no_cero(self):
        self.assertEqual(rw.premio_de(jugada(1), fila(1, aciertos=11)), (None, "desconocido", None))

    def test_pendiente_con_elige_8_acertado_es_desconocido(self):
        self.assertEqual(rw.premio_de(jugada(1), fila(1, aciertos=8, elige8_acertado=True)), (None, "desconocido", None))

    def test_sin_fila_ni_premio_es_desconocido(self):
        self.assertEqual(rw.premio_de(jugada(1), None), (None, "desconocido", None))

    def test_un_premio_confirmado_sobre_otro_boleto_queda_pendiente(self):
        """La J67 de la 25/26: 3,86 EUR anotados a mano sobre el boleto del motor (11 aciertos) y el boleto
        registrado como jugado con 7. No se puede saber que se cobro: ni cero ni 3,86."""
        ajena = fila(67, "2025_2026", jugado=False, aciertos=11, premio_eur=3.86, fuente_premio="confirmado_usuario")
        premio, origen, nota = rw.premio_de(jugada(67, "2025_2026"), None, ajena, (7, False))
        self.assertEqual((premio, origen), (None, "pendiente_de_confirmar"))
        self.assertIn("3,86 €", nota)
        self.assertIn("7 aciertos", nota)

    def test_otro_boleto_sin_importe_y_pocos_aciertos_del_jugado_es_cero(self):
        ajena = fila(66, "2025_2026", jugado=False, aciertos=11, premio_eur=0.0, fuente_premio="confirmado_usuario")
        self.assertEqual(rw.premio_de(jugada(66, "2025_2026"), None, ajena, (8, False)), (0.0, "sin_premio_por_aciertos", None))
        # con diez o mas aciertos, o sin poder recontar, no se inventa nada
        self.assertEqual(rw.premio_de(jugada(66, "2025_2026"), None, ajena, (10, False)), (None, "desconocido", None))
        self.assertEqual(rw.premio_de(jugada(66, "2025_2026"), None, ajena, None), (None, "desconocido", None))
        self.assertEqual(rw.premio_de(jugada(66, "2025_2026"), None, ajena, (8, True)), (None, "desconocido", None))

    def test_la_declaracion_de_marc_manda_sobre_todo_lo_demas(self):
        ajena = fila(67, "2025_2026", jugado=False, aciertos=11, premio_eur=3.86, fuente_premio="confirmado_usuario")
        self.assertEqual(rw.premio_de(jugada(67, "2025_2026", premio_eur=0), None, ajena, (7, False)), (0.0, "confirmado", None))


class BalanceTest(unittest.TestCase):

    def setUp(self):
        self.jugadas = [
            jugada(1),                                                       # sin coste
            jugada(2, importe_total=20.0),                                   # calculado
            jugada(3, importe_total=30.0, premio_eur=0),                     # cero declarado
            jugada(5, importe_total=39.0, premio_eur=40.3, elige8_premio_eur=3.32),
            jugada(6, importe_total=10.0),                                   # premio desconocido
            jugada(60, "2025_2026"),
        ]
        self.historial = [
            fila(1, aciertos=10, premio_eur=4.64, fuente_premio="multicolumna_loteriaanta"),
            fila(2, aciertos=11, premio_eur=6.0, fuente_premio="multicolumna_loteriaanta"),
            fila(3, aciertos=10, premio_eur=0.0, fuente_premio="confirmado_usuario"),
            fila(4, jugado=False, aciertos=13, premio_eur=12.28, fuente_premio="multicolumna_loteriaanta"),   # NO jugada
            fila(5, aciertos=13, premio_eur=40.3, fuente_premio="confirmado_usuario"),
            fila(6, aciertos=11),
            fila(60, "2025_2026", aciertos=12, premio_eur=11.92, fuente_premio="multicolumna_loteriaanta"),
        ]
        self.b = rw.balance_por_temporada(self.jugadas, self.historial, no_jugadas={("2026_2027", 4): "Parón."},
                                          recontar=lambda j: None)

    def test_las_temporadas_van_separadas_y_la_actual_primero(self):
        self.assertEqual(list(self.b), ["2026_2027", "2025_2026"])
        self.assertEqual(self.b["2026_2027"]["jornadas_jugadas"], 5)
        self.assertEqual(self.b["2025_2026"]["jornadas_jugadas"], 1)

    def test_solo_cuentan_las_jornadas_con_coste_y_premio(self):
        m = self.b["2026_2027"]["medible"]
        self.assertEqual(m["jornadas"], 3)                                   # J2, J3 y J5
        self.assertEqual(m["invertido_eur"], 89.0)
        self.assertEqual(m["recuperado_eur"], 49.62)                         # 6 + 0 + 40,30 + 3,32 del Elige 8
        self.assertEqual(m["neto_eur"], -39.38)
        self.assertEqual(m["recuperacion"], round(49.62 / 89.0, 4))
        self.assertEqual(m["recuperado_por_origen"], {"calculado": 6.0, "confirmado": 43.62})
        self.assertEqual(m["con_premio"], 2)

    def test_lo_confirmado_y_lo_calculado_van_separados_y_el_neto_es_estimado(self):
        m = self.b["2026_2027"]["medible"]
        self.assertEqual((m["confirmado_eur"], m["calculado_sin_confirmar_eur"]), (43.62, 6.0))
        self.assertEqual(m["jornadas_con_premio_sin_confirmar"], [2])
        self.assertTrue(m["estimado"])
        self.assertEqual(self.b["2026_2027"]["pendientes_de_confirmar"], [6])
        firmezas = {f["jornada"]: f["firmeza"] for f in self.b["2026_2027"]["jornadas"] if f["jugada"]}
        self.assertEqual(firmezas, {1: "calculado", 2: "calculado", 3: "confirmado", 5: "confirmado", 6: "pendiente"})

    def test_todo_confirmado_no_es_una_estimacion(self):
        b = rw.balance_por_temporada([jugada(3, importe_total=30.0, premio_eur=0), jugada(5, importe_total=39.0, premio_eur=40.3)],
                                     [], recontar=lambda j: None)
        self.assertFalse(b["2026_2027"]["medible"]["estimado"])
        self.assertEqual(b["2026_2027"]["medible"]["calculado_sin_confirmar_eur"], 0)

    def test_una_fila_de_otro_boleto_no_da_aciertos_ni_premio(self):
        """J66 y J67 de la 25/26: el historial guarda el boleto del motor; cuentan los aciertos del jugado."""
        jugadas = [jugada(66, "2025_2026"), jugada(67, "2025_2026")]
        historial = [fila(66, "2025_2026", jugado=False, aciertos=11, premio_eur=0.0, fuente_premio="confirmado_usuario"),
                     fila(67, "2025_2026", jugado=False, aciertos=11, premio_eur=3.86, fuente_premio="confirmado_usuario")]
        b = rw.balance_por_temporada(jugadas, historial, recontar=lambda j: {66: (8, False), 67: (7, False)}[j["jornada"]])["2025_2026"]
        j66, j67 = b["jornadas"]
        self.assertEqual((j66["aciertos"], j66["cobrado_eur"], j66["premio_origen"]), (8, 0.0, "sin_premio_por_aciertos"))
        self.assertEqual((j67["aciertos"], j67["cobrado_eur"], j67["premio_origen"], j67["firmeza"]), (7, None, "pendiente_de_confirmar", "pendiente"))
        self.assertIn("3,86 €", j67["nota"])
        self.assertEqual(b["pendientes_de_confirmar"], [67])
        self.assertEqual(b["premio_conocido"], {"jornadas": 1, "total_eur": 0.0})

    def test_lo_que_falta_se_dice(self):
        t = self.b["2026_2027"]
        self.assertEqual(t["sin_coste"], [1])
        self.assertEqual(t["sin_premio"], [6])
        self.assertEqual(t["premio_conocido"], {"jornadas": 4, "total_eur": 54.26})   # incluye los 4,64 de la J1 sin coste
        j6 = next(f for f in t["jornadas"] if f["jornada"] == 6)
        self.assertIsNone(j6["cobrado_eur"])
        self.assertIsNone(j6["neto_eur"])
        self.assertEqual(j6["premio_origen"], "desconocido")

    def test_la_jornada_no_jugada_no_entra_aunque_el_historial_tenga_su_fila(self):
        t = self.b["2026_2027"]
        self.assertEqual(t["no_jugadas"], [{"jornada": 4, "jugada": False, "motivo": "Parón."}])
        j4 = next(f for f in t["jornadas"] if f["jornada"] == 4)
        self.assertNotIn("cobrado_eur", j4)
        self.assertEqual(t["mejor_resultado"], 13)                           # el 13 es de la J5 jugada, no de la J4
        self.assertNotIn(12.28, [f.get("premio_eur") for f in t["jornadas"]])

    def test_una_temporada_sin_costes_no_tiene_cifras(self):
        m = self.b["2025_2026"]["medible"]
        self.assertEqual(m["jornadas"], 0)
        self.assertIsNone(m["invertido_eur"])
        self.assertIsNone(m["recuperacion"])
        self.assertEqual(self.b["2025_2026"]["premio_conocido"]["total_eur"], 11.92)


class MotorYCuotasTest(unittest.TestCase):

    def test_rps(self):
        self.assertAlmostEqual(rw.rps({"1": 1.0, "X": 0.0, "2": 0.0}, "1"), 0.0)
        self.assertAlmostEqual(rw.rps({"1": 1.0, "X": 0.0, "2": 0.0}, "2"), 1.0)
        self.assertAlmostEqual(rw.rps({"1": 1.0, "X": 0.0, "2": 0.0}, "X"), 0.5)   # fallar de cerca cuesta menos
        self.assertAlmostEqual(rw.rps({"1": 0.5, "X": 0.3, "2": 0.2}, "X"), (0.25 + 0.04) / 2)

    def setUp(self):
        a, b, r = {"1": 0.6, "X": 0.25, "2": 0.15}, {"1": 0.3, "X": 0.3, "2": 0.4}, {"1": 0.2, "X": 0.5, "2": 0.3}
        self.filas = [{"j": 1, "A": a, "B": b, "R": None, "y": "1"}, {"j": 1, "A": a, "B": b, "R": None, "y": "2"},
                      {"j": 2, "A": b, "B": a, "R": None, "y": "1"}, {"j": 3, "A": a, "B": a, "R": r, "y": "X"}]

    def test_todas_las_series_se_miden_en_los_mismos_partidos(self):
        c = rw.motor_frente_al_mercado(self.filas)["todas"]
        self.assertEqual((c["partidos"], c["jornadas"], c["jornadas_incluidas"]), (4, 3, [1, 2, 3]))
        self.assertEqual(set(c["series"]), {"motor", "consenso", "mixta"})
        self.assertEqual((c["series"]["motor"]["aciertos"], c["series"]["consenso"]["aciertos"]), (1, 2))
        self.assertEqual(sum(f["partidos"] for f in c["por_jornada"]), 4)
        self.assertEqual(sum(t["partidos"] for t in c["tramos"]), 4)
        self.assertEqual((c["jornadas_gana_el_motor"], c["jornadas_gana_el_consenso"], c["jornadas_empatan"]), (0, 1, 2))
        self.assertEqual(c["x_salieron"], 1)
        self.assertAlmostEqual(c["x_previstas_por_el_consenso"], round(0.3 + 0.3 + 0.25 + 0.25, 1))

    def test_la_mixta_usa_las_cuotas_reales_solo_donde_las_hay(self):
        c = rw.motor_frente_al_mercado(self.filas)["todas"]
        # en la J3 el consenso falla la X y las cuotas reales la aciertan: la mixta suma un acierto mas
        self.assertEqual(c["series"]["mixta"]["aciertos"], c["series"]["consenso"]["aciertos"] + 1)
        self.assertEqual((c["mixta_con_cuotas_reales_desde"], c["partidos_de_la_mixta_con_cuotas_reales"]), (3, 1))

    def test_el_tramo_con_cuotas_reales_no_mezcla_partidos_sin_ellas(self):
        sinc = [{"jornada": 3, "captura_posterior_a_la_prediccion": False}]
        r = rw.motor_frente_al_mercado(self.filas, sinc)["con_cuotas_reales"]
        self.assertEqual((r["partidos"], r["jornadas"], r["jornadas_incluidas"]), (1, 1, [3]))
        self.assertEqual(set(r["series"]), {"motor", "consenso", "cuotas_reales"})
        self.assertEqual([r["series"][k]["aciertos"] for k in ("motor", "consenso", "cuotas_reales")], [0, 0, 1])
        self.assertTrue(r["muestra_pequena"])                                # un partido no dice quien es mejor
        self.assertEqual(r["sincronizacion"], sinc)

    def test_sin_partidos_no_hay_cifras(self):
        c = rw.motor_frente_al_mercado([])
        self.assertEqual((c["todas"]["partidos"], c["todas"]["series"], c["con_cuotas_reales"]["partidos"]), (0, {}, 0))
        self.assertTrue(c["con_cuotas_reales"]["muestra_pequena"])


class EmpatesTest(unittest.TestCase):

    def test_recuento_del_boleto_jugado(self):
        detalle = [{"signo_nuestro": "1", "signo_oficial": "X"}, {"signo_nuestro": "1X", "signo_oficial": "X"},
                   {"signo_nuestro": "X", "signo_oficial": "1"}, {"signo_nuestro": "1X2", "signo_oficial": "2"},
                   {"signo_nuestro": "12", "signo_oficial": "1"}, {"signo_nuestro": "2", "signo_oficial": None}]
        historial = [fila(1, detalle_partidos=detalle), fila(4, jugado=False, detalle_partidos=detalle),
                     fila(60, "2025_2026", detalle_partidos=detalle)]
        r = rw.empates_y_coberturas(historial, [jugada(1), jugada(60, "2025_2026")], "2026_2027")
        self.assertEqual((r["jornadas"], r["partidos"]), (1, 5))             # ni la no jugada, ni la otra temporada, ni el partido sin signo
        self.assertEqual((r["x_salieron"], r["x_cubiertas"], r["x_sin_cubrir"]), (2, 1, 1))
        self.assertEqual((r["fallos"], r["fallos_que_fueron_x"]), (2, 1))
        self.assertEqual((r["x_fijas"], r["x_fijas_acertadas"]), (1, 0))
        self.assertEqual((r["signos_con_x_jugados"], r["x_jugadas_que_salieron"]), (3, 1))
        self.assertEqual(r["por_tipo"], {"FIJO": {"partidos": 2, "acertados": 0}, "DOBLE": {"partidos": 2, "acertados": 2},
                                         "TRIPLE": {"partidos": 1, "acertados": 1}})


class FicheroPublicadoTest(unittest.TestCase):
    """El fichero que lee la web: coherente consigo mismo y con lo archivado."""

    @classmethod
    def setUpClass(cls):
        cls.d = json.loads((ROOT / "data/memoria_ia/resumen_web.json").read_text(encoding="utf-8"))

    def test_las_claves_que_lee_la_portada(self):
        for clave in ("temporada_actual", "origenes_de_premio", "balance", "motor_frente_al_mercado", "empates_y_coberturas", "aprendido"):
            self.assertIn(clave, self.d)
        self.assertIn(self.d["temporada_actual"], self.d["balance"])
        for b in self.d["balance"].values():
            for f in b["jornadas"]:
                if f["jugada"]:
                    self.assertIn(f["premio_origen"], self.d["origenes_de_premio"])

    def test_la_j22_no_se_jugo_y_no_cuenta(self):
        t = self.d["balance"]["2026_2027"]
        self.assertEqual([n["jornada"] for n in t["no_jugadas"]], [22])
        j22 = next(f for f in t["jornadas"] if f["jornada"] == 22)
        self.assertFalse(j22["jugada"])
        self.assertIn("parón de selecciones", j22["motivo"])

    def test_el_balance_cuadra_con_sus_filas(self):
        for b in self.d["balance"].values():
            medibles = [f for f in b["jornadas"] if f["jugada"] and f["coste_eur"] is not None and f["cobrado_eur"] is not None]
            self.assertEqual(b["medible"]["jornadas"], len(medibles))
            if medibles:
                self.assertAlmostEqual(b["medible"]["invertido_eur"], sum(f["coste_eur"] for f in medibles), places=2)
                self.assertAlmostEqual(b["medible"]["recuperado_eur"], sum(f["cobrado_eur"] for f in medibles), places=2)
                self.assertAlmostEqual(b["medible"]["neto_eur"], b["medible"]["recuperado_eur"] - b["medible"]["invertido_eur"], places=2)

    def test_las_tres_referencias_sobre_los_mismos_partidos_y_sin_fotos_contaminadas(self):
        m = self.d["motor_frente_al_mercado"]["todas"]
        self.assertEqual(set(m["series"]), {"motor", "consenso", "mixta"})
        self.assertEqual(m["partidos"], sum(f["partidos"] for f in m["por_jornada"]))
        for serie in m["series"]:
            self.assertEqual(m["series"][serie]["aciertos"], sum(f["series"][serie]["aciertos"] for f in m["por_jornada"]))
        for contaminada in (9, 15, 21):
            self.assertNotIn(contaminada, m["jornadas_incluidas"])

    def test_la_comparacion_es_la_misma_que_la_del_estudio_de_recalibracion(self):
        """Mismo filtro y mismas probabilidades que estudio_recalibracion.cargar(): si alguien cambia uno, se nota."""
        import estudio_recalibracion as er
        base, (filas, _) = er.cargar(), rw.filas_de_mercado()
        self.assertEqual(len(base), len(filas))
        self.assertEqual([(r["j"], r["y"], r["A"], r["B"]) for r in base], [(r["j"], r["y"], r["A"], r["B"]) for r in filas])

    def test_el_consenso_y_las_cuotas_reales_no_son_lo_mismo(self):
        """Revision de Codex: Espanyol F - Sevilla F de la J29, consenso 43,25/28,75/28 y cuotas reales 34/29/37."""
        filas, _ = rw.filas_de_mercado()
        p = next(r for r in filas if r["j"] == 29 and r["num"] == 14)
        self.assertEqual({s: round(100 * v, 2) for s, v in p["B"].items()}, {"1": 43.25, "X": 28.75, "2": 28.0})
        self.assertEqual({s: round(100 * v, 2) for s, v in p["R"].items()}, {"1": 34.0, "X": 29.0, "2": 37.0})
        self.assertEqual(p["y"], "1")
        self.assertTrue(all(r["R"] is None for r in filas if r["j"] < 28))     # antes de la J28 no hay cuotas reales archivadas

    def test_las_cifras_reproducidas_por_codex_en_j28_j31(self):
        filas, _ = rw.filas_de_mercado()
        r = rw.motor_frente_al_mercado([x for x in filas if 28 <= x["j"] <= 31])["con_cuotas_reales"]
        self.assertEqual(r["partidos"], 56)
        self.assertEqual({k: (v["aciertos"], v["rps"]) for k, v in r["series"].items()},
                         {"motor": (35, 0.1536), "consenso": (34, 0.1516), "cuotas_reales": (33, 0.1569)})

    def test_la_captura_de_cuotas_no_es_posterior_a_la_prediccion_ni_al_corte(self):
        r = self.d["motor_frente_al_mercado"]["con_cuotas_reales"]
        self.assertEqual([s["jornada"] for s in r["sincronizacion"]], r["jornadas_incluidas"])
        for s in r["sincronizacion"]:
            self.assertLessEqual(s["captura_mas_reciente"], s["corte"])
            self.assertEqual(s["partidos_con_cuotas_reales"], 14)
            if s["jornada"] <= 31:                                           # comprobadas a mano el 23/12/2026
                self.assertFalse(s["captura_posterior_a_la_prediccion"], s)
        self.assertEqual(r["muestra_pequena"], r["partidos"] < r["minimo_para_decir_quien_va_delante"])

    def test_la_j67_de_la_temporada_pasada_esta_pendiente_y_la_j66_es_cero(self):
        t = self.d["balance"]["2025_2026"]
        j66, j67 = (next(f for f in t["jornadas"] if f["jornada"] == n) for n in (66, 67))
        self.assertEqual((j66["aciertos"], j66["cobrado_eur"], j66["premio_origen"]), (8, 0.0, "sin_premio_por_aciertos"))
        self.assertEqual((j67["aciertos"], j67["cobrado_eur"], j67["premio_origen"]), (7, None, "pendiente_de_confirmar"))
        self.assertIn(67, t["pendientes_de_confirmar"])

    def test_el_recuento_del_boleto_jugado_no_cruza_temporadas(self):
        jugadas = json.loads((ROOT / "data/quinielas_jugadas.json").read_text(encoding="utf-8"))["jugadas"]
        j67 = next(j for j in jugadas if j["jornada"] == 67 and j["temporada"] == "2025_2026")
        self.assertEqual(rw.aciertos_del_boleto_jugado(j67), (7, False))
        self.assertIsNone(rw.aciertos_del_boleto_jugado(dict(j67, temporada="2026_2027")))   # ese fichero es de la 25/26
        self.assertIsNone(rw.aciertos_del_boleto_jugado(dict(j67, signos=j67["signos"][:5])))

    def test_el_pipeline_lo_regenera_despues_de_los_premios(self):
        pasos = (ROOT / "actualizar_todo.py").read_text(encoding="utf-8")
        self.assertLess(pasos.index('"calcular_premios.py"'), pasos.index('"resumen_web.py"'))
        self.assertLess(pasos.index('"decisiones_boleto.py"'), pasos.index('"resumen_web.py"'))
        self.assertLess(pasos.index('"marcador_meta_14.py"'), pasos.index('"resumen_web.py"'))

    def test_no_toca_el_motor_ni_escribe_otra_cosa(self):
        codigo = (ROOT / "resumen_web.py").read_text(encoding="utf-8")
        self.assertEqual(codigo.count("write_text("), 1)
        self.assertNotIn("motor_prediccion_quiniela", codigo)
        self.assertNotIn("subprocess", codigo)


if __name__ == "__main__":
    unittest.main()
