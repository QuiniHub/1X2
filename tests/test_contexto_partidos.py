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
        self.assertEqual(cp.VERSION_HIPOTESIS, "2026-12-22.2")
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


if __name__ == "__main__":
    unittest.main()
