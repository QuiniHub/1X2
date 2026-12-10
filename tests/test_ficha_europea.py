"""Ficha europea por equipo (10/12/2026)."""
import sys
import unittest
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import ficha_europea as fe

P = [
    {"fecha": date(2026, 9, 9), "local": "Liverpool", "visitante": "Club Atletico de Madrid", "gl": 2, "gv": 1},
    {"fecha": date(2026, 10, 21), "local": "Stuttgart", "visitante": "Atlético de Madrid", "gl": 1, "gv": 1},
    {"fecha": date(2026, 10, 14), "local": "Club Atletico de Madrid", "visitante": "Lille", "gl": 2, "gv": 0},
    {"fecha": date(2026, 11, 5), "local": "Psv", "visitante": "Inter Milan", "gl": 0, "gv": 0},
    {"fecha": date(2026, 11, 25), "local": "PSV", "visitante": "Man. United", "gl": 1, "gv": 0},
    {"fecha": date(2026, 12, 9), "local": "Psv", "visitante": "Club Atletico de Madrid", "gl": 1, "gv": 1},
]


class FichaEuropeaTests(unittest.TestCase):
    def test_claves(self):
        self.assertEqual(fe.clave("Man. United"), fe.clave("Manchester United"))
        self.assertEqual(fe.clave("Inter Milan"), fe.clave("Inter de Milán"))
        self.assertNotEqual(fe.clave("Inter de Milán"), fe.clave("Inter Club D Escaldes"))
        self.assertNotEqual(fe.clave("Manchester United"), fe.clave("Manchester City"))

    def test_balance_solo_antes_de_la_fecha(self):
        b = fe.balance("Club Atletico de Madrid", date(2026, 12, 9), P)
        self.assertEqual(b["total"], [1, 1, 1])
        self.assertEqual(b["fuera"], [0, 1, 1])
        self.assertEqual(b["casa"], [1, 0, 0])

    def test_fijo_visitante_que_no_gana_fuera(self):
        texto, senales = fe.ficha("Psv", "Club Atletico de Madrid", date(2026, 12, 9), "2", P)
        self.assertIn("fuera 0V 1E 1D", texto)
        self.assertTrue(any("no ha ganado fuera" in s for s in senales))
        self.assertTrue(any("no ha perdido en casa" in s for s in senales))
        self.assertEqual(fe.ficha("Psv", "Club Atletico de Madrid", date(2026, 12, 9), "1", P)[1], [])
        self.assertEqual(fe.ficha("Lens", "Bodo Glimt", date(2026, 12, 9), "1", P), (None, []))


if __name__ == "__main__":
    unittest.main()


EUROPA = {"competiciones": {"uefa.champions": {"nombre": "Champions", "partidos": [
    {"fecha": "2026-09-16", "local": "Internazionale", "visitante": "AS Roma", "gl": 2, "gv": 0, "fase": "league-phase"},
    {"fecha": "2026-10-20", "local": "AS Roma", "visitante": "FC Porto", "gl": 1, "gv": 1, "fase": "league-phase"},
    {"fecha": "2026-10-21", "local": "FC Porto", "visitante": "Internazionale", "gl": 0, "gv": 1, "fase": "league-phase"},
    {"fecha": "2026-12-08", "local": "AS Roma", "visitante": "Internazionale", "gl": 0, "gv": 0, "fase": "league-phase"},
]}, "uefa.europa.conf": {"nombre": "Conference", "partidos": [
    {"fecha": "2026-10-22", "local": "Inter D'Escaldes", "visitante": "Getafe", "gl": 1, "gv": 0, "fase": "league-phase"},
]}}}


class FuenteCompletaTests(unittest.TestCase):
    def test_nombres_de_quiniela_a_la_fuente(self):
        self.assertEqual(fe.equipo_en_europa("Inter de Milán", EUROPA), ("uefa.champions", "Internazionale"))
        self.assertEqual(fe.equipo_en_europa("Inter Club D Escaldes", EUROPA), ("uefa.europa.conf", "Inter D'Escaldes"))
        self.assertEqual(fe.equipo_en_europa("Oporto", EUROPA)[1], "FC Porto")
        self.assertEqual(fe.equipo_en_europa("Getafe CF", EUROPA)[1], "Getafe")
        self.assertEqual(fe.equipo_en_europa("Sevilla FC", EUROPA), (None, None))
        self.assertEqual(fe.equipo_en_europa("Roma (F)", EUROPA), (None, None))

    def test_tabla_solo_con_lo_jugado_antes(self):
        t = fe.tabla_antes_de(EUROPA["competiciones"]["uefa.champions"]["partidos"], date(2026, 12, 8))
        self.assertEqual(t["Internazionale"], (1, 6, 2))
        self.assertEqual(t["AS Roma"], (3, 1, 2))

    def test_ficha_con_puesto_y_puntos(self):
        texto, senales = fe.ficha("Roma", "Inter de Milán", date(2026, 12, 8), "1", [], EUROPA)
        self.assertIn("Roma, Champions: 3.º de 3 con 1 punto (0V 1E 1D; en casa 0V 1E 0D)", texto)
        self.assertIn("Inter de Milán, Champions: 1.º de 3 con 6 puntos", texto)
        self.assertNotIn("solo cuentan", texto)
        self.assertEqual(senales, [])  # con un solo partido fuera no hay senal
