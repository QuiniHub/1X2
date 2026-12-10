"""Hora de cierre de ventas leida de Losilla (10/12/2026)."""
import sys
import tempfile
import unittest
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import cierre_ventas as cv

ESTADO = {"datosGeneralesQuiniela": {"jornada": 29, "temporada": 2027, "cierreParticulares": 1797076800, "cierreDnp": 1797075000}}
INICIO = datetime(2026, 12, 12, 13, 0, tzinfo=timezone.utc)  # 14:00 de Madrid


class CierreVentasTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.ruta = Path(self.tmp.name) / "cierres.json"

    def tearDown(self):
        self.tmp.cleanup()

    def test_registra_una_vez_y_lee(self):
        self.assertEqual(cv.registrar_desde_estado(ESTADO, ruta=self.ruta), "nuevo")
        self.assertEqual(cv.registrar_desde_estado(ESTADO, ruta=self.ruta), "sin_cambios")
        self.assertEqual(cv.cierre_de(29, INICIO, self.ruta), datetime(2026, 12, 12, 12, 0, tzinfo=timezone.utc))
        self.assertEqual(cv.corte(29, INICIO, self.ruta), datetime(2026, 12, 12, 12, 0, tzinfo=timezone.utc))

    def test_sin_dato_el_corte_es_el_primer_partido(self):
        self.assertIsNone(cv.cierre_de(29, INICIO, self.ruta))
        self.assertEqual(cv.corte(29, INICIO, self.ruta), INICIO)
        self.assertEqual(cv.registrar_desde_estado({"datosGeneralesQuiniela": {"jornada": 29}}, ruta=self.ruta), "sin_datos")
        self.assertEqual(cv.registrar_desde_estado(None, ruta=self.ruta), "sin_datos")

    def test_no_vale_el_cierre_de_otra_jornada_del_mismo_numero(self):
        cv.registrar_desde_estado(ESTADO, ruta=self.ruta)
        otra_temporada = datetime(2027, 12, 11, 13, 0, tzinfo=timezone.utc)
        self.assertIsNone(cv.cierre_de(29, otra_temporada, self.ruta))
        movido = datetime(2026, 12, 15, 13, 0, tzinfo=timezone.utc)      # a mas de dia y medio
        self.assertIsNone(cv.cierre_de(29, movido, self.ruta))
        antes_del_cierre = datetime(2026, 12, 12, 11, 0, tzinfo=timezone.utc)  # un cierre posterior al partido no vale
        self.assertIsNone(cv.cierre_de(29, antes_del_cierre, self.ruta))


if __name__ == "__main__":
    unittest.main()
