"""Alineaciones, rotaciones y minutos (22/12/2026, a propuesta de Codex)."""
import json
import sys
import tempfile
import unittest
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import alineaciones_equipos as al


def _jugador(ident, titular=True, cambios=(), sale=False, entra=False, roja=None):
    plays = [{"clock": {"displayValue": c}, "substitution": True} for c in cambios]
    if roja:
        plays.append({"clock": {"displayValue": roja}, "substitution": False, "redCard": True})
    return {"athlete": {"id": ident, "displayName": f"Jugador {ident}"}, "starter": titular,
            "subbedIn": entra, "subbedOut": sale, "plays": plays}


def _resumen(local, visitante, estado="STATUS_FULL_TIME"):
    return {"header": {"competitions": [{"status": {"type": {"name": estado}}}]},
            "rosters": [{"team": {"displayName": n}, "roster": r} for n, r in (local, visitante)]}


def _once(desde=1):
    return [_jugador(i) for i in range(desde, desde + 11)]


def _partido(fecha, titulares, liga=True, minutos=90, competicion="Liga", suplentes=()):
    jug = [{"id": str(i), "n": f"J{i}", "t": 1, "min": minutos} for i in titulares]
    jug += [{"id": str(i), "n": f"J{i}", "t": 0, "min": m} for i, m in suplentes]
    return {"fecha": fecha, "liga": liga, "competicion": competicion, "rival": "Rival", "jugadores": jug}


class AlineacionTest(unittest.TestCase):
    def test_titulares_cambios_y_minutos_estimados(self):
        local = _once()
        local[0] = _jugador(1, cambios=["66'"], sale=True)                    # sale en el 66
        local[1] = _jugador(2, roja="30'")                                    # expulsado en el 30
        local += [_jugador(20, False, ["66'"], entra=True),                   # entra en el 66
                  _jugador(21, False, ["45'", "90'+2'"], sale=True, entra=True),   # entra en el descanso y sale en el descuento
                  _jugador(22, False)]                                        # no juega: no se guarda
        a = al.alineacion_de(_resumen(("Liverpool", local), ("Bournemouth", _once(100))))
        self.assertEqual(a["duracion"], 90)
        liv = {j["id"]: j for j in a["equipos"]["Liverpool"]}
        self.assertEqual(sum(j["t"] for j in liv.values()), 11)
        self.assertEqual((liv["1"]["min"], liv["2"]["min"], liv["3"]["min"]), (66, 30, 90))
        self.assertEqual((liv["20"]["t"], liv["20"]["min"], liv["21"]["min"]), (0, 24, 45))
        self.assertNotIn("22", liv)
        self.assertEqual(liv["1"]["n"], "Jugador 1")

    def test_la_prorroga_dura_120_y_un_once_incompleto_no_se_guarda(self):
        a = al.alineacion_de(_resumen(("Sevilla", _once()), ("Cartagena", _once(100)[:10]), "STATUS_FINAL_PEN"))
        self.assertEqual(a["duracion"], 120)
        self.assertEqual(a["equipos"]["Sevilla"][0]["min"], 120)
        self.assertNotIn("Cartagena", a["equipos"])           # diez titulares: mejor sin dato que a medias
        self.assertEqual(al.alineacion_de({}), {"duracion": 90, "equipos": {}})
        self.assertEqual(al.alineacion_de(None)["equipos"], {})

    def test_el_partido_se_busca_por_dia_campo_y_nombre_con_un_dia_de_margen(self):
        marcadores = {"esp.1": {"2026-12-09": [{"id": "7", "local": "Rayo Vallecano", "visitante": "Athletic Club"}],
                                "2026-12-10": []}}
        p = {"codigo": "esp.1", "fecha": "2026-12-10", "equipo": "Athletic Club", "casa": False}
        self.assertEqual(al.buscar_evento(marcadores, p), "7")           # el calendario va en hora local y ESPN en UTC
        self.assertIsNone(al.buscar_evento(marcadores, {**p, "casa": True}))
        self.assertIsNone(al.buscar_evento(marcadores, {**p, "codigo": "eng.1"}))
        self.assertIsNone(al.buscar_evento(marcadores, {**p, "fecha": "2026-12-12"}))
        self.assertEqual(al.eventos_de_marcador({"events": [{"id": 9, "competitions": [{"competitors": [
            {"homeAway": "home", "team": {"displayName": "A"}}, {"homeAway": "away", "team": {"displayName": "B"}}]}]}]}),
            [{"id": "9", "local": "A", "visitante": "B"}])

    def _ficha(self):
        return {"estado": "ok", "codigo": "eng.1", "nombre_espn": "Liverpool", "nombre_fuente": "Liverpool", "liga": "Premier League",
                "ultimos": [{"fecha": "2026-12-19", "casa": True, "rival": "Tottenham Hotspur"},
                            {"fecha": "2026-12-12", "casa": False, "rival": "Fulham"}],
                "otros_recientes": [{"fecha": "2026-12-16", "casa": True, "rival": "AFC Bournemouth", "competicion": "Carabao Cup",
                                     "codigo": "eng.league_cup", "equipo_fuente": "Liverpool"}]}

    def test_los_partidos_de_la_ficha_van_del_mas_reciente_al_mas_antiguo(self):
        filas = al.partidos_de_ficha(self._ficha())
        self.assertEqual([(f["fecha"], f["codigo"], f["liga"]) for f in filas],
                         [("2026-12-19", "eng.1", True), ("2026-12-16", "eng.league_cup", False), ("2026-12-12", "eng.1", True)])
        self.assertEqual(al.partidos_de_ficha({"estado": "sin_fuente"}), [])
        self.assertEqual(al.partidos_de_ficha({**self._ficha(), "nombre_espn": None, "otros_recientes": []}), [])   # sin nombre en ESPN no se busca

    def test_descarga_una_vez_y_no_vuelve_a_pedir(self):
        pedidas = []

        def pedir(url, parametros):
            pedidas.append((url.split("/")[-2], url.split("/")[-1], dict(parametros)))
            if url.endswith("scoreboard"):
                dia, liga = parametros["dates"], url.split("/")[-2]
                casos = {("eng.1", "20261219"): ("11", "Liverpool", "Tottenham Hotspur"), ("eng.1", "20261212"): ("12", "Fulham", "Liverpool"),
                         ("eng.league_cup", "20261216"): ("13", "Liverpool", "AFC Bournemouth")}
                ev = casos.get((liga, dia))
                return {"events": [{"id": ev[0], "competitions": [{"competitors": [
                    {"homeAway": "home", "team": {"displayName": ev[1]}}, {"homeAway": "away", "team": {"displayName": ev[2]}}]}]}] if ev else []}
            if parametros["event"] == "12":
                return {}                                       # ESPN aun no tiene esa alineacion
            return _resumen(("Liverpool", _once()), ("Otro", _once(100)))

        forma = {"partidos": {"6": {"fecha": "2026-12-26", "local": {"estado": "sin_fuente"}, "visitante": self._ficha()}}}
        with tempfile.TemporaryDirectory() as d:
            datos, r = al.actualizar(forma, hoy=date(2026, 12, 22), directorio=d, pedir=pedir, pausa=0)
            self.assertEqual((r["partidos"], r["marcadores_pedidos"], r["resumenes_pedidos"], r["sin_identificador"]), (3, 3, 3, 0))
            self.assertEqual(sorted(datos["partidos"]), ["11", "12", "13"])
            self.assertEqual(datos["partidos"]["12"]["equipos"], {})
            guardado = json.loads((Path(d) / "2026_2027.json").read_text(encoding="utf-8"))
            self.assertEqual(guardado["partidos"]["13"]["codigo"], "eng.league_cup")
            pedidas.clear()
            _, r2 = al.actualizar(forma, hoy=date(2026, 12, 22), directorio=d, pedir=pedir, pausa=0)
            self.assertEqual((r2["marcadores_pedidos"], r2["resumenes_pedidos"]), (0, 0))   # el 12 sin alineacion ya es viejo: no se repite
            self.assertEqual(pedidas, [])
            _, r3 = al.actualizar(forma, hoy=date(2026, 12, 14), directorio=d, pedir=pedir, pausa=0)
            self.assertEqual(r3["resumenes_pedidos"], 1)                                     # reciente y sin alineacion: se vuelve a pedir
            bien, mal = al.enriquecer(forma, datos)
            self.assertEqual((bien, mal), (0, 1))                                            # solo un partido de liga con alineacion
            self.assertEqual(forma["partidos"]["6"]["visitante"]["rotacion"]["estado"], "datos_insuficientes")
            self.assertIn("alineaciones", forma["fuentes"])

    def test_el_tope_de_descargas_deja_el_resto_para_la_siguiente_pasada(self):
        def pedir(url, parametros):
            if url.endswith("scoreboard"):
                return {"events": [{"id": parametros["dates"], "competitions": [{"competitors": [
                    {"homeAway": "home", "team": {"displayName": "Liverpool"}}, {"homeAway": "away", "team": {"displayName": "X"}}]}]}]}
            return _resumen(("Liverpool", _once()), ("X", _once(100)))
        ficha = {**self._ficha(), "otros_recientes": [], "ultimos": [{"fecha": f"2026-12-{d:02d}", "casa": True, "rival": "X"} for d in (19, 12, 5)]}
        with tempfile.TemporaryDirectory() as d:
            _, r = al.actualizar({"partidos": {"1": {"local": ficha, "visitante": {}}}}, hoy=date(2026, 12, 22), directorio=d, pedir=pedir, pausa=0, maximo=2)
            self.assertEqual(r["resumenes_pedidos"], 2)


class RotacionTest(unittest.TestCase):
    HASTA = "2026-12-26"

    def test_habituales_cambios_minutos_y_descanso(self):
        """El caso que vio Codex: Copa entre semana con siete cambios."""
        partidos = [
            _partido("2026-12-19", range(1, 12)),                                               # liga
            _partido("2026-12-16", [1, 2, 3, 4, 20, 21, 22, 23, 24, 25, 26], liga=False, competicion="Carabao Cup",
                     suplentes=[(5, 30)]),                                                      # copa: repiten cuatro
            _partido("2026-12-12", range(1, 12)),                                               # liga
            _partido("2026-12-05", [1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 30]),                        # liga: un cambio
        ]
        r = al.rotacion(partidos, self.HASTA)
        self.assertEqual((r["estado"], r["partidos_de_liga"], r["umbral"], r["habituales"]), ("ok", 3, 2, 11))
        self.assertNotIn("J30", r["habituales_nombres"])                                        # una titularidad de tres no es habitual
        copa = r["entre_semana"][0]
        self.assertEqual((copa["estado"], copa["habituales_de_inicio"], copa["cambios"], copa["competicion"]), ("ok", 4, 7, "Carabao Cup"))
        self.assertEqual((r["ultima_liga"]["cambios"], r["ultimo"]["fecha"]), (0, "2026-12-19"))    # contra la liga anterior: la copa no cuenta
        self.assertEqual(r["titulares_en_los_3_ultimos"], 4)
        # 7 dias (desde el 19): un partido, 90 a cada habitual. 14 dias (desde el 12): 90+90 todos, mas la copa (4 x 90 + 30)
        self.assertEqual(r["minutos"]["7"], {"partidos": 1, "sin_alineacion": 0, "media_por_habitual": 90})
        self.assertEqual(r["minutos"]["14"], {"partidos": 3, "sin_alineacion": 0, "media_por_habitual": round((11 * 180 + 4 * 90 + 30) / 11)})
        self.assertEqual(r["descanso_habituales_dias"], 7.0)

    def test_los_cambios_se_cuentan_contra_el_partido_de_liga_anterior(self):
        partidos = [_partido("2026-12-19", [1, 2, 3, 4, 5, 6, 7, 8, 9, 40, 41]), _partido("2026-12-12", range(1, 12)), _partido("2026-12-05", range(1, 12))]
        r = al.rotacion(partidos, self.HASTA)
        self.assertEqual(r["ultima_liga"]["cambios"], 2)
        self.assertEqual(r["entre_semana"], [])

    def test_el_descanso_de_los_jugadores_no_es_el_del_equipo(self):
        """El equipo jugo hace 3 dias con suplentes: sus habituales llevan 7 sin jugar."""
        partidos = [_partido("2026-12-23", range(20, 31), liga=False, competicion="Copa"),
                    _partido("2026-12-19", range(1, 12)), _partido("2026-12-12", range(1, 12)), _partido("2026-12-05", range(1, 12))]
        r = al.rotacion(partidos, self.HASTA)
        self.assertEqual(r["entre_semana"][0]["habituales_de_inicio"], 0)
        self.assertEqual(r["descanso_habituales_dias"], 7.0)
        self.assertEqual(r["minutos"]["7"], {"partidos": 2, "sin_alineacion": 0, "media_por_habitual": 90})

    def test_sin_alineaciones_dice_datos_insuficientes(self):
        partidos = [_partido("2026-12-19", range(1, 12)), _partido("2026-12-12", range(1, 12)),
                    {"fecha": "2026-12-05", "liga": True, "competicion": "Liga", "rival": "X", "jugadores": None}]
        r = al.rotacion(partidos, self.HASTA)
        self.assertEqual(r["estado"], "datos_insuficientes")
        self.assertIn("2 de sus 3", r["motivo"])
        self.assertEqual(al.rotacion([], self.HASTA)["estado"], "datos_insuficientes")

    def test_un_partido_de_copa_sin_alineacion_se_dice(self):
        partidos = [{"fecha": "2026-12-22", "liga": False, "competicion": "Copa", "rival": "X", "jugadores": None},
                    _partido("2026-12-19", range(1, 12)), _partido("2026-12-12", range(1, 12)), _partido("2026-12-05", range(1, 12))]
        r = al.rotacion(partidos, self.HASTA)
        self.assertEqual(r["entre_semana"], [{"fecha": "2026-12-22", "competicion": "Copa", "rival": "X", "estado": "sin_alineacion"}])
        self.assertEqual(r["minutos"]["7"]["sin_alineacion"], 1)
        self.assertIsNone(r["titulares_en_los_3_ultimos"])

    def test_no_toca_el_motor(self):
        fuente = (ROOT / "alineaciones_equipos.py").read_text(encoding="utf-8")
        self.assertNotIn("motor_prediccion", fuente)
        self.assertNotIn("ultima_prediccion", fuente)


if __name__ == "__main__":
    unittest.main()
