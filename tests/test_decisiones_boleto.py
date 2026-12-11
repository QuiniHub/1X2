"""Registro de lo que el boleto real deja fuera, antes del cierre, y su medida (11/12/2026)."""
import sys
import unittest
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import decisiones_boleto as db


def _prediccion():
    # P1 sin dueno, P2 favorito con X viva, el resto favoritos claros.
    base = {"1": 80.0, "X": 12.0, "2": 8.0}
    partidos = [{"num": n, "local": f"L{n}", "visitante": f"V{n}", "mercado_losilla": dict(base)} for n in range(1, 15)]
    partidos[0]["mercado_losilla"] = {"1": 36.0, "X": 30.0, "2": 34.0}
    partidos[1]["mercado_losilla"] = {"1": 50.0, "X": 28.0, "2": 22.0}
    partidos[2]["mercado_losilla"] = {"1": 40.0, "X": 25.0, "2": 35.0}
    return {"jornada": 29, "generado_en": "2026-12-11T19:00:00+00:00", "partidos": partidos,
            "sorpresa_nombrada": {"num": 2, "signo": "2", "senales": [{"texto": "el visitante solo gana fuera"}]},
            "disponibilidad": {"generado_en": "2026-12-11T18:59:20+00:00",
                               "partidos": {"2": {"local": {"fuente_bajas": "futbolfantasy", "bajas_seguras": 4},
                                                  "visitante": {"fuente_bajas": "sin_fuente"}}}}}


def _cuotas(pred):
    return [{k: v / 100 for k, v in p["mercado_losilla"].items()} for p in pred["partidos"]]


SIGNOS = "12 1 12 1 1 1 1 1 1 1 1 1 1 1"
CORTE = datetime(2026, 12, 12, 12, 0, tzinfo=timezone.utc)
AHORA = datetime(2026, 12, 11, 20, 0, tzinfo=timezone.utc)


class RegistroTests(unittest.TestCase):
    def _reg(self, **k):
        pred = _prediccion()
        return db.construir_registro(SIGNOS, pred, {(2, "X"): {"motivo": "empata mucho", "fuente": "calendario"}},
                                     [2, 4, 5, 6, 7, 8, 9, 10], "M-0", k.get("corte", CORTE), k.get("ahora", AHORA), cuotas=_cuotas(pred))

    def test_lista_solo_lo_dejado_fuera_con_peso_y_marca_lo_nombrado(self):
        r = self._reg()
        fuera = [(d["num"], d["dejado_fuera"], d["nombrado"], d["nombrado_por"]) for d in r["dejados_fuera"]]
        self.assertEqual(fuera, [(1, "X", False, ""), (2, "X", True, "claude"), (2, "2", True, "web"), (3, "X", False, "")])
        d = r["dejados_fuera"][1]
        self.assertEqual((d["motivo"], d["fuente_motivo"]), ("empata mucho", "calendario"))
        self.assertEqual(d["bajas_seguras"], {"local": 4, "visitante": None})       # sin fuente = desconocido
        self.assertEqual(r["dejados_fuera"][2]["senales_web"], ["el visitante solo gana fuera"])
        self.assertEqual((r["boleto"]["columnas"], r["boleto"]["coste_eur"], r["boleto"]["pleno15"]), (4, 3.0, "M-0"))
        self.assertTrue(r["antes_del_cierre"])
        self.assertEqual(r["criterio"]["escrito_el"], "2026-12-11")

    def test_el_cambio_dice_que_entra_que_sale_y_cuanto_mueve_el_14(self):
        c = self._reg()["dejados_fuera"][1]["cambio_mismo_precio"]        # cubrir la X de P2 (fijo): sale un signo de un doble
        # de los dos dobles, dona el que menos baja el 14: P3 (pierde el 2, 35 %) antes que P1
        self.assertEqual((c["entra"], c["donante"], c["sale"]), ("X", 3, "2"))
        self.assertEqual(c["signos"][:3], ["12", "1X", "1"])
        self.assertAlmostEqual(c["p14_antes"] / c["p14_despues"], (0.50 * 0.75) / (0.78 * 0.40), places=3)
        # un doble solo puede crecer quitando de un triple: aqui no hay ninguno
        self.assertIsNone(self._reg()["dejados_fuera"][0]["cambio_mismo_precio"])

    def test_registrado_tras_el_cierre_no_cuenta(self):
        r = self._reg(ahora=datetime(2026, 12, 12, 12, 0, 1, tzinfo=timezone.utc))
        self.assertFalse(r["antes_del_cierre"])
        ev = db.evaluar(r, ["X"] * 14)
        self.assertEqual(db.resumen([ev])["jornadas"], 0)


class EvaluacionTests(unittest.TestCase):
    def setUp(self):
        pred = _prediccion()
        self.reg = db.construir_registro(SIGNOS, pred, {(2, "X"): {"motivo": "m", "fuente": "f"}}, None, None, CORTE, AHORA, cuotas=_cuotas(pred))

    def _cambio(self, oficiales, num=2, signo="X"):
        ev = db.evaluar(self.reg, oficiales)
        return ev, next(c for c in ev["cambios"] if c["num"] == num and c["dejado_fuera"] == signo)

    def test_los_tres_desenlaces_del_cambio(self):
        base = ["1"] * 14
        ev, c = self._cambio(["1", "X"] + base[2:])                      # sale la X y el donante no pierde
        self.assertEqual((c["saldo"], c["gana_un_acierto"], c["pierde_un_acierto"]), (1, True, False))
        self.assertEqual((ev["aciertos_del_boleto"], c["aciertos_con_cambio"], c["habria_dado_14"]), (13, 14, True))
        self.assertEqual((ev["vistas_y_no_pagadas"], ev["nombrados_que_salieron"]), (1, ["P2 X"]))
        ev, c = self._cambio(["1", "X", "2"] + base[3:])                 # sale la X pero tambien el signo quitado
        self.assertEqual((c["saldo"], c["aciertos_con_cambio"], c["habria_dado_14"]), (0, 13, False))
        ev, c = self._cambio(["1", "1", "2"] + base[3:])                 # no sale y encima cuesta el del donante
        self.assertEqual((c["saldo"], c["habria_quitado_el_14"]), (-1, True))
        self.assertEqual(ev["aciertos_del_boleto"], 14)

    def test_lo_que_sale_sin_haberlo_nombrado_se_cuenta_aparte(self):
        ev, _ = self._cambio(["X", "1", "X"] + ["1"] * 11)
        self.assertEqual(ev["salieron_sin_nombrar"], ["P1 X", "P3 X"])
        self.assertEqual(ev["vistas_y_no_pagadas"], 0)

    def test_resumen_separa_nombrados_y_decide_con_treinta(self):
        gana = db.evaluar(self.reg, ["1", "X"] + ["1"] * 12)
        pierde = db.evaluar(self.reg, ["1", "1", "2"] + ["1"] * 11)
        r = db.resumen([gana] * 3 + [pierde])
        # por jornada hay dos cambios nombrados (X y 2 de P2) con el mismo donante
        self.assertEqual((r["cambios_nombrados"]["ganan"], r["cambios_nombrados"]["pierden"], r["cambios_nombrados"]["habrian_dado_14"]), (3, 2, 3))
        self.assertTrue(r["estado"].startswith("midiendo: 5 de 30"))
        self.assertEqual(db.resumen([gana] * 30)["estado"], "proponerlo_a_marc")
        self.assertEqual(db.resumen([pierde] * 30)["estado"], "seguir_por_probabilidad")

    def test_en_el_flujo_y_con_registro_de_la_j29(self):
        texto = (ROOT / "actualizar_todo.py").read_text(encoding="utf-8")
        self.assertIn('"decisiones_boleto.py"', texto)
        self.assertEqual(db._parsear_nota("6:x:motivo con: dos puntos|fuente")[0], (6, "X"))


if __name__ == "__main__":
    unittest.main()
