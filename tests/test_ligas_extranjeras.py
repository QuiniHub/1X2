"""Ficha deportiva de los equipos: clasificacion, forma, descanso y copas (22/12/2026)."""
import json
import sys
import tempfile
import unittest
from unittest import mock
from datetime import date, datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import actualizar_ligas_extranjeras as le


def _entrada(nombre, puesto, pts, pj, g, e, p, gf, gc):
    st = {"rank": puesto, "points": pts, "gamesPlayed": pj, "wins": g, "ties": e, "losses": p,
          "pointsFor": gf, "pointsAgainst": gc}
    return {"team": {"displayName": nombre}, "stats": [{"name": k, "value": float(v)} for k, v in st.items()]}


TABLAS = {
    "eng.1": [_entrada("Newcastle United", 1, 6, 3, 2, 0, 1, 5, 2), _entrada("Aston Villa", 2, 4, 3, 1, 1, 1, 3, 3),
              _entrada("Leeds United", 3, 1, 2, 0, 1, 1, 1, 4)],
    "sco.1": [_entrada("Dundee", 1, 3, 1, 1, 0, 0, 2, 0), _entrada("Dundee United", 2, 0, 1, 0, 0, 1, 0, 2)],
}
MARCADORES = {  # (liga, AAAAMMDD) -> [(local, goles, visitante, goles, estado)]
    ("eng.1", "20260801"): [("Aston Villa", 1, "Newcastle United", 2, "STATUS_FULL_TIME")],
    ("eng.1", "20260808"): [("Newcastle United", 3, "Leeds United", 0, "STATUS_FULL_TIME")],
    ("eng.1", "20260815"): [("Leeds United", 1, "Aston Villa", 1, "STATUS_FULL_TIME")],
    ("eng.1", "20260820"): [("Aston Villa", 1, "Newcastle United", 0, "STATUS_FULL_TIME")],
    ("eng.1", "20260822"): [("Aston Villa", 0, "Leeds United", 0, "STATUS_SCHEDULED")],
    ("sco.1", "20260801"): [("Dundee", 2, "Dundee United", 0, "STATUS_FULL_TIME")],
    ("eng.league_cup", "20260818"): [("Leeds United", 1, "Aston Villa", 1, "STATUS_FINAL_PEN"),
                                     ("Newcastle United", 2, "Fleetwood Town", 1, "STATUS_FINAL_AET"),
                                     ("Hull City", 0, "Chelsea", 0, "STATUS_POSTPONED")],
    ("esp.copa_del_rey", "20260819"): [("Girona", 0, "Alavés", 3, "STATUS_FULL_TIME"), ("Deportivo", 2, "Mirandés", 1, "STATUS_FULL_TIME")],
}
NOMBRES_COPA = {"eng.league_cup": "English Carabao Cup", "esp.copa_del_rey": "Spanish Copa del Rey"}


class Fuente:
    def __init__(self):
        self.pedidas = []

    def __call__(self, url, parametros):
        liga = url.split("/soccer/")[1].split("/")[0]
        self.pedidas.append((liga, url.rsplit("/", 1)[1], parametros.get("dates")))
        if url.endswith("/standings"):
            return {"children": [{"standings": {"entries": TABLAS.get(liga, [])}}]}
        return {"leagues": [{"name": NOMBRES_COPA[liga]}] if liga in NOMBRES_COPA else [],
                "events": [{"date": f"{parametros['dates'][:4]}-{parametros['dates'][4:6]}-{parametros['dates'][6:]}T14:00Z",
                            "competitions": [{"status": {"type": {"name": estado}},
                                              "competitors": [{"homeAway": "home", "score": str(gl), "team": {"displayName": loc}},
                                                              {"homeAway": "away", "score": str(gv), "team": {"displayName": vis},
                                                               "winner": estado == "STATUS_FINAL_PEN"}]}]}
                           for loc, gl, vis, gv, estado in MARCADORES.get((liga, parametros["dates"]), [])]}


class LigasExtranjerasTest(unittest.TestCase):
    HOY = date(2026, 8, 21)

    def _actualizar(self, equipos, directorio, fuente=None, paises=()):
        fuente = fuente or Fuente()
        datos, resumen = le.actualizar(equipos, paises, hoy=self.HOY, directorio=directorio, pedir=fuente, pausa=0)
        return datos, resumen, fuente

    def test_la_clasificacion_trae_ganados_empatados_perdidos_y_goles(self):
        tabla = le.clasificacion_de({"children": [{"standings": {"entries": TABLAS["eng.1"]}}]})
        self.assertEqual(tabla[0], {"equipo": "Newcastle United", "pos": 1, "pts": 6, "pj": 3, "g": 2, "e": 0, "p": 1, "gf": 5, "gc": 2})
        self.assertEqual(le.clasificacion_de({"children": [{"standings": {"entries": [{"team": {}, "stats": []}]}}]}), [])

    def test_solo_pide_resultados_de_las_ligas_con_equipos_de_la_jornada(self):
        with tempfile.TemporaryDirectory() as d:
            datos, resumen, fuente = self._actualizar(["Newcastle", "Aston Villa"], d)
            self.assertEqual(sorted({liga for liga, que, _ in fuente.pedidas if que == "standings"}), sorted(le.LIGAS))
            self.assertEqual({liga for liga, que, _ in fuente.pedidas if que == "scoreboard"}, {"eng.1", "eng.fa", "eng.league_cup"})
            self.assertEqual(list(resumen), ["Premier League", "eng.fa", "English Carabao Cup"])   # el nombre de la copa, el de la fuente
            self.assertEqual(len(datos["competiciones"]["eng.1"]["partidos"]), 4)      # el aplazado no cuenta
            self.assertEqual(datos["competiciones"]["sco.1"]["partidos"], [])
            self.assertTrue((Path(d) / "2026_2027.json").exists())

    def test_no_mezcla_el_fichero_de_las_copas_europeas(self):
        """Primera version (22/12/2026): leia data/memoria_ia/europa y el Liverpool salia dos
        veces, en la Champions y en la Premier, asi que diez equipos se quedaban sin ficha."""
        with tempfile.TemporaryDirectory() as d:
            datos, _, _ = self._actualizar(["Newcastle"], d)
            self.assertEqual(sorted(datos["competiciones"]), sorted(le.LIGAS))
            self.assertEqual(sorted(datos["copas"]), ["eng.fa", "eng.league_cup"])
        con_copa = {"competiciones": {"uefa.champions": {"clasificacion": [{"equipo": "Aston Villa"}]},
                                      "eng.1": {"clasificacion": [{"equipo": "Aston Villa"}]}}}
        self.assertEqual(le.buscar_equipo("Aston Villa", con_copa), ("eng.1", "Aston Villa"))

    def test_la_segunda_vez_solo_repite_los_ultimos_dias(self):
        with tempfile.TemporaryDirectory() as d:
            self._actualizar(["Newcastle"], d)
            _, _, fuente = self._actualizar(["Newcastle"], d)
            dias = [f for liga, que, f in fuente.pedidas if que == "scoreboard" and liga == "eng.1"]
            self.assertEqual(dias, ["20260819", "20260820", "20260821"])
        self.assertEqual(len(le.dias_pendientes([], date(2026, 8, 3), date(2026, 7, 25))), 10)   # cualquier dia de la semana

    def test_el_nombre_igual_manda_sobre_el_contenido(self):
        with tempfile.TemporaryDirectory() as d:
            datos, _, _ = self._actualizar(["Dundee", "Leeds"], d)
        self.assertEqual(le.buscar_equipo("Dundee", datos), ("sco.1", "Dundee"))
        self.assertEqual(le.buscar_equipo("Dundee United", datos), ("sco.1", "Dundee United"))
        self.assertEqual(le.buscar_equipo("Newcastle", datos), ("eng.1", "Newcastle United"))
        self.assertEqual(le.buscar_equipo("Leeds", datos), ("eng.1", "Leeds United"))
        self.assertEqual(le.buscar_equipo("United", datos), (None, None))           # tres candidatos
        self.assertEqual(le.buscar_equipo("Aston Villa W", datos), (None, None))    # el femenino no es el primer equipo
        self.assertEqual(le.buscar_equipo("Getafe", datos), (None, None))

    def test_la_ficha_cuenta_solo_lo_jugado_antes_de_la_jornada(self):
        with tempfile.TemporaryDirectory() as d:
            datos, _, _ = self._actualizar(["Aston Villa", "Newcastle"], d)
        f = le.ficha_equipo("Aston Villa", "local", datos, hasta="2026-08-18")
        self.assertEqual((f["pos"], f["de"], f["pts"], f["liga"]), (2, 3, 4, "Premier League"))
        self.assertEqual([(x["fecha"], x["casa"], x["rival"], x["gf"], x["gc"], x["r"]) for x in f["ultimos"]],
                         [("2026-08-15", False, "Leeds United", 1, 1, "E"), ("2026-08-01", True, "Newcastle United", 1, 2, "D")])
        self.assertEqual(f["en_su_campo"]["donde"], "casa")
        self.assertEqual([x["rival"] for x in f["en_su_campo"]["ultimos"]], ["Newcastle United"])
        self.assertEqual(f["en_su_campo"]["balance"], {"pj": 1, "g": 0, "e": 0, "p": 1, "gf": 1, "gc": 2})
        self.assertEqual(f["balance"], {"pj": 2, "g": 0, "e": 1, "p": 1, "gf": 2, "gc": 3})
        self.assertFalse(f["cuadra_con_clasificacion"])     # la tabla ya lleva el partido del dia 20
        todo = le.ficha_equipo("Aston Villa", "local", datos)
        self.assertTrue(todo["cuadra_con_clasificacion"])
        self.assertEqual(todo["ultimos"][0]["r"], "V")
        self.assertIsNone(todo["descanso_dias"])            # sin fecha del partido no hay descanso que contar
        fuera = le.ficha_equipo("Newcastle", "visitante", datos)
        self.assertEqual((fuera["en_su_campo"]["donde"], [x["r"] for x in fuera["en_su_campo"]["ultimos"]]), ("fuera", ["D", "V"]))
        self.assertEqual(le.ficha_equipo("Getafe", "local", datos), {"equipo": "Getafe", "estado": "sin_fuente"})

    def test_descanso_y_copa_entre_semana_con_prorroga_y_penaltis(self):
        with tempfile.TemporaryDirectory() as d:
            datos, _, _ = self._actualizar(["Aston Villa", "Newcastle", "Leeds"], d)
        copa = datos["copas"]["eng.league_cup"]["partidos"]
        self.assertEqual(len(copa), 2)                                  # el aplazado no es un partido jugado
        villa = le.ficha_equipo("Aston Villa", "visitante", datos, hasta="2026-08-20")
        self.assertEqual(villa["ultimo_partido"], {"fecha": "2026-08-18", "casa": False, "rival": "Leeds United", "gf": 1, "gc": 1, "r": "E",
                                                   "competicion": "English Carabao Cup", "prorroga": True, "penaltis": True, "pasa": True,
                                                   "codigo": "eng.league_cup", "equipo_fuente": "Aston Villa"})   # para buscar su alineacion
        self.assertEqual(villa["descanso_dias"], 2)
        self.assertEqual(len(villa["otros_recientes"]), 1)
        self.assertEqual(len(villa["ultimos"]), 2)                      # la copa no entra en los ultimos de LIGA
        leeds = le.ficha_equipo("Leeds", "local", datos, hasta="2026-08-20")
        self.assertEqual((leeds["otros_recientes"][0]["penaltis"], leeds["otros_recientes"][0]["pasa"]), (True, False))
        newcastle = le.ficha_equipo("Newcastle", "local", datos, hasta="2026-08-22")
        self.assertEqual((newcastle["ultimo_partido"]["competicion"], newcastle["descanso_dias"]), ("Premier League", 2))
        self.assertEqual([(x["rival"], x.get("prorroga"), x.get("penaltis")) for x in newcastle["otros_recientes"]], [("Fleetwood Town", True, None)])
        tarde = le.ficha_equipo("Newcastle", "local", datos, hasta="2026-09-20")
        self.assertEqual(tarde["otros_recientes"], [])                  # solo las dos ultimas semanas
        # Europa: del fichero de las copas europeas, con el mismo nombre de la fuente
        europa = {"competiciones": {"uefa.champions": {"nombre": "Champions", "partidos": [
            {"fecha": "2026-08-19", "local": "Aston Villa", "visitante": "Lille", "gl": 2, "gv": 0}]}}}
        self.assertEqual(le.ficha_equipo("Aston Villa", "local", datos, "2026-08-20", europa=europa)["ultimo_partido"]["competicion"], "Champions")

    def _repo(self, d):
        """Clasificacion y calendario minimos de Primera y Segunda, como los del repo."""
        def tabla(*filas):
            return [{"posicion": i + 1, "equipo": n, "pj": pj, "g": g, "e": e, "p": p, "gf": gf, "gc": gc, "puntos": 3 * g + e}
                    for i, (n, pj, g, e, p, gf, gc) in enumerate(filas)]
        def jugado(loc, vis, fecha, res):
            return {"local": loc, "visitante": vis, "fecha": fecha, "resultado": res, "estado": "Jugado" if res else "Pendiente"}
        (Path(d) / "clasificaciones_oficiales.json").write_text(json.dumps({"actualizado_en": "2026-08-21T09:00:00+00:00",
            "primera": tabla(("Deportivo Alaves", 2, 1, 1, 0, 3, 1), ("RC Deportivo de La Coruna", 2, 1, 0, 1, 2, 3), ("FC Barcelona", 1, 0, 1, 0, 1, 1),
                             ("RCD Espanyol de Barcelona", 1, 0, 0, 1, 0, 1)),
            "segunda": tabla(("Tenerife", 1, 1, 0, 0, 2, 0), ("Real Sociedad B", 1, 0, 0, 1, 0, 2))}), encoding="utf-8")
        (Path(d) / "calendario_primera.json").write_text(json.dumps({"jornadas": [
            {"jornada": 1, "partidos": [jugado("Deportivo Alaves", "RC Deportivo de La Coruna", "2026-08-15", "2-0"),
                                        jugado("RC Deportivo de La Coruna", "RCD Espanyol de Barcelona", "2026-08-16", "1-0")]},
            {"jornada": 2, "partidos": [jugado("FC Barcelona", "Deportivo Alaves", "2026-08-18", "1-1"),
                                        jugado("RCD Espanyol de Barcelona", "FC Barcelona", "2026-08-30", "")]}]}), encoding="utf-8")
        (Path(d) / "calendario_segunda.json").write_text(json.dumps({"jornadas": [
            {"jornada": 1, "partidos": [jugado("CD Tenerife", "Real Sociedad B", "2026-08-15", "2-0")]}]}), encoding="utf-8")

    def test_primera_y_segunda_salen_del_repo(self):
        with tempfile.TemporaryDirectory() as d:
            self._repo(d)
            datos = le.con_espana({}, d)
        self.assertEqual(sorted(datos["competiciones"]), ["esp.1", "esp.2"])
        self.assertEqual(len(datos["competiciones"]["esp.1"]["partidos"]), 3)            # el pendiente no cuenta
        self.assertEqual(datos["competiciones"]["esp.2"]["clasificacion"][0]["equipo"], "CD Tenerife")   # el nombre del calendario
        f = le.ficha_equipo("Deportivo Alaves", "visitante", datos, hasta="2026-08-22", liga="esp.1")
        self.assertEqual((f["pos"], f["pts"], f["liga"], f["fuente"], f["cuadra_con_clasificacion"]),
                         (1, 4, "Primera División", le.FUENTE_ESPANA, True))
        self.assertEqual([x["r"] for x in f["ultimos"]], ["E", "V"])
        self.assertIsNone(f["nombre_espn"])                 # sin la tabla de ESPN no se sabe como lo llama: no se inventa
        self.assertEqual((f["descanso_dias"], f["en_su_campo"]["balance"]["pj"]), (4, 1))
        # un filial que juega en Segunda es un equipo de Segunda; sin decir la liga, no se busca
        self.assertEqual(le.buscar_equipo("R. Sociedad B", datos, "esp.2"), ("esp.2", "Real Sociedad B"))
        self.assertEqual(le.buscar_equipo("R. Sociedad B", datos), (None, None))
        self.assertEqual(le.buscar_equipo("Tenerife", datos, "esp.2"), ("esp.2", "CD Tenerife"))
        self.assertEqual(le.buscar_equipo("FC Barcelona", datos, "esp.1"), ("esp.1", "FC Barcelona"))   # y no el Espanyol de Barcelona
        self.assertEqual(le.buscar_equipo("Barcelona (F)", datos), (None, None))          # la Liga F no es la Primera masculina

    def test_los_nombres_de_espn_se_casan_con_las_dos_tablas(self):
        """'Deportivo' en ESPN es el de La Coruna, aunque la palabra este en 'Deportivo Alaves'."""
        def fila(n, pj, pts, gf, gc):
            return {"equipo": n, "pj": pj, "pts": pts, "gf": gf, "gc": gc}
        nuestra = [fila("Deportivo Alaves", 2, 4, 3, 1), fila("RC Deportivo de La Coruna", 2, 3, 2, 3), fila("FC Barcelona", 1, 1, 1, 1),
                   fila("RCD Espanyol de Barcelona", 1, 0, 0, 1), fila("Real Sociedad B", 1, 0, 0, 2)]
        espn = [fila("Alavés", 2, 4, 3, 1), fila("Deportivo", 2, 3, 2, 3), fila("Barcelona", 1, 1, 1, 1), fila("Espanyol", 1, 0, 0, 1)]
        self.assertEqual(le.nombres_espn(nuestra, espn), {"Deportivo Alaves": "Alavés", "RC Deportivo de La Coruna": "Deportivo",
                                                          "FC Barcelona": "Barcelona", "RCD Espanyol de Barcelona": "Espanyol"})
        # con las cifras desfasadas sigue saliendo por descarte; sin tabla de ESPN no se inventa nada
        desfasada = [fila("Alavés", 3, 7, 5, 1), fila("Deportivo", 3, 3, 2, 5), fila("Barcelona", 2, 4, 3, 1), fila("Espanyol", 2, 0, 0, 3)]
        self.assertEqual(le.nombres_espn(nuestra, desfasada)["RC Deportivo de La Coruna"], "Deportivo")
        self.assertEqual(le.nombres_espn(nuestra, None), {})
        self.assertIsNone(le.nombre_en_espn("Deportivo Alaves", {"Deportivo", "Girona"}))     # por nombre contenido, nunca
        self.assertEqual(le.nombre_en_espn("Club Atletico de Madrid", {"Atlético Madrid", "Arosa"}), "Atlético Madrid")
        self.assertIsNone(le.nombre_en_espn("Real Sociedad B", {"Real Sociedad"}))

    def test_la_copa_del_rey_llega_a_la_ficha_del_equipo_correcto(self):
        with tempfile.TemporaryDirectory() as d, tempfile.TemporaryDirectory() as repo:
            self._repo(repo)
            fuente = Fuente()
            TABLAS["esp.1"] = [_entrada("Alavés", 1, 4, 2, 1, 1, 0, 3, 1), _entrada("Deportivo", 2, 3, 2, 1, 0, 1, 2, 3),
                               _entrada("Barcelona", 3, 1, 1, 0, 1, 0, 1, 1), _entrada("Espanyol", 4, 0, 1, 0, 0, 1, 0, 1)]
            try:
                datos, resumen, _ = self._actualizar([], d, fuente, paises=("esp",))
            finally:
                TABLAS.pop("esp.1")
            self.assertEqual({liga for liga, que, _ in fuente.pedidas if que == "standings"}, {"esp.1", "esp.2"})   # sin extranjeros no se piden sus tablas
            self.assertIn("Spanish Copa del Rey", resumen)
            datos = le.con_espana(datos, repo)
        alaves = le.ficha_equipo("Deportivo Alaves", "local", datos, hasta="2026-08-22", liga="esp.1")
        depor = le.ficha_equipo("RC Deportivo de La Coruna", "visitante", datos, hasta="2026-08-22", liga="esp.1")
        self.assertEqual([(x["rival"], x["gf"], x["gc"], x["competicion"]) for x in alaves["otros_recientes"]], [("Girona", 3, 0, "Spanish Copa del Rey")])
        self.assertEqual([(x["rival"], x["gf"], x["gc"]) for x in depor["otros_recientes"]], [("Mirandés", 2, 1)])
        self.assertEqual((alaves["descanso_dias"], depor["descanso_dias"]), (3, 3))
        self.assertEqual((alaves["nombre_espn"], depor["nombre_espn"]), ("Alavés", "Deportivo"))
        self.assertEqual((alaves["otros_recientes"][0]["codigo"], alaves["otros_recientes"][0]["equipo_fuente"]), ("esp.copa_del_rey", "Alavés"))

    def test_la_foto_de_las_fichas_se_guarda_antes_del_cierre_y_luego_no_se_toca(self):
        """Codex 22/12/2026: guardar la informacion antes del cierre para medir despues si ayuda."""
        jornada = {"partidos": [{"num": 1, "fecha": "2026-12-26", "hora": "13:30"}, {"num": 2, "fecha": "2026-12-27", "hora": "16:00"}]}
        forma = {"jornada": 32, "partidos": {"1": {"local": {"estado": "ok"}}}}
        with tempfile.TemporaryDirectory() as d:
            cierres = Path(d) / "cierres.json"
            cierres.write_text(json.dumps({"2026_2027": {"32": {"particulares": "2026-12-26T11:30:00+00:00"}}}), encoding="utf-8")
            antes = datetime(2026, 12, 26, 11, 0, tzinfo=timezone.utc)
            linea = le.guardar_foto(forma, jornada, antes, d, cierres)
            destino = Path(d) / "2026_2027" / "jornada_32.json"
            foto = json.loads(destino.read_text(encoding="utf-8"))
            self.assertIn("guardada", linea)
            self.assertEqual((foto["foto_tomada_en"], foto["cierre"], foto["cierre_es"], foto["partidos"]),
                             ("2026-12-26T11:00:00+00:00", "2026-12-26T11:30+00:00", "cierre de ventas", forma["partidos"]))
            # entre el cierre de ventas y el primer partido (12:30 UTC) ya no se toca
            despues = le.guardar_foto({**forma, "partidos": {}}, jornada, datetime(2026, 12, 26, 11, 45, tzinfo=timezone.utc), d, cierres)
            self.assertIn("no se toca", despues)
            self.assertEqual(json.loads(destino.read_text(encoding="utf-8"))["partidos"], forma["partidos"])
            # sin cierre conocido, el corte es el primer partido
            sin = Path(d) / "sin"
            le.guardar_foto(forma, jornada, datetime(2026, 12, 26, 12, 0, tzinfo=timezone.utc), sin, Path(d) / "no_existe.json")
            self.assertEqual(json.loads((sin / "2026_2027" / "jornada_32.json").read_text(encoding="utf-8"))["cierre_es"], "primer partido")
            self.assertIn("no se guarda", le.guardar_foto(forma, {}, antes, d, cierres))

    def test_las_rotaciones_y_el_contraste_no_tumban_la_ficha_si_fallan(self):
        import alineaciones_equipos as al
        import contraste_resultados as cr
        forma = {"jornada": 32, "partidos": {}}
        with mock.patch.object(al, "actualizar", side_effect=RuntimeError("sin red")), \
             mock.patch.object(cr, "enriquecer", return_value="Contraste: hecho"):
            lineas = le.completar(forma, {})
        self.assertEqual(len(lineas), 2)
        self.assertIn("no se han podido completar (sin red)", lineas[0])
        self.assertEqual(lineas[1], "Contraste: hecho")

    def test_la_forma_lleva_los_catorce_y_el_pleno(self):
        with tempfile.TemporaryDirectory() as d:
            datos, _, _ = self._actualizar(["Aston Villa", "Leeds", "Dundee"], d)
        pred = {"jornada": 32, "partidos": [{"num": 1, "local": "Aston Villa", "visitante": "Leeds"},
                                            {"num": 15, "local": "No", "visitante": "Vale"}],
                "pleno15": {"local": "Dundee", "visitante": "Getafe"}}
        forma = le.construir_forma(pred, datos, {1: "liga_extranjera", 15: "liga_extranjera"}, {1: "2026-08-22", 15: "2026-08-23"},
                                   ahora=datetime(2026, 8, 21, 9, 0, tzinfo=timezone.utc))
        self.assertEqual((forma["jornada"], sorted(forma["partidos"])), (32, ["1", "15"]))
        self.assertEqual((forma["partidos"]["1"]["fecha"], forma["partidos"]["15"]["fecha"]), ("2026-08-22", "2026-08-23"))
        self.assertEqual(forma["partidos"]["15"]["local"]["nombre_fuente"], "Dundee")
        self.assertEqual(forma["partidos"]["15"]["visitante"]["estado"], "sin_fuente")
        self.assertEqual(forma["partidos"]["1"]["local"]["descanso_dias"], 2)
        self.assertIn("no pesa en ninguna probabilidad", forma["nota"])
        self.assertEqual(forma["partidos"]["1"]["local"]["nombre_espn"], "Aston Villa")
        json.dumps(forma)

    def test_solo_cuentan_los_partidos_marcados_como_liga_extranjera(self):
        pred = {"jornada": 32, "partidos": [{"num": 1, "local": "Aston Villa", "visitante": "Leeds"},
                                            {"num": 2, "local": "Getafe CF", "visitante": "Sevilla FC"}]}
        jornada = {"partidos": [{"num": 1, "local": "Aston Villa", "visitante": "Leeds", "competicion_resuelta": "liga_extranjera", "fecha": "2026-12-27"},
                                {"num": 2, "local": "Getafe", "visitante": "Sevilla", "competicion_resuelta": "primera_division", "fecha": "2026-12-26"}]}
        comp, fechas = le.competiciones_y_fechas(pred, jornada)
        self.assertEqual((comp, fechas), ({1: "liga_extranjera", 2: "primera_division"}, {1: "2026-12-27", 2: "2026-12-26"}))
        self.assertEqual(le.equipos_extranjeros(pred, comp), ["Aston Villa", "Leeds"])
        # un fichero del mismo numero de otra temporada (otros equipos) no cuenta
        self.assertEqual(le.competiciones_y_fechas({"jornada": 32, "partidos": [{"num": 1, "local": "Girona", "visitante": "Elche"}]}, jornada), ({}, {}))

    def test_entra_en_el_pipeline_despues_de_europa_y_no_toca_el_motor(self):
        texto = (ROOT / "actualizar_todo.py").read_text(encoding="utf-8")
        self.assertLess(texto.index('"actualizar_europa.py"'), texto.index('"actualizar_ligas_extranjeras.py"'))
        fuente = (ROOT / "actualizar_ligas_extranjeras.py").read_text(encoding="utf-8")
        self.assertNotIn("motor_prediccion", fuente)
        self.assertNotIn("PREDICCION.write", fuente)     # la prediccion no se toca: la forma va en su propio fichero


if __name__ == "__main__":
    unittest.main()
