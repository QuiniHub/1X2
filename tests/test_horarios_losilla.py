"""Horas de los partidos tomadas de Losilla (auditoria de Codex del 11/12/2026:
Mallorca-Burgos de la J29 estaba a las 16:30 y se juega a las 18:30)."""
import json
import tempfile
import unittest
from datetime import datetime, timezone
from pathlib import Path

import horarios_losilla as hl


def _estado(jornada=29, hora_p10=1797183000):
    return {"datosGeneralesQuiniela": {"jornada": jornada, "temporada": 2027},
            f"jornada_{jornada}_2027": {"partidos": [
                {"num": 1, "local": "LEVANTE", "visitante": "ALAVES", "fecha": 1797080400},      # sab 12/12 14:00 peninsular
                {"num": 10, "local": "MALLORCA", "visitante": "BURGOS", "fecha": hora_p10},      # dom 13/12 18:30 peninsular
                {"num": 15, "local": "R.MADRID", "visitante": "OSASUNA", "fecha": 1797192000}]}}  # dom 13/12 21:00


def _jornada(d, p10=("RCD Mallorca", "Burgos CF"), resultado="Pendiente", fecha="2026-12-13"):
    datos = {"partidos": [
        {"num": 1, "local": "Levante UD", "visitante": "Deportivo Alaves", "fecha": "2026-12-12", "hora": "14:00", "resultado": "Pendiente"},
        {"num": 10, "local": p10[0], "visitante": p10[1], "fecha": fecha, "hora": "16:30", "resultado": resultado}],
        "pleno15": {"num": 15, "local": "Real Madrid CF", "visitante": "CA Osasuna", "fecha": "2026-12-13", "hora": "21:00", "resultado": "Pendiente"}}
    Path(d, "jornada_29.json").write_text(json.dumps(datos), encoding="utf-8")


def _p10(d):
    return json.loads(Path(d, "jornada_29.json").read_text(encoding="utf-8"))["partidos"][1]


class HorariosLosillaTests(unittest.TestCase):
    AHORA = datetime(2026, 12, 11, 9, 0, tzinfo=timezone.utc)

    def test_corrige_la_hora_y_solo_esa(self):
        with tempfile.TemporaryDirectory() as d:
            _jornada(d)
            cambios = hl.corregir_jornada(_estado(), d, Path(d, "horarios.json"), self.AHORA)
            self.assertEqual([(c["num"], c["antes"], c["ahora"]) for c in cambios], [(10, "2026-12-13 16:30", "2026-12-13 18:30")])
            self.assertEqual((_p10(d)["hora"], _p10(d)["hora_fuente"]), ("18:30", "losilla"))
            self.assertEqual(hl.corregir_jornada(_estado(), d, Path(d, "horarios.json"), self.AHORA), [])  # idempotente

    def test_sigue_corrigiendo_cuando_losilla_ya_anuncia_la_jornada_siguiente(self):
        with tempfile.TemporaryDirectory() as d:
            ruta = Path(d, "horarios.json")
            _jornada(d)
            hl.corregir_jornada(_estado(), d, ruta, self.AHORA)
            _jornada(d)                                        # el calendario vuelve a pisar la hora
            siguiente = {"datosGeneralesQuiniela": {"jornada": 30, "temporada": 2027}, "jornada_30_2027": {"partidos": []}}
            domingo = datetime(2026, 12, 13, 9, 0, tzinfo=timezone.utc)
            self.assertEqual(len(hl.corregir_jornada(siguiente, d, ruta, domingo)), 1)
            self.assertEqual(_p10(d)["hora"], "18:30")
            _jornada(d)
            self.assertEqual(hl.corregir_jornada(None, d, ruta, datetime(2026, 12, 20, tzinfo=timezone.utc)), [])  # ya caducado

    def test_no_toca_otro_partido_ni_otra_temporada_ni_uno_jugado(self):
        with tempfile.TemporaryDirectory() as d:
            ruta = Path(d, "horarios.json")
            _jornada(d, p10=("RCD Mallorca", "Cadiz CF"))      # otro rival en esa casilla
            self.assertEqual(hl.corregir_jornada(_estado(), d, ruta, self.AHORA), [])
            _jornada(d, fecha="2025-12-14")                     # la J29 de la temporada anterior
            self.assertEqual(hl.corregir_jornada(_estado(), d, ruta, self.AHORA), [])
            _jornada(d, resultado="1-0")                        # ya jugado
            self.assertEqual(hl.corregir_jornada(_estado(), d, ruta, self.AHORA), [])
            self.assertEqual(_p10(d)["hora"], "16:30")

    def test_estado_vacio_no_rompe(self):
        with tempfile.TemporaryDirectory() as d:
            self.assertEqual(hl.corregir_jornada({}, d, Path(d, "h.json"), self.AHORA), [])
            self.assertEqual(hl.horarios_del_estado({"datosGeneralesQuiniela": {"jornada": "x"}}), (None, None, {}))


if __name__ == "__main__":
    unittest.main()
