"""Capturas fechadas del mercado (auditoria 09/12/2026)."""
import sys
import tempfile
import unittest
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import capturas_mercado as cm


def _bloque(real1=76, jornada=28):
    return {"jornada": jornada, "partidos": [
        {"numero": 1, "local": "A", "visitante": "B", "probabilidad_1": 84.0,
         "fuentes_detalle": {"tecnicos": {"1": 76, "X": 16, "2": 8}, "quinielista": {"1": 96, "X": 3, "2": 1},
                             "lae": {"1": 88, "X": 7, "2": 5}, "real": {"1": real1, "X": 16, "2": 100 - 16 - real1}}},
        {"numero": 15, "local": "C", "visitante": "D", "fuentes_detalle": {"real": {"1": 1, "X": 1, "2": 1}}},
        {"numero": 2, "local": "E", "visitante": "F"},
    ]}


class CapturasTests(unittest.TestCase):
    def test_temporada(self):
        self.assertEqual(cm.temporada_de(datetime(2026, 12, 9, tzinfo=timezone.utc)), "2026_2027")
        self.assertEqual(cm.temporada_de(datetime(2027, 7, 31, tzinfo=timezone.utc)), "2026_2027")
        self.assertEqual(cm.temporada_de(datetime(2027, 8, 1, tzinfo=timezone.utc)), "2027_2028")

    def test_guarda_sin_mezclar_y_solo_si_cambia(self):
        with tempfile.TemporaryDirectory() as d:
            t1 = datetime(2026, 12, 8, 10, 0, tzinfo=timezone.utc)
            t2 = datetime(2026, 12, 8, 15, 0, tzinfo=timezone.utc)
            t3 = datetime(2026, 12, 8, 19, 0, tzinfo=timezone.utc)
            self.assertEqual(cm.registrar_captura(_bloque(), t1, d), "nueva")
            self.assertEqual(cm.registrar_captura(_bloque(), t2, d), "sin_cambios")
            self.assertEqual(cm.registrar_captura(_bloque(real1=70), t3, d), "nueva")
            c = cm.captura_al_corte("2026_2027", 28, datetime(2026, 12, 8, 17, 45, tzinfo=timezone.utc), d)
            self.assertEqual(c["capturado_en"], t1.isoformat())
            p = c["partidos"]
            self.assertEqual(len(p), 1)  # el pleno y el partido sin desglose no entran
            self.assertEqual(p[0]["real"]["1"], 76.0)
            self.assertEqual(p[0]["lae"]["1"], 88.0)
            self.assertNotIn("probabilidad_1", p[0])
            self.assertEqual(cm.captura_al_corte("2026_2027", 28, "2026-12-08T20:00:00+00:00", d)["partidos"][0]["real"]["1"], 70.0)
            self.assertIsNone(cm.captura_al_corte("2026_2027", 28, "2026-12-08T09:00:00+00:00", d))
            self.assertIsNone(cm.captura_al_corte("2026_2027", 29, t3, d))

    def test_lectura_parcial_no_tapa_la_ultima_cuota(self):
        with tempfile.TemporaryDirectory() as d:
            t1 = datetime(2026, 12, 8, 10, 0, tzinfo=timezone.utc)
            t2 = datetime(2026, 12, 8, 12, 0, tzinfo=timezone.utc)
            cm.registrar_captura(_bloque(), t1, d)
            solo_lae = {"jornada": 28, "partidos": [{"numero": 1, "local": "A", "visitante": "B",
                        "fuentes_detalle": {"lae": {"1": 80, "X": 12, "2": 8}}}]}
            self.assertEqual(cm.registrar_captura(solo_lae, t2, d), "nueva")
            real = cm.ternas_al_corte("2026_2027", 28, datetime(2026, 12, 8, 13, 0), "real", d)
            self.assertEqual(real[1]["terna"]["1"], 76.0)
            self.assertEqual(real[1]["capturado_en"], t1.isoformat())
            self.assertEqual(cm.ternas_al_corte("2026_2027", 28, t2, "lae", d)[1]["terna"]["1"], 80.0)

    def test_ternas_absurdas_y_fraccion_de_segundo(self):
        self.assertIsNone(cm._terna({"1": 101, "X": -5, "2": 4}))
        self.assertIsNone(cm._terna({"1": float("inf"), "X": 0, "2": 0}))
        with tempfile.TemporaryDirectory() as d:
            t = datetime(2026, 12, 8, 10, 0, 0, 900000, tzinfo=timezone.utc)
            cm.registrar_captura(_bloque(), t, d)
            self.assertIsNone(cm.captura_al_corte("2026_2027", 28, t.replace(microsecond=500000), d))

    def test_sin_datos(self):
        with tempfile.TemporaryDirectory() as d:
            self.assertEqual(cm.registrar_captura({}, None, d), "sin_datos")
            self.assertEqual(cm.registrar_captura({"jornada": 3, "partidos": [{"numero": 1}]}, None, d), "sin_datos")
            self.assertEqual(list(Path(d).iterdir()), [])


def _completo(brentford=56, jornada=32, origen=None):
    """Catorce casillas; la 4 lleva el 2 que se le diga (56 = serie de siempre, 52 = la otra)."""
    partidos = [{"numero": n, "local": f"L{n}", "visitante": f"V{n}",
                 "fuentes_detalle": {"real": {"1": 50, "X": 25, "2": 25}}} for n in range(1, 15)]
    partidos[3]["fuentes_detalle"]["real"] = {"1": 100 - 23 - brentford, "X": 23, "2": brentford}
    bloque = {"jornada": jornada, "partidos": partidos}
    if origen:
        bloque["origen"] = origen
    return bloque


class EstabilidadTests(unittest.TestCase):
    """Revision de Codex del 23/12/2026: la columna de cuotas salta a otra serie y vuelve."""
    HORA = lambda self, h, m=0: datetime(2026, 12, 23, h, m, tzinfo=timezone.utc)

    def test_la_captura_guarda_de_donde_venia_y_no_cuenta_como_cambio(self):
        with tempfile.TemporaryDirectory() as d:
            origen = {"modificado": {"betfair": "2026-12-23T11:57:17+00:00"}, "real_decimales": {"4": [20.93, 23.17, 55.9]},
                      "respuesta": {"cf-cache-status": "HIT", "age": "336"}}
            self.assertEqual(cm.registrar_captura(_completo(origen=origen), self.HORA(12), d), "nueva")
            otro = dict(origen, modificado={"betfair": "2026-12-23T12:20:00+00:00"})
            self.assertEqual(cm.registrar_captura(_completo(origen=otro), self.HORA(12, 30), d), "sin_cambios")
            guardada = cm._capturas("2026_2027", 32, d)
            self.assertEqual(len(guardada), 1)
            self.assertEqual(guardada[0]["origen"]["respuesta"]["cf-cache-status"], "HIT")
            self.assertEqual(guardada[0]["origen"]["real_decimales"]["4"], [20.93, 23.17, 55.9])

    def test_salto_y_valoracion_con_la_misma_captura(self):
        with tempfile.TemporaryDirectory() as d:
            for hora, brentford in ((9, 56), (10, 44), (11, 56)):
                cm.registrar_captura(_completo(brentford), self.HORA(hora), d)
            capturas = cm._capturas("2026_2027", 32, d)
            self.assertEqual(cm.salto(capturas[0], capturas[1]), 24.0)
            fijo2 = ["1"] * 3 + ["2"] + ["1"] * 10
            doble = ["1"] * 3 + ["X2"] + ["1"] * 10
            filas = cm.valorar_boletos(capturas, {"fijo": fijo2, "doble": doble})
            self.assertEqual([f["salto"] for f in filas], [None, 24.0, 24.0])
            # cada boleto se mide con la captura de su fila: el 14 del fijo baja con el 44 y vuelve
            self.assertAlmostEqual(filas[0]["valores"]["fijo"]["p14"], 0.56 * 0.5 ** 13)
            self.assertAlmostEqual(filas[1]["valores"]["fijo"]["p14"], 0.44 * 0.5 ** 13)
            self.assertAlmostEqual(filas[2]["valores"]["doble"]["p14"], 0.79 * 0.5 ** 13)
            p14, p13 = cm.aciertos_del_boleto(fijo2, cm.probabilidades_de(capturas[0]))
            self.assertAlmostEqual(p13, p14 + 0.44 * 0.5 ** 13 + 13 * 0.5 * 0.56 * 0.5 ** 12)
            est = cm.estabilidad_del_orden(filas)
            self.assertEqual((est["capturas"], est["ordenes_distintos"], est["primero_en_solitario"]["doble"]), (3, 1, 3))
            self.assertEqual((est["primero_compartido"]["doble"], est["primero_en_solitario"]["fijo"]), (0, 0))
            self.assertEqual(est["pares"]["doble > fijo"], {"veces": 3, "al_reves": 0, "iguales": 0})

    def test_dos_boletos_iguales_comparten_el_primer_puesto(self):
        """Codex, 23/12/2026: 'claude/referencia' y 'web/matematico' eran el mismo boleto y el
        recuento daba las 98 primeras posiciones al que iba antes por orden alfabetico."""
        with tempfile.TemporaryDirectory() as d:
            for hora, brentford in ((9, 56), (10, 44), (11, 55)):
                cm.registrar_captura(_completo(brentford), self.HORA(hora), d)
            capturas = cm._capturas("2026_2027", 32, d)
            doble = ["1"] * 3 + ["X2"] + ["1"] * 10
            boletos = {"claude/referencia": doble, "web/matematico": ["1"] * 3 + ["2X"] + ["1"] * 10,
                       "otro": ["1"] * 3 + ["2"] + ["1"] * 10}
            filas = cm.valorar_boletos(capturas, boletos)
            self.assertEqual(filas[0]["puestos"], [["claude/referencia", "web/matematico"], ["otro"]])
            est = cm.estabilidad_del_orden(filas, boletos)
            self.assertEqual(est["boletos_identicos"], [["claude/referencia", "web/matematico"]])
            self.assertEqual(est["primero_en_solitario"], {"claude/referencia": 0, "otro": 0, "web/matematico": 0})
            self.assertEqual(est["primero_compartido"], {"claude/referencia": 3, "otro": 0, "web/matematico": 3})
            self.assertEqual(est["pares"]["claude/referencia > web/matematico"], {"veces": 0, "al_reves": 0, "iguales": 3})
            self.assertEqual(est["ordenes_distintos"], 1)

    def test_empate_entre_boletos_distintos_es_compartido_pero_no_identico(self):
        self.assertEqual(cm.puestos_de({"a": 0.2, "b": 0.2, "c": 0.3}), [["c"], ["a", "b"]])
        self.assertEqual(cm.boletos_identicos({"a": ["1"] * 14, "b": ["X"] * 14}), [])

    def test_aviso_solo_cuando_salta_o_retrocede(self):
        with tempfile.TemporaryDirectory() as d:
            cm.registrar_captura(_completo(56), self.HORA(9), d)
            cm.registrar_captura(_completo(55), self.HORA(10), d)
            self.assertIsNone(cm.aviso_de_estabilidad("2026_2027", 32, directorio=d))
            cm.registrar_captura(_completo(44), self.HORA(11), d)
            aviso = cm.aviso_de_estabilidad("2026_2027", 32, directorio=d)
            self.assertEqual((aviso["salto"], aviso["retrocede"], aviso["saltos_recientes"]), (22.0, False, 1))
            self.assertIn("salta 22 puntos", aviso["texto"])
            # con el corte antes del salto no hay aviso: no se mira lo que vino despues
            self.assertIsNone(cm.aviso_de_estabilidad("2026_2027", 32, corte=self.HORA(10, 30), directorio=d))
        with tempfile.TemporaryDirectory() as d:
            nueva = {"modificado": {"betfair": "2026-12-23T11:00:00+00:00"}}
            vieja = {"modificado": {"betfair": "2026-12-22T17:30:00+00:00"}}
            cm.registrar_captura(_completo(56, origen=nueva), self.HORA(11, 5), d)
            cm.registrar_captura(_completo(55, origen=vieja), self.HORA(11, 30), d)
            aviso = cm.aviso_de_estabilidad("2026_2027", 32, directorio=d)
            self.assertTrue(aviso["retrocede"])
            self.assertIn("MAS ANTIGUAS", aviso["texto"])

    def test_captura_incompleta_no_se_valora(self):
        self.assertIsNone(cm.probabilidades_de({"partidos": [{"num": 1, "real": {"1": 50.0, "X": 25.0, "2": 25.0}}]}))
        self.assertEqual(cm.valorar_boletos([{"capturado_en": "x", "partidos": []}], {"a": ["1"] * 14}), [])


if __name__ == "__main__":
    unittest.main()
