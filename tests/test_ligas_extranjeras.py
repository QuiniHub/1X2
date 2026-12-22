"""Clasificacion y forma de los equipos de ligas extranjeras (22/12/2026)."""
import json
import sys
import tempfile
import unittest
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
}


class Fuente:
    def __init__(self):
        self.pedidas = []

    def __call__(self, url, parametros):
        liga = url.split("/soccer/")[1].split("/")[0]
        self.pedidas.append((liga, url.rsplit("/", 1)[1], parametros.get("dates")))
        if url.endswith("/standings"):
            return {"children": [{"standings": {"entries": TABLAS.get(liga, [])}}]}
        return {"events": [{"date": f"{parametros['dates'][:4]}-{parametros['dates'][4:6]}-{parametros['dates'][6:]}T14:00Z",
                            "competitions": [{"status": {"type": {"name": estado}},
                                              "competitors": [{"homeAway": "home", "score": str(gl), "team": {"displayName": loc}},
                                                              {"homeAway": "away", "score": str(gv), "team": {"displayName": vis}}]}]}
                           for loc, gl, vis, gv, estado in MARCADORES.get((liga, parametros["dates"]), [])]}


class LigasExtranjerasTest(unittest.TestCase):
    HOY = date(2026, 8, 21)

    def _actualizar(self, equipos, directorio, fuente=None):
        fuente = fuente or Fuente()
        datos, resumen = le.actualizar(equipos, hoy=self.HOY, directorio=directorio, pedir=fuente, pausa=0)
        return datos, resumen, fuente

    def test_la_clasificacion_trae_ganados_empatados_perdidos_y_goles(self):
        tabla = le.clasificacion_de({"children": [{"standings": {"entries": TABLAS["eng.1"]}}]})
        self.assertEqual(tabla[0], {"equipo": "Newcastle United", "pos": 1, "pts": 6, "pj": 3, "g": 2, "e": 0, "p": 1, "gf": 5, "gc": 2})
        self.assertEqual(le.clasificacion_de({"children": [{"standings": {"entries": [{"team": {}, "stats": []}]}}]}), [])

    def test_solo_pide_resultados_de_las_ligas_con_equipos_de_la_jornada(self):
        with tempfile.TemporaryDirectory() as d:
            datos, resumen, fuente = self._actualizar(["Newcastle", "Aston Villa"], d)
            self.assertEqual(sorted({liga for liga, que, _ in fuente.pedidas if que == "standings"}), sorted(le.LIGAS))
            self.assertEqual({liga for liga, que, _ in fuente.pedidas if que == "scoreboard"}, {"eng.1"})
            self.assertEqual(list(resumen), ["Premier League"])
            self.assertEqual(len(datos["competiciones"]["eng.1"]["partidos"]), 4)      # el aplazado no cuenta
            self.assertEqual(datos["competiciones"]["sco.1"]["partidos"], [])
            self.assertTrue((Path(d) / "2026_2027.json").exists())

    def test_no_mezcla_el_fichero_de_las_copas_europeas(self):
        """Primera version (22/12/2026): leia data/memoria_ia/europa y el Liverpool salia dos
        veces, en la Champions y en la Premier, asi que diez equipos se quedaban sin ficha."""
        with tempfile.TemporaryDirectory() as d:
            datos, _, _ = self._actualizar(["Newcastle"], d)
            self.assertEqual(sorted(datos["competiciones"]), sorted(le.LIGAS))
        con_copa = {"competiciones": {"uefa.champions": {"clasificacion": [{"equipo": "Aston Villa"}]},
                                      "eng.1": {"clasificacion": [{"equipo": "Aston Villa"}]}}}
        self.assertEqual(le.buscar_equipo("Aston Villa", con_copa), ("eng.1", "Aston Villa"))

    def test_la_segunda_vez_solo_repite_los_ultimos_dias(self):
        with tempfile.TemporaryDirectory() as d:
            self._actualizar(["Newcastle"], d)
            _, _, fuente = self._actualizar(["Newcastle"], d)
            dias = [f for liga, que, f in fuente.pedidas if que == "scoreboard"]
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
        f = le.ficha_equipo("Aston Villa", "local", datos, hasta="2026-08-20")
        self.assertEqual((f["pos"], f["de"], f["pts"], f["liga"]), (2, 3, 4, "Premier League"))
        self.assertEqual([(x["fecha"], x["casa"], x["rival"], x["gf"], x["gc"], x["r"]) for x in f["ultimos"]],
                         [("2026-08-15", False, "Leeds United", 1, 1, "E"), ("2026-08-01", True, "Newcastle United", 1, 2, "D")])
        self.assertEqual(f["en_su_campo"]["donde"], "casa")
        self.assertEqual([x["rival"] for x in f["en_su_campo"]["ultimos"]], ["Newcastle United"])
        self.assertEqual(f["en_su_campo"]["balance"], {"pj": 1, "g": 0, "e": 0, "p": 1, "gf": 1, "gc": 2})
        self.assertFalse(f["cuadra_con_clasificacion"])     # la tabla ya lleva el partido del dia 20
        todo = le.ficha_equipo("Aston Villa", "local", datos)
        self.assertTrue(todo["cuadra_con_clasificacion"])
        self.assertEqual(todo["ultimos"][0]["r"], "V")
        fuera = le.ficha_equipo("Newcastle", "visitante", datos)
        self.assertEqual((fuera["en_su_campo"]["donde"], [x["r"] for x in fuera["en_su_campo"]["ultimos"]]), ("fuera", ["D", "V"]))
        self.assertEqual(le.ficha_equipo("Getafe", "local", datos), {"equipo": "Getafe", "estado": "sin_fuente"})

    def test_la_forma_lleva_los_catorce_y_el_pleno(self):
        with tempfile.TemporaryDirectory() as d:
            datos, _, _ = self._actualizar(["Aston Villa", "Leeds", "Dundee"], d)
        pred = {"jornada": 32, "partidos": [{"num": 1, "local": "Aston Villa", "visitante": "Leeds"},
                                            {"num": 15, "local": "No", "visitante": "Vale"}],
                "pleno15": {"local": "Dundee", "visitante": "Getafe"}}
        forma = le.construir_forma(pred, datos, "2026-08-22", datetime(2026, 8, 21, 9, 0, tzinfo=timezone.utc))
        self.assertEqual((forma["jornada"], forma["hasta"], sorted(forma["partidos"])), (32, "2026-08-22", ["1", "15"]))
        self.assertEqual(forma["partidos"]["15"]["local"]["nombre_fuente"], "Dundee")
        self.assertEqual(forma["partidos"]["15"]["visitante"]["estado"], "sin_fuente")
        self.assertIn("no pesa en ninguna probabilidad", forma["nota"])
        json.dumps(forma)

    def test_solo_cuentan_los_partidos_marcados_como_liga_extranjera(self):
        pred = {"jornada": 32, "partidos": [{"num": 1, "local": "Aston Villa", "visitante": "Leeds"},
                                            {"num": 2, "local": "Getafe CF", "visitante": "Sevilla FC"}]}
        jornada = {"partidos": [{"num": 1, "local": "Aston Villa", "visitante": "Leeds", "competicion_resuelta": "liga_extranjera", "fecha": "2026-12-27"},
                                {"num": 2, "local": "Getafe", "visitante": "Sevilla", "competicion_resuelta": "primera_division", "fecha": "2026-12-26"}]}
        self.assertEqual(le.equipos_extranjeros(pred, jornada), ["Aston Villa", "Leeds"])
        self.assertEqual(le.primer_dia(jornada), "2026-12-26")
        # un fichero del mismo numero de otra temporada (otros equipos) no cuenta
        self.assertEqual(le.equipos_extranjeros({"jornada": 32, "partidos": [{"num": 1, "local": "Girona", "visitante": "Elche"}]}, jornada), [])

    def test_entra_en_el_pipeline_despues_de_europa_y_no_toca_el_motor(self):
        texto = (ROOT / "actualizar_todo.py").read_text(encoding="utf-8")
        self.assertLess(texto.index('"actualizar_europa.py"'), texto.index('"actualizar_ligas_extranjeras.py"'))
        fuente = (ROOT / "actualizar_ligas_extranjeras.py").read_text(encoding="utf-8")
        self.assertNotIn("motor_prediccion", fuente)
        self.assertNotIn("PREDICCION.write", fuente)     # la prediccion no se toca: la forma va en su propio fichero


if __name__ == "__main__":
    unittest.main()
