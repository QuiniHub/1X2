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
    """Codex 22/12/2026: 18 hipotesis a la vez; 30 apariciones no aprueban nada; y un veredicto
    que se recalcula cada jornada acaba diciendo lo que el azar quiera."""
    DIRECCIONALES = sorted(i for i, (efecto, _) in __import__("contexto_partidos").HIPOTESIS.items() if efecto != "sin_direccion")
    FUERTE = [_jornada(k, 10) for k in (1, 2, 3)]                               # 30 de 30 al 40 %: indicio en la primera mirada

    def _estado(self, jornadas, ident="cinco_sin_ganar"):
        return ac.evaluar_hipotesis(jornadas, self.DIRECCIONALES)["por_hipotesis"][ident]

    def test_son_catorce_hipotesis_con_direccion_y_tres_miradas_fijas(self):
        h = ac.evaluar_hipotesis([], self.DIRECCIONALES)
        self.assertEqual((h["hipotesis_con_direccion"], len(h["por_hipotesis"]), h["miradas_fijadas"]), (14, 14, [30, 60, 120]))
        self.assertEqual(h["umbral_de_cada_mirada"], round(0.05 / (14 * 3), 5))
        self.assertEqual({f["estado"] for f in h["por_hipotesis"].values()}, {"pocos_datos"})

    def test_la_cuenta_exacta(self):
        self.assertAlmostEqual(ac.cola_superior([0.5, 0.5], 2), 0.25)
        self.assertAlmostEqual(ac.cola_superior([0.5, 0.2], 1), 0.6)
        self.assertAlmostEqual(ac.cola_superior([0.3] * 5, 0), 1.0)

    def test_pocas_apariciones_no_dicen_nada_aunque_acierten_todas(self):
        f = self._estado([_jornada(1, 10), _jornada(2, 10)])                    # 20 de 20
        self.assertEqual((f["estado"], f["llega_al_minimo_para_mirarla"], f["miradas"], f["proxima_mirada_a"]), ("pocos_datos", False, [], 30))

    def test_treinta_apariciones_que_salen_como_decian_las_cuotas_no_son_indicio(self):
        f = self._estado([_jornada(k, 4) for k in (1, 2, 3)])                   # 12 de 30, lo esperado
        self.assertEqual((f["estado"], f["apariciones"], f["esperado_por_cuotas"], f["proxima_mirada_a"]), ("sin_indicio", 30, 12.0, 60))
        self.assertEqual(len(f["miradas"]), 1)

    def test_lo_que_pasaria_mirando_una_sola_no_pasa_repartiendo_la_exigencia(self):
        f = self._estado([_jornada(k, 6) for k in (1, 2, 3)])                   # 18 de 30 al 40 %: p de 0,02
        m = f["miradas"][0]
        self.assertLess(m["p_valor"], 0.05)
        self.assertGreater(m["p_valor"], m["umbral"])
        self.assertEqual((f["estado"], m["pasa"]), ("sin_indicio", False))

    def test_solo_se_mira_al_llegar_a_30_60_y_120_y_luego_nunca_mas(self):
        flojas = [_jornada(k, 4) for k in range(1, 7)]                          # 60 apariciones sin nada
        f = self._estado(flojas + [_jornada(7, 10)])                            # 70: una jornada perfecta entre miradas no se mira
        self.assertEqual(([m["mirada_a"] for m in f["miradas"]], f["estado"], f["proxima_mirada_a"]), ([30, 60], "sin_indicio", 120))
        f = self._estado([_jornada(k, 4) for k in range(1, 13)] + [_jornada(k, 10) for k in range(13, 20)])
        self.assertEqual(([m["mirada_a"] for m in f["miradas"]], f["estado"], f["proxima_mirada_a"]),
                         ([30, 60, 120], "sin_indicio_tras_todas_las_miradas", None))   # 70 aciertos seguidos despues ya no se miran

    def test_un_indicio_tiene_que_repetirse_despues_en_una_sola_prueba(self):
        f = self._estado(self.FUERTE)
        self.assertEqual((f["estado"], f["indicio"]["detectado_al_cerrar"]["jornada"]), ("indicio_pendiente_de_confirmar", 3))
        f = self._estado(self.FUERTE + [_jornada(4, 10), _jornada(5, 10)])      # 20 de 20 nuevas: aun no hay veredicto, ni cuenta adelantada
        self.assertEqual((f["estado"], f["confirmacion"]["veredicto"], f["confirmacion"]["apariciones_hasta_ahora"]), ("indicio_pendiente_de_confirmar", None, 20))
        self.assertNotIn("p_valor", f["confirmacion"])
        f = self._estado(self.FUERTE + [_jornada(k, 4) for k in (4, 5, 6)])     # despues sale como las cuotas: era azar
        self.assertEqual((f["estado"], f["confirmacion"]["salio_lo_que_apuntaba"]), ("no_confirmado", 12))
        f = self._estado(self.FUERTE + [_jornada(k, 9) for k in (4, 5, 6)])
        self.assertEqual((f["estado"], f["confirmacion"]["fijado_al_cerrar"]["jornada"]), ("confirmado_fuera_de_muestra", 6))
        self.assertEqual(f["confirmacion"]["muestra"], {"desde": {"temporada": "2026_2027", "jornada": 4}, "hasta": {"temporada": "2026_2027", "jornada": 6}})

    def test_el_caso_de_codex_19_de_30_luego_22_de_33_luego_22_de_36(self):
        """Antes: no confirmada, confirmada, no confirmada. Ahora el veredicto se fija con las 30 primeras y no se mueve."""
        pasos = [[_jornada(4, 19, 30, esperado=0.5)],
                 [_jornada(4, 19, 30, esperado=0.5), _jornada(5, 3, 3, esperado=0.5)],
                 [_jornada(4, 19, 30, esperado=0.5), _jornada(5, 3, 3, esperado=0.5), _jornada(6, 0, 3, esperado=0.5)]]
        filas = [self._estado(self.FUERTE + extra) for extra in pasos]
        self.assertEqual([f["estado"] for f in filas], ["no_confirmado"] * 3)
        self.assertEqual(len({json.dumps(f["confirmacion"], sort_keys=True) for f in filas}), 1)       # el veredicto original, identico
        self.assertEqual((filas[0]["confirmacion"]["salio_lo_que_apuntaba"], filas[0]["confirmacion"]["apariciones"]), (19, 30))
        self.assertEqual([f["seguimiento_posterior"]["apariciones"] for f in filas], [0, 3, 6])        # lo posterior va aparte
        self.assertEqual(filas[2]["seguimiento_posterior"]["salio_lo_que_apuntaba"], 3)
        al_reves = self._estado(self.FUERTE + [_jornada(4, 21, 30, esperado=0.5)] + [_jornada(k, 0, 10, esperado=0.5) for k in (5, 6, 7)])
        self.assertEqual(al_reves["estado"], "confirmado_fuera_de_muestra")                           # y uno confirmado tampoco se desconfirma solo
        self.assertEqual(al_reves["seguimiento_posterior"]["salio_lo_que_apuntaba"], 0)               # pero el seguimiento lo ensena

    def test_anadir_jornadas_nunca_cambia_lo_ya_decidido(self):
        import random
        azar = random.Random(7)
        jornadas = [_jornada(k, azar.randint(0, 10), 10, esperado=0.4) for k in range(1, 31)]
        jornadas[0:3] = self.FUERTE
        final = self._estado(jornadas)
        for k in range(1, 31):
            f = self._estado(jornadas[:k])
            self.assertEqual(f["miradas"], final["miradas"][:len(f["miradas"])])
            if f.get("indicio"):
                self.assertEqual(f["indicio"], final["indicio"])
            if (f.get("confirmacion") or {}).get("veredicto"):
                self.assertEqual(f["confirmacion"], final["confirmacion"])

    def test_ningun_estado_cambia_nada_por_si_solo(self):
        h = ac.evaluar_hipotesis(self.FUERTE + [_jornada(k, 9) for k in (4, 5, 6)], self.DIRECCIONALES)
        self.assertIn("decide Marc", h["aviso"])
        self.assertIn("no se toca el motor hasta demostrar mejoras fuera de muestra", ac.CRITERIO)


def _contexto_con_ausentes():
    c = contexto()
    c["partidos"]["3"].update(fecha="2026-12-26", equipos={
        "local": {"estado": "ok", "codigo": "eng.1", "nombre_espn": "Local FC",
                  "rotacion": {"ausencias": {"habituales": [{"id": "1", "n": "Titular"}, {"id": "2", "n": "Entra"}, {"id": "3", "n": "Banquillo"},
                                                            {"id": "4", "n": "Fuera"}, {"n": "Sin Id"}],
                                             "expulsados": ["Rojo"], "expulsados_id": ["9"]}}},
        "visitante": {"estado": "ok", "codigo": "eng.1", "nombre_espn": "Visitante FC", "rotacion": {"ausencias": {"habituales": [{"id": "50", "n": "Otro"}]}}}})
    return c


def _resumen(banquillo=True, terminado=True):
    def plantel(prefijo, extra):
        titulares = [{"starter": True, "athlete": {"id": f"{prefijo}{k}", "displayName": f"T{k}"}} for k in range(10)]
        return titulares + extra
    local = plantel("L", [{"starter": True, "athlete": {"id": "1", "displayName": "Titular"}},
                          {"starter": False, "subbedIn": True, "athlete": {"id": "2", "displayName": "Entra"}},
                          {"starter": False, "subbedIn": True, "athlete": {"id": "77", "displayName": "Sin Id"}}]
                    + ([{"starter": False, "athlete": {"id": "3", "displayName": "Banquillo"}}] if banquillo else []))
    visitante = plantel("V", [{"starter": True, "athlete": {"id": "60", "displayName": "Once"}}])
    return {"header": {"competitions": [{"status": {"type": {"completed": terminado, "name": "STATUS_FULL_TIME" if terminado else "STATUS_SCHEDULED"}}}]},
            "rosters": [{"team": {"displayName": "Local FC"}, "roster": local}, {"team": {"displayName": "Visitante FC"}, "roster": visitante}]}


class SeguimientoDeAusentesTest(unittest.TestCase):
    """Codex 22/12/2026: mirar despues si el ausente fue titular, suplente, jugo o ni fue convocado."""
    DESPUES = datetime(2026, 12, 28, 9, 0, tzinfo=timezone.utc)

    def _pedir(self, resumen, llamadas=None):
        def pedir(url, parametros):
            if llamadas is not None:
                llamadas.append(url.rsplit("/", 1)[-1])
            if url.endswith("/scoreboard"):
                if parametros["dates"] != "20261226":
                    return {"events": []}
                return {"events": [{"id": "777", "competitions": [{"competitors": [{"homeAway": "home", "team": {"displayName": "Local FC"}},
                                                                                   {"homeAway": "away", "team": {"displayName": "Visitante FC"}}]}]}]}
            self.assertEqual(parametros, {"event": "777"})
            return resumen
        return pedir

    def test_lista_a_los_senalados_antes_del_cierre(self):
        a = ac.ausentes_de(_contexto_con_ausentes())
        self.assertEqual([(x["num"], x["lado"], x["jugador"], x["tipo"], x["id"]) for x in a],
                         [(3, "local", "Titular", "habitual_ausente", "1"), (3, "local", "Entra", "habitual_ausente", "2"),
                          (3, "local", "Banquillo", "habitual_ausente", "3"), (3, "local", "Fuera", "habitual_ausente", "4"),
                          (3, "local", "Sin Id", "habitual_ausente", None), (3, "local", "Rojo", "expulsado", "9"),
                          (3, "visitante", "Otro", "habitual_ausente", "50")])
        self.assertEqual(ac.ausentes_de(contexto()), [])

    def test_dice_que_hizo_cada_uno_en_el_partido(self):
        s = ac.seguir_ausencias(_contexto_con_ausentes(), None, self.DESPUES, self._pedir(_resumen()))
        p = s["partidos"]["3"]
        self.assertEqual((p["estado"], p["evento"], p["comprobado_en"]), ("comprobado", "777", "2026-12-28"))
        self.assertTrue(p["equipos"]["local"]["convocatoria_fiable"])
        self.assertEqual({j["jugador"]: j["que_paso"] for j in p["equipos"]["local"]["jugadores"]},
                         {"Titular": "titular", "Entra": "suplente_que_jugo", "Banquillo": "suplente_sin_jugar", "Fuera": "fuera_de_la_convocatoria",
                          "Sin Id": "suplente_que_jugo", "Rojo": "fuera_de_la_convocatoria"})      # sin id se busca por el nombre exacto

    def test_sin_banquillo_en_la_fuente_no_se_afirma_que_no_fue_convocado(self):
        s = ac.seguir_ausencias(_contexto_con_ausentes(), None, self.DESPUES, self._pedir(_resumen(banquillo=False)))
        local = s["partidos"]["3"]["equipos"]["local"]
        self.assertFalse(local["convocatoria_fiable"])
        self.assertEqual({j["jugador"]: j["que_paso"] for j in local["jugadores"]}["Fuera"], "no_jugo_sin_dato_de_banquillo")
        self.assertEqual({j["jugador"]: j["que_paso"] for j in local["jugadores"]}["Banquillo"], "no_jugo_sin_dato_de_banquillo")

    def test_no_se_mira_antes_del_cierre_ni_antes_del_partido_ni_dos_veces(self):
        c = _contexto_con_ausentes()
        self.assertIsNone(ac.seguir_ausencias(c, None, datetime(2026, 12, 26, 9, 0, tzinfo=timezone.utc), self._pedir(_resumen())))
        llamadas = []
        mismo_dia = ac.seguir_ausencias(c, None, datetime(2026, 12, 26, 20, 0, tzinfo=timezone.utc), self._pedir(_resumen(), llamadas))
        self.assertEqual((mismo_dia["partidos"]["3"]["estado"], llamadas), ("pendiente", []))
        sin_acabar = ac.seguir_ausencias(c, mismo_dia, self.DESPUES, self._pedir(_resumen(terminado=False)))
        self.assertEqual(sin_acabar["partidos"]["3"]["estado"], "pendiente")
        hecho = ac.seguir_ausencias(c, sin_acabar, self.DESPUES, self._pedir(_resumen()))
        otra = ac.seguir_ausencias(c, hecho, datetime(2026, 12, 30, tzinfo=timezone.utc), self._pedir(_resumen(), llamadas))
        self.assertEqual((otra["partidos"], llamadas), (hecho["partidos"], []))          # lo comprobado no se vuelve a pedir
        tarde = ac.seguir_ausencias(c, None, datetime(2027, 1, 5, tzinfo=timezone.utc), self._pedir(_resumen(terminado=False)))
        self.assertEqual(tarde["partidos"]["3"]["estado"], "sin_datos")                 # una semana sin alineacion: se deja

    def test_un_fallo_de_la_fuente_deja_el_partido_pendiente(self):
        def roto(url, parametros):
            raise RuntimeError("sin red")
        s = ac.seguir_ausencias(_contexto_con_ausentes(), None, self.DESPUES, roto)
        self.assertEqual(s["partidos"]["3"]["estado"], "pendiente")
        self.assertIn("sin red", s["partidos"]["3"]["motivo"])

    def test_el_resumen_cuenta_por_tipo_de_aviso(self):
        s = ac.seguir_ausencias(_contexto_con_ausentes(), None, self.DESPUES, self._pedir(_resumen()))
        r = ac.resumen_de_seguimientos({("2026_2027", 32): s})
        self.assertEqual(r["por_tipo"]["habitual_ausente"], {"senalados": 6, "titular": 1, "suplente_que_jugo": 2, "suplente_sin_jugar": 1,
                                                             "fuera_de_la_convocatoria": 1, "no_jugo_sin_dato_de_banquillo": 1})   # el visitante no trae banquillo
        self.assertEqual(r["por_tipo"]["expulsado"], {"senalados": 1, "fuera_de_la_convocatoria": 1})
        self.assertEqual(r["jornadas"], [{"temporada": "2026_2027", "jornada": 32, "partidos_con_ausentes": 1, "comprobados": 1, "pendientes": 0, "sin_datos": 0}])
        self.assertEqual(ac.resumen_de_seguimientos(None)["por_tipo"], {})

    def test_se_guarda_en_su_fichero_y_entra_en_el_aprendizaje(self):
        with tempfile.TemporaryDirectory() as d:
            fotos = Path(d) / "fotos" / "2026_2027"
            fotos.mkdir(parents=True)
            (fotos / "jornada_32.json").write_text(json.dumps(_contexto_con_ausentes()), encoding="utf-8")
            seg = ac.actualizar_seguimientos(Path(d) / "fotos", Path(d) / "seg", self.DESPUES, self._pedir(_resumen()), 0)
            guardado = json.loads((Path(d) / "seg" / "2026_2027" / "jornada_32.json").read_text(encoding="utf-8"))
            self.assertEqual(guardado["partidos"]["3"]["estado"], "comprobado")
            salida = ac.construir(Path(d) / "fotos", Path(d) / "no_hay", None, self.DESPUES, None, seg)
            self.assertEqual(salida["ausencias_despues"]["por_tipo"]["habitual_ausente"]["senalados"], 6)
            self.assertEqual(salida["jornadas_evaluadas"], 0)                           # el seguimiento no espera al cierre de la quiniela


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


def _sel(num, signo, p, acierta_si="sale_el_signo", cubierto=False, cambio=None, **extra):
    return {"num": num, "partido": f"Local{num} - Visitante{num}", "signo": signo, "acierta_si": acierta_si, "p_de_acertar": p,
            "cubierto_en_el_boleto": cubierto, "signo_sacrificado": cambio, **extra}


class PronosticoTest(unittest.TestCase):
    """23/12/2026: aciertos y falsas alarmas del pronostico guardado antes del cierre."""
    PRON = {"version": "v", "guardado_en": "2026-12-25T10:00:00+00:00", "boleto_de_referencia": "registrado", "categorias": {
        "x": {"metodos": {"cuotas": [_sel(2, "X", 0.30, cubierto=True), _sel(4, "X", 0.28), _sel(5, "X", 0.27)],
                          "ojeador": [_sel(2, "X", 0.30, cubierto=True, confianza="alta"),
                                      _sel(6, "X", 0.2, cambio={"entraria": "X", "num": 3, "signo": "2"})]}},
        "favorito_dudoso": {"metodos": {"cuotas": [_sel(3, "1", 0.4, "no_sale_el_signo", cambio={"entraria": "2", "num": 2, "signo": "X"})], "ojeador": []}},
        "x_fija": {"metodos": {"cuotas": [], "ojeador": [_sel(2, "X", 0.30)]}}}}

    def test_cuenta_aciertos_falsas_alarmas_y_lo_que_esperaban_las_cuotas(self):
        e = ac.evaluar_pronostico(self.PRON, OFICIALES)["categorias"]
        cuotas, ojo = e["x"]["metodos"]["cuotas"], e["x"]["metodos"]["ojeador"]
        self.assertEqual((cuotas["selecciones"], cuotas["aciertos"], cuotas["falsas_alarmas"], cuotas["esperados_por_cuotas"]), (3, 1, 2, 0.85))
        self.assertEqual((ojo["selecciones"], ojo["aciertos"], ojo["falsas_alarmas"]), (2, 1, 1))
        # el mismo numero de selecciones: las dos primeras de las cuotas, no las tres
        self.assertEqual(ojo["las_cuotas_con_las_mismas_selecciones"], {"selecciones": 2, "aciertos": 1})
        self.assertEqual((ojo["cubiertas_en_el_boleto"], ojo["aciertos_fuera_del_boleto"]), (1, 0))

    def test_el_favorito_dudoso_acierta_si_el_favorito_no_gana(self):
        e = ac.evaluar_pronostico(self.PRON, OFICIALES)["categorias"]["favorito_dudoso"]
        fila = e["metodos"]["cuotas"]["detalle"][0]
        self.assertTrue(fila["acerto"])                                    # en el 3 salio el 2
        self.assertEqual(e["abstenciones"], ["ojeador"])
        # cubrirlo quitando la X del 2, que salio: se gana uno y se pierde otro
        self.assertEqual(fila["con_el_cambio"]["aciertos"], 0)
        x = ac.evaluar_pronostico(self.PRON, OFICIALES)["categorias"]["x"]["metodos"]["ojeador"]
        self.assertEqual({k: x["cambios_uno_a_uno"][k] for k in ("ganaban", "perdian", "igual")}, {"ganaban": 0, "perdian": 1, "igual": 0})
        self.assertNotIn("saldo_de_cubrirlas_al_mismo_precio", x)          # lo individual ya no se suma
        self.assertIsNone(x["conjunto"])                                   # sin boleto conjunto guardado no se inventa

    def test_tres_cambios_con_el_mismo_donante_no_suman_tres_aciertos(self):
        """Codex 23/12/2026, J32: tres X del motor pagadas con la misma X del Aston Villa. Si salen
        los tres empates y gana el Villa, uno a uno 'ganaban' los tres; jugable solo era uno."""
        boleto = ["1X"] + ["1"] * 13
        cambio = {"entraria": "X", "num": 1, "signo": "X", "lo_usa_tambien_otra_seleccion": True}
        pron = {"version": "v", "guardado_en": "x", "boleto": boleto, "categorias": {"x": {
            "metodos": {"motor": [_sel(n, "X", 0.26, cambio=cambio) for n in (11, 12, 13)]},
            "conjuntos": {"motor": {"signos": ["1"] * 10 + ["1X"] + ["1"] * 3, "estructura": "0T+1D", "columnas": 2, "coste_eur": 1.5,
                                    "mismo_coste_que_el_boleto": True, "aplicados": [{}], "no_caben": [{}, {}], "p14": 0.001, "p14_del_boleto": 0.002}}}}}
        oficiales = ["1"] * 10 + ["X", "X", "X", "1"]
        m = ac.evaluar_pronostico(pron, oficiales)["categorias"]["x"]["metodos"]["motor"]
        self.assertEqual((m["aciertos"], m["cambios_uno_a_uno"]["ganaban"]), (3, 3))
        self.assertTrue(all(f["con_el_cambio"]["lo_usa_tambien_otra_seleccion"] for f in m["detalle"]))
        c = m["conjunto"]
        self.assertEqual((c["aciertos_del_boleto"], c["aciertos_del_conjunto"], c["diferencia"], c["cambios_aplicados"], c["no_cabian"]), (11, 12, 1, 1, 2))
        j = {"pronostico": ac.evaluar_pronostico(pron, oficiales)}
        t = ac.acumular_pronosticos([j, j])["por_pregunta"]["x"]["motor"]
        self.assertEqual(t["conjuntos"]["saldo_de_aciertos"], 2)           # y no 6
        self.assertEqual((t["cambios_uno_a_uno"]["ganaban"], t["conjuntos"]["ganaban"]), (6, 2))

    def test_sin_referencia_de_las_cuotas_no_se_inventa_la_comparacion(self):
        e = ac.evaluar_pronostico(self.PRON, OFICIALES)["categorias"]["x_fija"]["metodos"]["ojeador"]
        self.assertIsNone(e["las_cuotas_con_las_mismas_selecciones"])      # las cuotas se abstuvieron
        self.assertEqual((e["aciertos"], e["esperados_por_cuotas"]), (1, 0.3))
        self.assertIsNone(ac.evaluar_pronostico(None, OFICIALES))

    def test_el_acumulado_separa_abstenciones_de_fallos(self):
        j = ac.evaluar_jornada({**contexto(), "pronostico_de_sorpresas": self.PRON}, OFICIALES)
        sin = ac.evaluar_jornada(contexto(), OFICIALES)
        self.assertIsNone(sin["pronostico"])
        t = ac.acumular_pronosticos([j, j, sin])
        self.assertEqual(t["jornadas_con_pronostico"], 2)
        ojo = t["por_pregunta"]["x"]["ojeador"]
        self.assertEqual((ojo["jornadas_con_seleccion"], ojo["selecciones"], ojo["aciertos"], ojo["falsas_alarmas"]), (2, 4, 2, 2))
        self.assertEqual(ojo["frente_a_las_cuotas_con_las_mismas"], {"selecciones": 4, "aciertos": 2, "aciertos_de_las_cuotas": 2})
        self.assertEqual((t["por_pregunta"]["favorito_dudoso"]["ojeador"]["abstenciones"], t["por_pregunta"]["favorito_dudoso"]["ojeador"]["selecciones"]), (2, 0))


class TiposDeSorpresaTest(unittest.TestCase):
    """La segunda familia se mide aparte y no toca la exigencia de la primera."""
    def _jornada(self, n_x, n_2, jornada=32):
        c = contexto()
        c["jornada"] = jornada
        for n in range(1, 15):
            c["partidos"][str(n)]["tipos_que_se_pudieron_mirar"] = ["favorito_marca_poco", "favorito_encaja_mucho"]
            c["partidos"][str(n)]["tipo_de_sorpresa"] = (
                ([{"id": "favorito_marca_poco", "apunta_a": "X", "certeza": "hecho_comprobado"}] if n <= n_x else [])
                + ([{"id": "favorito_encaja_mucho", "apunta_a": "2", "certeza": "hecho_comprobado"}] if n <= n_2 else []))
        return {"temporada": "2026_2027", **ac.evaluar_jornada(c, OFICIALES)}

    def test_cada_senal_se_mide_contra_el_signo_al_que_apunta(self):
        f = self._jornada(3, 3)["partidos"]
        self.assertEqual([(t["id"], t["salio"], t["esperado"]) for t in f[1]["tipos"]],
                         [("favorito_marca_poco", True, 0.22), ("favorito_encaja_mucho", False, 0.18)])      # en el 2 salio la X
        self.assertEqual([t["salio"] for t in f[2]["tipos"]], [False, True])                                 # en el 3 salio el 2

    def test_familia_aparte_con_su_propio_umbral(self):
        import contexto_partidos as cp
        jornadas = [self._jornada(3, 14, 32 + k) for k in range(3)]
        e = ac.evaluar_tipos(jornadas)
        self.assertEqual((e["hipotesis"], e["jornadas_con_estos_datos"]), (len(cp.HIPOTESIS_DE_TIPO), 3))
        self.assertAlmostEqual(e["umbral_de_cada_mirada"], round(0.05 / (len(cp.HIPOTESIS_DE_TIPO) * 3), 5))
        poco = e["por_hipotesis"]["favorito_marca_poco"]
        self.assertEqual((poco["apariciones"], poco["salio_lo_que_apuntaba"], poco["estado"], poco["apunta_a"]), (9, 3, "pocos_datos", "empate"))
        self.assertEqual(poco["con_la_senal"], {"partidos": 9, "favorito_gano": 3, "favorito_empato": 3, "favorito_perdio": 3, "esperado_que_ganara": 5.4})
        self.assertEqual(poco["sin_la_senal_pudiendose_mirar"]["partidos"], 33)
        mucho = e["por_hipotesis"]["favorito_encaja_mucho"]
        self.assertEqual((mucho["apariciones"], len(mucho["miradas"]), mucho["miradas"][0]["mirada_a"]), (42, 1, 30))
        self.assertEqual(e["favoritos_caidos"], {"total": 6, "por_empate": 3, "por_derrota": 3, "sin_ninguna_senal_de_esta_familia": 0,
                                                 "sin_ninguna_senal_de_ninguna_familia": 0})
        # la primera familia no se entera: mismo umbral con o sin la segunda
        direccionales = sorted(i for i, (efecto, _) in cp.HIPOTESIS.items() if efecto != "sin_direccion")
        self.assertEqual(ac.evaluar_hipotesis(jornadas, direccionales)["umbral_de_cada_mirada"], round(0.05 / (len(direccionales) * 3), 5))

    def test_las_jornadas_anteriores_a_esta_familia_no_cuentan_como_ausencia_de_senal(self):
        vieja = {"temporada": "2026_2027", **ac.evaluar_jornada(contexto(), OFICIALES)}
        e = ac.evaluar_tipos([vieja])
        self.assertEqual(e["jornadas_con_estos_datos"], 0)
        self.assertEqual(e["por_hipotesis"]["favorito_marca_poco"]["sin_la_senal_pudiendose_mirar"]["partidos"], 0)


if __name__ == "__main__":
    unittest.main()
