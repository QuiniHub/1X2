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
        import optimizador_boleto as ob
        d = pub.consenso_para_desempate([{"num": 6, "mercado_losilla": {"1": 27, "X": 30.5, "2": 42.5}}])[0]
        self.assertEqual(ob.orden_signos([0.28, 0.28, 0.44]), [2, 0, 1])                       # antes: el 1 por ir primero
        self.assertEqual(ob.orden_signos([0.28, 0.28, 0.44], desempate_i=[d["1"], d["X"], d["2"]]), [2, 1, 0])
        self.assertEqual(ob.orden_signos([0.36, 0.36, 0.28], desempate_i=[0.3, 0.4, 0.3]), [1, 0, 2])  # tambien el signo base

    def test_sin_empate_exacto_el_consenso_no_pinta_nada(self):
        import optimizador_boleto as ob
        self.assertEqual(ob.orden_signos([0.36, 0.25, 0.39], desempate_i=[0.1, 0.8, 0.1]), [2, 0, 1])
        # casi empate (auditoria externa 11/12/2026): una diezmilmillonesima de diferencia sigue mandando
        self.assertEqual(ob.orden_signos([0.3333333334, 0.3333333333, 0.3333333333], desempate_i=[0.1, 0.1, 0.8]), [0, 2, 1])
        self.assertEqual(ob.orden_signos([0.3333333333, 0.3333333334, 0.3333333333], desempate_i=[0.8, 0.1, 0.1]), [1, 0, 2])

    def test_empate_sin_consenso_se_queda_el_orden_de_siempre(self):
        import optimizador_boleto as ob
        d = pub.consenso_para_desempate([{"num": 14}, {"num": 13, "mercado_losilla": {"1": 50, "X": 20}}])
        self.assertEqual(d[0], {"1": 1 / 3, "X": 1 / 3, "2": 1 / 3})
        self.assertEqual(d[1], {"1": 1 / 3, "X": 1 / 3, "2": 1 / 3})                           # terna parcial: no se usa
        self.assertEqual(ob.orden_signos([0.35, 0.30, 0.35], desempate_i=[1 / 3] * 3), [0, 2, 1])

    def test_el_desempate_no_cambia_la_probabilidad_de_14(self):
        import optimizador_boleto as ob
        probs = [{"1": 0.28, "X": 0.28, "2": 0.44}] * 6 + [{"1": 0.70, "X": 0.20, "2": 0.10}] * 8
        des = [{"1": 0.27, "X": 0.31, "2": 0.42}] * 14
        a = ob.optimizar(probs, None, 8, objetivo="P14")
        b = ob.optimizar(probs, None, 8, objetivo="P14", desempate=des)
        self.assertEqual(a["valor_objetivo"], b["valor_objetivo"])
        self.assertEqual([s for s in a["signos"] if len(s) == 2], ["12"] * 3)
        self.assertEqual([s for s in b["signos"] if len(s) == 2], ["X2"] * 3)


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


class AuditoriaExterna1112Tests(unittest.TestCase):
    """Casos que reprodujo la auditoria externa del 11/12/2026 sobre R16, R09 y el marcador."""

    def test_r16_no_avisa_si_mover_el_doble_empeora_el_14(self):
        pred = _pred({1: {"1": 44, "X": 28, "2": 28}, 5: {"1": 54, "X": 45, "2": 1}})
        self.assertEqual(_r16("1 1 1 1 1X 1 1 1 1 1 1 1 1 1", pred, apuestas=2), [])

    def test_r16_avisa_aunque_el_margen_sea_pequeno_si_el_14_sube(self):
        pred = _pred({1: {"1": 44, "X": 43, "2": 13}, 5: {"1": 50, "X": 25, "2": 25}})
        avisos = _r16("1 1 1 1 1X 1 1 1 1 1 1 1 1 1", pred, apuestas=2)
        self.assertEqual([a["partido"] for a in avisos], [1])
        self.assertIn("mejora el 14", avisos[0]["sugerencia"])

    def test_r16_nombra_el_doble_del_que_sale_el_signo(self):
        pred = _pred({1: {"1": 42, "X": 30, "2": 28}, 2: {"1": 65, "X": 20, "2": 15}, 3: {"1": 49, "X": 26, "2": 25}})
        avisos = _r16("1 1X 1X 1 1 1 1 1 1 1 1 1 1 1", pred, apuestas=4)
        self.assertEqual(len(avisos), 1)
        donante = "P2" if "de P2" in avisos[0]["sugerencia"] else "P3"
        self.assertIn(f"doble en {donante} ", avisos[0]["mensaje"])
        self.assertNotIn("P3" if donante == "P2" else "P2", avisos[0]["mensaje"])

    def test_r16_en_reducida_el_margen_exacto_de_10_puntos_avisa(self):
        pred = _pred({1: {"1": 34, "X": 33, "2": 33}, 5: {"1": 44, "X": 30, "2": 26}})
        avisos = _r16("1 1 1 1 1X 1 1 1 1 1 1 1 1 1", pred, apuestas=1)      # 1 apuesta != 2 columnas: reducida
        self.assertEqual([a["partido"] for a in avisos], [1])
        self.assertIn("reducido", avisos[0]["sugerencia"])

    def test_el_cambio_avisa_si_encarece_el_elige_8(self):
        pred = _pred({1: {"1": 36, "X": 28, "2": 36}, 5: {"1": 76, "X": 16, "2": 8}})
        dentro = _r16("1 1 1 1 1X 1 1 1 1 1 1 1 1 1", pred, apuestas=2, elige8_partidos=[1, 2, 3, 4, 6, 7, 8, 9])
        self.assertIn("OJO: el Elige 8 pasa de 0.50 a 1.00 EUR", dentro[0]["sugerencia"])
        igual = _r16("1 1 1 1 1X 1 1 1 1 1 1 1 1 1", pred, apuestas=2, elige8_partidos=[1, 2, 3, 4, 5, 6, 7, 8])
        self.assertNotIn("OJO", igual[0]["sugerencia"])

    def test_r09_busca_otro_cambio_si_la_x_mas_alta_no_tiene_donante(self):
        # P8 ya es doble (12) y no hay triple del que quitar; P1 (fijo) si tiene donante: el doble de P11.
        m = {k: {"1": 45, "X": 30, "2": 25} for k in range(1, 15)}
        m[8] = {"1": 36, "X": 34, "2": 30}
        m[1] = {"1": 40, "X": 32, "2": 28}
        m[11] = {"1": 80, "X": 12, "2": 8}
        res = rb.revisar("1 1 1 1 1 1 1 12 1 1 1X 1 1 1", _pred(m), reglas=REGLAS, fechas={}, europea=False, calendario=[], apuestas=4)
        r09 = [a for a in res["avisos"] if a["regla"] == "R09_x_cubiertas"]
        self.assertEqual(len(r09), 1)
        self.assertIn("P8", r09[0]["sugerencia"])
        self.assertIn("cubrir X en P1", r09[0]["sugerencia"])
        self.assertNotIn("no hay otra cobertura", r09[0]["sugerencia"])

    def test_una_terna_a_medias_no_vale_como_mercado(self):
        q, fuente = rb.probs_mercado({"mercado_losilla": {"1": 50, "X": 20}, "probabilidades": {"1": 40, "X": 30, "2": 30}})
        self.assertEqual((fuente, q["2"]), ("probabilidades", 0.3))
        self.assertEqual(rb.probs_mercado({"mercado_losilla": {"1": 50, "X": 20}})[1], "uniforme")

    FOTO = {"refrescado_en": "2026-12-12T11:59:58+00:00", "cierre_ventas_utc": "2026-12-12T12:00:00+00:00",
            "primer_partido_utc": "2026-12-12T13:00:00+00:00"}

    def _foto(self, **bloque):
        return {**self.FOTO, "prediccion": {"optimizador_boleto": {
            "meta_14": {"signos": ["1", "12"] + ["1"] * 12, "fuente_probabilidad": "cuotas"}, **bloque}}}

    def test_dos_segundos_antes_del_corte_sigue_siendo_prospectiva(self):
        self.assertEqual(mm.minutos_antes_del_inicio(self._foto()), 0.0)        # lo que se ensena, redondeado
        self.assertEqual(mm.referencia_de_foto(self._foto())[1], "prospectiva")  # lo que clasifica, exacto

    def test_bloque_calculado_despues_del_corte_no_es_prospectivo(self):
        self.assertFalse(mm.horas_internas_coherentes(self._foto(generado_en="2026-12-12T12:05:00+00:00")))
        self.assertNotEqual(mm.referencia_de_foto(self._foto(generado_en="2026-12-12T12:05:00+00:00"))[1], "prospectiva")
        self.assertTrue(mm.horas_internas_coherentes(self._foto(generado_en="2026-12-12T11:59:40+00:00")))
        # bloque fechado mas de un minuto DESPUES de la propia foto: tampoco
        self.assertFalse(mm.horas_internas_coherentes(self._foto(generado_en="2026-12-12T11:59:59.5+00:00") | {"refrescado_en": "2026-12-12T11:00:00+00:00"}))

    def test_el_cambio_guardado_tiene_que_poder_rehacerse(self):
        ref = ["1", "12"] + ["1"] * 12
        bueno = {"entra_x_en": 1, "donante": 2, "signo_que_sale": "2", "signos": ["1X", "1"] + ["1"] * 12}
        self.assertEqual(mm.intercambio_guardado_valido(bueno, ref), (1, 2, "2"))
        self.assertIsNone(mm.intercambio_guardado_valido({**bueno, "signos": ["1X", "12"] + ["1"] * 12}, ref))  # no cuadra
        self.assertIsNone(mm.intercambio_guardado_valido({"entra_x_en": 1, "signo_que_sale": "2"}, ref))        # sin donante
        self.assertIsNone(mm.intercambio_guardado_valido({**bueno, "signo_que_sale": "X"}, ref))                # el donante no lleva X
        self.assertIsNone(mm.intercambio_guardado_valido({**bueno, "donante": 3}, ref))                         # P3 es fijo
        oficiales = ["X", "1"] + ["1"] * 12
        snap = {"prediccion": {"optimizador_boleto": {"meta_14": {"signos": ref, "intercambio_x": {"entra_x_en": 1, "signo_que_sale": "2"}}}}}
        self.assertIsNone(mm.intercambio_x(ref, snap, oficiales, recalcular=False))                             # antes: KeyError
        snap["prediccion"]["optimizador_boleto"]["meta_14"]["intercambio_x"] = bueno
        self.assertTrue(mm.intercambio_x(ref, snap, oficiales, recalcular=False)["guardado_antes_del_cierre"])  # vale sin consenso
        self.assertIsNone(mm.intercambio_x(ref, snap, oficiales, prospectiva=False, recalcular=False))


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


class AvisoEmpatesWebTests(unittest.TestCase):
    """El aviso de empates de la pagina (JavaScript) tiene que dar lo mismo que R09 del
    revisor. La auditoria externa del 11/12/2026 señalo que ninguna prueba ejecutaba ese
    codigo: aqui se saca la funcion pura de clasica.html y se ejecuta con Node (en la
    integracion continua lo hay; sin Node la prueba de paridad se omite)."""
    HTML = (ROOT / "clasica.html").read_text(encoding="utf-8")

    def _funcion(self):
        ini, fin = self.HTML.index("// <calculo-empates>"), self.HTML.index("// </calculo-empates>")
        return self.HTML[ini:fin]

    def test_contrato_del_aviso(self):
        js = self._funcion()
        self.assertIn("function calcularAvisoEmpates(entrada, elige8Nums)", js)
        self.assertIn("res.fuera > 2.25", js)                       # mismo umbral que R09
        self.assertEqual(REGLAS["R09_x_cubiertas"]["parametros"]["x_sin_cubrir_maxima"], 2.25)
        self.assertNotIn("xCubiertas", self.HTML)                   # el recuento viejo de casillas
        self.assertIn("calcularAvisoEmpates(partidos.map(", self.HTML)
        self.assertIn("jugada incompleta", self.HTML)

    def test_paridad_con_el_revisor(self):
        import json
        import shutil
        import subprocess
        node = shutil.which("node")
        if not node:
            self.skipTest("sin Node en esta maquina")
        m = {k: {"1": 45, "X": 30, "2": 25} for k in range(1, 15)}
        m.update({1: {"1": 40, "X": 32, "2": 28}, 6: {"1": 28, "X": 28, "2": 44}, 8: {"1": 36, "X": 34, "2": 30},
                  11: {"1": 80, "X": 12, "2": 8}, 3: {"1": 10, "X": 15, "2": 75}})
        pred = _pred(m)
        partidos = {p["num"]: p for p in pred["partidos"]}
        boletos = ["1 1 1 1 1 1 1 12 1 1 1X 1 1 1", "1X2 1 2 1 1 2 1 12 12 1 1 1 1 12", "1 1 X2 1 1 2 1 12 1 1 1X 1 1 1",
                   "1 1 2 1 1 2 1 1 1 1 1 1 1 1", "1X 1X 2 1X 1 X2 1 1X2 1 1 1 1 1 1X"]
        casos = [[{"num": k, "mercado": m[k], "respaldo": m[k], "signos": s} for k, s in zip(range(1, 15), b.split())] for b in boletos]
        guion = self._funcion() + "\nconst casos = " + json.dumps(casos) + ";\n" + (
            "console.log(JSON.stringify(casos.map(c => { const r = calcularAvisoEmpates(c, []); "
            "return [r.esperadas, r.fuera, r.alerta, r.sinX, r.cambio && [r.cambio.entra, r.cambio.donante, r.cambio.sale, r.cambio.p14Antes, r.cambio.p14Despues]]; })));\n"
            "const p = casos[0].map(c => ({...c})); p[5] = {num: 6, mercado: {'1': 50, 'X': 20}, respaldo: null, signos: '1'};\n"
            "const r = calcularAvisoEmpates(p, []); console.log(JSON.stringify([r.conProbabilidad, r.completa]));\n"
            "const q = casos[0].map(c => ({...c})); q[13].signos = '';\n"
            "const s = calcularAvisoEmpates(q, []); console.log(JSON.stringify([s.marcadas, s.completa, s.cambio]));\n"
            "const e = calcularAvisoEmpates(casos[1], [2, 3, 4, 5, 6, 7, 8, 9]); console.log(JSON.stringify([e.cambio.elige8Antes, e.cambio.elige8Despues]));\n")
        salida = subprocess.run([node, "-e", guion], capture_output=True, text=True, timeout=60)
        self.assertEqual(salida.returncode, 0, salida.stderr)
        lineas = [json.loads(x) for x in salida.stdout.strip().splitlines()]
        for boleto, (esp, fuera, alerta, sin_x, cambio) in zip(boletos, lineas[0]):
            signos = rb.normalizar_signos(boleto.split())
            px = {k: rb.probs_mercado(partidos[k])[0]["X"] for k in partidos}
            fuera_py = sum(v for k, v in px.items() if "X" not in signos[k - 1])
            orden = sorted((k for k in px if "X" not in signos[k - 1]), key=lambda k: px[k], reverse=True)
            c = rb.primer_cambio_de_x(signos, partidos, orden)
            self.assertAlmostEqual(esp, sum(px.values()), places=9, msg=boleto)
            self.assertAlmostEqual(fuera, fuera_py, places=9, msg=boleto)
            self.assertEqual(alerta, fuera_py > 2.25, boleto)
            self.assertEqual(sin_x, orden[:3], boleto)
            if c is None:
                self.assertIsNone(cambio, boleto)
            else:
                self.assertEqual(cambio[:3], [c["partido"], c["donante"], c["signo_que_sale"]], boleto)
                self.assertAlmostEqual(cambio[3], c["p14_antes"], places=12, msg=boleto)
                self.assertAlmostEqual(cambio[4], c["p14_despues"], places=12, msg=boleto)
        self.assertEqual(lineas[1], [13, False])                    # terna a medias: no se mide
        self.assertEqual(lineas[2], [13, False, None])              # jugada incompleta: no se calcula
        self.assertEqual(lineas[3], [2.0, 3.0])                     # el cambio encarece el Elige 8


class SiempreAPor14Tests(unittest.TestCase):
    """Marc, 11/12/2026: 'siempre vamos a por 14', sea cual sea el numero de dobles y
    triples. La pagina coloca las coberturas con la tabla que publica el optimizador."""
    PROBS = ([{"1": 0.36, "X": 0.30, "2": 0.34}, {"1": 0.44, "X": 0.43, "2": 0.13}, {"1": 0.40, "X": 0.30, "2": 0.30},
              {"1": 0.28, "X": 0.28, "2": 0.44}, {"1": 0.50, "X": 0.27, "2": 0.23}]
             + [{"1": 0.70 - 0.01 * i, "X": 0.20, "2": 0.10 + 0.01 * i} for i in range(9)])

    def _p14(self, signos):
        v = 1.0
        for s, q in zip(signos.split(), self.PROBS):
            v *= sum(q[x] for x in s)
        return v

    def test_cada_estructura_es_la_de_mas_probabilidad_de_14(self):
        from itertools import combinations
        tabla = pub.boletos_por_estructura(self.PROBS, max_triples=2, max_dobles=3)
        self.assertEqual(len(tabla), 12)
        orden = [sorted(q, key=lambda s: -q[s]) for q in self.PROBS]
        for t in range(3):
            for d in range(4):
                mejor = 0.0
                for T in combinations(range(14), t):
                    for D in combinations([i for i in range(14) if i not in T], d):
                        v = 1.0
                        for i, q in enumerate(self.PROBS):
                            v *= 1.0 if i in T else q[orden[i][0]] + q[orden[i][1]] if i in D else q[orden[i][0]]
                        mejor = max(mejor, v)
                fila = tabla[f"{t}T+{d}D"]
                signos = fila["signos"].split()
                self.assertEqual((sum(len(s) == 3 for s in signos), sum(len(s) == 2 for s in signos)), (t, d))
                self.assertAlmostEqual(self._p14(fila["signos"]), mejor, places=12)
                self.assertAlmostEqual(fila["P14"], mejor, places=6)

    def test_el_doble_va_al_44_43_antes_que_al_40_30_30_y_el_empate_lo_decide_el_consenso(self):
        tabla = pub.boletos_por_estructura(self.PROBS)
        self.assertEqual(tabla["0T+1D"]["signos"].split()[1], "1X")           # P2 (44/43/13) rinde mas de doble
        des = [{"1": 0.27, "X": 0.31, "2": 0.42}] * 14
        self.assertEqual(pub.boletos_por_estructura(self.PROBS)["0T+4D"]["signos"].split()[3], "12")
        self.assertEqual(pub.boletos_por_estructura(self.PROBS, des)["0T+4D"]["signos"].split()[3], "X2")
        self.assertEqual(pub.boletos_por_estructura(self.PROBS[:13]), {})

    def test_la_pagina_usa_esa_tabla_antes_que_el_reparto_del_motor(self):
        html = (ROOT / "clasica.html").read_text(encoding="utf-8")
        self.assertIn("function boletoPor14(triples, dobles)", html)
        self.assertIn("meta_14?.por_estructura", html)
        plan = html[html.index("function planAssignments("):html.index("function computeAssignments(")]
        self.assertLess(plan.index("if (por14) {"), plan.index("} else if (esElPublicado) {"))
        self.assertIn("const esElPublicado = !por14 &&", plan)
        self.assertIn("boletoPor14(Number(meta14Inicial.triples), Number(meta14Inicial.dobles))", html)
