"""Colocacion de dobles y X sin cubrir (Marc, 11/12/2026): desempate de signos iguales,
regla R16 del revisor y contadores del marcador."""
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import estudio_colocacion_dobles as ecd
import marcador_meta_14 as mm
import publicar_optimizador_boleto as pub
import revisar_boleto as rb

REGLAS = rb.cargar_reglas()
CLARO = {"1": 60, "X": 25, "2": 15}


def _pred(mercados):
    return {"jornada": 99, "partidos": [
        {"num": k, "local": f"L{k}", "visitante": f"V{k}", "probabilidades": mercados.get(k, CLARO),
         "mercado_losilla": mercados.get(k, CLARO)} for k in range(1, 15)]}


def _r16(signos, pred, **kw):
    res = rb.revisar(signos, pred, reglas=REGLAS, fechas={}, europea=False, calendario=[], **kw)
    return [a for a in res["avisos"] if a["regla"] == "R16_colocacion_de_dobles"]


class DesempateTests(unittest.TestCase):
    def test_el_empate_lo_decide_el_consenso_y_no_el_orden(self):
        probs = [{"1": 0.28, "X": 0.28, "2": 0.44}]
        partidos = [{"num": 6, "mercado_losilla": {"1": 27, "X": 30.5, "2": 42.5}}]
        q = pub.desempatar_con_consenso(probs, partidos)[0]
        self.assertGreater(q["X"], q["1"])                      # antes ganaba el 1 por ir primero
        self.assertAlmostEqual(q["X"], 0.28, places=5)          # la probabilidad publicada no cambia
        self.assertAlmostEqual(sum(q.values()), 1.0, places=9)

    def test_sin_empate_no_se_toca(self):
        probs = [{"1": 0.36, "X": 0.25, "2": 0.39}]
        partidos = [{"num": 9, "mercado_losilla": {"1": 10, "X": 80, "2": 10}}]
        self.assertEqual(pub.desempatar_con_consenso(probs, partidos)[0], probs[0])

    def test_empate_sin_consenso_se_deja_igual(self):
        probs = [{"1": 0.35, "X": 0.30, "2": 0.35}]
        self.assertEqual(pub.desempatar_con_consenso(probs, [{"num": 14}])[0], probs[0])


class ReglaR16Tests(unittest.TestCase):
    def test_avisa_si_el_doble_esta_en_el_favorito_y_el_sin_dueno_va_de_fijo(self):
        pred = _pred({1: {"1": 36, "X": 28, "2": 36}, 5: {"1": 76, "X": 16, "2": 8}})
        avisos = _r16("1 1 1 1 1X 1 1 1 1 1 1 1 1 1", pred, apuestas=2)
        self.assertEqual([a["partido"] for a in avisos], [1])
        self.assertIn("P5", avisos[0]["mensaje"])
        self.assertIn("mejora el 14", avisos[0]["sugerencia"])

    def test_no_avisa_si_el_doble_ya_esta_en_el_partido_sin_dueno(self):
        pred = _pred({1: {"1": 36, "X": 28, "2": 36}, 5: {"1": 76, "X": 16, "2": 8}})
        self.assertEqual(_r16("12 1 1 1 1 1 1 1 1 1 1 1 1 1", pred, apuestas=2), [])

    def test_no_avisa_entre_dos_partidos_parecidos(self):
        pred = _pred({1: {"1": 40, "X": 28, "2": 32}, 5: {"1": 44, "X": 30, "2": 26}})
        self.assertEqual(_r16("1 1 1 1 1X 1 1 1 1 1 1 1 1 1", pred, apuestas=2), [])


class MarcadorColocacionTests(unittest.TestCase):
    def setUp(self):
        self.probs = [{"1": 0.36, "X": 0.28, "2": 0.36}] + [{"1": 0.60, "X": 0.25, "2": 0.15}] * 13

    def test_el_mercado_pone_el_doble_en_el_partido_sin_dueno(self):
        oficiales = ["2"] + ["1"] * 13
        sellado = ["1"] + ["1X"] + ["1"] * 12
        m = ecd.medir_colocacion(sellado, self.probs, oficiales)
        self.assertEqual(m["estructura"], "0T+1D")
        self.assertEqual(m["mercado_misma_estructura"][0], "12")
        self.assertEqual((m["aciertos_sellado"], m["aciertos_mercado"]), (13, 14))
        self.assertEqual((m["dobles_sellado_salvaron"], m["dobles_mercado_salvaron"]), (0, 1))
        self.assertEqual((m["dobles_sellado_sin_dueno"], m["dobles_mercado_sin_dueno"]), (0, 1))

    def test_x_en_partidos_sin_dueno(self):
        x = ecd.medir_x_sin_dueno(self.probs, ["X"] + ["X"] * 13)
        self.assertEqual((x["partidos"], x["x_salieron"]), (1, 1))     # solo cuenta el partido sin dueño
        self.assertAlmostEqual(x["x_previstas"], 0.28)

    def test_resumen_separa_lo_prospectivo(self):
        base = {"colocacion": ecd.medir_colocacion(["1"] + ["1X"] + ["1"] * 12, self.probs, ["2"] + ["1"] * 13),
                "x_sin_dueno": ecd.medir_x_sin_dueno(self.probs, ["X"] + ["1"] * 13)}
        filas = [{**base, "origen_referencia": "retroactiva"},
                 {**base, "origen_referencia": "prospectiva", "sellado_antes_del_corte": True},
                 {**base, "origen_referencia": "prospectiva", "sellado_antes_del_corte": False}]
        c = mm.resumen_colocacion(filas)
        self.assertEqual((c["todas"]["jornadas"], c["prospectivas"]["jornadas"]), (3, 1))
        self.assertEqual(c["todas"]["aciertos_mercado_misma_estructura"] - c["todas"]["aciertos_sellado"], 3)
        x = mm.resumen_x_sin_dueno(filas)
        self.assertEqual((x["todas"]["partidos"], x["prospectivas"]["partidos"]), (3, 2))
        self.assertEqual(x["criterio"]["escrito_el"], "2026-12-11")

    def test_intercambio_x_gana_pierde_o_igual(self):
        mercados = {1: {"1": 36, "X": 30, "2": 34}, 2: {"1": 40, "X": 22, "2": 38}}
        snap = {"prediccion": {"partidos": [
            {"num": k, "local": f"L{k}", "visitante": f"V{k}", "mercado_losilla": mercados.get(k, {"1": 70, "X": 20, "2": 10})}
            for k in range(1, 15)]}}
        referencia = ["1", "12"] + ["1"] * 12
        # sin donante del mismo tamano para P1 (fijo -> hace falta un doble): el doble es P2
        gana = mm.intercambio_x(referencia, snap, ["X", "1"] + ["1"] * 12)
        self.assertEqual((gana["entra_x_en"], gana["donante"], gana["signo_que_sale"], gana["resultado"]), (1, 2, "2", "gana"))
        self.assertEqual(mm.intercambio_x(referencia, snap, ["1", "2"] + ["1"] * 12)["resultado"], "pierde")
        self.assertEqual(mm.intercambio_x(referencia, snap, ["1", "1"] + ["1"] * 12)["resultado"], "igual")
        r = mm.resumen_intercambio_x([{"intercambio_x": gana, "origen_referencia": "prospectiva"}])
        self.assertEqual((r["todas"]["gana"], r["prospectivas"]["jornadas"]), (1, 0))   # recalculado despues: no es prospectivo

    def test_el_cambio_guardado_en_la_foto_es_el_que_cuenta(self):
        probs = [{"1": 0.36, "X": 0.30, "2": 0.34}, {"1": 0.40, "X": 0.22, "2": 0.38}] + [{"1": 0.70, "X": 0.20, "2": 0.10}] * 12
        referencia = ["1", "12"] + ["1"] * 12
        g = pub.intercambio_x_de_referencia(referencia, probs)
        self.assertEqual((g["entra_x_en"], g["donante"], g["signo_que_sale"]), (1, 2, "2"))
        self.assertEqual(g["signos"][:2], ["1X", "1"])
        self.assertAlmostEqual(g["p14_despues"] / g["p14_antes"], (0.66 / 0.36) * (0.40 / 0.78), places=3)
        snap = {"prediccion": {"optimizador_boleto": {"meta_14": {"signos": referencia, "intercambio_x": g}}, "partidos": []}}
        fila = mm.intercambio_x(referencia, snap, ["X", "1"] + ["1"] * 12)
        self.assertEqual((fila["resultado"], fila["guardado_antes_del_cierre"]), ("gana", True))
        r = mm.resumen_intercambio_x([{"intercambio_x": fila, "origen_referencia": "prospectiva"}])
        self.assertEqual(r["prospectivas"]["gana"], 1)
        # si la referencia de la foto es otra, el cambio guardado no vale
        self.assertIsNone(mm.intercambio_x(["1"] * 14, snap, ["X"] + ["1"] * 13))
        self.assertIsNone(pub.intercambio_x_de_referencia(["1X2"] * 14, probs + []))

    def test_foto_sin_mercado_no_se_mide(self):
        self.assertIsNone(mm.mercado_de_la_foto({"prediccion": {"partidos": [{"num": 1}]}}))


if __name__ == "__main__":
    unittest.main()
