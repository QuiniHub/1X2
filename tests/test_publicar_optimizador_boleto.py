"""Tests del publicador del optimizador de boleto (26/11/2026)."""
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import publicar_optimizador_boleto as pub


class ResumenBacktestTests(unittest.TestCase):
    def test_resumen_lee_las_claves_reales(self):
        r = pub.resumen_backtest()
        # el JSON del backtest existe en el repo: las claves mapeadas deben venir con valor
        self.assertEqual(r["variante_publicada"], "P13plus")
        self.assertIsNotNone(r["nuestro_premio_eur"])
        self.assertIsNotNone(r["variante_trece_o_mas"])
        # el veredicto bruto va aparte; el campo que pinta la web lleva ademas el
        # aviso de que P13plus se eligio a posteriori (auditoria 26/11/2026)
        self.assertIn(r["veredicto_variante_publicada_bruto"], ("supera", "no supera"))
        self.assertTrue(r["veredicto_variante_publicada"].startswith(r["veredicto_variante_publicada_bruto"]))
        self.assertIn("a posteriori", r["veredicto_variante_publicada"])


class BloqueTests(unittest.TestCase):
    def test_bloque_con_prediccion_real_o_no_disponible(self):
        bloque = pub.construir_bloque()
        self.assertIn(bloque["estado"], ("ok", "no_disponible"))
        self.assertEqual(bloque["modo"], "sombra")
        if bloque["estado"] == "ok":
            self.assertEqual(len(bloque["signos"]), 14)
            self.assertEqual(bloque["columnas"], pub.PRESUPUESTO_PRINCIPAL)
            cols = 1
            for s in bloque["signos"]:
                cols *= len(s)
            self.assertLessEqual(cols, pub.PRESUPUESTO_PRINCIPAL)
            self.assertEqual(set(bloque["alternativas_por_presupuesto"]), {str(p) for p in pub.PRESUPUESTOS_ALTERNATIVOS})
            self.assertTrue(0 <= bloque["P13plus"] <= 1)


if __name__ == "__main__":
    unittest.main()


class ReferenciaAlCorteTests(unittest.TestCase):
    """Auditoria de Codex 10/12/2026: las cuotas de referencia se cortaban a la hora de
    ejecucion y bastaba con que coincidiera uno de los dos equipos."""

    def test_el_corte_nunca_pasa_del_primer_partido(self):
        import json
        import tempfile
        from datetime import datetime, timezone
        from pathlib import Path
        import publicar_optimizador_boleto as pob
        with tempfile.TemporaryDirectory() as d:
            Path(d, "jornada_29.json").write_text(json.dumps({"partidos": [
                {"fecha": "2026-12-12", "hora": "14:00"}, {"fecha": "2026-12-13", "hora": "21:00"}]}), encoding="utf-8")
            inicio = datetime(2026, 12, 12, 13, 0, tzinfo=timezone.utc)  # 14:00 de Madrid
            tarde = datetime(2026, 12, 12, 13, 20, tzinfo=timezone.utc)
            pronto = datetime(2026, 12, 11, 9, 0, tzinfo=timezone.utc)
            sin_cierres = Path(d, "no_existe.json")
            from datetime import timedelta
            self.assertEqual(pob.corte_de_referencia(29, tarde, d, sin_cierres), inicio - timedelta(seconds=1))
            self.assertEqual(pob.corte_de_referencia(29, pronto, d, sin_cierres), pronto)
            self.assertEqual(pob.corte_de_referencia(30, tarde, d), tarde)  # sin calendario no se inventa
            # con el cierre de ventas conocido (12:00 UTC), el corte es ese y no el partido
            import cierre_ventas as cv
            cierres = Path(d, "cierres.json")
            cv.registrar_desde_estado({"datosGeneralesQuiniela": {"jornada": 29, "temporada": 2027,
                                                                  "cierreParticulares": 1797076800}}, ruta=cierres)
            self.assertEqual(pob.corte_de_referencia(29, tarde, d, cierres), datetime(2026, 12, 12, 11, 59, 59, tzinfo=timezone.utc))

    def _escenario(self, d, capturas):
        """Calendario J29 (P1 con otro nombre para el local) y capturas en un directorio temporal."""
        import json
        from pathlib import Path
        import capturas_mercado as cm
        equipos = [("Olympique", "RC Celta de Vigo")] + [(f"Local{i}", f"Visitante{i}") for i in range(2, 15)]
        partidos = [{"num": i + 1, "local": l, "visitante": v, "mercado_losilla": {"1": 50, "X": 30, "2": 20}}
                    for i, (l, v) in enumerate(equipos)]
        jornadas = Path(d, "jornadas"); jornadas.mkdir()
        cal = [{"num": 1, "local": "Marseille", "visitante": "RC Celta de Vigo", "fecha": "2026-12-12", "hora": "14:00"}]
        cal += [{"num": p["num"], "local": p["local"], "visitante": p["visitante"], "fecha": "2026-12-12", "hora": "16:00"}
                for p in partidos[1:]]
        (jornadas / "jornada_29.json").write_text(json.dumps({"partidos": cal}), encoding="utf-8")
        destino = cm.ruta("2026_2027", 29, Path(d, "capturas"))
        destino.parent.mkdir(parents=True)
        destino.write_text(json.dumps({"capturas": capturas(partidos)}), encoding="utf-8")
        return {"jornada": 29, "partidos": partidos, "probs": []}, Path(d, "capturas"), jornadas

    @staticmethod
    def _captura(hora, filas):
        return {"capturado_en": hora, "partidos": filas}

    def _fila(self, p, terna=(60, 25, 15), local=None, visitante=None):
        return {"num": p["num"], "local": local or p["local"], "visitante": visitante or p["visitante"],
                "real": dict(zip(("1", "X", "2"), terna))}

    def test_tienen_que_coincidir_los_dos_equipos_en_las_14(self):
        import tempfile
        from datetime import datetime, timezone
        import publicar_optimizador_boleto as pob
        ahora = datetime(2026, 12, 12, 10, 0, tzinfo=timezone.utc)
        # 1) nombre distinto en la prediccion pero el del calendario casa: se aceptan las cuotas
        with tempfile.TemporaryDirectory() as d:
            datos, cap, jor = self._escenario(d, lambda ps: [self._captura("2026-12-12T09:00:00+00:00", [
                self._fila(ps[0], local="OL. MARSELLA", visitante="CELTA")] + [self._fila(p) for p in ps[1:]])])
            probs, fuente = pob.probabilidades_de_referencia(datos, ahora, cap, jor)
            self.assertIn("cuotas", fuente)
            self.assertAlmostEqual(probs[0]["1"], 0.6)
        # 2) un solo rival distinto: ya no se acepta, y la fuente dice la casilla
        with tempfile.TemporaryDirectory() as d:
            datos, cap, jor = self._escenario(d, lambda ps: [self._captura("2026-12-12T09:00:00+00:00", [
                self._fila(ps[0], local="OL. MARSELLA", visitante="CELTA")] + [self._fila(ps[1], visitante="Otro")]
                + [self._fila(p) for p in ps[2:]])])
            probs, fuente = pob.probabilidades_de_referencia(datos, ahora, cap, jor)
            self.assertIn("consenso", fuente)
            self.assertIn("P2", fuente)
            self.assertAlmostEqual(probs[0]["1"], 0.5)

    def test_una_lectura_parcial_con_otro_rival_no_pisa_la_buena(self):
        import tempfile
        from datetime import datetime, timezone
        import publicar_optimizador_boleto as pob
        ahora = datetime(2026, 12, 12, 10, 0, tzinfo=timezone.utc)
        with tempfile.TemporaryDirectory() as d:
            datos, cap, jor = self._escenario(d, lambda ps: [
                self._captura("2026-12-12T08:00:00+00:00", [self._fila(ps[0], (36, 28, 36), "OL. MARSELLA", "CELTA")]
                              + [self._fila(p) for p in ps[1:]]),
                self._captura("2026-12-12T09:00:00+00:00", [self._fila(ps[0], (10, 20, 70), "OL. MARSELLA", "Otro")])])
            probs, fuente = pob.probabilidades_de_referencia(datos, ahora, cap, jor)
            self.assertIn("cuotas", fuente)
            self.assertAlmostEqual(probs[0]["1"], 0.36)

    def test_no_cuenta_la_captura_del_instante_del_corte_ni_las_posteriores(self):
        import tempfile
        from datetime import datetime, timezone
        import publicar_optimizador_boleto as pob
        tarde = datetime(2026, 12, 12, 15, 0, tzinfo=timezone.utc)   # primer partido: 13:00 UTC
        with tempfile.TemporaryDirectory() as d:
            datos, cap, jor = self._escenario(d, lambda ps: [
                self._captura("2026-12-12T09:00:00+00:00", [self._fila(ps[0], (36, 28, 36), "OL. MARSELLA", "CELTA")]
                              + [self._fila(p) for p in ps[1:]]),
                self._captura("2026-12-12T13:00:00+00:00", [self._fila(ps[0], (10, 20, 70), "OL. MARSELLA", "CELTA")]),
                self._captura("2026-12-12T13:15:00+00:00", [self._fila(ps[0], (5, 5, 90), "OL. MARSELLA", "CELTA")])])
            probs, fuente = pob.probabilidades_de_referencia(datos, tarde, cap, jor)
            self.assertIn("cuotas", fuente)
            self.assertAlmostEqual(probs[0]["1"], 0.36)

    def test_alias_europeos_en_la_comparacion(self):
        import publicar_optimizador_boleto as pob
        self.assertTrue(pob._mismo_equipo("PSG", "Paris Saint-Germain"))
        self.assertTrue(pob._mismo_equipo("NAPOLI", "Nápoles"))
        self.assertFalse(pob._mismo_equipo("ARSENAL", "Lyon"))
