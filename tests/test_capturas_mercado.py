"""Capturas fechadas del mercado (auditoria 09/12/2026)."""
import sys
import tempfile
import unittest
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import capturas_mercado as cm


def _bloque(real1=76, jornada=28):
    return {"jornada": jornada, "partidos": [
        {"numero": 1, "local": "A", "visitante": "B", "probabilidad_1": 84.0,
         "fuentes_detalle": {"tecnicos": {"1": 76, "X": 16, "2": 8}, "quinielista": {"1": 96, "X": 3, "2": 1},
                             "lae": {"1": 88, "X": 7, "2": 5}, "real": {"1": real1, "X": 16, "2": 100 - 16 - real1}}},
        {"numero": 15, "local": "C", "visitante": "D", "fuentes_detalle": {"real": {"1": 1, "X": 1, "2": 1}}},
        {"numero": 2, "local": "E", "visitante": "F"},
    ]}


class CapturasTests(unittest.TestCase):
    def test_temporada(self):
        self.assertEqual(cm.temporada_de(datetime(2026, 12, 9, tzinfo=timezone.utc)), "2026_2027")
        self.assertEqual(cm.temporada_de(datetime(2027, 7, 31, tzinfo=timezone.utc)), "2026_2027")
        self.assertEqual(cm.temporada_de(datetime(2027, 8, 1, tzinfo=timezone.utc)), "2027_2028")

    def test_guarda_sin_mezclar_y_solo_si_cambia(self):
        with tempfile.TemporaryDirectory() as d:
            t1 = datetime(2026, 12, 8, 10, 0, tzinfo=timezone.utc)
            t2 = datetime(2026, 12, 8, 15, 0, tzinfo=timezone.utc)
            t3 = datetime(2026, 12, 8, 19, 0, tzinfo=timezone.utc)
            self.assertEqual(cm.registrar_captura(_bloque(), t1, d), "nueva")
            self.assertEqual(cm.registrar_captura(_bloque(), t2, d), "sin_cambios")
            self.assertEqual(cm.registrar_captura(_bloque(real1=70), t3, d), "nueva")
            c = cm.captura_al_corte("2026_2027", 28, datetime(2026, 12, 8, 17, 45, tzinfo=timezone.utc), d)
            self.assertEqual(c["capturado_en"], t1.isoformat())
            p = c["partidos"]
            self.assertEqual(len(p), 1)  # el pleno y el partido sin desglose no entran
            self.assertEqual(p[0]["real"]["1"], 76.0)
            self.assertEqual(p[0]["lae"]["1"], 88.0)
            self.assertNotIn("probabilidad_1", p[0])
            self.assertEqual(cm.captura_al_corte("2026_2027", 28, "2026-12-08T20:00:00+00:00", d)["partidos"][0]["real"]["1"], 70.0)
            self.assertIsNone(cm.captura_al_corte("2026_2027", 28, "2026-12-08T09:00:00+00:00", d))
            self.assertIsNone(cm.captura_al_corte("2026_2027", 29, t3, d))

    def test_lectura_parcial_no_tapa_la_ultima_cuota(self):
        with tempfile.TemporaryDirectory() as d:
            t1 = datetime(2026, 12, 8, 10, 0, tzinfo=timezone.utc)
            t2 = datetime(2026, 12, 8, 12, 0, tzinfo=timezone.utc)
            cm.registrar_captura(_bloque(), t1, d)
            solo_lae = {"jornada": 28, "partidos": [{"numero": 1, "local": "A", "visitante": "B",
                        "fuentes_detalle": {"lae": {"1": 80, "X": 12, "2": 8}}}]}
            self.assertEqual(cm.registrar_captura(solo_lae, t2, d), "nueva")
            real = cm.ternas_al_corte("2026_2027", 28, datetime(2026, 12, 8, 13, 0), "real", d)
            self.assertEqual(real[1]["terna"]["1"], 76.0)
            self.assertEqual(real[1]["capturado_en"], t1.isoformat())
            self.assertEqual(cm.ternas_al_corte("2026_2027", 28, t2, "lae", d)[1]["terna"]["1"], 80.0)

    def test_ternas_absurdas_y_fraccion_de_segundo(self):
        self.assertIsNone(cm._terna({"1": 101, "X": -5, "2": 4}))
        self.assertIsNone(cm._terna({"1": float("inf"), "X": 0, "2": 0}))
        with tempfile.TemporaryDirectory() as d:
            t = datetime(2026, 12, 8, 10, 0, 0, 900000, tzinfo=timezone.utc)
            cm.registrar_captura(_bloque(), t, d)
            self.assertIsNone(cm.captura_al_corte("2026_2027", 28, t.replace(microsecond=500000), d))

    def test_sin_datos(self):
        with tempfile.TemporaryDirectory() as d:
            self.assertEqual(cm.registrar_captura({}, None, d), "sin_datos")
            self.assertEqual(cm.registrar_captura({"jornada": 3, "partidos": [{"numero": 1}]}, None, d), "sin_datos")
            self.assertEqual(list(Path(d).iterdir()), [])


if __name__ == "__main__":
    unittest.main()
