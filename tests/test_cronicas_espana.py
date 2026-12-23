"""Cronica de todos los partidos de Primera y Segunda (23/12/2026, peticion de Marc)."""
import json
import sys
import tempfile
import unittest
from datetime import date, datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import cronicas_espana as ce  # noqa: E402


def _suceso(segundos, texto, equipo, gol=True, roja=False, propia=False, tanda=False, tipo="Goal"):
    return {"type": {"text": "Own Goal" if propia else "Red Card" if roja else tipo}, "clock": {"value": segundos, "displayValue": texto},
            "team": {"id": equipo}, "scoringPlay": gol, "redCard": roja, "ownGoal": propia, "shootout": tanda}


def _evento(ident, fecha, local, visitante, marcador=None, sucesos=(), estado="STATUS_FULL_TIME", anio=2026):
    terminado = marcador is not None
    return {"id": ident, "date": fecha, "season": {"year": anio, "slug": "2026-27-laliga"},
            "competitions": [{"status": {"type": {"name": estado if terminado else "STATUS_SCHEDULED", "completed": terminado}},
                              "competitors": [{"homeAway": "home", "score": str((marcador or (0, 0))[0]), "team": {"id": local[0], "displayName": local[1]}},
                                              {"homeAway": "away", "score": str((marcador or (0, 0))[1]), "team": {"id": visitante[0], "displayName": visitante[1]}}],
                              "details": list(sucesos)}]}


A, B, C = ("1", "Alfa"), ("2", "Beta"), ("3", "Gamma")


class PartidoTests(unittest.TestCase):
    def test_goles_descanso_descuento_propia_puerta_y_roja(self):
        p = ce.partido_de(_evento("10", "2026-12-20T13:00Z", A, B, (3, 2), [
            _suceso(171, "3'", "2"), _suceso(1328, "23'", "1", propia=True), _suceso(2700, "45'+2'", "1"),
            _suceso(2984, "50'", "1"), _suceso(4000, "67'", "2", gol=False, roja=True), _suceso(5400, "90'+4'", "2")]))
        self.assertEqual((p["estado"], p["l"], p["vi"], p["duracion"]), ("terminado", "Alfa", "2", 90))
        cr = p["cr"]
        self.assertEqual((cr["estado"], cr["final"], cr["descanso"]), ("ok", [3, 2], [2, 1]))       # el 45+2 es de la primera parte
        self.assertEqual([(g["m"], g["x"], g["per"], g["lado"]) for g in cr["goles"]],
                         [(3, 0, 1, "visitante"), (23, 0, 1, "local"), (45, 2, 1, "local"), (50, 0, 2, "local"), (90, 4, 2, "visitante")])
        self.assertEqual((cr["goles"][1]["pp"], cr["rojas"]), (1, [{"m": 67, "lado": "visitante"}]))

    def test_si_los_goles_no_dan_el_marcador_queda_incompleta(self):
        p = ce.partido_de(_evento("11", "2026-12-20T13:00Z", A, B, (1, 5), [_suceso(100, "2'", "2")] * 4 + [_suceso(200, "4'", "1")]))
        self.assertEqual(p["cr"]["estado"], "incompleta")
        self.assertNotIn("goles", p["cr"])
        self.assertEqual(p["cr"]["final"], [1, 5])                                                # el resultado oficial si se guarda

    def test_cero_a_cero_sin_sucesos_cuadra_y_se_avisa(self):
        cr = ce.partido_de(_evento("12", "2026-12-20T13:00Z", A, B, (0, 0)))["cr"]
        self.assertEqual((cr["estado"], cr["goles"], cr["sin_sucesos"]), ("ok", [], 1))
        self.assertEqual(ce.partido_de(_evento("13", "2026-12-20T13:00Z", A, B, (1, 0)))["cr"]["estado"], "incompleta")

    def test_prorroga_y_tanda(self):
        p = ce.partido_de(_evento("14", "2027-06-10T19:00Z", A, B, (2, 2), [
            _suceso(600, "10'", "1"), _suceso(4800, "80'", "2"), _suceso(5800, "97'", "1"), _suceso(7000, "117'", "2"),
            _suceso(7200, "120'", "1", tanda=True), _suceso(7200, "120'", "2", tanda=True)], estado="STATUS_FINAL_PEN"))
        self.assertEqual((p["duracion"], p["cr"]["estado"], [g["per"] for g in p["cr"]["goles"]]), (120, "ok", [1, 2, 3, 4]))

    def test_un_partido_por_jugar_queda_pendiente(self):
        p = ce.partido_de(_evento("15", "2027-01-03T20:00Z", A, B))
        self.assertEqual((p["estado"], "cr" in p), ("pendiente", False))
        self.assertIsNone(ce.partido_de({"id": "x"}))


class ActualizarTests(unittest.TestCase):
    """La fuente se respeta: un mes cerrado no se vuelve a pedir y el mes en curso, cada seis horas."""
    def _pedir(self):
        llamadas = []

        def pedir(url, parametros):
            llamadas.append((url.split("/soccer/")[1].split("/")[0], parametros["dates"]))
            mes = parametros["dates"]
            if mes == "202608":
                return {"events": [_evento("1", "2026-08-15T19:00Z", A, B, (1, 0), [_suceso(600, "10'", "1")])]}
            if mes == "202612":
                return {"events": [_evento("2", "2026-12-20T13:00Z", B, A, (0, 0), [_suceso(900, "15'", "1", gol=False, tipo="Yellow Card")]),
                                   _evento("3", "2026-12-30T20:00Z", A, C)]}
            return {"events": []}
        return pedir, llamadas

    def test_incremental(self):
        pedir, llamadas = self._pedir()
        ahora = datetime(2026, 12, 23, 12, 0, tzinfo=timezone.utc)
        with tempfile.TemporaryDirectory() as tmp:
            datos, r = ce.actualizar(ahora=ahora, directorio=tmp, pedir=pedir, pausa=0)
            self.assertEqual(r["peticiones"], 10)                                  # agosto a diciembre, dos competiciones
            self.assertEqual([m for c, m in llamadas if c == "esp.1"], ["202608", "202609", "202610", "202611", "202612"])
            self.assertEqual(sorted(datos["esp.1"]["partidos"]), ["1", "2", "3"])
            self.assertTrue(datos["esp.1"]["meses"]["202608"]["cerrado"])
            self.assertFalse(datos["esp.1"]["meses"]["202609"]["cerrado"])          # vacio: no se da por cerrado
            self.assertFalse(datos["esp.1"]["meses"]["202612"]["cerrado"])          # el mes en curso nunca
            llamadas.clear()
            _, r = ce.actualizar(ahora=ahora.replace(hour=14), directorio=tmp, pedir=pedir, pausa=0)
            self.assertEqual(sorted(set(m for _, m in llamadas)), ["202609", "202610", "202611"])   # ni agosto (cerrado) ni diciembre (hace 2 h)
            llamadas.clear()
            ce.actualizar(ahora=ahora.replace(hour=19), directorio=tmp, pedir=pedir, pausa=0)
            self.assertIn(("esp.1", "202612"), llamadas)                           # siete horas despues, si
            self.assertNotIn(("esp.1", "202608"), llamadas)

    def test_un_fallo_de_red_no_rompe_ni_borra(self):
        with tempfile.TemporaryDirectory() as tmp:
            pedir, _ = self._pedir()
            ahora = datetime(2026, 12, 23, 12, 0, tzinfo=timezone.utc)
            ce.actualizar(ahora=ahora, directorio=tmp, pedir=pedir, pausa=0)

            def roto(url, parametros):
                raise OSError("sin red")
            datos, r = ce.actualizar(ahora=ahora.replace(day=24), directorio=tmp, pedir=roto, pausa=0)
            self.assertGreater(r["fallos"], 0)
            self.assertEqual(sorted(datos["esp.1"]["partidos"]), ["1", "2", "3"])

    def test_un_terminado_no_vuelve_a_pendiente(self):
        with tempfile.TemporaryDirectory() as tmp:
            alm = ce.ingerir({"events": [_evento("1", "2026-08-15T19:00Z", A, B, (1, 0), [_suceso(600, "10'", "1")])]}, "esp.1", tmp)
            ce.ingerir({"events": [_evento("1", "2026-08-15T19:00Z", A, B)]}, "esp.1", tmp, alm)
            self.assertEqual(alm["2026_2027"]["partidos"]["1"]["estado"], "terminado")

    def test_meses_de_la_temporada(self):
        self.assertEqual(ce.meses_de("2026_2027", date(2027, 2, 3)), ["202608", "202609", "202610", "202611", "202612", "202701", "202702"])
        self.assertEqual(ce.meses_de("2026_2027", date(2026, 7, 20)), [])


class ResumenTests(unittest.TestCase):
    def _partidos(self):
        eventos, n = [], 0

        def juega(fecha, local, visitante, marcador, sucesos):
            nonlocal n
            n += 1
            eventos.append(_evento(str(n), fecha, local, visitante, marcador, sucesos))
        g = lambda seg, texto, eq: _suceso(seg, texto, eq)
        # tres jornadas para tener tabla: Alfa gana las tres, Beta una, Gamma ninguna
        juega("2026-08-15T19:00Z", A, B, (1, 0), [g(600, "10'", "1")])
        juega("2026-08-22T19:00Z", A, C, (2, 0), [g(600, "10'", "1"), g(4900, "82'", "1")])
        juega("2026-08-29T19:00Z", B, C, (1, 0), [g(600, "10'", "2")])
        juega("2026-09-05T19:00Z", B, A, (0, 1), [g(3000, "50'", "1")])
        juega("2026-09-12T19:00Z", C, A, (0, 3), [g(100, "2'", "1")] * 3)
        juega("2026-09-19T19:00Z", C, B, (1, 1), [g(100, "2'", "2"), g(5000, "84'", "3")])
        # desde aqui los tres llevan al menos tres partidos: ya se puede decir quien va por encima
        juega("2026-09-26T19:00Z", C, A, (2, 1), [g(100, "2'", "1"), g(3000, "50'", "3"), g(5300, "89'", "3")])     # Gamma remonta al lider
        juega("2026-10-03T19:00Z", A, B, (0, 0), [_suceso(900, "15'", "1", gol=False, tipo="Yellow Card")])
        alm = ce.ingerir({"events": eventos}, "esp.1", tempfile.mkdtemp())
        return alm["2026_2027"]["partidos"]

    def test_casa_y_fuera_por_separado(self):
        eq = ce.resumen_de_equipos(self._partidos())
        alfa = eq["1"]
        self.assertEqual((alfa["equipo"], alfa["total"]["partidos"], alfa["casa"]["partidos"], alfa["fuera"]["partidos"]), ("Alfa", 6, 3, 3))
        self.assertEqual((alfa["casa"]["gano_marcando_primero"], alfa["casa"]["sin_goles"], alfa["fuera"]["ventajas_desperdiciadas"]), (2, 1, 1))
        self.assertEqual(alfa["total"]["empates_por_marcador"], {"0-0": 1, "1-1": 0, "2-2": 0, "otros": 0})
        gamma = eq["3"]
        self.assertEqual((gamma["casa"]["remonto"], gamma["casa"]["rescato_el_empate"], gamma["casa"]["goles_a_favor_desde_el_80"]), (1, 1, 2))
        self.assertEqual(gamma["fuera"]["estado"], "datos_insuficientes")            # solo dos salidas

    def test_contra_superiores_e_inferiores_con_la_tabla_de_antes_del_partido(self):
        eq = ce.resumen_de_equipos(self._partidos())
        self.assertEqual(eq["3"]["contra_superiores"], {"g": 1, "e": 1, "p": 0})     # Gamma gano al lider cuando iba ultimo, y antes empato con Beta
        self.assertEqual(eq["1"]["contra_inferiores"], {"g": 0, "e": 1, "p": 1})     # y Alfa perdio ese y empato con Beta
        self.assertEqual(eq["2"]["contra_superiores"], {"g": 0, "e": 1, "p": 0})

    def test_solo_cuenta_lo_anterior_a_la_fecha(self):
        partidos = self._partidos()
        antes = ce.resumen_de_equipos(partidos, hasta="2026-09-26")
        self.assertEqual(antes["3"]["total"]["partidos"], 4)                          # el del 26/09 no entra
        self.assertEqual(antes["3"]["contra_superiores"], {"g": 0, "e": 1, "p": 0})
        self.assertEqual(antes["3"]["total"]["remonto"], 0)
        self.assertEqual(ce.resumen_de_equipos(partidos, hasta="2026-08-15"), {})

    def test_publica_validacion_y_no_reescribe_si_nada_cambia(self):
        partidos = self._partidos()
        datos = {"codigo": "esp.1", "competicion": "Primera Division", "temporada": "2026_2027", "partidos": partidos}
        with tempfile.TemporaryDirectory() as tmp:
            destino = Path(tmp) / "guiones.json"
            s = ce.publicar({"esp.1": datos}, ahora=datetime(2026, 12, 23, 12, 0, tzinfo=timezone.utc), destino=destino)
            v = s["competiciones"]["esp.1"]["validacion"]
            self.assertEqual((v["terminados"], v["cronica_valida"], v["incompletas"], v["goles"]), (8, 8, [], 13))
            primera = destino.read_text(encoding="utf-8")
            ce.publicar({"esp.1": datos}, ahora=datetime(2026, 12, 23, 18, 0, tzinfo=timezone.utc), destino=destino)
            self.assertEqual(destino.read_text(encoding="utf-8"), primera)
            self.assertIn("OBSERVACION", json.loads(primera)["que_es"])


if __name__ == "__main__":
    unittest.main()
