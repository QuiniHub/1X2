"""Lo que se aprende de una jornada cerrada con el contexto guardado antes del cierre (22/12/2026)."""
import json
import sys
import tempfile
import unittest
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import aprendizaje_contexto as ac  # noqa: E402

Q = {"1": 0.6, "X": 0.22, "2": 0.18}
CONTRA = {"id": "cinco_sin_ganar", "lado": "local", "a_favor_de": ["X", "2"], "en_contra_de": ["1"]}
A_FAVOR = {"id": "invicto_en_su_campo", "lado": "local", "a_favor_de": ["1", "X"], "en_contra_de": ["2"]}
NEUTRA = {"id": "banquillo_nuevo", "lado": "local", "a_favor_de": [], "en_contra_de": []}


def partido(n, senales=(), q=Q):
    return {"partido": f"Local{n} - Visitante{n}", "local": f"Local{n}", "visitante": f"Visitante{n}", "cuotas": q,
            "favorito": {"signo": "1" if q["1"] >= q["2"] else "2", "p": max(q["1"], q["2"])}, "senales": list(senales), "desconocido": ["algo"]}


def contexto(senales=None, boletos=True):
    senales = senales or {}
    c = {"jornada": 32, "foto_tomada_en": "2026-12-25T10:00:00+00:00", "cierre": "2026-12-26T11:30:00+00:00", "hipotesis_version": "2026-12-22",
         "partidos": {str(n): partido(n, senales.get(n, ())) for n in range(1, 15)}}
    if boletos:
        c["boletos"] = {"por_estructura": {"0T+1D": {"solo_cuotas": {"signos": ["1X"] + ["1"] * 13, "p14": 0.001},
                                                    "experimental": {"signos": ["1", "1X"] + ["1"] * 12, "p14": 0.001}, "se_apartan_en": [1, 2]}}}
    return c


OFICIALES = ["1", "X", "2"] + ["1"] * 11        # el favorito cae en el 2 (empate) y en el 3 (derrota)


class PartidoTest(unittest.TestCase):
    def test_el_papel_de_una_senal_se_mide_contra_el_favorito(self):
        self.assertEqual(ac.papel_de(CONTRA, "1"), "contra_el_favorito")
        self.assertEqual(ac.papel_de(CONTRA, "2"), "a_favor_del_favorito")
        self.assertEqual(ac.papel_de(A_FAVOR, "1"), "a_favor_del_favorito")
        self.assertEqual(ac.papel_de(NEUTRA, "1"), "sin_direccion")

    def test_distingue_el_empate_de_la_derrota(self):
        gano, empato, perdio = (ac.evaluar_partido(1, partido(1, [CONTRA, NEUTRA]), o) for o in ("1", "X", "2"))
        self.assertEqual((gano["favorito_gano"], gano["fallo_por"]), (True, None))
        self.assertEqual((empato["favorito_gano"], empato["fallo_por"]), (False, "empate"))
        self.assertEqual((perdio["favorito_gano"], perdio["fallo_por"]), (False, "derrota"))
        self.assertEqual(gano["avisos_contra_el_favorito"], 1)
        self.assertEqual(gano["senales"][0], {"id": "cinco_sin_ganar", "lado": "local", "causa": "resultados", "certeza": "hecho_comprobado",
                                              "papel": "contra_el_favorito", "salio_lo_que_apuntaba": False, "esperado": 0.4})
        self.assertEqual(gano["senales"][1], {"id": "banquillo_nuevo", "lado": "local", "causa": "banquillo", "certeza": "hecho_comprobado",
                                              "papel": "sin_direccion"})
        self.assertTrue(empato["senales"][0]["salio_lo_que_apuntaba"])
        ausencia = ac.evaluar_partido(1, partido(1, [dict(CONTRA, id="ausencias_de_peso")]), "1")["senales"][0]
        self.assertEqual((ausencia["causa"], ausencia["certeza"]), ("ausencias", "vista_en_el_ultimo_partido_sin_confirmar_para_este"))

    def test_dos_senales_del_mismo_hecho_son_un_solo_aviso(self):
        """Codex 22/12/2026: sin ganar en su campo y cinco sin ganar salen de los mismos resultados."""
        f = ac.evaluar_partido(1, partido(1, [CONTRA, dict(CONTRA, id="sin_ganar_en_su_campo"), dict(CONTRA, id="poco_descanso")]), "X")
        self.assertEqual((f["avisos_contra_el_favorito"], f["causas_contra_el_favorito"]), (3, 2))
        j = {"partidos": [f], "boletos": {}}
        causas = ac.acumular([j])["causas"]
        self.assertEqual({k: v["apariciones"] for k, v in causas.items()}, {"resultados|contra_el_favorito": 1, "desgaste|contra_el_favorito": 1})

    def test_sin_cuotas_o_sin_resultado_no_hay_fila(self):
        self.assertIsNone(ac.evaluar_partido(1, {"partido": "A - B"}, "1"))
        self.assertIsNone(ac.evaluar_partido(1, partido(1), "Pendiente"))


class JornadaTest(unittest.TestCase):
    def setUp(self):
        self.j = ac.evaluar_jornada(contexto({2: [CONTRA], 4: [CONTRA], 5: [A_FAVOR]}), OFICIALES, sellado=["1", "1X"] + ["1"] * 12)

    def test_cuenta_los_favoritos_caidos_los_avisados_y_las_falsas_alarmas(self):
        j = self.j
        self.assertEqual((j["favoritos"], j["favoritos_que_fallaron"], j["por_empate"], j["por_derrota"]), (14, 2, 1, 1))
        self.assertEqual(j["esperado_que_fallaran"], 5.6)                 # 14 favoritos al 60 %
        self.assertEqual(j["caidos_sin_ningun_aviso"], 1)                 # el 3 cayo sin que nada lo avisara
        self.assertEqual(j["avisados_que_ganaron"], 1)                    # el 4 tenia aviso y gano: falsa alarma
        self.assertEqual(j["origen"], "registrado_antes_del_cierre")

    def test_compara_los_tres_boletos_con_la_misma_estructura(self):
        b = self.j["boletos"]["0T+1D"]
        self.assertEqual((b["solo_cuotas"]["aciertos"], b["experimental"]["aciertos"], b["sellado"]["aciertos"]), (12, 13, 13))
        self.assertEqual((b["solo_cuotas"]["sorpresas_cubiertas"], b["experimental"]["sorpresas_cubiertas"], b["solo_cuotas"]["sorpresas"]), (0, 1, 2))
        self.assertFalse(b["experimental"]["catorce"])
        self.assertAlmostEqual(b["solo_cuotas"]["p14_antes_del_cierre"], round(0.82 * 0.6 ** 13, 6))
        self.assertEqual(self.j["sellado"]["estructura"], "0T+1D")

    def test_un_sellado_de_otra_estructura_no_se_compara_en_esa_fila(self):
        j = ac.evaluar_jornada(contexto(), OFICIALES, sellado=["1X2", "1X"] + ["1"] * 12)
        self.assertNotIn("sellado", j["boletos"]["0T+1D"])
        self.assertEqual((j["sellado"]["estructura"], j["sellado"]["aciertos"]), ("1T+1D", 13))

    def test_la_tabla_por_senal_cuenta_tambien_cuando_el_favorito_gano(self):
        a = ac.acumular([self.j, self.j])
        fila = a["senales"]["cinco_sin_ganar|contra_el_favorito"]
        self.assertEqual((fila["apariciones"], fila["favorito_gano"], fila["favorito_empato"], fila["favorito_perdio"]), (4, 2, 2, 0))
        self.assertEqual((fila["salio_lo_que_apuntaba"], fila["esperado_que_saliera"], fila["esperado_que_ganara"]), (2, 1.6, 2.4))
        self.assertFalse(fila["llega_al_minimo_para_mirarla"])            # cuatro apariciones no dicen nada
        self.assertEqual(a["senales"]["todos_los_favoritos"]["apariciones"], 28)
        self.assertEqual(a["senales"]["sin_ningun_aviso_contra_el_favorito"]["apariciones"], 24)
        self.assertEqual(a["senales"]["sin_ningun_aviso_contra_el_favorito"]["favorito_perdio"], 2)
        b = a["boletos"]["0T+1D"]
        self.assertEqual((b["jornadas"], b["aciertos_solo_cuotas"], b["aciertos_experimental"], b["aciertos_sellado"], b["jornadas_con_sellado"]), (2, 24, 26, 26, 2))
        self.assertEqual((b["sorpresas"], b["sorpresas_cubiertas_solo_cuotas"], b["sorpresas_cubiertas_experimental"]), (4, 0, 2))

    def test_treinta_apariciones_solo_permiten_empezar_a_mirar(self):
        a = ac.acumular([self.j] * 15)
        self.assertTrue(a["senales"]["cinco_sin_ganar|contra_el_favorito"]["llega_al_minimo_para_mirarla"])
        self.assertEqual(ac.MINIMO_APARICIONES, 30)
        self.assertNotIn("se_puede_valorar", a["senales"]["cinco_sin_ganar|contra_el_favorito"])


def _jornada(numero, aciertos, apariciones=10, ident="cinco_sin_ganar", esperado=0.4):
    """Una jornada con 'apariciones' de una senal que apuntaba a algo al 40 % y salio 'aciertos' veces."""
    senal = lambda salio: {"id": ident, "lado": "local", "causa": "resultados", "certeza": "hecho_comprobado", "papel": "contra_el_favorito",
                           "salio_lo_que_apuntaba": salio, "esperado": esperado}
    return {"temporada": "2026_2027", "jornada": numero, "boletos": {},
            "partidos": [{"favorito_gano": k >= aciertos, "fallo_por": None if k >= aciertos else "empate", "p_favorito": 0.6,
                          "avisos_contra_el_favorito": 1, "senales": [senal(k < aciertos)]} for k in range(apariciones)]}


class ComparacionesMultiplesTest(unittest.TestCase):
    """Codex 22/12/2026: 18 hipotesis a la vez; 30 apariciones no aprueban nada."""
    DIRECCIONALES = sorted(i for i, (efecto, _) in __import__("contexto_partidos").HIPOTESIS.items() if efecto != "sin_direccion")

    def _estado(self, jornadas, ident="cinco_sin_ganar"):
        return ac.evaluar_hipotesis(jornadas, self.DIRECCIONALES)["por_hipotesis"][ident]

    def test_son_catorce_hipotesis_con_direccion_y_todas_tienen_fila(self):
        h = ac.evaluar_hipotesis([], self.DIRECCIONALES)
        self.assertEqual((h["hipotesis_con_direccion"], len(h["por_hipotesis"])), (14, 14))
        self.assertEqual({f["estado"] for f in h["por_hipotesis"].values()}, {"pocos_datos"})

    def test_la_cuenta_exacta_y_el_reparto_de_la_exigencia(self):
        self.assertAlmostEqual(ac.cola_superior([0.5, 0.5], 2), 0.25)
        self.assertAlmostEqual(ac.cola_superior([0.5, 0.2], 1), 0.6)
        self.assertAlmostEqual(ac.cola_superior([0.3] * 5, 0), 1.0)
        h = ac.holm({"a": 0.001, "b": 0.004, "c": 0.2}, 14)
        self.assertEqual([h[k][1] for k in "abc"], [True, False, False])        # b pasaria sola al 5 %, no entre catorce
        self.assertAlmostEqual(h["a"][0], 0.05 / 14)
        self.assertAlmostEqual(h["b"][0], 0.05 / 13)
        self.assertEqual(ac.holm({"a": 0.2, "b": 0.0001}, 14)["a"][1], False)

    def test_pocas_apariciones_no_dicen_nada_aunque_acierten_todas(self):
        f = self._estado([_jornada(1, 10), _jornada(2, 10)])                    # 20 de 20
        self.assertEqual((f["estado"], f["llega_al_minimo_para_mirarla"], f["contraste"]), ("pocos_datos", False, None))

    def test_treinta_apariciones_que_salen_como_decian_las_cuotas_no_son_indicio(self):
        f = self._estado([_jornada(k, 4) for k in (1, 2, 3)])                   # 12 de 30, lo esperado
        self.assertEqual((f["estado"], f["apariciones"], f["esperado_por_cuotas"]), ("sin_indicio", 30, 12.0))
        self.assertFalse(f["contraste"]["pasa"])

    def test_lo_que_pasaria_mirando_una_sola_no_pasa_mirando_catorce(self):
        f = self._estado([_jornada(1, 6), _jornada(2, 6), _jornada(3, 6)])      # 18 de 30 al 40 %: p de 0,02, pero hay catorce
        self.assertLess(f["contraste"]["p_valor"], 0.05)
        self.assertGreater(f["contraste"]["p_valor"], f["contraste"]["umbral_corregido"])
        self.assertEqual(f["estado"], "sin_indicio")

    def test_un_indicio_tiene_que_repetirse_despues(self):
        fuerte = [_jornada(k, 9) for k in (1, 2, 3)]                            # 27 de 30
        f = self._estado(fuerte)
        self.assertEqual(f["estado"], "indicio_pendiente_de_confirmar")
        self.assertEqual((f["fuera_de_muestra"]["detectado_en"]["jornada"], f["fuera_de_muestra"]["apariciones_posteriores"]), (3, 0))
        f = self._estado(fuerte + [_jornada(4, 9), _jornada(5, 9)])             # 18 de 20 nuevas: aun pocas
        self.assertEqual((f["estado"], f["fuera_de_muestra"]["apariciones_posteriores"]), ("indicio_pendiente_de_confirmar", 20))
        f = self._estado(fuerte + [_jornada(k, 4) for k in (4, 5, 6)])          # despues sale como las cuotas: era azar
        self.assertEqual((f["estado"], f["fuera_de_muestra"]["salio_lo_que_apuntaba"]), ("no_confirmado", 12))
        f = self._estado(fuerte + [_jornada(k, 9) for k in (4, 5, 6)])
        self.assertEqual(f["estado"], "confirmado_fuera_de_muestra")
        self.assertEqual(f["fuera_de_muestra"]["detectado_en"]["jornada"], 3)   # la fecha del indicio no se mueve

    def test_ningun_estado_cambia_nada_por_si_solo(self):
        h = ac.evaluar_hipotesis([_jornada(k, 9) for k in range(1, 7)], self.DIRECCIONALES)
        self.assertIn("decide Marc", h["aviso"])
        self.assertIn("no se toca el motor hasta demostrar mejoras fuera de muestra", ac.CRITERIO)


class ConstruirTest(unittest.TestCase):
    def _escribir(self, raiz, c, estado="cerrada", oficiales=OFICIALES, equipos=None):
        fotos, jornadas = raiz / "fotos" / "2026_2027", raiz / "jornadas"
        fotos.mkdir(parents=True, exist_ok=True)
        jornadas.mkdir(exist_ok=True)
        (fotos / "jornada_32.json").write_text(json.dumps(c), encoding="utf-8")
        partidos = [{"num": n, "local": (equipos or {}).get(n, f"Local{n}"), "visitante": f"Visitante{n}", "signo_oficial": oficiales[n - 1]} for n in range(1, 15)]
        (jornadas / "jornada_32.json").write_text(json.dumps({"estado": estado, "partidos": partidos}), encoding="utf-8")
        return raiz / "fotos", jornadas

    def test_solo_aprende_de_jornadas_cerradas_con_foto_previa(self):
        ahora = datetime(2026, 12, 29, tzinfo=timezone.utc)
        jugadas = {"jugadas": [{"jornada": 32, "temporada": "2026_2027", "signos": ["1", "1X"] + ["1"] * 12}]}
        marcador = {"jornadas": [{"jornada": 32, "temporada": "2026_2027", "antes_del_cierre": True,
                                  "cambios": [{"num": 3, "saldo": 1, "habria_dado_14": True}, {"num": 5, "saldo": -1}, {"num": 6, "saldo": 0}]}]}
        with tempfile.TemporaryDirectory() as d:
            fotos, jornadas = self._escribir(Path(d), contexto({2: [CONTRA]}))
            s = ac.construir(fotos, jornadas, jugadas, ahora, marcador)
            self.assertEqual((s["jornadas_evaluadas"], s["jornadas_con_contexto_sin_cerrar"]), (1, []))
            j = s["jornadas"][0]
            self.assertEqual((j["temporada"], j["jornada"], j["sellado"]["aciertos"]), ("2026_2027", 32, 13))
            i = j["intercambios_al_mismo_precio"]
            self.assertEqual((i["probados"], i["habrian_mejorado"], i["habrian_empeorado"], i["sin_efecto"], i["habrian_dado_el_14"]), (3, 1, 1, 1, 1))
            self.assertEqual(s["retrospectivo"]["jornadas"], [])
            self.assertIn("30 apariciones", s["criterio"])
            self.assertEqual(s["hipotesis"]["hipotesis_con_direccion"], 14)
            self.assertEqual(s["hipotesis"]["por_hipotesis"]["cinco_sin_ganar"]["estado"], "pocos_datos")
        with tempfile.TemporaryDirectory() as d:                               # sin cerrar: espera
            fotos, jornadas = self._escribir(Path(d), contexto(), estado="abierta")
            s = ac.construir(fotos, jornadas, jugadas, ahora)
            self.assertEqual((s["jornadas_evaluadas"], s["jornadas_con_contexto_sin_cerrar"]), (0, [{"temporada": "2026_2027", "jornada": 32}]))
        with tempfile.TemporaryDirectory() as d:                               # el mismo numero con otros equipos: otra temporada
            fotos, jornadas = self._escribir(Path(d), contexto(), equipos={1: "Otro Equipo"})
            self.assertEqual(ac.construir(fotos, jornadas, jugadas, ahora)["jornadas_evaluadas"], 0)
        with tempfile.TemporaryDirectory() as d:                               # sin sello de 'antes del cierre' no entra
            sin_foto = contexto()
            del sin_foto["foto_tomada_en"]
            fotos, jornadas = self._escribir(Path(d), sin_foto)
            s = ac.construir(fotos, jornadas, jugadas, ahora)
            self.assertEqual((s["jornadas_evaluadas"], s["jornadas_con_contexto_sin_cerrar"]), (0, []))

    def test_los_intercambios_solo_salen_de_un_registro_previo_al_cierre(self):
        m = {"jornadas": [{"jornada": 32, "temporada": "2026_2027", "antes_del_cierre": False, "cambios": [{"saldo": 1}]}]}
        self.assertIsNone(ac.intercambios_de(m, "2026_2027", 32))
        self.assertIsNone(ac.intercambios_de({}, "2026_2027", 32))


if __name__ == "__main__":
    unittest.main()
