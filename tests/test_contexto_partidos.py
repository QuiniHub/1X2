"""Contexto de los 15 partidos antes del cierre (22/12/2026): senales con direccion, lo que no
se sabe y los boletos en sombra. Nada de esto puede tocar la prediccion."""
import copy
import sys
import unittest
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import contexto_partidos as cp  # noqa: E402


def ficha(pos=9, de=20, casa=(2, 2, 2), liga=(6, 6, 4), ultimos="VEDVE", descanso=7, **extra):
    g, e, p = casa
    lg, le, lp = liga
    return {"estado": "ok", "equipo": "Equipo", "liga": "Premier League", "pos": pos, "de": de, "pts": 20,
            "balance": {"pj": lg + le + lp, "g": lg, "e": le, "p": lp}, "en_su_campo": {"balance": {"pj": g + e + p, "g": g, "e": e, "p": p}},
            "ultimos": [{"r": r} for r in ultimos], "descanso_dias": descanso,
            "contraste": {"estado": "coincide"}, **extra}


def ids(senales):
    return [s["id"] for s in senales]


Q = {"1": 0.45, "X": 0.26, "2": 0.29}


class SenalesTest(unittest.TestCase):
    def test_un_equipo_normal_no_da_ninguna_senal(self):
        self.assertEqual(cp.senales_de_equipo(ficha(), "local", Q), [])
        self.assertEqual(cp.senales_de_equipo(None, "local", Q), [])
        self.assertEqual(cp.senales_de_equipo({"estado": "sin_fuente"}, "local", Q), [])

    def test_el_favorito_entre_los_tres_ultimos_solo_si_es_el_favorito(self):
        s = cp.senales_de_equipo(ficha(pos=20), "local", Q)
        self.assertEqual(ids(s), ["favorito_en_los_tres_ultimos"])
        self.assertEqual((s[0]["a_favor_de"], s[0]["en_contra_de"]), (["X", "2"], ["1"]))
        self.assertEqual(cp.senales_de_equipo(ficha(pos=20), "visitante", Q), [])      # colista, pero no favorito
        self.assertEqual(cp.senales_de_equipo(ficha(pos=17), "local", Q), [])          # 17.o de 20 no es de los tres ultimos
        self.assertEqual(cp.senales_de_equipo(ficha(pos=20), "local", None), [])       # sin cuotas no hay favorito

    def test_cada_senal_dice_a_que_signos_favorece_segun_el_lado(self):
        local = cp.senales_de_equipo(ficha(casa=(3, 5, 0)), "local", Q)
        self.assertEqual(ids(local), ["invicto_en_su_campo", "empata_mucho_en_su_campo"])
        self.assertEqual((local[0]["a_favor_de"], local[0]["en_contra_de"]), (["1", "X"], ["2"]))
        self.assertEqual((local[1]["a_favor_de"], local[1]["en_contra_de"]), (["X"], ["1", "2"]))
        fuera = cp.senales_de_equipo(ficha(casa=(4, 1, 0), ultimos="VVVVV"), "visitante", Q)
        self.assertEqual(ids(fuera), ["invicto_en_su_campo", "cinco_victorias_seguidas"])
        self.assertEqual((fuera[0]["a_favor_de"], fuera[0]["en_contra_de"]), (["2", "X"], ["1"]))
        self.assertEqual((fuera[1]["a_favor_de"], fuera[1]["en_contra_de"]), (["2"], ["1"]))

    def test_umbrales_de_empates_rachas_y_descanso(self):
        self.assertEqual(ids(cp.senales_de_equipo(ficha(casa=(2, 4, 2)), "local", Q)), [])                 # la mitad justa no es 'mucho'
        self.assertEqual(ids(cp.senales_de_equipo(ficha(liga=(4, 8, 4)), "local", Q)), ["empata_mucho_en_liga"])
        self.assertEqual(ids(cp.senales_de_equipo(ficha(casa=(0, 2, 4), ultimos="EDDED"), "local", Q)), ["sin_ganar_en_su_campo", "cinco_sin_ganar"])
        self.assertEqual(ids(cp.senales_de_equipo(ficha(ultimos="VVVV"), "local", Q)), [])                 # cuatro no son cinco
        self.assertEqual(ids(cp.senales_de_equipo(ficha(descanso=3, ultimo_partido={"prorroga": True}), "local", Q)), ["poco_descanso", "prorroga_reciente"])
        self.assertEqual(ids(cp.senales_de_equipo(ficha(descanso=7, ultimo_partido={"prorroga": True}), "local", Q)), [])

    def test_rotaciones_y_ausencias(self):
        ro = {"estado": "ok", "habituales": 12, "ultimo": {"fecha": "2026-12-23"},
              "entre_semana": [{"fecha": "2026-12-23", "competicion": "Copa", "estado": "ok", "habituales_de_inicio": 9}],
              "ausencias": {"habituales": [{"n": "Uno"}, {"n": "Dos"}], "titulares_equivalentes": 2.1, "acumulacion": ["defensa"], "expulsados": ["Rojo"]}}
        s = cp.senales_de_equipo(ficha(descanso=4, rotacion=ro), "visitante", Q)
        self.assertEqual(ids(s), ["desgaste_entre_semana", "ausencias_de_peso", "ausencias_en_una_linea", "expulsado_probable_sancion"])
        self.assertEqual((s[0]["a_favor_de"], s[0]["en_contra_de"]), (["X", "1"], ["2"]))
        self.assertEqual((s[3]["efecto"], s[3]["a_favor_de"], s[3]["en_contra_de"]), ("sin_direccion", [], []))
        roto = dict(ro, entre_semana=[dict(ro["entre_semana"][0], habituales_de_inicio=2)], ausencias={})
        self.assertEqual(ids(cp.senales_de_equipo(ficha(descanso=4, rotacion=roto), "local", Q)), ["roto_entre_semana"])
        viejo = dict(ro, ultimo={"fecha": "2026-12-20"}, ausencias={})                # lo ultimo fue liga: lo de entre semana ya no pesa
        self.assertEqual(cp.senales_de_equipo(ficha(descanso=4, rotacion=viejo), "local", Q), [])
        self.assertEqual(cp.senales_de_equipo(ficha(rotacion={"estado": "datos_insuficientes"}), "local", Q), [])

    def test_todas_las_senales_estan_en_las_hipotesis_escritas_de_antemano(self):
        for ident, (efecto, que) in cp.HIPOTESIS.items():
            self.assertIn(efecto, ("contra", "a_favor", "no_pierde", "empate", "sin_direccion"), ident)
            self.assertTrue(que)
        self.assertEqual(cp.VERSION_HIPOTESIS, "2026-12-23.2")
        self.assertEqual(cp.HISTORIAL[-1][0], cp.VERSION_HIPOTESIS)                   # cada cambio de regla deja su fecha
        self.assertEqual(sorted(cp.CAUSA_DE), sorted(cp.HIPOTESIS))                   # toda senal tiene una causa, y solo una
        self.assertEqual(sum(len(v) for v in cp.CAUSAS.values()), len(cp.HIPOTESIS))

    def test_una_ausencia_en_el_ultimo_partido_no_es_una_baja_confirmada(self):
        """Codex 22/12/2026: que no jugara el ultimo no quiere decir que falte en este."""
        ro = {"estado": "ok", "habituales": 12, "ultimo": {"fecha": "2026-12-20"},
              "ausencias": {"habituales": [{"n": "Uno"}, {"n": "Dos"}], "titulares_equivalentes": 2.1, "acumulacion": ["medio"], "expulsados": ["Rojo"]}}
        vistas = cp.senales_de_equipo(ficha(rotacion=ro), "local", Q)
        self.assertEqual({s["certeza"] for s in vistas}, {cp.VISTA})
        self.assertTrue(all("no se sabe si faltarán ahora" in s["texto"] or "sin confirmar" in s["texto"] for s in vistas))
        bajas = {"fuente": "futbolfantasy", "bajas_seguras": 3, "jugadores": [{"jugador": "Uno", "tipo": "lesionado", "habitual": True, "linea": "medio", "titular": 4, "de": 5}]}
        confirmadas = cp.senales_de_bajas(bajas, "local", "Equipo")
        self.assertEqual({s["certeza"] for s in confirmadas}, {cp.CONFIRMADA})
        self.assertEqual(cp.senales_de_equipo(ficha(casa=(3, 5, 0)), "local", Q)[0]["certeza"], cp.HECHO)
        # Juntas: es la misma noticia. En el experimental cuentan solo las confirmadas, y UNA vez.
        todas = vistas + confirmadas
        self.assertEqual(cp.pesos_de(todas), [0.0, 0.0, 0.0, 0.5, 0.5])
        self.assertEqual(cp.pesos_de(vistas), [0.5, 0.5, 0.0])                         # el expulsado no apunta a ningun signo
        self.assertEqual([(g["causa"], g["confirmada"], len(g["senales"])) for g in cp.causas_de(todas)], [("ausencias", True, 5)])
        self.assertEqual([(g["causa"], g["confirmada"]) for g in cp.causas_de(vistas)], [("ausencias", False)])

    def test_varias_senales_del_mismo_hecho_cuentan_como_una_causa(self):
        """Codex 22/12/2026: el 3-5-0 del Hull da dos senales, pero es un solo motivo."""
        hull = cp.senales_de_equipo(ficha(casa=(3, 5, 0)), "local", Q)
        self.assertEqual((ids(hull), [s["causa"] for s in hull]), (["invicto_en_su_campo", "empata_mucho_en_su_campo"], ["resultados", "resultados"]))
        self.assertEqual(cp.pesos_de(hull), [0.5, 0.5])
        p = cp.probabilidades_con_contexto(Q, hull)
        movido = sum(abs(p[g] - Q[g]) for g in cp.S) / 2
        self.assertLessEqual(movido, cp.PASO + 1e-9)                                  # entre las dos, un paso como mucho
        una = cp.probabilidades_con_contexto(Q, hull[:1])
        self.assertAlmostEqual(sum(abs(una[g] - Q[g]) for g in cp.S) / 2, cp.PASO)
        rival = cp.senales_de_equipo(ficha(ultimos="VVVVV"), "visitante", Q)          # otro equipo: otra causa, cuenta aparte
        self.assertEqual(cp.pesos_de(hull + rival), [0.5, 0.5, 1.0])
        self.assertEqual(len(cp.causas_de(hull + rival)), 2)


class BajasYBanquilloTest(unittest.TestCase):
    HABITUALES = [{"n": "Frenkie de Jong", "linea": "medio", "titular": 4, "de": 5, "minutos_pct": 80, "goles": 1, "asistencias": 2},
                  {"n": "Eric García", "linea": "defensa", "titular": 3, "de": 5, "minutos_pct": 60, "goles": 0, "asistencias": 0},
                  {"n": "Dani García", "linea": "medio", "titular": 3, "de": 5, "minutos_pct": 55, "goles": 0, "asistencias": 0}]

    def test_un_nombre_solo_casa_con_un_habitual_si_no_hay_duda(self):
        self.assertEqual(cp.habitual_de("De Jong", self.HABITUALES)["n"], "Frenkie de Jong")
        self.assertIsNone(cp.habitual_de("García", self.HABITUALES))        # dos Garcia: no se adivina
        self.assertIsNone(cp.habitual_de("Pedri", self.HABITUALES))
        self.assertIsNone(cp.habitual_de("", self.HABITUALES))

    def test_sin_fuente_de_bajas_no_es_lo_mismo_que_sin_bajas(self):
        d = {"partidos": {"1": {"local": {"fuente_bajas": "sin_fuente"},
                                "visitante": {"fuente_bajas": "futbolfantasy", "lesionados": [{"jugador": "De Jong"}, "Suplente"],
                                              "sancionados": [{"jugador": "Otro", "motivo": "roja"}], "dudas": ["Pedri"], "bajas_seguras": 3}}}}
        self.assertIsNone(cp.bajas_de(d, 1, "local", None))
        b = cp.bajas_de(d, 1, "visitante", {"rotacion": {"habituales_detalle": self.HABITUALES}})
        self.assertEqual((b["fuente"], b["bajas_seguras"], b["se_sabe_quien_es_habitual"]), ("futbolfantasy", 3, True))
        self.assertEqual(b["jugadores"][0], {"jugador": "De Jong", "tipo": "lesionado", "habitual": True, "linea": "medio", "titular": 4, "de": 5,
                                             "minutos_pct": 80, "goles": 1, "asistencias": 2})
        self.assertEqual([(j["jugador"], j["tipo"], j["habitual"]) for j in b["jugadores"][1:]],
                         [("Suplente", "lesionado", False), ("Otro", "sancionado", False), ("Pedri", "duda", False)])
        s = cp.senales_de_bajas(b, "visitante", "Barça")
        self.assertEqual(ids(s), ["bajas_conocidas", "baja_conocida_de_un_habitual"])
        self.assertIn("De Jong (medio, titular 4 de 5)", s[1]["texto"])
        self.assertEqual(cp.senales_de_bajas(None, "local", "X"), [])
        self.assertFalse(cp.bajas_de(d, 1, "visitante", None)["se_sabe_quien_es_habitual"])

    def test_banquillo_nuevo_solo_en_los_ultimos_treinta_dias(self):
        ceses = {"ceses": [{"equipo": "Elche CF", "fecha_cese": "2026-12-06", "saliente": "Uno", "interino": "Dos", "fecha_nuevo": None, "nuevo": None}]}
        b = cp.entrenador_de(ceses, "Elche CF", "2026-12-20")
        self.assertEqual((b["dias"], b["interino"], b["nuevo"]), (14, True, "Dos"))
        self.assertIsNone(cp.entrenador_de(ceses, "Elche CF", "2027-02-01"))
        self.assertIsNone(cp.entrenador_de(ceses, "Elche CF", "2026-12-01"))      # el cese aun no habia ocurrido
        self.assertIsNone(cp.entrenador_de(ceses, "Getafe CF", "2026-12-20"))
        self.assertIsNone(cp.entrenador_de(ceses, "Elche CF", "sin fecha"))


class ExperimentalTest(unittest.TestCase):
    def test_cada_senal_mueve_un_paso_y_nunca_mas_del_tope(self):
        contra_local = cp._senal("cinco_sin_ganar", "local", "A", "x")
        p = cp.probabilidades_con_contexto(Q, [contra_local])
        self.assertAlmostEqual(sum(p.values()), 1.0)
        self.assertAlmostEqual(p["1"], 0.45 - cp.PASO)
        self.assertAlmostEqual(p["X"], 0.26 + cp.PASO / 2)
        self.assertAlmostEqual(p["2"], 0.29 + cp.PASO / 2)
        repetida = cp.probabilidades_con_contexto(Q, [contra_local] * 10)             # la misma causa diez veces sigue siendo una
        self.assertAlmostEqual(repetida["1"], 0.45 - cp.PASO)
        tres = [cp._senal(i, "local", "A", "x") for i in ("cinco_sin_ganar", "poco_descanso", "ausencias_de_peso")]
        tope = cp.probabilidades_con_contexto(Q, tres + [cp._senal("cinco_victorias_seguidas", "visitante", "B", "x")])
        self.assertGreaterEqual(tope["1"], (0.45 - cp.TOPE) / (1 + cp.TOPE) - 1e-9)   # cuatro causas contra el 1: 12 puntos, se queda en 8
        self.assertLess(tope["1"], 0.45 - 2 * cp.PASO)
        sin = cp.probabilidades_con_contexto(Q, [cp._senal("banquillo_nuevo", "local", "A", "x")])
        self.assertEqual({k: round(v, 6) for k, v in sin.items()}, Q)              # sin direccion no mueve nada

    def test_la_estructura_se_lee_del_boleto(self):
        self.assertEqual(cp.estructura_de(["1X2", "1", "12", "X2"] + ["1"] * 10), "1T+2D")


def _prediccion():
    partidos = [{"num": n, "local": f"Local{n}", "visitante": f"Visitante{n}", "probabilidades": {"1": 50.0, "X": 27.0, "2": 23.0},
                 "mercado_losilla": {"1": 48.0, "X": 27.0, "2": 25.0}} for n in range(1, 15)]
    partidos[1]["probabilidades"] = {"1": 30.0, "X": 28.0, "2": 42.0}                 # el motor ve favorito al visitante
    return {"jornada": 32, "partidos": partidos, "pleno15": {"local": "Local15", "visitante": "Visitante15"},
            "disponibilidad": {"partidos": {str(n): {"local": {"fuente_bajas": "sin_fuente"}, "visitante": {"fuente_bajas": "sin_fuente"}} for n in range(1, 15)}}}


def _forma():
    partidos = {str(n): {"fecha": "2026-12-26", "local": ficha(), "visitante": ficha()} for n in range(1, 16)}
    partidos["1"]["local"] = ficha(pos=20, ultimos="EDDED")
    partidos["3"]["visitante"] = {"estado": "sin_fuente"}
    return {"jornada": 32, "partidos": partidos}


class ConstruirTest(unittest.TestCase):
    AHORA = datetime(2026, 12, 22, 18, 0, tzinfo=timezone.utc)
    CUOTAS = [{"1": 0.5 - 0.01 * n, "X": 0.26, "2": 0.24 + 0.01 * n} for n in range(14)]

    def setUp(self):
        self.pred = _prediccion()
        self.antes = copy.deepcopy(self.pred)
        self.c = cp.construir(self.pred, _forma(), cuotas=self.CUOTAS, fuente_cuotas="cuotas de prueba", ahora=self.AHORA)

    def test_guarda_los_quince_partidos_tambien_los_que_no_tienen_ninguna_senal(self):
        self.assertEqual(sorted(self.c["partidos"], key=int), [str(n) for n in range(1, 16)])
        r = self.c["resumen"]
        self.assertEqual((r["partidos"], r["con_senales"], r["sin_senales"]), (15, 1, 14))
        self.assertTrue(self.c["partidos"]["5"]["sin_senales"])
        self.assertEqual(self.c["partidos"]["5"]["senales"], [])
        self.assertEqual(ids(self.c["partidos"]["1"]["senales"]), ["favorito_en_los_tres_ultimos", "cinco_sin_ganar"])
        self.assertEqual([s["peso_en_el_experimental"] for s in self.c["partidos"]["1"]["senales"]], [0.5, 0.5])
        self.assertEqual([(g["causa"], g["senales"]) for g in self.c["partidos"]["1"]["causas"]],
                         [("resultados", ["favorito_en_los_tres_ultimos", "cinco_sin_ganar"])])
        self.assertEqual((r["senales"], r["causas_distintas"], r["senales_de_ausencias_sin_confirmar"], r["senales_de_bajas_confirmadas"]), (3, 2, 0, 0))
        self.assertEqual(self.c["partidos"]["1"]["balance"], {"1": {"a_favor": 0, "en_contra": 2}, "X": {"a_favor": 2, "en_contra": 0}, "2": {"a_favor": 2, "en_contra": 0}})

    def _con_ausente(self, observaciones):
        """P13: el local tiene dos habituales del ataque que no jugaron la ultima de liga (19/12)."""
        forma = _forma()
        forma["partidos"]["13"]["local"] = ficha(rotacion={
            "estado": "ok", "habituales": 11, "ausencias": {
                "partido": {"fecha": "2026-12-19", "competicion": "Liga", "rival": "Hibernian"}, "motivo": "desconocido",
                "habituales": [{"n": "Josh Campbell", "linea": "ataque", "titular": 4, "de": 5, "minutos_pct": 120, "id": "1"},
                               {"n": "Otro Delantero", "linea": "ataque", "titular": 5, "de": 5, "minutos_pct": 90, "id": "2"}],
                "titulares_equivalentes": 2.1, "por_linea": {"ataque": 2}, "acumulacion": ["ataque"], "expulsados": [], "expulsados_id": []}})
        return cp.construir(self.pred, forma, observaciones={"jornada": 32, "observaciones": observaciones}, cuotas=self.CUOTAS, ahora=self.AHORA)

    def test_una_ausencia_desmentida_por_un_dato_posterior_no_cuenta_y_se_ensena_la_contradiccion(self):
        """Codex 23/12/2026, caso Josh Campbell (St. Johnstone): no jugo contra el Hibernian porque
        esta cedido por ese club; la prensa posterior lo daba disponible y el contexto seguia
        tratandolo como posible baja."""
        sin = self._con_ausente([])["partidos"]["13"]
        self.assertEqual(ids(sin["senales"]), ["ausencias_de_peso", "ausencias_en_una_linea"])
        self.assertEqual(sin["contradicciones"], [])
        dato = {"num": 13, "equipo": "local", "momento": "antes_del_cierre", "disponibles": ["Campbell"], "id": "P13-abc",
                "que_se_vio": "Cedido por el Hibernian: no podia jugar contra su club; vuelve", "fuente": "Irish News / PA",
                "observado_en": "2026-12-22T09:00:00+00:00", "registrado_en": "2026-12-23T07:13:47+00:00"}
        con = self._con_ausente([dato])["partidos"]["13"]
        self.assertEqual(ids(con["senales"]), [])                                     # ya no hay dos ausentes ni dos titulares de peso
        (c,) = con["contradicciones"]
        self.assertEqual((c["jugador"], c["lado"], c["equipo"]), ("Josh Campbell", "local", "Local13"))
        self.assertEqual((c["ausencia"]["partido"]["fecha"], c["ausencia"]["fuente"]), ("2026-12-19", "ESPN (alineaciones)"))
        self.assertEqual((c["disponibilidad"]["fuente"], c["disponibilidad"]["observado_en"], c["disponibilidad"]["observacion"]),
                         ("Irish News / PA", "2026-12-22T09:00:00+00:00", "P13-abc"))
        au = con["equipos"]["local"]["rotacion"]["ausencias"]
        self.assertEqual(([h["n"] for h in au["habituales"]], [h["n"] for h in au["contradichas"]]), (["Otro Delantero"], ["Josh Campbell"]))
        self.assertEqual((au["titulares_equivalentes"], au["por_linea"], au["acumulacion"]), (0.9, {"ataque": 1}, []))

    def test_solo_corrige_lo_dicho_despues_de_la_ausencia_y_antes_del_cierre(self):
        base = {"num": 13, "equipo": "local", "momento": "antes_del_cierre", "disponibles": ["Josh Campbell"], "id": "P13-abc",
                "que_se_vio": "x", "fuente": "y", "observado_en": "2026-12-22T09:00:00+00:00"}
        for no_vale in (dict(base, observado_en="2026-12-18T09:00:00+00:00"),         # dicho antes del partido en el que falto
                        dict(base, momento="antes_del_partido"),                       # despues del cierre
                        dict(base, equipo="visitante"),                                # del otro equipo
                        dict(base, num=12),                                            # de otro partido
                        dict(base, disponibles=["Delantero Sin Nombre Parecido"]),
                        {k: v for k, v in base.items() if k != "disponibles"}):        # una observacion corriente
            p = self._con_ausente([no_vale])["partidos"]["13"]
            self.assertEqual((ids(p["senales"]), p["contradicciones"]), (["ausencias_de_peso", "ausencias_en_una_linea"], []))

    def test_guarda_cuotas_consenso_y_motor_por_separado_sin_tocar_la_prediccion(self):
        p = self.c["partidos"]["1"]
        self.assertEqual(p["cuotas"], {"1": 0.5, "X": 0.26, "2": 0.24})
        self.assertEqual(p["consenso_losilla"], {"1": 0.48, "X": 0.27, "2": 0.25})
        self.assertEqual(p["motor"], {"1": 0.5, "X": 0.27, "2": 0.23})
        self.assertEqual(p["favorito"], {"signo": "1", "p": 0.5})
        self.assertEqual(self.pred, self.antes)                                     # ni una probabilidad cambiada
        self.assertEqual(ids(self.c["partidos"]["2"]["senales"]), ["motor_y_cuotas_discrepan"])
        self.assertTrue(self.c["partidos"]["2"]["sin_senales"])                     # esa senal no apunta a ningun signo

    def test_dice_lo_que_no_se_sabe(self):
        self.assertEqual(self.c["partidos"]["5"]["desconocido"],
                         ["Local5: rotaciones (datos insuficientes)", "Local5: bajas y sanciones (sin fuente)",
                          "Visitante5: rotaciones (datos insuficientes)", "Visitante5: bajas y sanciones (sin fuente)"])
        self.assertIn("Visitante3: clasificación, forma y rotaciones (sin ficha)", self.c["partidos"]["3"]["desconocido"])
        self.assertIn("cuotas 1X2 del pleno (la referencia no las trae)", self.c["partidos"]["15"]["desconocido"])
        self.assertEqual(self.c["resumen"]["con_algo_desconocido"], 15)

    def test_los_dos_boletos_en_sombra_tienen_la_misma_estructura_y_la_misma_vara(self):
        par = self.c["boletos"]["por_estructura"]["1T+3D"]
        for quien in ("solo_cuotas", "experimental"):
            self.assertEqual(cp.estructura_de(par[quien]["signos"]), "1T+3D")
        self.assertGreaterEqual(par["solo_cuotas"]["p14"], par["experimental"]["p14"])   # medidos los dos con las cuotas
        self.assertEqual(par["se_apartan_en"], [i + 1 for i, (a, b) in enumerate(zip(par["solo_cuotas"]["signos"], par["experimental"]["signos"])) if a != b])
        self.assertIsNone(self.c["boletos"]["registrado"])
        self.assertIn("EN SOMBRA", self.c["boletos"]["aviso"])

    def test_el_boleto_registrado_anade_su_estructura(self):
        registro = {"jornada": 32, "guardado_en": "2026-12-25T10:00:00+00:00", "boleto": {"signos": ["1X2", "1X", "12"] + ["1"] * 11}}
        c = cp.construir(self.pred, _forma(), registro=registro, cuotas=self.CUOTAS, ahora=self.AHORA)
        self.assertEqual(sorted(c["boletos"]["por_estructura"]), ["1T+2D", "1T+3D"])
        self.assertEqual(c["boletos"]["registrado"]["estructura"], "1T+2D")
        otro = cp.construir(self.pred, _forma(), registro=dict(registro, jornada=31), cuotas=self.CUOTAS, ahora=self.AHORA)
        self.assertEqual(sorted(otro["boletos"]["por_estructura"]), ["1T+3D"])      # un registro de otra jornada no cuenta

    def test_sin_cuotas_o_con_fichas_de_otra_jornada_no_inventa(self):
        c = cp.construir(self.pred, dict(_forma(), jornada=31), ahora=self.AHORA)
        self.assertNotIn("boletos", c)
        self.assertIsNone(c["partidos"]["1"]["favorito"])
        self.assertEqual(c["partidos"]["1"]["senales"], [])
        self.assertIn("cuotas de referencia", c["partidos"]["1"]["desconocido"])
        self.assertIn("día del partido", c["partidos"]["1"]["desconocido"])

    def test_lo_guardado_antes_del_cierre_no_se_reescribe_despues(self):
        """Codex 22/12/2026: conservar siempre lo original, con los partidos sin senales y las falsas alarmas."""
        import json
        import tempfile
        import actualizar_ligas_extranjeras as le
        jornada = {"partidos": [{"num": 1, "fecha": "2026-12-26", "hora": "13:30"}]}
        with tempfile.TemporaryDirectory() as d:
            cierres = Path(d) / "cierres.json"
            cierres.write_text(json.dumps({"2026_2027": {"32": {"particulares": "2026-12-26T11:30:00+00:00"}}}), encoding="utf-8")
            le.guardar_foto(self.c, jornada, datetime(2026, 12, 26, 11, 0, tzinfo=timezone.utc), d, cierres, que="Contexto pre-cierre")
            destino = Path(d) / "2026_2027" / "jornada_32.json"
            original = destino.read_bytes()
            foto = json.loads(original)
            self.assertEqual(sum(p["sin_senales"] for p in foto["partidos"].values()), 14)      # los que no avisaban de nada tambien estan
            self.assertEqual((foto["hipotesis_version"], foto["foto_tomada_en"]), (cp.VERSION_HIPOTESIS, "2026-12-26T11:00:00+00:00"))
            # Despues del cierre llega otro contexto (otra version de las reglas, otras senales): no entra.
            otro = cp.construir(self.pred, {"jornada": 32, "partidos": {}}, cuotas=self.CUOTAS, ahora=self.AHORA)
            linea = le.guardar_foto(otro, jornada, datetime(2026, 12, 26, 18, 0, tzinfo=timezone.utc), d, cierres, que="Contexto pre-cierre")
            self.assertIn("no se toca", linea)
            self.assertEqual(destino.read_bytes(), original)


class TiposDeSorpresaTest(unittest.TestCase):
    """Segunda familia (23/12/2026): si el favorito cae, a que signo apunta. Cada senal, a UNO."""
    Q1 = {"1": 0.55, "X": 0.25, "2": 0.20}

    def _f(self, gf, gc, pj=16, **extra):
        f = ficha(**extra)
        f["balance"].update(pj=pj, gf=gf, gc=gc)
        return f

    def test_poco_gol_apunta_al_empate_y_defensa_floja_a_la_derrota(self):
        s, mirables = cp.tipos_de_sorpresa(self.Q1, {"local": self._f(14, 30), "visitante": self._f(26, 14)})
        self.assertEqual({x["id"]: x["apunta_a"] for x in s},
                         {"favorito_marca_poco": "X", "rival_encaja_poco": "X", "favorito_encaja_mucho": "2", "rival_marca_mucho": "2"})
        self.assertTrue(all(x["efecto"] in ("empate", "derrota") for x in s))
        self.assertEqual(sorted(mirables), ["favorito_encaja_mucho", "favorito_marca_poco", "rival_encaja_poco", "rival_marca_mucho"])

    def test_con_favorito_visitante_la_derrota_es_el_1(self):
        q = {"1": 0.20, "X": 0.25, "2": 0.55}
        local = self._f(20, 20, casa=(5, 1, 0))                      # 16 puntos en 6 en su campo
        s, mirables = cp.tipos_de_sorpresa(q, {"local": local, "visitante": self._f(20, 26)})
        self.assertEqual({x["id"]: x["apunta_a"] for x in s}, {"favorito_encaja_mucho": "1", "rival_fuerte_en_su_campo": "1"})
        self.assertIn("rival_fuerte_en_su_campo", mirables)
        # con el favorito en casa esa hipotesis no se puede mirar: no es una senal ausente
        self.assertNotIn("rival_fuerte_en_su_campo", cp.tipos_de_sorpresa(self.Q1, {"local": local, "visitante": self._f(20, 20)})[1])

    def test_sin_datos_no_se_mira_y_un_equipo_normal_no_da_nada(self):
        self.assertEqual(cp.tipos_de_sorpresa(self.Q1, {"local": {"estado": "sin_fuente"}, "visitante": None}), ([], []))
        self.assertEqual(cp.tipos_de_sorpresa(None, {}), ([], []))
        pocos = cp.tipos_de_sorpresa(self.Q1, {"local": self._f(2, 9, pj=6), "visitante": self._f(9, 2, pj=6)})
        self.assertEqual(pocos, ([], []))                            # menos de 8 partidos de liga
        s, mirables = cp.tipos_de_sorpresa(self.Q1, {"local": self._f(22, 20), "visitante": self._f(20, 22)})
        self.assertEqual((s, len(mirables)), ([], 4))

    def test_el_goleador_el_portero_y_la_defensa_del_favorito(self):
        rot = {"estado": "ok", "habituales_detalle": [
            {"n": "Portero", "linea": "porteria", "goles": 0}, {"n": "Central A", "linea": "defensa", "goles": 1},
            {"n": "Central B", "linea": "defensa", "goles": 0}, {"n": "Nueve", "linea": "delantera", "goles": 6}, {"n": "Extremo", "linea": "delantera", "goles": 2}],
            "ausencias": {"habituales": [{"n": "Nueve", "linea": "delantera"}, {"n": "Portero", "linea": "porteria"}, {"n": "Central A", "linea": "defensa"}]}}
        s, mirables = cp.tipos_de_sorpresa(self.Q1, {"local": self._f(22, 20, rotacion=rot), "visitante": self._f(20, 22)})
        por = {x["id"]: x for x in s}
        self.assertEqual(sorted(por), ["favorito_sin_su_goleador", "favorito_sin_su_portero"])     # un solo defensa no es 'bajas atras'
        self.assertEqual((por["favorito_sin_su_goleador"]["apunta_a"], por["favorito_sin_su_portero"]["apunta_a"]), ("X", "2"))
        self.assertEqual(por["favorito_sin_su_goleador"]["certeza"], cp.VISTA)                   # ausencia vista, no baja confirmada
        self.assertIn("favorito_con_bajas_atras", mirables)
        # las ausencias del RIVAL no cuentan para estas hipotesis
        s2, _ = cp.tipos_de_sorpresa(self.Q1, {"local": self._f(22, 20), "visitante": self._f(20, 22, rotacion=rot)})
        self.assertEqual(s2, [])

    def test_son_otra_familia_no_entran_en_las_senales_ni_en_el_experimental(self):
        self.assertFalse(set(cp.HIPOTESIS_DE_TIPO) & set(cp.HIPOTESIS))
        forma = _forma()
        forma["partidos"]["5"]["local"]["balance"].update(gf=10, gc=30)
        con = cp.construir(_prediccion(), forma, cuotas=ConstruirTest.CUOTAS, fuente_cuotas="p", ahora=ConstruirTest.AHORA)
        sin = cp.construir(_prediccion(), _forma(), cuotas=ConstruirTest.CUOTAS, fuente_cuotas="p", ahora=ConstruirTest.AHORA)
        self.assertEqual(sorted(t["id"] for t in con["partidos"]["5"]["tipo_de_sorpresa"]), ["favorito_encaja_mucho", "favorito_marca_poco"])
        self.assertEqual(con["partidos"]["5"]["senales"], [])
        self.assertEqual(con["boletos"], sin["boletos"])
        self.assertEqual(con["hipotesis_version"], sin["hipotesis_version"])
        self.assertEqual(set(con["tipos_de_sorpresa"]["hipotesis"]), set(cp.HIPOTESIS_DE_TIPO))
        self.assertIn("capacidad_de_remontada", con["tipos_de_sorpresa"]["no_se_puede_mirar"])


class PronosticoDeSorpresasTest(unittest.TestCase):
    AHORA = datetime(2026, 12, 22, 18, 0, tzinfo=timezone.utc)
    CUOTAS = ([{"1": 0.60, "X": 0.22, "2": 0.18}, {"1": 0.36, "X": 0.33, "2": 0.31}, {"1": 0.30, "X": 0.30, "2": 0.40}, {"1": 0.80, "X": 0.13, "2": 0.07}]
              + [{"1": 0.50, "X": 0.27, "2": 0.23}] * 10)

    def _c(self, obs=None, registro=None):
        return cp.construir(_prediccion(), _forma(), None, {"jornada": 32, "observaciones": obs or []}, registro, self.CUOTAS, "cuotas de prueba", ahora=self.AHORA)

    def _obs(self, num, pronostico, signos, confianza="media", momento="antes_del_cierre", ident=None):
        return {"id": ident or f"{num}{pronostico}{confianza}", "num": num, "que_se_vio": "lo que se vio", "fuente": "prensa", "observado_en": "2026-12-22T10:00:00+00:00",
                "momento": momento, "signos_sugeridos": signos, "pronostico": pronostico, "confianza": confianza}

    def test_las_cuotas_contestan_cada_pregunta_y_el_ojeador_se_abstiene_si_no_guardo_nada(self):
        p = self._c()["pronostico_de_sorpresas"]
        cat = p["categorias"]
        self.assertEqual([(f["num"], f["signo"]) for f in cat["x"]["metodos"]["cuotas"]], [(2, "X"), (3, "X"), (5, "X")])
        # sorpresa concreta: solo en partidos con dueno (favorito al 45 % o mas); el 2 y el 3 no lo tienen
        self.assertEqual([(f["num"], f["signo"]) for f in cat["sorpresa"]["metodos"]["cuotas"]], [(5, "X"), (6, "X"), (7, "X")])
        dudoso = cat["favorito_dudoso"]["metodos"]["cuotas"][0]
        self.assertEqual((dudoso["num"], dudoso["signo"], dudoso["acierta_si"], dudoso["p_de_acertar"]), (1, "1", "no_sale_el_signo", 0.4))
        # X fija: solo donde ningun signo llega al 45 % (el 2 y el 3); la mas alta es la del 2
        self.assertEqual([(f["num"], f["signo"]) for f in cat["x_fija"]["metodos"]["cuotas"]], [(2, "X")])
        # profundas: un signo por partido, aunque el 4 tenga dos por debajo del 20 %
        self.assertEqual([(f["num"], f["signo"]) for f in cat["profunda"]["metodos"]["cuotas"]], [(1, "2"), (4, "X")])
        for c in cat.values():
            self.assertIn("ojeador", c["abstenciones"])
            self.assertTrue(all(len(filas) <= c["selecciones_como_mucho"] for filas in c["metodos"].values()))
        self.assertNotIn("cuotas", cat["x_fija"]["abstenciones"])
        self.assertEqual(p["boleto_de_referencia"], "solo_cuotas_1T+3D")

    def test_cada_seleccion_dice_si_esta_cubierta_y_que_signo_habria_que_quitar(self):
        cat = self._c()["pronostico_de_sorpresas"]["categorias"]
        boleto = self._c()["pronostico_de_sorpresas"]["boleto"]
        for f in cat["x"]["metodos"]["cuotas"]:
            self.assertEqual(f["cubierto_en_el_boleto"], "X" in boleto[f["num"] - 1])
            if f["cubierto_en_el_boleto"]:
                self.assertIsNone(f["signo_sacrificado"])
            else:
                self.assertEqual(f["signo_sacrificado"]["entraria"], "X")
                self.assertIn(f["signo_sacrificado"]["signo"], boleto[f["signo_sacrificado"]["num"] - 1])
        for campo in ("partido", "signo", "probabilidad", "motivo", "fuente", "hora", "confianza"):
            self.assertIn(campo, cat["x"]["metodos"]["cuotas"][0])

    def test_el_ojeador_entra_con_su_confianza_y_solo_con_lo_guardado_antes_del_cierre(self):
        obs = [self._obs(7, "x", ["X"], "baja"), self._obs(8, "x", ["X"], "alta"), self._obs(9, "x", ["X"], "media"), self._obs(10, "x", ["X"], "baja", ident="z"),
               self._obs(11, "x", ["X"], "alta", momento="antes_del_partido"), self._obs(12, "x", ["X"], "alta", momento="historica"),
               self._obs(1, "favorito_dudoso", []), self._obs(2, "x_fija", ["X"], "alta"),
               self._obs(1, "profunda", ["2"]), self._obs(5, "profunda", ["2"]),        # el 2 del partido 5 esta al 23 %: no es profunda
               {"id": "sin", "num": 6, "que_se_vio": "sin pronostico", "momento": "antes_del_cierre", "signos_sugeridos": ["X"]}]
        cat = self._c(obs)["pronostico_de_sorpresas"]["categorias"]
        ojo = cat["x"]["metodos"]["ojeador"]
        self.assertEqual([(f["num"], f["confianza"]) for f in ojo], [(8, "alta"), (9, "media"), (7, "baja")])   # tres como mucho, por confianza
        self.assertEqual((ojo[0]["fuente"], ojo[0]["hora"], ojo[0]["motivo"]), ("prensa", "2026-12-22T10:00:00+00:00", "lo que se vio"))
        dudoso = cat["favorito_dudoso"]["metodos"]["ojeador"][0]
        self.assertEqual((dudoso["num"], dudoso["signo"], dudoso["acierta_si"]), (1, "1", "no_sale_el_signo"))
        self.assertEqual([(f["num"], f["signo"]) for f in cat["x_fija"]["metodos"]["ojeador"]], [(2, "X")])
        self.assertEqual([(f["num"], f["signo"]) for f in cat["profunda"]["metodos"]["ojeador"]], [(1, "2")])
        self.assertNotIn("ojeador", cat["x"]["abstenciones"])
        self.assertIn("ojeador", cat["sorpresa"]["abstenciones"])
        # lo que no entra queda anotado con su motivo, no se pierde
        self.assertEqual([(d["num"], d["observacion"]) for d in cat["x"]["descartadas_del_ojeador"]], [(10, "z")])
        self.assertEqual([(d["num"], d["signo"]) for d in cat["profunda"]["descartadas_del_ojeador"]], [(5, "2")])
        self.assertIn("20 %", cat["profunda"]["descartadas_del_ojeador"][0]["motivo"])

    def test_el_ojeador_cumple_las_mismas_condiciones_que_los_demas(self):
        """Codex 23/12/2026: se aceptaba como sorpresa el signo favorito y como favorito seguro un equipo al 43 %."""
        obs = [self._obs(5, "sorpresa", ["1"], ident="favorito"),            # el 1 es el favorito (50 %)
               self._obs(2, "sorpresa", ["2"], ident="sin_dueno"),           # 36/33/31: no hay dueno
               self._obs(6, "sorpresa", ["X"], ident="buena"), self._obs(6, "sorpresa", ["2"], "baja", ident="mismo_partido"),
               self._obs(2, "favorito_dudoso", [], ident="al_36"),           # favorito al 36 %: no es 'seguro'
               self._obs(1, "x_fija", ["X"], ident="con_dueno")]             # el 1 esta al 60 %
        cat = self._c(obs)["pronostico_de_sorpresas"]["categorias"]
        self.assertEqual([(f["num"], f["signo"]) for f in cat["sorpresa"]["metodos"]["ojeador"]], [(6, "X")])
        self.assertEqual({d["observacion"] for d in cat["sorpresa"]["descartadas_del_ojeador"]}, {"favorito", "sin_dueno", "mismo_partido"})
        self.assertEqual(cat["favorito_dudoso"]["metodos"]["ojeador"], [])
        self.assertIn("55 %", cat["favorito_dudoso"]["descartadas_del_ojeador"][0]["motivo"])
        self.assertEqual(cat["x_fija"]["metodos"]["ojeador"], [])
        # y las condiciones son las mismas para todos: ninguna seleccion de ningun metodo las incumple
        for categoria, c in cat.items():
            for filas in c["metodos"].values():
                self.assertEqual(len({f["num"] for f in filas}), len(filas), categoria)          # un partido por seleccion
                for f in filas:
                    self.assertTrue(cp.elegible(categoria, f["signo"], self.CUOTAS[f["num"] - 1])[0], (categoria, f["metodo"], f["num"]))

    def test_las_profundas_del_motor_son_de_partidos_distintos(self):
        """Codex 23/12/2026, J32: el motor elegia a la vez la X y el 2 del Celtic."""
        motor = self._c()["pronostico_de_sorpresas"]["categorias"]["profunda"]["metodos"]["motor"]
        self.assertEqual([f["num"] for f in motor], [4, 1])            # en el 4 el motor sube la X y el 2: solo entra una
        self.assertEqual(len({f["num"] for f in motor}), len(motor))

    def test_un_mismo_signo_no_se_sacrifica_dos_veces(self):
        """Codex 23/12/2026, J32: las tres X del motor se pagaban con la misma X del Aston Villa."""
        un_doble = ["1X"] + ["1"] * 13
        p = self._c(registro={"jornada": 32, "boleto": {"signos": un_doble}, "guardado_en": "2026-12-22T12:00:00+00:00"})["pronostico_de_sorpresas"]
        x = p["categorias"]["x"]
        filas = x["metodos"]["cuotas"]
        self.assertEqual([f["num"] for f in filas], [2, 3, 5])
        donantes = {(f["signo_sacrificado"]["num"], f["signo_sacrificado"]["signo"]) for f in filas}
        self.assertEqual(len(donantes), 1)                               # una a una, las tres piden el mismo signo
        self.assertTrue(all(f["signo_sacrificado"]["lo_usa_tambien_otra_seleccion"] for f in filas))
        conjunto = x["conjuntos"]["cuotas"]
        # a la vez, cada cambio parte del boleto que dejo el anterior: ningun signo sale dos veces,
        # y con un solo doble las otras dos X solo caben quitando el favorito de su propio partido
        salen = [(a["sale"]["num"], a["sale"]["signo"]) for a in conjunto["aplicados"]]
        self.assertEqual(len(set(salen)), len(salen))
        self.assertEqual(salen.count((1, "X")), 1)
        self.assertEqual(len(conjunto["aplicados"]) + len(conjunto["no_caben"]), 3)
        for a in conjunto["aplicados"]:
            self.assertIn("X", conjunto["signos"][a["entra"]["num"] - 1])
        self.assertNotEqual(conjunto["p14"], conjunto["p14_del_boleto"])                          # el 14 se recalcula con el boleto conjunto
        self.assertEqual((conjunto["columnas"], conjunto["coste_eur"], conjunto["estructura"], conjunto["mismo_coste_que_el_boleto"]), (2, 1.5, "0T+1D", True))
        self.assertEqual(sum(len(s) for s in conjunto["signos"]), sum(len(s) for s in un_doble))
        tres = ["1X", "1X", "1X"] + ["1"] * 11                            # con tres dobles caben mas, cada uno con su donante
        c3 = self._c(registro={"jornada": 32, "boleto": {"signos": tres}, "guardado_en": "x"})["pronostico_de_sorpresas"]["categorias"]["x"]["conjuntos"]["cuotas"]
        salen = [(a["sale"]["num"], a["sale"]["signo"]) for a in c3["aplicados"]]
        self.assertEqual(len(set(salen)), len(salen))
        self.assertEqual(c3["columnas"], 8)
        for a in c3["aplicados"]:
            self.assertIn(a["entra"]["signo"], c3["signos"][a["entra"]["num"] - 1])
        import intercambios_boleto as ib
        self.assertAlmostEqual(c3["p14"], ib.p13_p14(c3["signos"], self.CUOTAS)[1], places=6)

    def test_no_cambia_la_prediccion_ni_los_boletos(self):
        pred = _prediccion()
        antes = copy.deepcopy(pred)
        con = cp.construir(pred, _forma(), None, {"jornada": 32, "observaciones": [self._obs(8, "x", ["X"], "alta")]}, None, self.CUOTAS, "p", ahora=self.AHORA)
        self.assertEqual(pred, antes)
        self.assertEqual(con["boletos"], self._c()["boletos"])

    def test_con_boleto_registrado_la_cobertura_se_mide_sobre_ese(self):
        signos = ["1", "1X2", "12", "1", "1X", "1X", "1", "1", "1", "1", "1", "1", "1", "1"]
        p = self._c(registro={"jornada": 32, "boleto": {"signos": signos}, "guardado_en": "2026-12-22T12:00:00+00:00"})["pronostico_de_sorpresas"]
        self.assertEqual((p["boleto_de_referencia"], p["boleto"]), ("registrado", signos))
        x = {f["num"]: f["cubierto_en_el_boleto"] for f in p["categorias"]["x"]["metodos"]["cuotas"]}
        self.assertEqual(x, {2: True, 3: False, 5: True})


if __name__ == "__main__":
    unittest.main()
