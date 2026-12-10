"""Resultados y clasificacion europeos (10/12/2026)."""
import sys
import tempfile
import unittest
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import actualizar_europa as ae


def _evento(local, visitante, gl, gv, estado="STATUS_FULL_TIME"):
    return {"date": "2026-12-09T20:00Z", "season": {"slug": "league-phase"}, "competitions": [{
        "status": {"type": {"name": estado}},
        "competitors": [{"homeAway": "home", "score": str(gl), "team": {"displayName": local}},
                        {"homeAway": "away", "score": str(gv), "team": {"displayName": visitante}}]}]}


class ActualizarEuropaTests(unittest.TestCase):
    def test_solo_partidos_terminados(self):
        datos = {"events": [_evento("Liverpool", "FC Porto", 1, 2), _evento("Lens", "Bodo/Glimt", 1, 0, "STATUS_IN_PROGRESS")]}
        self.assertEqual(ae.partidos_de_marcador(datos), [
            {"fecha": "2026-12-09", "local": "Liverpool", "visitante": "FC Porto", "gl": 1, "gv": 2, "fase": "league-phase"}])

    def test_dias_pendientes(self):
        hoy = date(2026, 12, 10)  # jueves
        dias = ae.dias_pendientes(["2026-12-01", "2026-12-02", "2026-12-03"], hoy, date(2026, 12, 1))
        self.assertEqual([d.isoformat() for d in dias], ["2026-12-08", "2026-12-09", "2026-12-10"])
        self.assertIn(date(2026, 12, 2), ae.dias_pendientes([], hoy, date(2026, 12, 1)))
        self.assertNotIn(date(2026, 12, 5), ae.dias_pendientes([], hoy, date(2026, 12, 1)))

    def test_actualizar_acumula_y_no_duplica(self):
        def pedir(url, parametros):
            if "standings" in url:
                return {"children": [{"standings": {"entries": [{"team": {"displayName": "Liverpool"}, "stats": [
                    {"name": "rank", "value": 1.0}, {"name": "points", "value": 3.0}, {"name": "gamesPlayed", "value": 1.0}]}]}}]}
            if parametros["dates"] == "20260909" and "uefa.champions/" in url:
                return {"events": [_evento("Liverpool", "FC Porto", 1, 2)]}
            return {"events": []}
        with tempfile.TemporaryDirectory() as d:
            for _ in range(2):
                resumen = ae.actualizar(hoy=date(2026, 9, 10), directorio=d, pedir=pedir, pausa=0)
            self.assertEqual(resumen["Champions"], (1, 1, 0))
            datos = ae.cargar("2026_2027", d)
            self.assertEqual(datos["competiciones"]["uefa.champions"]["clasificacion"][0]["pts"], 3)
            self.assertEqual(len(datos["competiciones"]["uefa.champions"]["partidos"]), 1)


if __name__ == "__main__":
    unittest.main()
