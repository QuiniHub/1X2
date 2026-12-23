"""Estudio de comportamientos (23/12/2026): rasgos solo con lo anterior y medidas del prerregistro."""
import math
import random
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import estudio_comportamientos as ec  # noqa: E402


def _goles(*pares):
    return {"estado": "ok", "goles": [{"m": m, "x": 0, "per": 1 if m <= 45 else 2, "lado": lado} for m, lado in pares]}


def _partido(fecha, li, vi, goles, q=(0.5, 0.25, 0.25), temporada="2024_2025"):
    cr = _goles(*goles)
    final = [sum(1 for _, l in goles if l == "local"), sum(1 for _, l in goles if l == "visitante")]
    return {"temporada": temporada, "codigo": "esp.1", "fecha": fecha, "inicio": fecha + "T18:00Z", "li": li, "vi": vi, "l": li, "v": vi,
            "final": final, "q": dict(zip("1X2", q)), "con_guion": True,
            "guion": {"local": ec.guion(cr, "local"), "visitante": ec.guion(cr, "visitante")}}


class GuionTests(unittest.TestCase):
    def test_ventaja_desperdiciada_remontada_y_goles_desde_el_80(self):
        cr = _goles((10, "local"), (60, "visitante"), (85, "visitante"), (90, "visitante"))
        local, visitante = ec.guion(cr, "local"), ec.guion(cr, "visitante")
        self.assertEqual((local["resultado"], local["por_delante"], local["por_detras"], local["encajo_primero"], local["encajados_80"]),
                         ("p", True, True, False, 2))
        self.assertEqual((visitante["resultado"], visitante["por_detras"], visitante["por_delante"], visitante["encajo_primero"], visitante["puntos"]),
                         ("g", True, True, True, 3))

    def test_cero_cero(self):
        g = ec.guion(_goles(), "local")
        self.assertEqual((g["cero_cero"], g["encajo_primero"], g["por_delante"], g["resultado"]), (True, False, False, "e"))

    def test_el_gol_del_79_no_es_desde_el_80_y_el_del_descuento_de_la_primera_tampoco(self):
        cr = {"goles": [{"m": 79, "x": 0, "per": 2, "lado": "visitante"}, {"m": 45, "x": 3, "per": 1, "lado": "visitante"},
                        {"m": 90, "x": 5, "per": 2, "lado": "visitante"}]}
        self.assertEqual(ec.guion(cr, "local")["encajados_80"], 1)


class CuotasTests(unittest.TestCase):
    def test_sin_margen(self):
        q = ec.sin_margen({"1": "2.0", "X": "3.5", "2": "4.0"})
        self.assertAlmostEqual(sum(q.values()), 1.0)
        self.assertAlmostEqual(q["1"], 0.5 / (0.5 + 1 / 3.5 + 0.25))
        self.assertIsNone(ec.sin_margen({"1": "", "X": "3.5", "2": "4.0"}))
        self.assertIsNone(ec.sin_margen({"1": "0.9", "X": "3.5", "2": "4.0"}))

    def test_media_del_mercado_y_respaldo(self):
        csv = "HomeTeam,AwayTeam,AvgH,AvgD,AvgA,B365H,B365D,B365A\nA,B,2.0,3.5,4.0,1.5,4,6\nC,D,,,,2.0,3.5,4.0\nE,F,,,,,,\n"
        q = ec.cuotas_del_csv(csv)
        self.assertEqual(sorted(q), [("A", "B"), ("C", "D")])
        self.assertAlmostEqual(q[("A", "B")]["1"], q[("C", "D")]["1"])


class SoloLoAnteriorTests(unittest.TestCase):
    def _temporada(self):
        # A juega seis veces en casa y encaja primero en todas; el septimo dia hay dos partidos
        lista = [_partido(f"2024-09-{d:02d}", "A", f"R{d}", [(5, "visitante"), (50, "local"), (70, "local")]) for d in range(1, 7)]
        lista.append(_partido("2024-10-01", "A", "Z", [(5, "local")]))
        lista.append(_partido("2024-10-01", "Y", "A2", [(5, "local")]))
        lista.append(_partido("2024-10-08", "A", "W", [(5, "local")]))
        return lista

    def test_el_rasgo_no_incluye_el_propio_partido_ni_los_del_mismo_dia(self):
        filas = ec.filas_de_estudio(self._temporada())
        h3 = filas["H3|casa"]
        self.assertEqual([(f["fecha"], f["x"]) for f in h3], [("2024-09-06", 1.0), ("2024-10-01", 1.0), ("2024-10-08", 6 / 7)])
        # el sexto partido solo ve cinco anteriores (minimo de sede); antes no hay fila
        self.assertEqual(h3[0]["y"], 0)        # A gano ese partido: objetivo 'no gana' = 0
        h4 = filas["H4|casa"]
        self.assertEqual([round(f["x"], 3) for f in h4], [1.0, 1.0, 1.0])     # fue por detras y acabo ganando en todos los anteriores

    def test_superior_e_inferior_con_la_tabla_de_entonces(self):
        tabla = {"A": (9, 3), "B": (3, 3), "C": (9, 2)}
        self.assertTrue(ec._superior(tabla, "A", "B"))
        self.assertFalse(ec._superior(tabla, "B", "A"))
        self.assertIsNone(ec._superior(tabla, "A", "C"))        # C no ha jugado tres
        self.assertIsNone(ec._superior({"A": (6, 3), "B": (6, 3)}, "A", "B"))

    def test_minimos(self):
        entradas = [dict(ec.guion(_goles((5, "local")), "local"), rival_superior=None)] * 4
        self.assertIsNone(ec.rasgos_de(entradas))
        r = ec.rasgos_de(entradas + entradas[:1])
        self.assertEqual((r["n"], r["encaja_primero"], r["rescata"], r["puntos_contra_superiores"]), (5, 0.0, None, None))
        self.assertEqual(r["desperdicia"], 0.0)                  # cinco partidos por delante, ninguno sin ganar


class MedidasTests(unittest.TestCase):
    def test_holm_cuenta_las_pruebas_que_faltan(self):
        self.assertEqual(ec.holm({"a": 0.001, "b": 0.02}, 28), {"a": 0.028, "b": 0.54})
        self.assertEqual(ec.holm({"a": 0.04, "b": 0.03}, 2), {"b": 0.06, "a": 0.06})     # no baja al avanzar

    def test_son_veintiocho_pruebas(self):
        self.assertEqual(len(ec.pruebas_previstas()), 28)
        self.assertEqual(len(set(ec.pruebas_previstas())), 28)

    def test_la_logistica_recupera_el_signo(self):
        azar = random.Random(1)
        X, y = [], []
        for _ in range(3000):
            a, b = azar.gauss(0, 1), azar.gauss(0, 1)
            X.append([1.0, a, b])
            y.append(int(azar.random() < 1 / (1 + math.exp(-(0.2 + 1.0 * a - 0.7 * b)))))
        beta = ec.ajustar_logistica(X, y)
        self.assertAlmostEqual(beta[1], 1.0, delta=0.15)
        self.assertAlmostEqual(beta[2], -0.7, delta=0.15)

    def test_permutacion_repetible_y_unilateral(self):
        buenas = [0.02] * 60 + [-0.01] * 40
        self.assertEqual(ec.p_de_permutacion(buenas, 2000), ec.p_de_permutacion(buenas, 2000))
        self.assertLess(ec.p_de_permutacion(buenas, 2000), 0.01)
        self.assertGreater(ec.p_de_permutacion([-d for d in buenas], 2000), 0.99)

    def _filas(self, efecto, semilla=7, por_temporada=600):
        azar = random.Random(semilla)
        filas = []
        for temporada in ("2023_2024", "2024_2025", "2025_2026", "2026_2027"):
            for _ in range(por_temporada):
                p0, x = azar.uniform(0.25, 0.75), azar.random()
                p = 1 / (1 + math.exp(-(math.log(p0 / (1 - p0)) + efecto * (x - 0.5))))
                filas.append({"temporada": temporada, "x": x, "p0": p0, "y": int(azar.random() < p)})
        return filas

    def test_un_efecto_real_se_detecta_y_el_ruido_no(self):
        con = ec.veredictos({"H3|casa|esp.1": ec.evaluar(self._filas(3.0))})["H3|casa|esp.1"]
        self.assertTrue(con["evaluable"])
        self.assertEqual(con["fuera_de_muestra"], 1800)
        self.assertGreater(con["mejora_de_log_loss"], 0)
        self.assertTrue(con["signo_esperado_en_todos_los_pliegues"])
        self.assertTrue(con["veredicto"].startswith("cumple"))
        sin = ec.veredictos({"H3|casa|esp.1": ec.evaluar(self._filas(0.0))})["H3|casa|esp.1"]
        self.assertEqual(sin["veredicto"], "no demostrada")

    def test_sin_partidos_suficientes_no_es_evaluable(self):
        v = ec.veredictos({"H6|partido|esp.1": ec.evaluar(self._filas(3.0, por_temporada=40))})["H6|partido|esp.1"]
        self.assertFalse(v["evaluable"])
        self.assertTrue(v["veredicto"].startswith("no evaluable"))

    def test_el_entrenamiento_es_solo_lo_anterior(self):
        filas = self._filas(3.0)
        informe = ec.evaluar(filas)
        self.assertEqual([(p["temporada"], p["entrenamiento"], p["prueba"]) for p in informe["pliegues"]],
                         [("2024_2025", 600, 600), ("2025_2026", 1200, 600), ("2026_2027", 1800, 600)])


if __name__ == "__main__":
    unittest.main()
