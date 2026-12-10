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
            self.assertEqual(pob.corte_de_referencia(29, tarde, d, sin_cierres), inicio)
            self.assertEqual(pob.corte_de_referencia(29, pronto, d, sin_cierres), pronto)
            self.assertEqual(pob.corte_de_referencia(30, tarde, d), tarde)  # sin calendario no se inventa
            # con el cierre de ventas conocido (12:00 UTC), el corte es ese y no el partido
            import cierre_ventas as cv
            cierres = Path(d, "cierres.json")
            cv.registrar_desde_estado({"datosGeneralesQuiniela": {"jornada": 29, "temporada": 2027,
                                                                  "cierreParticulares": 1797076800}}, ruta=cierres)
            self.assertEqual(pob.corte_de_referencia(29, tarde, d, cierres), datetime(2026, 12, 12, 12, 0, tzinfo=timezone.utc))

    def test_tienen_que_coincidir_los_dos_equipos(self):
        from unittest import mock
        import publicar_optimizador_boleto as pob
        equipos = [("Levante UD", "Deportivo Alaves")] + [(f"Local{i}", f"Visitante{i}") for i in range(2, 15)]
        partidos = [{"num": i + 1, "local": l, "visitante": v, "mercado_losilla": {"1": 50, "X": 30, "2": 20}}
                    for i, (l, v) in enumerate(equipos)]
        datos = {"jornada": 29, "partidos": partidos, "probs": []}
        def ternas(otros_visitantes=0, otro_partido=False):
            # 'otros_visitantes': en cuantas casillas el visitante de la captura es otro equipo.
            return {p["num"]: {"terna": {"1": 60, "X": 25, "2": 15},
                               "local": "Otro" if otro_partido and p["num"] == 1 else p["local"],
                               "visitante": "Otro" if p["num"] <= otros_visitantes else p["visitante"]} for p in partidos}
        def fuente_con(**kw):
            with mock.patch("capturas_mercado.ternas_al_corte", return_value=ternas(**kw)):
                return pob.probabilidades_de_referencia(datos)
        probs, fuente = fuente_con()
        self.assertIn("cuotas", fuente)
        self.assertAlmostEqual(probs[0]["1"], 0.6)
        self.assertIn("cuotas", fuente_con(otros_visitantes=4)[1])    # nombres escritos distinto: se tolera
        probs, fuente = fuente_con(otros_visitantes=5)                # demasiadas casillas sin los dos equipos
        self.assertIn("consenso", fuente)
        self.assertAlmostEqual(probs[0]["1"], 0.5)
        self.assertIn("consenso", fuente_con(otros_visitantes=1, otro_partido=True)[1])  # una casilla sin ninguno

    def test_alias_europeos_en_la_comparacion(self):
        import publicar_optimizador_boleto as pob
        self.assertTrue(pob._mismo_equipo("PSG", "Paris Saint-Germain"))
        self.assertTrue(pob._mismo_equipo("NAPOLI", "Nápoles"))
        self.assertFalse(pob._mismo_equipo("ARSENAL", "Lyon"))
