"""Ficha europea por equipo (10/12/2026; identidad estricta tras la auditoria de Codex)."""
import sys
import unittest
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import ficha_europea as fe


def _p(fecha, local, visitante, gl, gv):
    return {"fecha": fecha, "local": local, "visitante": visitante, "gl": gl, "gv": gv, "fase": "league-phase"}


EUROPA = {"competiciones": {"uefa.champions": {"nombre": "Champions", "partidos": [
    _p("2026-09-16", "Internazionale", "AS Roma", 2, 0),
    _p("2026-10-20", "AS Roma", "FC Porto", 1, 1),
    _p("2026-10-21", "FC Porto", "Internazionale", 0, 1),
    _p("2026-11-04", "Barcelona", "Internazionale", 1, 1),
    _p("2026-11-05", "AS Roma", "Barcelona", 0, 3),
    _p("2026-11-25", "Sporting CP", "Arsenal", 1, 0),
    _p("2026-11-25", "Manchester City", "Paris Saint-Germain", 1, 1),
    _p("2026-12-08", "AS Roma", "Internazionale", 0, 0),
]}, "uefa.europa": {"nombre": "Europa League", "partidos": [
    _p("2026-10-22", "Real Sociedad", "Lyon", 1, 0),
]}, "uefa.europa.conf": {"nombre": "Conference", "partidos": [
    _p("2026-10-22", "Inter D'Escaldes", "Getafe", 1, 0),
]}}}


class IdentidadTests(unittest.TestCase):
    def test_nombres_de_quiniela_a_la_fuente(self):
        self.assertEqual(fe.equipo_en_europa("Inter de Milán", EUROPA), ("uefa.champions", "Internazionale"))
        self.assertEqual(fe.equipo_en_europa("Inter Club D Escaldes", EUROPA), ("uefa.europa.conf", "Inter D'Escaldes"))
        self.assertEqual(fe.equipo_en_europa("Oporto", EUROPA)[1], "FC Porto")
        self.assertEqual(fe.equipo_en_europa("Getafe CF", EUROPA)[1], "Getafe")
        self.assertEqual(fe.equipo_en_europa("Sporting Lisboa", EUROPA)[1], "Sporting CP")
        self.assertEqual(fe.equipo_en_europa("Real Sociedad de Futbol", EUROPA)[1], "Real Sociedad")
        self.assertEqual(fe.equipo_en_europa("Sevilla FC", EUROPA), (None, None))

    def test_cruces_falsos_de_la_auditoria(self):
        for nombre in ("RCD Espanyol de Barcelona", "Sporting", "Real Sporting de Gijon", "Real Sociedad B",
                       "Arsenal W", "Lyon W", "Manchester City W", "Paris Saint Germain W", "Roma W",
                       "Barcelona (F)", "Roma (F)"):
            self.assertEqual(fe.equipo_en_europa(nombre, EUROPA), (None, None), nombre)


class FichaTests(unittest.TestCase):
    def test_tabla_solo_con_lo_jugado_antes(self):
        t = fe.tabla_antes_de(EUROPA["competiciones"]["uefa.champions"]["partidos"], date(2026, 10, 21))
        self.assertEqual(t["Internazionale"][1:], (3, 1))  # el partido del mismo dia del corte no cuenta
        self.assertEqual(t["AS Roma"][1:], (1, 2))

    def test_ficha_con_puesto_puntos_y_senal(self):
        texto, senales = fe.ficha("Roma", "Inter de Milán", date(2026, 12, 8), "1", EUROPA)
        self.assertIn("Roma, Champions:", texto)
        self.assertIn("con 1 punto (0V 1E 2D; en casa 0V 1E 1D)", texto)
        self.assertIn("Inter de Milán, Champions:", texto)
        self.assertIn("fuera 1V 1E 0D", texto)
        self.assertEqual(senales, ["El fijo ha ganado 0 de sus 3 partidos europeos",
                                   "El visitante no ha perdido fuera en Europa (1V 1E 0D)"])
        self.assertEqual(fe.ficha("Roma", "Inter de Milán", date(2026, 12, 8), "2", EUROPA)[1], [])

    def test_nombre_del_calendario_como_alternativa(self):
        # J28 P12: la prediccion decia 'Olympique' y el calendario 'Marseille'.
        self.assertEqual(fe.ficha("Olympique", "Real Sociedad de Futbol", date(2026, 12, 8), "", EUROPA), (None, []))
        texto, _ = fe.ficha_con_alternativa([("Olympique", "Real Sociedad de Futbol"), ("Lyon", "Real Sociedad de Futbol")],
                                            date(2026, 12, 8), "", EUROPA)
        self.assertIn("Lyon, Europa League:", texto)
        self.assertEqual(fe.ficha_con_alternativa([("Olympique", "X"), (None, None)], date(2026, 12, 8), "", EUROPA), (None, []))

    def test_sin_ficha_si_no_comparten_competicion(self):
        # Liga dentro de una jornada mixta: Barcelona (Champions) contra Real Sociedad (Europa League).
        self.assertEqual(fe.ficha("FC Barcelona", "Real Sociedad de Futbol", date(2026, 12, 8), "1", EUROPA), (None, []))
        self.assertEqual(fe.ficha("FC Barcelona", "RCD Espanyol de Barcelona", date(2026, 12, 8), "1", EUROPA), (None, []))
        self.assertEqual(fe.ficha("Arsenal W", "Lyon W", date(2026, 12, 8), "1", EUROPA), (None, []))
        self.assertEqual(fe.ficha("Roma", "Inter de Milán", date(2026, 12, 8), "1", {}), (None, []))


if __name__ == "__main__":
    unittest.main()
