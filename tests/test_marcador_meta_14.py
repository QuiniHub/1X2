"""Marcador de la meta: 14 con 18 EUR al directo (Marc, 09/12/2026)."""
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import marcador_meta_14 as mm


class MarcadorMeta14Tests(unittest.TestCase):
    def test_balance_de_cambios(self):
        referencia = ["1X"] + ["1"] * 13
        sellado = ["1"] + ["1"] * 5 + ["1X"] + ["1"] * 7
        oficiales = ["X"] + ["1"] * 5 + ["X"] + ["1"] * 6 + ["2"]
        nombres = [f"P{k}" for k in range(1, 15)]
        r = mm.comparar(referencia, sellado, oficiales, nombres)
        self.assertEqual(r["aciertos_referencia"], 12)   # falla P7 (X) y P14 (2)
        self.assertEqual(r["aciertos_sellado"], 12)      # falla P1 (X) y P14 (2)
        self.assertEqual([c["num"] for c in r["cambios_que_ganaron"]], [7])
        self.assertEqual([c["num"] for c in r["cambios_que_perdieron"]], [1])
        self.assertEqual(r["fijos_referencia_caidos"], [7, 14])
        self.assertEqual(r["cambios"], 2)

    def test_referencia_prospectiva_si_la_foto_la_trae(self):
        snap = {"prediccion": {"optimizador_boleto": {"meta_14": {"signos": ["1"] * 14, "fuente_probabilidad": "cuotas"}}}}
        self.assertEqual(mm.referencia_de_foto(snap), (["1"] * 14, "prospectiva", "cuotas"))
        self.assertEqual(mm.referencia_de_foto({"prediccion": {"partidos": []}}), (None, None, None))


if __name__ == "__main__":
    unittest.main()


class FijosAvisadosTests(unittest.TestCase):
    def test_salva_y_cuesta(self):
        import marcador_meta_14 as mm
        snap = {"prediccion": {"optimizador_boleto": {"meta_14": {"fijos": [
            {"num": 3, "fijo": "1", "senales": ["El fijo ha ganado 1 de sus 5 partidos europeos"], "signo_a_cubrir": "X",
             "cambio": {"donante": 6, "signo_que_sale": "2"}},
            {"num": 5, "fijo": "1", "senales": ["Zona de tormenta: algo"], "signo_a_cubrir": "2",
             "cambio": {"donante": 6, "signo_que_sale": "2"}},
            {"num": 9, "fijo": "1", "senales": []},
        ]}}}}
        oficiales = ["1", "X", "X", "X", "1", "2", "1", "X", "2", "1", "2", "1", "1", "1"]
        filas = mm.fijos_avisados(snap, oficiales)
        self.assertEqual([(f["num"], f["cayo"], f.get("salva"), f.get("cuesta")) for f in filas],
                         [(3, True, True, True), (5, False, False, True), (9, True, None, None)])
        r = mm.resumen_avisados([{"fijos_avisados": filas}, {}])
        self.assertEqual(r["jornadas_con_dato"], 1)
        self.assertEqual(r["avisados"], {"fijos": 2, "cayeron": 1, "con_cambio_posible": 2, "cambio_salva": 1, "cambio_cuesta": 2})
        self.assertEqual(r["avisados_por_europa"]["fijos"], 1)
        self.assertEqual(r["sin_aviso"], {"fijos": 1, "cayeron": 1, "con_cambio_posible": 0, "cambio_salva": 0, "cambio_cuesta": 0})
