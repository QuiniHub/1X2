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
        self.assertEqual(rw.premio_de(jugada(1, premio_eur=0), fila(1, aciertos=12, premio_eur=8.0)), (0.0, "confirmado"))
        self.assertEqual(rw.premio_de(jugada(1, premio_eur=15.9), None), (15.9, "confirmado"))

    def test_un_premio_calculado_se_dice_calculado(self):
        self.assertEqual(rw.premio_de(jugada(1), fila(1, aciertos=11, premio_eur=6.52, fuente_premio="multicolumna_loteriaanta")),
                         (6.52, "calculado"))

    def test_pocos_aciertos_y_elige_8_fallado_es_cero_seguro(self):
        self.assertEqual(rw.premio_de(jugada(1), fila(1, aciertos=9)), (0.0, "sin_premio_por_aciertos"))

    def test_pendiente_con_diez_o_mas_aciertos_es_desconocido_no_cero(self):
        self.assertEqual(rw.premio_de(jugada(1), fila(1, aciertos=11)), (None, "desconocido"))

    def test_pendiente_con_elige_8_acertado_es_desconocido(self):
        self.assertEqual(rw.premio_de(jugada(1), fila(1, aciertos=8, elige8_acertado=True)), (None, "desconocido"))

    def test_sin_fila_ni_premio_es_desconocido(self):
        self.assertEqual(rw.premio_de(jugada(1), None), (None, "desconocido"))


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
        self.b = rw.balance_por_temporada(self.jugadas, self.historial, no_jugadas={("2026_2027", 4): "Parón."})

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

    def test_los_dos_se_miden_en_los_mismos_partidos(self):
        a, b = {"1": 0.6, "X": 0.25, "2": 0.15}, {"1": 0.3, "X": 0.3, "2": 0.4}
        filas = [{"j": 1, "A": a, "B": b, "y": "1"}, {"j": 1, "A": a, "B": b, "y": "2"},
                 {"j": 2, "A": b, "B": a, "y": "1"}, {"j": 3, "A": a, "B": a, "y": "X"}]
        c = rw.comparar_motor_y_cuotas(filas)
        self.assertEqual((c["partidos"], c["jornadas"], c["jornadas_incluidas"]), (4, 3, [1, 2, 3]))
        self.assertEqual((c["motor"]["aciertos"], c["cuotas"]["aciertos"]), (1, 2))
        self.assertEqual(sum(f["partidos"] for f in c["por_jornada"]), 4)
        self.assertEqual(sum(t["partidos"] for t in c["tramos"]), 4)
        self.assertEqual((c["jornadas_gana_el_motor"], c["jornadas_ganan_las_cuotas"], c["jornadas_empatan"]), (0, 1, 2))
        self.assertEqual(c["x_salieron"], 1)
        self.assertAlmostEqual(c["x_previstas_por_cuotas"], round(0.3 + 0.3 + 0.25 + 0.25, 1))

    def test_sin_partidos_no_hay_cifras(self):
        self.assertEqual(rw.comparar_motor_y_cuotas([]), {"partidos": 0, "jornadas": 0, "por_jornada": []})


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
        for clave in ("temporada_actual", "origenes_de_premio", "balance", "motor_frente_a_cuotas", "empates_y_coberturas", "aprendido"):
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

    def test_motor_y_cuotas_sobre_los_mismos_partidos_y_sin_fotos_contaminadas(self):
        m = self.d["motor_frente_a_cuotas"]
        self.assertEqual(m["partidos"], sum(f["partidos"] for f in m["por_jornada"]))
        self.assertEqual(m["motor"]["aciertos"], sum(f["motor"]["aciertos"] for f in m["por_jornada"]))
        self.assertEqual(m["cuotas"]["aciertos"], sum(f["cuotas"]["aciertos"] for f in m["por_jornada"]))
        for contaminada in (9, 15, 21):
            self.assertNotIn(contaminada, m["jornadas_incluidas"])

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
