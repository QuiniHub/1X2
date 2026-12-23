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


def _jugador(ident, titular=True, cambios=(), sale=False, entra=False, roja=None, posicion="Center Midfielder", goles=0, asistencias=0):
    plays = [{"clock": {"displayValue": c}, "substitution": True} for c in cambios]
    if roja:
        plays.append({"clock": {"displayValue": roja}, "substitution": False, "redCard": True})
    return {"athlete": {"id": ident, "displayName": f"Jugador {ident}"}, "starter": titular,
            "position": {"displayName": posicion if titular else "Substitute"},
            "stats": [{"abbreviation": "G", "displayValue": str(goles)}, {"abbreviation": "A", "displayValue": str(asistencias)}],
            "subbedIn": entra, "subbedOut": sale, "plays": plays}


def _resumen(local, visitante, estado="STATUS_FULL_TIME"):
    return {"header": {"competitions": [{"status": {"type": {"name": estado}}}]},
            "rosters": [{"team": {"displayName": n}, "roster": r} for n, r in (local, visitante)]}


def _once(desde=1):
    return [_jugador(i) for i in range(desde, desde + 11)]


def _linea(i):
    return "porteria" if i == 1 else "defensa" if i <= 5 else "medio" if i <= 8 else "ataque"


def _partido(fecha, titulares, liga=True, minutos=90, competicion="Liga", suplentes=()):
    jug = [{"id": str(i), "n": f"J{i}", "t": 1, "min": minutos, "l": _linea(i)} for i in titulares]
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
        self.assertEqual((liv["2"].get("r"), liv["1"].get("r"), liv["3"]["l"], liv["20"].get("l")), (1, None, "medio", None))

    def test_linea_goles_y_minutos_desconocidos(self):
        """Codex 22/12/2026: un minuto desconocido se queda en desconocido, no en cero."""
        local = _once()
        local[0] = _jugador(1, posicion="Goalkeeper")
        local[1] = _jugador(2, posicion="Center Left Defender", goles=2, asistencias=1)
        local[2] = _jugador(3, posicion="Right Back")
        local[3] = _jugador(4, posicion="Attacking Midfielder Left")
        local[4] = _jugador(5, posicion="Left Forward")
        local.append(_jugador(20, False, [], entra=True))                    # entra, pero ESPN no dice cuando
        a = {j["id"]: j for j in al.alineacion_de(_resumen(("A", local), ("B", _once(100))))["equipos"]["A"]}
        self.assertEqual([a[i].get("l") for i in "12345"], ["porteria", "defensa", "defensa", "medio", "ataque"])
        self.assertEqual((a["2"]["g"], a["2"]["a"], a["3"].get("g")), (2, 1, None))
        self.assertIsNone(a["20"]["min"])
        self.assertEqual(al.linea_de({"displayName": "Substitute"}), None)
        self.assertEqual(al.linea_de(None), None)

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
            self.assertEqual(datos["partidos"]["11"]["v"], al.VERSION)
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
            # una alineacion guardada con el formato anterior (sin linea ni goles) se vuelve a pedir una vez
            viejo = json.loads((Path(d) / "2026_2027.json").read_text(encoding="utf-8"))
            viejo["partidos"]["11"].pop("v")
            (Path(d) / "2026_2027.json").write_text(json.dumps(viejo), encoding="utf-8")
            _, r4 = al.actualizar(forma, hoy=date(2026, 12, 22), directorio=d, pedir=pedir, pausa=0)
            self.assertEqual(r4["resumenes_pedidos"], 1)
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
        self.assertEqual((r["estado"], r["partidos_de_liga"], r["partidos_de_liga_mirados"], r["umbral"], r["habituales"]), ("ok", 3, 3, 2, 11))
        self.assertNotIn("J30", r["habituales_nombres"])                                        # una titularidad de tres no es habitual
        copa = r["entre_semana"][0]
        self.assertEqual((copa["estado"], copa["habituales_de_inicio"], copa["cambios"], copa["competicion"]), ("ok", 4, 7, "Carabao Cup"))
        self.assertEqual((r["ultima_liga"]["cambios"], r["ultimo"]["fecha"]), (0, "2026-12-19"))    # contra la liga anterior: la copa no cuenta
        self.assertEqual(r["titulares_en_los_3_ultimos"], 4)
        # 7 dias (desde el 19): un partido, 90 a cada habitual. 14 dias (desde el 12): 90+90 todos, mas la copa (4 x 90 + 30)
        self.assertEqual(r["minutos"]["7"], {"partidos": 1, "sin_alineacion": 0, "media_por_habitual": 90, "apariciones_sin_minuto": 0})
        self.assertEqual(r["minutos"]["14"], {"partidos": 3, "sin_alineacion": 0, "apariciones_sin_minuto": 0,
                                              "media_por_habitual": round((11 * 180 + 4 * 90 + 30) / 11)})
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
        self.assertEqual(r["minutos"]["7"], {"partidos": 2, "sin_alineacion": 0, "media_por_habitual": 90, "apariciones_sin_minuto": 0})

    def test_un_minuto_desconocido_no_cuenta_como_cero(self):
        partidos = [_partido("2026-12-19", range(1, 11), suplentes=[(11, None)]), _partido("2026-12-12", range(1, 12)), _partido("2026-12-05", range(1, 12))]
        r = al.rotacion(partidos, self.HASTA)
        self.assertEqual(r["minutos"]["7"]["apariciones_sin_minuto"], 1)                 # el 11 entro sin minuto conocido
        self.assertEqual(r["minutos"]["7"]["media_por_habitual"], round(10 * 90 / 11))   # la media sale de lo que se sabe
        self.assertEqual(r["descanso_habituales_dias"], 7.0)                             # y cuenta como que jugo ese dia
        self.assertEqual(r["ausencias"]["habituales"], [])

    def test_el_convocado_que_no_sale_del_banquillo_no_es_una_ausencia(self):
        """23/12/2026: en la J32 ocho 'ausentes' (Gray, Bentancur, Osula, Emersonn...) estaban en el banquillo."""
        ultimo = _partido("2026-12-19", [1, 2, 3, 4, 5, 6, 7, 8, 20, 21, 22])           # faltan J9, J10 y J11
        antes = [_partido("2026-12-12", range(1, 12)), _partido("2026-12-05", range(1, 12))]
        sin_dato = al.rotacion([ultimo] + antes, self.HASTA)["ausencias"]
        self.assertEqual(([h["n"] for h in sin_dato["habituales"]], sin_dato["en_el_banquillo"], sin_dato["banquillo_conocido"]),
                         (["J10", "J11", "J9"], [], False))
        self.assertNotIn("convocado", sin_dato["habituales"][0])                         # sin banquillo en la fuente no se afirma nada
        a = al.rotacion([dict(ultimo, banquillo=["9", "10", "40"])] + antes, self.HASTA)["ausencias"]
        self.assertEqual(([h["n"] for h in a["habituales"]], [h["n"] for h in a["en_el_banquillo"]], a["banquillo_conocido"]),
                         (["J11"], ["J10", "J9"], True))
        self.assertIs(a["habituales"][0]["convocado"], False)                            # fuera de la convocatoria
        self.assertEqual((a["por_linea"], a["acumulacion"]), ({"ataque": 1}, []))         # sin el dato eran tres del ataque juntos
        self.assertEqual(sin_dato["acumulacion"], ["ataque"])
        self.assertLess(a["titulares_equivalentes"], sin_dato["titulares_equivalentes"])

    def test_el_banquillo_solo_se_guarda_si_la_fuente_lo_lista(self):
        con = _resumen(("Casa", _once() + [_jugador(30, titular=False), _jugador(31, titular=False, entra=True)]), ("Fuera", _once(50)))
        self.assertEqual(al.banquillo_de(con), {"Casa": ["30"]})                         # 'Fuera' no lista banquillo: no se sabe

    def test_las_ausencias_pesan_segun_quien_falta(self):
        """Codex 22/12/2026: titularidad, minutos, linea, goles y acumulacion en una misma linea."""
        completo = _partido("2026-12-12", range(1, 12))
        completo["jugadores"][9].update({"g": 2, "a": 1})                                 # el 10, delantero: dos goles y una asistencia
        partidos = [
            _partido("2026-12-23", range(20, 31), liga=False, competicion="Copa"),        # copa con suplentes: tampoco jugaron
            _partido("2026-12-19", [1, 2, 3, 4, 5, 6, 7, 8, 40, 41, 42]),                 # faltan 9, 10 y 11: los tres de ataque
            completo, _partido("2026-12-05", range(1, 12)), _partido("2026-11-28", range(1, 12)),
        ]
        partidos[1]["jugadores"][0]["r"] = 1                                              # el portero, expulsado en la ultima de liga
        a = al.rotacion(partidos, self.HASTA)["ausencias"]
        self.assertEqual(a["partido"]["fecha"], "2026-12-19")
        self.assertEqual([h["n"] for h in a["habituales"]], ["J10", "J11", "J9"])
        diez = a["habituales"][0]
        self.assertEqual((diez["linea"], diez["titular"], diez["de"], diez["minutos_pct"], diez["goles"], diez["asistencias"],
                          diez["partidos_seguidos_sin_jugar"]), ("ataque", 3, 4, 75, 2, 1, 2))
        self.assertEqual((a["por_linea"], a["acumulacion"]), ({"ataque": 3}, ["ataque"]))
        self.assertEqual(a["titulares_equivalentes"], 2.2)                                # tres jugadores al 75 % de los minutos
        self.assertEqual(a["expulsados"], ["J1"])
        self.assertIn("desconocido", a["motivo"])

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


def _suceso(minuto, equipo, tipo="Goal", gol=True, periodo=None, tanda=False):
    base = int(str(minuto).split("'")[0] or 0)
    return {"type": {"text": tipo}, "clock": {"displayValue": minuto}, "team": {"id": equipo}, "scoringPlay": gol,
            "period": {"number": periodo or (1 if base <= 45 else 2)}, "shootout": tanda,
            "participants": [{"athlete": {"displayName": "Alguien"}}]}       # el resumen trae al jugador en 'participants'


def _cronica(local, visitante, sucesos, estado="STATUS_FULL_TIME"):
    return {"header": {"competitions": [{"status": {"type": {"name": estado}},
                                         "competitors": [{"homeAway": "home", "score": str(local), "team": {"id": "10", "displayName": "Casa"}},
                                                         {"homeAway": "away", "score": str(visitante), "team": {"id": "20", "displayName": "Fuera"}}]}]},
            "keyEvents": sucesos}


class CronicaTests(unittest.TestCase):
    """23/12/2026: minuto y equipo de cada gol (keyEvents de ESPN), validados contra el marcador."""
    def test_goles_con_minuto_descuento_y_resultado_al_descanso(self):
        c = al.cronica_de(_cronica(2, 1, [_suceso("", None, "Kickoff", False), _suceso("37'", "10"), _suceso("45'+2'", "20"),
                                          _suceso("48'", "10", "Yellow Card", False), _suceso("83'", "10", "Goal - Header"),
                                          _suceso("88'", "20", "Red Card", False)]))
        self.assertEqual((c["estado"], c["final"], c["descanso"]), ("ok", [2, 1], [1, 1]))
        self.assertEqual([(g["m"], g["x"], g["per"], g["lado"]) for g in c["goles"]], [(37, 0, 1, "local"), (45, 2, 1, "visitante"), (83, 0, 2, "local")])
        self.assertEqual(c["rojas"], [{"m": 88, "lado": "visitante"}])

    def test_la_cuenta_tiene_que_dar_el_marcador_oficial(self):
        falta_uno = al.cronica_de(_cronica(2, 1, [_suceso("37'", "10"), _suceso("55'", "20")]))
        self.assertEqual(falta_uno["estado"], "incompleta")
        self.assertNotIn("goles", falta_uno)                      # a medias es desconocido: no se guarda la lista
        self.assertIn("2-1", falta_uno["motivo"])
        self.assertEqual(al.cronica_de(_cronica(1, 0, []))["estado"], "incompleta")          # sin sucesos no se sabe ni si fue 0-0
        self.assertEqual(al.cronica_de({})["estado"], "incompleta")
        sin_minuto = al.cronica_de(_cronica(1, 0, [{"type": {"text": "Goal"}, "team": {"id": "10"}, "scoringPlay": True, "period": {"number": 1}}]))
        self.assertEqual(sin_minuto["estado"], "incompleta")
        cero = al.cronica_de(_cronica(0, 0, [_suceso("", None, "Kickoff", False), _suceso("90'+5'", None, "End Regular Time", False)]))
        self.assertEqual((cero["estado"], cero["goles"], cero["descanso"]), ("ok", [], [0, 0]))

    def test_gol_en_propia_puerta_sube_a_quien_beneficia_lo_apunte_la_fuente_a_quien_lo_apunte(self):
        al_beneficiado = al.cronica_de(_cronica(1, 0, [_suceso("23'", "10", "Own Goal")]))
        al_autor = al.cronica_de(_cronica(1, 0, [_suceso("23'", "20", "Own Goal")]))
        for c in (al_beneficiado, al_autor):
            self.assertEqual((c["estado"], c["goles"][0]["lado"], c["goles"][0]["pp"]), ("ok", "local", 1))

    def test_penalti_prorroga_y_tanda(self):
        c = al.cronica_de(_cronica(2, 2, [_suceso("10'", "10", "Penalty - Scored"), _suceso("80'", "20"), _suceso("100'", "10", periodo=3),
                                          _suceso("118'", "20", periodo=4), _suceso("120'", "10", "Penalty - Scored", periodo=5, tanda=True),
                                          _suceso("120'", "20", "Penalty - Scored", periodo=5, tanda=True)], "STATUS_FINAL_PEN"))
        self.assertEqual((c["estado"], c["final"], len(c["goles"])), ("ok", [2, 2], 4))       # la tanda no son goles del partido
        self.assertEqual(c["goles"][0].get("pen"), 1)
        self.assertEqual([g["per"] for g in c["goles"]], [1, 2, 3, 4])

    def test_un_gol_anulado_no_es_un_gol(self):
        c = al.cronica_de(_cronica(1, 0, [_suceso("12'", "20", "VAR - Goal Disallowed", False), _suceso("60'", "10")]))
        self.assertEqual((c["estado"], len(c["goles"])), ("ok", 1))


class GuionTests(unittest.TestCase):
    def _p(self, casa, final, descanso, goles):
        return {"casa": casa, "liga": True, "cr": {"estado": "ok", "final": final, "descanso": descanso,
                                                  "goles": [{"m": m, "x": 0, "per": 1 if m <= 45 else 2, "lado": lado} for m, lado in goles], "rojas": []}}

    def test_quien_marca_primero_remontadas_y_ventajas_desperdiciadas(self):
        partidos = [self._p(True, [2, 1], [0, 1], [(10, "visitante"), (60, "local"), (85, "local")]),      # remonta
                    self._p(True, [1, 1], [1, 0], [(20, "local"), (88, "visitante")]),                      # ventaja desperdiciada
                    self._p(False, [1, 1], [1, 0], [(30, "local"), (70, "visitante")]),                     # fuera: rescata el empate
                    self._p(False, [0, 0], [0, 0], []),
                    self._p(True, [0, 2], [0, 0], [(50, "visitante"), (81, "visitante")])]
        g = al.guion_de(partidos)
        self.assertEqual((g["estado"], g["partidos"]), ("ok", 5))
        self.assertEqual((g["marco_primero"], g["encajo_primero"], g["sin_goles"]), (1, 3, 1))
        self.assertEqual((g["remonto"], g["rescato_el_empate"], g["perdio_encajando_primero"], g["ventajas_desperdiciadas"], g["gano_marcando_primero"]), (1, 1, 1, 1, 0))
        self.assertEqual((g["empate_al_final"], g["empate_al_descanso"]), (3, 2))
        self.assertEqual((g["ganaba_al_descanso"], g["ganaba_al_descanso_y_no_gano"], g["perdia_al_descanso"], g["perdia_al_descanso_y_puntuo"]), (1, 1, 2, 2))
        self.assertEqual((g["goles_a_favor_desde_el_80"], g["goles_en_contra_desde_el_80"]), (1, 2))
        self.assertEqual(g["goles_por_tramo"]["tramos"], ["1-15", "16-30", "31-45", "46-60", "61-75", "76-90"])
        self.assertEqual(g["goles_por_tramo"]["a_favor"], [0, 1, 0, 1, 1, 1])
        self.assertEqual(sum(g["goles_por_tramo"]["en_contra"]), 5)

    def test_las_cronicas_incompletas_no_cuentan_y_con_pocas_no_se_resume(self):
        mala = {"casa": True, "liga": True, "cr": {"estado": "incompleta", "motivo": "x"}}
        buena = self._p(True, [1, 0], [1, 0], [(5, "local")])
        self.assertEqual(al.guion_de([buena, buena, mala, {"casa": True, "liga": True, "cr": None}])["estado"], "datos_insuficientes")
        g = al.guion_de([buena, buena, buena, mala])
        self.assertEqual((g["partidos"], g["sin_cronica"], g["gano_marcando_primero"]), (3, 1, 3))

    def test_con_prorroga_cuenta_el_resultado_a_los_90_minutos(self):
        copa = {"casa": True, "liga": True, "cr": {"estado": "ok", "final": [2, 1], "descanso": [0, 1],
                                                  "goles": [{"m": 10, "x": 0, "per": 1, "lado": "visitante"}, {"m": 70, "x": 0, "per": 2, "lado": "local"},
                                                            {"m": 105, "x": 0, "per": 3, "lado": "local"}], "rojas": []}}
        g = al.guion_de([copa, copa, copa])
        self.assertEqual((g["rescato_el_empate"], g["remonto"], g["empate_al_final"]), (3, 0, 3))


if __name__ == "__main__":
    unittest.main()
