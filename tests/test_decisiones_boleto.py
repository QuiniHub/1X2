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
        # la X y el 2 de P2 estan nombrados los dos, pero son UN partido: cuentan una vez
        self.assertEqual((r["cambios_nombrados"]["cambios"], r["cambios_nombrados"]["ganan"], r["cambios_nombrados"]["pierden"],
                          r["cambios_nombrados"]["habrian_dado_14"]), (4, 3, 1, 3))
        self.assertTrue(r["estado"].startswith("midiendo: 4 de 30"))
        self.assertEqual(db.resumen([gana] * 30)["estado"], "proponerlo_a_marc")
        self.assertEqual(db.resumen([pierde] * 30)["estado"], "seguir_por_probabilidad")

    def test_en_el_flujo_y_con_registro_de_la_j29(self):
        texto = (ROOT / "actualizar_todo.py").read_text(encoding="utf-8")
        self.assertIn('"decisiones_boleto.py"', texto)
        self.assertEqual(db._parsear_nota("6:x:motivo con: dos puntos|fuente")[0], (6, "X"))


class CosteRealTests(unittest.TestCase):
    """23/12/2026, auditoria J1-J31: lo que se mide al cierre, por separado."""
    def setUp(self):
        pred = _prediccion()
        self.reg = db.construir_registro(SIGNOS, pred, {(2, "X"): {"motivo": "m", "fuente": "f", "tipo": "baja"}}, [2, 4, 5, 6, 7, 8, 9, 10],
                                         "M-0", CORTE, AHORA, cuotas=_cuotas(pred), solo_cuotas="1X 12 1 1 1 1 1 1 1 1 1 1 1 1".split())

    def test_el_registro_conserva_la_hora_y_las_cuotas_con_que_se_midio(self):
        v = self.reg["vara"]
        self.assertEqual((v["tomada_en"], len(v["ternas"])), ("2026-12-11T20:00:00+00:00", 14))
        self.assertEqual(v["ternas"][0], {"1": 0.36, "X": 0.3, "2": 0.34})
        self.assertIn("cuotas", v["fuente"])

    def test_el_registro_guarda_los_fijos_con_su_riesgo(self):
        f = self.reg["fijos"]
        self.assertEqual((f["fijos"], f["expuestos"]), (12, 0))                          # P2 al 50 % y el resto al 80 %
        self.assertEqual(f["lista"][0]["num"], 2)
        self.assertEqual(f["lista"][0]["proteccion"][0]["donante"], 3)                   # de donde saldria el signo, guardado antes del cierre

    def test_unos_empates_y_doses_acertados_y_fallados(self):
        ev = db.evaluar(self.reg, ["X", "X", "2"] + ["1"] * 11)
        b = ev["balance"]
        self.assertEqual(b["por_signo"]["X"], {"salieron": 2, "acertados": 0, "fallados": 2})
        self.assertEqual(b["por_signo"]["2"], {"salieron": 1, "acertados": 1, "fallados": 0})
        self.assertEqual(b["por_signo"]["1"], {"salieron": 11, "acertados": 11, "fallados": 0})
        self.assertEqual(b["por_casilla"]["fijos"], {"partidos": 12, "acertados": 11, "fallados": 1})
        self.assertEqual(b["por_casilla"]["dobles"], {"partidos": 2, "acertados": 1, "fallados": 1})
        self.assertEqual((ev["fijos"]["todos"]["fallados"], ev["fijos"]["todos"]["por_empate"], ev["fijos"]["origen"]), (1, 1, "guardados_con_el_registro"))

    def test_lo_ganado_y_lo_perdido_frente_a_solo_cuotas_signo_a_signo(self):
        # el real juega 12 en P1 y P3 y 1 en P2; el de solo cuotas, 1X en P1, 12 en P2 y 1 en P3
        f = db.evaluar(self.reg, ["2", "2", "2"] + ["1"] * 11)["frente_a_solo_cuotas"]
        self.assertEqual(f["por_signo"]["2"], {"ganados": 2, "perdidos": 1})              # entran y salen: P1 y P3; quitado y sale: P2
        self.assertEqual(f["por_signo"]["X"], {"ganados": 0, "perdidos": 0})
        self.assertEqual([(c["num"], c["signo"], c["salio"]) for c in f["coberturas_sacrificadas"]], [(1, "X", False), (2, "2", True)])
        r = db.resumen([{**db.evaluar(self.reg, ["2", "2", "2"] + ["1"] * 11), "coincide_con_el_sellado": True}])["balance_frente_a_solo_cuotas"]
        self.assertEqual((r["aciertos_netos"], r["coberturas_sacrificadas"], r["sacrificadas_que_salieron"]), (1, 2, 1))

    def test_la_quiniela_y_el_elige_8_se_cuentan_aparte(self):
        c = db.evaluar(self.reg, ["1"] * 14)["costes"]
        self.assertEqual((c["quiniela_eur"], c["elige8_eur"]), (3.0, 0.5))

    def test_lo_nombrado_y_dejado_fuera_signo_a_signo_con_tipo_y_competicion(self):
        ev = db.evaluar(self.reg, ["1", "X"] + ["1"] * 12, {2: "segunda_division"})
        fila = next(c for c in ev["cambios"] if (c["num"], c["dejado_fuera"]) == (2, "X"))
        self.assertEqual((fila["tipo"], fila["cuota"], fila["competicion"]), ("baja", 28.0, "segunda_division"))
        self.assertEqual((fila["p14_antes"] is not None, fila["p14_despues"] is not None), (True, True))
        n = db.resumen([ev, db.evaluar(self.reg, ["1"] * 14, {2: "segunda_division"})])["nombrados_fuera"]
        # dos jornadas, dos signos nombrados en cada una (la X a mano y el 2 de la web): sale uno de cuatro
        self.assertEqual((n["signos"], n["salieron"], n["falsas_alarmas"], n["esperados_por_cuotas"]), (4, 1, 3, 1.0))
        self.assertEqual(n["frecuencia_de_falsas_alarmas"], 0.75)
        self.assertEqual((n["aciertos_recuperables"], n["aciertos_que_se_habrian_sacrificado"], n["saldo_neto"]), (1, 0, 1))
        self.assertEqual(sorted(n["por_tipo"]), ["baja", "sorpresa_de_la_web"])
        self.assertEqual(n["por_competicion"]["segunda_division"]["signos"], 4)
        self.assertEqual([e["salieron"] for e in n["evolucion"]], [1, 0])

    def test_un_registro_antiguo_sin_fijos_se_mide_con_la_captura_que_se_le_pase(self):
        viejo = {k: v for k, v in self.reg.items() if k not in ("fijos", "vara")}
        self.assertIsNone(db.evaluar(viejo, ["1"] * 14)["fijos"])
        ev = db.evaluar(viejo, ["1"] * 14, vara=_cuotas(_prediccion()), fuente_vara="la captura de las 20:00")
        self.assertEqual((ev["fijos"]["todos"]["fijos"], ev["fijos"]["origen"]), (12, "recalculados con la captura de las 20:00"))

    def test_signos_cubiertos_no_son_aciertos_de_columna_en_una_reducida(self):
        oficiales = ["1"] * 14
        directa = db.lo_sellado(self.reg, {"signos": SIGNOS.split(), "modalidad": "selae_multiple_directa_2D_4_apuestas", "aciertos_mejor_columna": 14}, oficiales)
        self.assertEqual((directa["es_reducida"], directa["signos_cubiertos"], directa["mejor_columna_jugada"]), (False, 14, 14))
        reducida = db.lo_sellado(self.reg, {"signos": SIGNOS.split(), "modalidad": "losilla_reducida_al_13_2_apuestas", "aciertos_mejor_columna": 13}, oficiales)
        self.assertEqual((reducida["es_reducida"], reducida["signos_cubiertos"], reducida["mejor_columna_jugada"]), (True, 14, 13))
        sin = db.lo_sellado(self.reg, {"signos": SIGNOS.split(), "modalidad": "otra"}, oficiales)
        self.assertEqual((sin["es_reducida"], sin["mejor_columna_jugada"], sin["mejor_columna_estado"]), (None, None, "sin_apuntar"))
        self.assertIsNone(db.lo_sellado(self.reg, None, oficiales))

    def test_las_senales_del_contexto_solo_valen_si_son_de_la_jornada(self):
        import json, tempfile
        with tempfile.TemporaryDirectory() as d:
            ruta = Path(d) / "c.json"
            ruta.write_text(json.dumps({"jornada": 29, "partidos": {"2": {"senales": [{"id": "x"}]}, "15": {"senales": []}}}), encoding="utf-8")
            self.assertEqual(db.senales_del_contexto(29, ruta)[2], [{"id": "x"}])
            self.assertEqual(db.senales_del_contexto(30, ruta), {})


class InformacionFrenteACuotasTests(unittest.TestCase):
    """12/12/2026: en que se aparta el boleto real del de solo cuotas, y por que motivo."""
    SOLO_CUOTAS = "12 1 12 1 1 1 1 1 1 1 1 1 1 1"
    REAL = "12 1X 1 1 1 1 1 1 1 1 1 1 1 1"          # mueve el doble de P3 a P2 por una baja

    def _reg(self, ahora=AHORA):
        pred = _prediccion()
        pred["optimizador_boleto"] = {"meta_14": {"por_estructura": {"0T+2D": {"signos": self.SOLO_CUOTAS, "P14": 0.1}}}}
        notas = dict([db._parsear_nota("2:X:baja del goleador local|diario 11/12|baja")])
        return db.construir_registro(self.REAL, pred, notas, None, None, CORTE, ahora, cuotas=_cuotas(pred))

    def test_guarda_el_boleto_de_solo_cuotas_y_cada_diferencia_con_su_motivo(self):
        r = self._reg()
        self.assertEqual(r["solo_cuotas"]["signos"][:3], ["12", "1", "12"])
        dif = [(d["num"], d["signo"], d["sentido"], d["tipo"], d["cuota"]) for d in r["diferencias_con_solo_cuotas"]]
        self.assertEqual(dif, [(2, "X", "entra", "baja", 28.0), (3, "2", "sale", "paga_el_cambio", 35.0)])
        self.assertEqual(r["diferencias_con_solo_cuotas"][0]["fuente_motivo"], "diario 11/12")
        self.assertEqual(r["criterio_informacion"]["escrito_el"], "2026-12-12")

    def test_la_web_guarda_su_propio_elige8_con_las_mismas_apuestas(self):
        pred = _prediccion()
        pred["optimizador_boleto"] = {"meta_14": {"por_estructura": {"0T+2D": {"signos": self.SOLO_CUOTAS, "P14": 0.1}}}}
        pred["pleno15"] = {"pronostico_marcador": "M-0"}
        r = db.construir_registro(self.REAL, pred, None, [4, 5, 6, 7, 8, 9, 10, 11], "2-0", CORTE, AHORA, cuotas=_cuotas(pred))
        self.assertEqual((r["elige8"]["apuestas"], r["elige8"]["coste_eur"]), (1, 0.5))
        web = r["solo_cuotas"]["elige8"]
        self.assertEqual((web["apuestas"], web["partidos"]), (1, [4, 5, 6, 7, 8, 9, 10, 11]))   # ocho fijos al 80 %: los primeros
        self.assertEqual(r["solo_cuotas"]["pleno15"], "M-0")
        # con un doble dentro (2 apuestas), la web elige su doble mas cubierto y siete fijos
        r2 = db.construir_registro(self.REAL, pred, None, [2, 5, 6, 7, 8, 9, 10, 11], None, CORTE, AHORA, cuotas=_cuotas(pred))
        self.assertEqual((r2["elige8"]["apuestas"], r2["solo_cuotas"]["elige8"]["apuestas"]), (2, 2))
        self.assertIn(3, r2["solo_cuotas"]["elige8"]["partidos"])          # P3 12 cubre 75 %, P1 12 el 70 %
        ev = db.evaluar(r, ["1"] * 14)["frente_a_solo_cuotas"]
        self.assertEqual((ev["elige8_real"]["ocho_de_ocho"], ev["elige8_web"]["aciertos"]), (True, 8))
        ev = db.evaluar(r, ["1"] * 3 + ["2"] + ["1"] * 10)["frente_a_solo_cuotas"]
        self.assertEqual((ev["elige8_real"]["aciertos"], ev["elige8_real"]["ocho_de_ocho"]), (7, False))

    def test_sin_tabla_publicada_no_inventa_referencia(self):
        pred = _prediccion()
        r = db.construir_registro(self.REAL, pred, None, None, None, CORTE, AHORA, cuotas=_cuotas(pred))
        self.assertIsNone(r["solo_cuotas"])
        self.assertEqual(r["diferencias_con_solo_cuotas"], [])
        self.assertIsNone(db.evaluar(r, ["1"] * 14)["frente_a_solo_cuotas"])

    def test_al_cierre_dice_que_gano_y_que_costo_la_informacion(self):
        ev = db.evaluar(self._reg(), ["1", "X", "1"] + ["1"] * 11)["frente_a_solo_cuotas"]     # salio la X nombrada
        self.assertEqual((ev["aciertos_real"], ev["aciertos_solo_cuotas"], ev["saldo"], ev["catorce_real"], ev["catorce_solo_cuotas"]),
                         (14, 13, 1, True, False))
        ev = db.evaluar(self._reg(), ["1", "1", "2"] + ["1"] * 11)["frente_a_solo_cuotas"]     # salio lo que se quito
        self.assertEqual((ev["saldo"], [s["salio"] for s in ev["signos"]]), (-1, [False, True]))

    def test_resumen_por_tipo_y_decision_con_cuarenta(self):
        gana = db.evaluar(self._reg(), ["1", "X", "1"] + ["1"] * 11)
        pierde = db.evaluar(self._reg(), ["1", "1", "2"] + ["1"] * 11)
        r = db.resumen([gana, pierde, pierde])["informacion_frente_a_cuotas"]
        self.assertEqual((r["jornadas"], r["aciertos_real"], r["aciertos_solo_cuotas"]), (3, 40, 41))
        self.assertEqual(r["por_tipo"]["entra:baja"], {"signos": 3, "salieron": 1, "esperados": 0.84})
        self.assertEqual(r["por_tipo"]["sale:paga_el_cambio"]["salieron"], 2)
        self.assertTrue(r["estado"].startswith("midiendo: 3 de 40"))
        self.assertEqual(db.resumen([gana] * 40)["informacion_frente_a_cuotas"]["estado"], "candidata")
        self.assertEqual(db.resumen([pierde] * 40)["informacion_frente_a_cuotas"]["estado"], "cerrar_como_ruido")
        tardio = db.evaluar(self._reg(ahora=datetime(2026, 12, 12, 13, 0, tzinfo=timezone.utc)), ["1", "X", "1"] + ["1"] * 11)
        self.assertEqual(db.resumen([tardio])["informacion_frente_a_cuotas"]["jornadas"], 0)

    def test_no_es_candidata_si_el_boleto_real_pierde_aciertos(self):
        """Revision externa 12/12/2026: 40 signos entrados que salen todos, pero el boleto real
        20 aciertos por debajo del de solo cuotas -> antes decia 'candidata'."""
        def ev(real, cuotas):
            return {"antes_del_cierre": True, "cambios": [], "vistas_y_no_pagadas": 0,
                    "frente_a_solo_cuotas": {"aciertos_real": real, "aciertos_solo_cuotas": cuotas, "saldo": real - cuotas,
                                             "catorce_real": real == 14, "catorce_solo_cuotas": cuotas == 14,
                                             "signos": [{"num": 2, "signo": "X", "sentido": "entra", "cuota": 28.0, "tipo": "baja", "salio": True},
                                                        {"num": 3, "signo": "2", "sentido": "sale", "cuota": 35.0, "tipo": "paga_el_cambio", "salio": False}]}}
        r = db.resumen_informacion([ev(10, 10)] * 20 + [ev(10, 11)] * 20)
        self.assertEqual((r["saldo_de_aciertos"], r["entrados_por_informacion"]["salieron"]), (-20, 40))
        self.assertTrue(r["estado"].startswith("no_es_regla"))
        r = db.resumen_informacion([ev(14, 13)] * 39 + [ev(13, 14)])
        self.assertEqual((r["estado"], r["catorces_real"], r["catorces_solo_cuotas"]), ("candidata", 39, 1))

    def test_el_1_y_la_x_del_mismo_partido_cuentan_una_vez(self):
        e = {"antes_del_cierre": True, "cambios": [], "vistas_y_no_pagadas": 0,
             "frente_a_solo_cuotas": {"aciertos_real": 11, "aciertos_solo_cuotas": 10, "saldo": 1, "catorce_real": False, "catorce_solo_cuotas": False,
                                      "signos": [{"num": 6, "signo": "1", "sentido": "entra", "cuota": 29.0, "tipo": "corazonada", "salio": True},
                                                 {"num": 6, "signo": "X", "sentido": "entra", "cuota": 28.0, "tipo": "lectura_de_futbol", "salio": False}]}}
        r = db.resumen_informacion([e])
        self.assertEqual(r["entrados_por_informacion"], {"partidos": 1, "salieron": 1, "esperados": 0.57, "z": round((1 - 0.57) / (0.57 * 0.43) ** 0.5, 2)})
        self.assertEqual(r["por_tipo"]["entra:corazonada"]["salieron"], 1)        # el desglose por motivo sigue por signo

    def test_un_registro_que_no_es_el_boleto_sellado_no_cuenta(self):
        reg = self._reg()
        self.assertIsNone(db.coincide_con_el_sellado(reg, None))
        self.assertTrue(db.coincide_con_el_sellado(reg, {"signos": self.REAL.split()}))
        self.assertFalse(db.coincide_con_el_sellado(reg, {"signos": self.SOLO_CUOTAS.split()}))
        ev = {**db.evaluar(reg, ["1", "X", "1"] + ["1"] * 11), "coincide_con_el_sellado": False}
        r = db.resumen([ev])
        self.assertEqual((r["jornadas"], r["descartadas_por_no_coincidir_con_el_sellado"], r["informacion_frente_a_cuotas"]["jornadas"]), (0, 1, 0))


if __name__ == "__main__":
    unittest.main()


class LecturasYFallosTests(unittest.TestCase):
    """23/12/2026: que se sabia antes del cierre, por que se dejo fuera y en que tipo cae cada fallo."""
    REAL = "1 1 12 1 1 1 2 1 1 1 1 1 1 1X".split()
    SOLO_CUOTAS = "12 1 12 1 1 1 1 1 1 1 1 1 1 1".split()
    OFICIALES = ["2", "X", "X", "2", "X", "2", "1"] + ["1"] * 7

    def _obs(self, num, signos, momento="antes_del_cierre"):
        return {"id": f"P{num}-a", "num": num, "tipo": "baja", "que_se_vio": "sin su portero", "fuente": "prensa local",
                "observado_en": "2026-12-11T10:00:00+00:00", "signos_sugeridos": list(signos), "momento": momento}

    def setUp(self):
        pred = _prediccion()
        self.reg = db.construir_registro(
            self.REAL, pred, {(2, "X"): {"motivo": "empata mucho", "fuente": "calendario", "tipo": "lectura_de_futbol"}}, None, None, CORTE, AHORA,
            cuotas=_cuotas(pred), solo_cuotas=self.SOLO_CUOTAS,
            observaciones=[self._obs(4, "2"), self._obs(6, "2"), self._obs(9, "1"), self._obs(8, "X", momento="historica")],
            senales={5: [{"id": "poco_descanso", "a_favor_de": ["X", "2"], "texto": "tres dias de descanso"}],
                     10: [{"id": "banquillo_nuevo", "a_favor_de": [], "texto": "entrenador nuevo"}]},
            fuera=db._parsear_fuera(["2:X:presupuesto", "4:2:criterio:no lo creo"]))
        self.lecturas = {(l["num"], l["signo"]): l for l in self.reg["lecturas"]}

    def test_guarda_cada_lectura_con_su_cuota_y_si_va_contra_las_cuotas(self):
        self.assertEqual(sorted(self.lecturas), [(2, "2"), (2, "X"), (4, "2"), (6, "2"), (9, "1")])      # la historica no entra
        x = self.lecturas[(2, "X")]
        self.assertEqual((x["cuota"], x["puesto_del_signo"], x["contra_el_mercado"], x["cubierto"]), (28.0, 2, True, False))
        self.assertEqual(x["evidencias"][0]["origen"], "nota")
        self.assertEqual(self.lecturas[(2, "2")]["evidencias"][0]["origen"], "web")
        self.assertEqual(self.lecturas[(4, "2")]["evidencias"][0]["id"], "P4-a")
        favor = self.lecturas[(9, "1")]
        self.assertEqual((favor["contra_el_mercado"], favor["cubierto"], favor["decision"]), (False, True, "cubierto"))
        self.assertNotIn("sacrificio", favor)

    def test_guarda_por_que_queda_fuera_cada_lectura(self):
        self.assertEqual(self.lecturas[(2, "X")]["decision"], "fuera_por_presupuesto")
        self.assertEqual((self.lecturas[(4, "2")]["decision"], self.lecturas[(4, "2")]["explicacion"]), ("fuera_por_criterio", "no lo creo"))
        self.assertEqual(self.lecturas[(6, "2")]["decision"], "fuera_sin_declarar")
        self.assertEqual(self.lecturas[(2, "2")]["decision"], "fuera_sin_declarar")

    def test_guarda_que_habria_que_quitar_para_cubrirla(self):
        s = self.lecturas[(2, "X")]["sacrificio"]
        # un fijo solo crece quitando un signo de un doble; de los dos, el cambio que deja el 14 mas alto: la X de P14 (12 %)
        self.assertEqual(s["sale"], {"num": 14, "signo": "X", "cuota": 12.0})
        self.assertAlmostEqual(s["p14_despues"] / s["p14_antes"], (0.78 * 0.80) / (0.50 * 0.92), places=3)
        self.assertEqual(s["p14_antes"], self.reg["boleto"]["p14"])

    def test_las_senales_de_contexto_con_direccion_se_conservan_por_signo(self):
        self.assertEqual(list(self.reg["senales_por_signo"]), ["5"])                # la que no apunta a ningun signo no se guarda aqui
        self.assertEqual(self.reg["criterio_de_fallos"]["escrito_el"], "2026-12-23")

    def test_cada_fallo_cae_en_un_solo_tipo(self):
        fallos = {f["num"]: (f["tipo"], f["subtipo"]) for f in db.clasificar_fallos(self.reg, self.OFICIALES)}
        self.assertEqual(fallos, {
            1: ("colocacion_de_coberturas", "cobertura_llevada_a_otro_partido"),      # el de solo cuotas lo cubria con un doble
            2: ("condicionada_por_presupuesto", "lectura_fuera_por_dinero"),
            3: ("sin_evidencia_previa", None),
            4: ("error_de_prediccion", "lectura_descartada"),
            5: ("error_de_prediccion", "senal_de_contexto_sin_lectura"),
            6: ("error_de_prediccion", "lectura_sin_motivo_declarado"),
            7: ("error_de_prediccion", "signo_distinto_al_de_las_cuotas"),
        })

    def test_el_fallo_dice_que_se_sabia_y_que_habria_costado_cubrirlo(self):
        fallos = {f["num"]: f for f in db.clasificar_fallos(self.reg, self.OFICIALES)}
        f = fallos[2]
        self.assertEqual((f["jugado"], f["salio"], f["cuota"], f["puesto_del_signo"], f["en_solo_cuotas"]), ("1", "X", 28.0, 2, False))
        self.assertEqual(f["sabiamos"][0]["que"], "empata mucho")
        s = f["sacrificio"]
        self.assertEqual(s["habria_perdido_un_acierto"], self.OFICIALES[s["sale"]["num"] - 1] == s["sale"]["signo"])
        self.assertEqual(s["saldo"], 1 - int(s["habria_perdido_un_acierto"]))
        self.assertEqual(fallos[5]["senales_de_contexto"][0]["id"], "poco_descanso")
        self.assertEqual(fallos[3]["sabiamos"], [])
        self.assertEqual(fallos[1]["partido"], "L1 - V1")

    def test_un_acierto_no_es_un_fallo_y_un_registro_antiguo_no_se_clasifica(self):
        self.assertEqual(db.clasificar_fallos(self.reg, [s[0] for s in self.REAL]), [])
        antiguo = {k: v for k, v in self.reg.items() if k != "lecturas"}
        self.assertIsNone(db.clasificar_fallos(antiguo, self.OFICIALES))
        self.assertIsNone(db.evaluar_lecturas(antiguo, self.OFICIALES))
        ev = db.evaluar(antiguo, self.OFICIALES)
        self.assertEqual(db.resumen([ev])["fallos_por_tipo"]["jornadas"], 0)

    def test_al_cierre_cada_lectura_dice_si_salio_y_el_resumen_las_cuenta(self):
        ev = db.evaluar(self.reg, self.OFICIALES)
        salio = {(l["num"], l["signo"]): l["salio"] for l in ev["lecturas"]}
        self.assertEqual(salio, {(2, "X"): True, (2, "2"): False, (4, "2"): True, (6, "2"): True, (9, "1"): True})
        r = db.resumen([ev])
        self.assertEqual(r["fallos_por_tipo"]["por_tipo"], {"colocacion_de_coberturas": 1, "error_de_prediccion": 4,
                                                           "condicionada_por_presupuesto": 1, "sin_evidencia_previa": 1})
        self.assertEqual(r["fallos_por_tipo"]["fallos"], 7)
        lect = r["lecturas"]
        self.assertEqual((lect["todas"]["lecturas"], lect["todas"]["salieron"]), (5, 4))
        self.assertAlmostEqual(lect["todas"]["esperadas_por_las_cuotas"], 0.28 + 0.22 + 0.08 + 0.08 + 0.80)
        self.assertEqual((lect["contra_el_mercado"]["lecturas"], lect["con_el_mercado"]["lecturas"]), (4, 1))
        self.assertEqual(lect["fuera_por_presupuesto"], {"lecturas": 1, "salieron": 1, "esperadas_por_las_cuotas": 0.28})
        self.assertEqual(lect["cubrir_las_dejadas_fuera"]["lecturas"], 4)

    def test_el_motivo_mal_escrito_no_se_acepta(self):
        self.assertEqual(db._parsear_fuera(["6:1X:presupuesto"]), {(6, "1"): {"motivo": "presupuesto", "explicacion": None},
                                                                   (6, "X"): {"motivo": "presupuesto", "explicacion": None}})
        for mal in ("6:X", "6:X:porque si", "15:X:presupuesto", "6:Z:criterio"):
            with self.assertRaises(ValueError):
                db._parsear_fuera([mal])
