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
        snap = {"refrescado_en": "2026-12-12T11:00:00+00:00", "primer_partido_utc": "2026-12-12T13:00:00+00:00",
                "prediccion": {"optimizador_boleto": {"meta_14": {"signos": ["1"] * 14, "fuente_probabilidad": "cuotas"}}}}
        self.assertEqual(mm.referencia_de_foto(snap), (["1"] * 14, "prospectiva", "cuotas"))
        self.assertEqual(mm.referencia_de_foto({"prediccion": {"partidos": []}}), (None, None, None))



class SelladoAntesDelCorteTests(unittest.TestCase):
    """Auditoria de Codex 11/12/2026: el sellado tiene que constar antes del corte."""
    FOTO = {"jornada": 29, "primer_partido_utc": "2026-12-12T13:00:00+00:00", "cierre_ventas_utc": "2026-12-12T12:00:00+00:00"}

    def test_antes_despues_y_sin_dato(self):
        import marcador_meta_14 as mm
        self.assertTrue(mm.sellado_antes_del_corte({"validado_en": "2026-12-12T10:30:00+00:00"}, self.FOTO))
        self.assertFalse(mm.sellado_antes_del_corte({"validado_en": "2026-12-12T12:30:00+00:00"}, self.FOTO))  # entre cierre y partido
        self.assertIsNone(mm.sellado_antes_del_corte({}, self.FOTO))
        self.assertIsNone(mm.sellado_antes_del_corte({"validado_en": "2026-12-12T10:30:00+00:00"}, {}))


if __name__ == "__main__":
    unittest.main()


class FijosAvisadosTests(unittest.TestCase):
    def test_salva_y_cuesta(self):
        import marcador_meta_14 as mm
        snap = {"prediccion": {"optimizador_boleto": {"meta_14": {"fijos": [
            {"num": 3, "fijo": "1", "senales": ["El fijo ha ganado 1 de sus 5 partidos europeos"],
             "senales_r15": ["El fijo ha ganado 1 de sus 5 partidos europeos"], "signo_a_cubrir": "X",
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
        self.assertEqual([f["aviso_europeo"] for f in filas], [True, False, False])
        self.assertEqual(r["avisados"], {"fijos": 2, "cayeron": 1, "con_cambio_posible": 2, "cambio_salva": 1, "cambio_cuesta": 2})
        self.assertEqual(r["avisados_por_europa"]["fijos"], 1)
        self.assertEqual(r["sin_aviso"], {"fijos": 1, "cayeron": 1, "con_cambio_posible": 0, "cambio_salva": 0, "cambio_cuesta": 0})


class AuditoriaCodexTests(unittest.TestCase):
    META = {"prediccion": {"optimizador_boleto": {"meta_14": {"signos": ["1"] * 14}}}}

    def test_prospectiva_solo_si_la_foto_es_anterior_al_primer_partido(self):
        antes = {**self.META, "refrescado_en": "2026-12-12T11:00:00+00:00", "primer_partido_utc": "2026-12-12T13:00:00+00:00"}
        self.assertEqual(mm.referencia_de_foto(antes)[1], "prospectiva")
        self.assertEqual(mm.minutos_antes_del_inicio(antes), 120.0)
        despues = {**antes, "refrescado_en": "2026-12-12T13:05:00+00:00"}
        self.assertNotEqual(mm.referencia_de_foto(despues)[1], "prospectiva")
        sin_hora = {**self.META, "primer_partido_utc": "2026-12-12T13:00:00+00:00"}
        self.assertNotEqual(mm.referencia_de_foto(sin_hora)[1], "prospectiva")
        a_mano = {**antes, "sobrescrito_tras_congelar": True}
        self.assertEqual(mm.referencia_de_foto(a_mano), (None, None, None))  # ni prospectiva ni historia

    def test_el_margen_se_mide_contra_el_cierre_de_ventas(self):
        snap = {**self.META, "refrescado_en": "2026-12-12T12:20:00+00:00", "primer_partido_utc": "2026-12-12T13:00:00+00:00",
                "cierre_ventas_utc": "2026-12-12T12:00:00+00:00"}
        self.assertEqual(mm.minutos_antes_del_inicio(snap), -20.0)   # antes del partido pero con la venta cerrada
        self.assertNotEqual(mm.referencia_de_foto(snap)[1], "prospectiva")
        self.assertEqual(mm.referencia_de_foto({**snap, "refrescado_en": "2026-12-12T11:00:00+00:00"})[1], "prospectiva")

    def test_calendario_movido_no_convierte_la_foto_en_prospectiva(self):
        # La foto se rehizo a las 13:05; el calendario actual dice que el primer partido es al dia siguiente.
        snap = {**self.META, "refrescado_en": "2026-12-12T13:05:00+00:00", "primer_partido_utc": "2026-12-12T13:00:00+00:00"}
        jornada = {"partidos": [{"fecha": "2026-12-13", "hora": "14:00"}]}
        self.assertNotEqual(mm.referencia_de_foto(snap, jornada)[1], "prospectiva")

    def test_un_solo_cambio_por_jornada(self):
        base = {"avisado": True, "aviso_europeo": True, "cayo": True, "signo_a_cubrir": "X", "donante": 6, "signo_que_sale": "X"}
        fijos = [{**base, "num": 3, "p14_despues": 0.004, "salva": False, "cuesta": True},
                 {**base, "num": 5, "p14_despues": 0.004, "salva": False, "cuesta": True},
                 {**base, "num": 8, "p14_despues": 0.003, "salva": True, "cuesta": True, "aviso_europeo": False}]
        e = mm.cambio_elegido(fijos, solo_r15=True)
        self.assertEqual((e["num"], e["resultado"]), (3, "pierde"))
        r = mm.resumen_avisados([{"fijos_avisados": fijos, "cambio_elegido": mm.cambio_elegido(fijos, False), "cambio_elegido_r15": e}])
        self.assertEqual(r["un_cambio_por_jornada_r15"], {"jornadas": 1, "gana": 0, "pierde": 1, "empate": 0})
        self.assertEqual(r["avisados"]["cambio_cuesta"], 3)  # el recuento por aviso sigue, pero no es la vara de medir
        self.assertIsNone(mm.cambio_elegido([{"num": 9, "avisado": False, "aviso_europeo": False}], False))
