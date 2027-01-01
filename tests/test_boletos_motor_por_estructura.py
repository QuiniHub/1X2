# -*- coding: utf-8 -*-
"""El boleto del motor para cada estructura (excepcion funcional del 1/01/2027).

El generador de la portada solo podia cargar el boleto precalculado del motor. Ahora el motor
publica, ademas, su boleto para cada numero de triples y dobles. Lo que se vigila aqui:
  - es el MISMO reparto que hace predecir() cuando se le indican dobles y triples;
  - no toca los partidos ni cambia probabilidades;
  - la fila de la estructura que el motor ha jugado es identica a su boleto, y si no lo
    fuera la tabla no se publica.
"""
import copy
import math
import unittest

import motor_prediccion_quiniela as motor

PROBS = [(13, 20, 67), (35, 32, 33), (64, 20, 16), (57, 24, 19), (84, 11, 5), (26, 28, 46), (26, 24, 50),
         (36, 37, 27), (71, 18, 11), (61, 24, 15), (50, 28, 22), (34, 32, 34), (54, 28, 18), (15, 24, 61)]


def evaluados():
    filas = []
    for i, (a, x, b) in enumerate(PROBS, 1):
        probs = {"1": float(a), "X": float(x), "2": float(b)}
        filas.append({"num": i, "local": f"Local {i}", "visitante": f"Visitante {i}", "probabilidades": probs,
                      "signo_base": motor.signo_top(probs), "incertidumbre": 100.0 - max(a, x, b)})
    return filas


def reparto_de_predecir(filas, dobles, triples):
    """Copia literal del reparto de predecir() con la cobertura indicada a mano."""
    por_triple = sorted(filas, key=motor.prioridad_triple, reverse=True)
    triples_set = {p["num"] for p in por_triple[:triples]}
    por_doble = sorted([p for p in filas if p["num"] not in triples_set], key=motor.prioridad_doble, reverse=True)
    dobles_set = {p["num"] for p in por_doble[:dobles]}
    signos = []
    for partido in sorted(filas, key=lambda p: p["num"]):
        if partido["num"] in triples_set:
            signo = "1X2"
        elif partido["num"] in dobles_set:
            signo = motor.doble_top(partido["probabilidades"])
            if motor.cobertura_de_autor(partido["probabilidades"], partido.get("local"), partido.get("visitante")):
                if "X" not in signo:
                    signo = "".join(s for s in ("1", "X", "2") if s in {motor.signo_top(partido["probabilidades"]), "X"})
        else:
            signo = partido["signo_base"]
            if motor.x_de_autor(partido["probabilidades"], partido.get("local"), partido.get("visitante")):
                signo = "X"
        signos.append(signo)
    return signos


class BoletosDelMotorPorEstructuraTest(unittest.TestCase):

    def test_cada_fila_es_el_reparto_de_predecir(self):
        filas = evaluados()
        tabla = motor.boletos_del_motor_por_estructura(filas)
        self.assertGreaterEqual(len(tabla), 60)
        for clave, fila in tabla.items():
            t, d = (int(x.rstrip("TD")) for x in clave.split("+"))
            self.assertEqual(fila["signos"].split(), reparto_de_predecir(filas, d, t), clave)

    def test_la_clave_dice_lo_que_hay(self):
        for clave, fila in motor.boletos_del_motor_por_estructura(evaluados()).items():
            signos = fila["signos"].split()
            self.assertEqual(len(signos), 14)
            self.assertEqual(clave, f"{sum(len(s) == 3 for s in signos)}T+{sum(len(s) == 2 for s in signos)}D")

    def test_no_toca_los_partidos(self):
        filas = evaluados()
        antes = copy.deepcopy(filas)
        motor.boletos_del_motor_por_estructura(filas)
        self.assertEqual(filas, antes)

    def test_p14_motor_son_sus_probabilidades_y_nada_mas(self):
        filas = evaluados()
        tabla = motor.boletos_del_motor_por_estructura(filas)
        for clave in ("0T+0D", "0T+6D", "2T+3D", "3T+1D"):
            esperado = math.prod(sum(p["probabilidades"][s] for s in signo) / sum(p["probabilidades"].values())
                                 for p, signo in zip(filas, tabla[clave]["signos"].split()))
            self.assertAlmostEqual(tabla[clave]["P14_motor"], esperado, places=6)
        self.assertGreater(tabla["0T+6D"]["P14_motor"], tabla["0T+0D"]["P14_motor"])

    def test_topes_y_entrada_incompleta(self):
        tabla = motor.boletos_del_motor_por_estructura(evaluados())
        self.assertIn("7T+7D", tabla)
        self.assertIn("0T+10D", tabla)
        self.assertNotIn("8T+0D", tabla)
        self.assertNotIn("0T+11D", tabla)
        self.assertEqual(motor.boletos_del_motor_por_estructura(evaluados()[:13]), {})

    def test_el_signo_por_tipo_no_inventa_nada(self):
        partido = evaluados()[0]
        self.assertEqual(motor.signo_del_motor_por_tipo(partido, "TRIPLE"), "1X2")
        self.assertEqual(motor.signo_del_motor_por_tipo(partido, "DOBLE"), "X2")
        self.assertEqual(motor.signo_del_motor_por_tipo(partido, "FIJO"), "2")


class BloquePublicadoTest(unittest.TestCase):

    def partidos(self, signos):
        return [{"num": i, "signo_final": s} for i, s in enumerate(signos, 1)]

    def test_la_fila_original_coincide_y_se_publica(self):
        tabla = motor.boletos_del_motor_por_estructura(evaluados())
        bloque = motor.bloque_boletos_por_estructura(tabla, self.partidos(tabla["2T+4D"]["signos"].split()), True)
        self.assertEqual((bloque["estado"], bloque["original"], bloque["coincide_con_el_original"]), ("ok", "2T+4D", True))
        self.assertEqual(bloque["tabla"], tabla)
        self.assertEqual(bloque["signos_del_original"], tabla["2T+4D"]["signos"])

    def test_si_la_fila_original_no_coincide_no_se_publica(self):
        tabla = motor.boletos_del_motor_por_estructura(evaluados())
        otro = tabla["2T+4D"]["signos"].split()
        i = next(k for k, s in enumerate(otro) if len(s) == 1)
        otro[i] = "X" if otro[i] != "X" else "1"
        bloque = motor.bloque_boletos_por_estructura(tabla, self.partidos(otro), True)
        self.assertEqual((bloque["estado"], bloque["tabla"]), ("no_disponible", {}))

    def test_sin_tabla_o_con_una_estructura_fuera_de_la_tabla(self):
        self.assertEqual(motor.bloque_boletos_por_estructura({}, self.partidos(["1"] * 14), True)["estado"], "no_disponible")
        tabla = motor.boletos_del_motor_por_estructura(evaluados())
        bloque = motor.bloque_boletos_por_estructura(tabla, self.partidos(["1X2"] * 8 + ["1"] * 6), False)
        self.assertEqual((bloque["estado"], bloque["original"], bloque["coincide_con_el_original"]), ("ok", "8T+0D", False))


if __name__ == "__main__":
    unittest.main()
