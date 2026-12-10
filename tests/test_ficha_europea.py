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
