"""Lo que se vio de cada partido se guarda aunque el signo quede fuera (16/12/2026).

Caso real: J30, Cartagena-Sevilla. Rotacion del Sevilla anotada antes del cierre, 1 al 19 % y
X al 22 %, boleto con el 2 fijo. El registro perdio la nota del 1 (umbral del 20 %) y dejo la
X en la lista sin relacion con la rotacion. Salio X.
"""
import contextlib
import io
import json
import sys
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import decisiones_boleto as db
import observaciones_partido as op

CORTE = datetime(2026, 12, 15, 19, 0, tzinfo=timezone.utc)
INICIO = datetime(2026, 12, 15, 20, 0, tzinfo=timezone.utc)
AHORA = datetime(2026, 12, 15, 12, 42, tzinfo=timezone.utc)
P3 = {"num": 3, "local": "Fc Cartagena", "visitante": "Sevilla FC"}
TERNA = {"1": 0.19, "X": 0.22, "2": 0.59}
FIJOS = "2 2 2 1 2 2 2 1 1 2 2 2 1 1"


def _prediccion():
    partidos = [{"num": n, "local": f"L{n}", "visitante": f"V{n}", "mercado_losilla": {"1": 10.0, "X": 15.0, "2": 75.0}} for n in range(1, 15)]
    partidos[2].update(local=P3["local"], visitante=P3["visitante"], mercado_losilla={k: v * 100 for k, v in TERNA.items()})
    return {"jornada": 30, "partidos": partidos}


def _cuotas(pred):
    return [{k: v / 100 for k, v in p["mercado_losilla"].items()} for p in pred["partidos"]]


def _rotacion(**k):
    base = dict(equipo="visitante", tipo="rotacion", rotacion="anunciada", signos="1X", cuotas=TERNA, fuente_cuotas="cuotas")
    ahora, inicio = k.pop("ahora", AHORA), k.pop("inicio", INICIO)
    return op.construir(P3, "el entrenador anuncia que rota entero", "rueda de prensa", ahora, CORTE, inicio, **{**base, **k})


class CartagenaTests(unittest.TestCase):
    def _registro(self, signos=FIJOS, notas=None, observaciones=None, pred=None, con_cuotas=True):
        pred = pred or _prediccion()
        return db.construir_registro(signos, pred, notas, None, None, CORTE, AHORA, cuotas=_cuotas(pred) if con_cuotas else None,
                                     observaciones=[_rotacion()] if observaciones is None else observaciones)

    def test_la_rotacion_se_conserva_y_queda_unida_al_1_y_a_la_x(self):
        r = self._registro()
        self.assertEqual(len(r["observaciones"]), 1)
        o = r["observaciones"][0]
        self.assertEqual((o["tipo"], o["rotacion"], o["equipo"], o["nombre_equipo"], o["fuente"]),
                         ("rotacion", "anunciada", "visitante", "Sevilla FC", "rueda de prensa"))
        self.assertEqual(o["signos"], [{"signo": "1", "cuota": 19.0, "cubierto": False, "en_la_lista": False},
                                       {"signo": "X", "cuota": 22.0, "cubierto": False, "en_la_lista": True}])
        # el 20 % sigue mandando en la lista de alternativas, que ahora enlaza con la observacion
        lista = [(d["dejado_fuera"], d["observaciones"]) for d in r["dejados_fuera"] if d["num"] == 3]
        self.assertEqual(lista, [("X", [o["id"]])])

    def test_la_nota_del_signo_al_19_ya_no_se_pierde(self):
        notas = db._parsear_notas(["3:1x:rota entero|rueda de prensa|rotacion"])
        self.assertEqual(sorted(notas), [(3, "1"), (3, "X")])
        r = self._registro(notas=notas, observaciones=[])
        self.assertEqual([(n["signo"], n["cuota"], n["cubierto"], n["tipo"], n["motivo"]) for n in r["notas"]],
                         [("1", 19.0, False, "rotacion", "rota entero"), ("X", 22.0, False, "rotacion", "rota entero")])

    def test_se_guarda_al_5_por_ciento_cubierta_o_sin_cuotas(self):
        pred = _prediccion()
        pred["partidos"][2]["mercado_losilla"] = {"1": 5.0, "X": 10.0, "2": 85.0}
        self.assertEqual([s["cuota"] for s in self._registro(pred=pred)["observaciones"][0]["signos"]], [5.0, 10.0])
        cubierto = self._registro(signos=FIJOS.replace("2 2 2 1", "2 2 1X2 1", 1))["observaciones"][0]["signos"]
        self.assertEqual([(s["cubierto"], s["en_la_lista"]) for s in cubierto], [(True, False), (True, False)])
        pred["partidos"][2].pop("mercado_losilla")
        with mock.patch.object(db, "cuotas_reales", lambda p: (None, "consenso")):         # sin leer las del repo
            sin = self._registro(pred=pred, con_cuotas=False)["observaciones"][0]["signos"]
        self.assertEqual([(s["cuota"], s["en_la_lista"]) for s in sin], [(None, False), (None, False)])     # no se inventa un 33 %

    def test_una_observacion_no_nombra_ni_mueve_el_criterio_escrito(self):
        con, sin = self._registro(), self._registro(observaciones=[])
        for d in con["dejados_fuera"] + sin["dejados_fuera"]:
            d.pop("observaciones")
        self.assertEqual(con["dejados_fuera"], sin["dejados_fuera"])
        oficiales = ["2", "2", "X"] + FIJOS.split()[3:]
        r_con, r_sin = db.resumen([db.evaluar(con, oficiales)]), db.resumen([db.evaluar(sin, oficiales)])
        # 23/12/2026: la observacion SI cambia la contabilidad nueva (lecturas y tipo de cada fallo), que no decide
        # nada; todo lo demas, con los dos criterios escritos el 11 y el 12 de diciembre, sigue identico.
        contabilidad = ("fallos_por_tipo", "lecturas")
        self.assertEqual({k: v for k, v in r_con.items() if k not in contabilidad}, {k: v for k, v in r_sin.items() if k not in contabilidad})
        self.assertEqual((r_con["estado"], r_con["criterio"], r_con["informacion_frente_a_cuotas"]),
                         (r_sin["estado"], r_sin["criterio"], r_sin["informacion_frente_a_cuotas"]))
        self.assertNotEqual(r_con["lecturas"]["todas"]["lecturas"], r_sin["lecturas"]["todas"]["lecturas"])


class ObservacionTests(unittest.TestCase):
    def test_el_momento_lo_decide_el_reloj(self):
        self.assertEqual(_rotacion()["momento"], "antes_del_cierre")
        once = _rotacion(ahora=datetime(2026, 12, 15, 19, 5, tzinfo=timezone.utc), rotacion="confirmada_en_el_once")
        self.assertEqual(once["momento"], "antes_del_partido")
        for k in ({"ahora": INICIO}, {"inicio": None}, {"observado_en": AHORA + timedelta(hours=1)}):
            with self.assertRaises(ValueError):
                _rotacion(**k)

    def test_despues_del_partido_solo_como_historica_y_con_evidencia(self):
        tarde = INICIO + timedelta(days=1)
        with self.assertRaises(ValueError):
            _rotacion(ahora=tarde, historica=True)
        o = _rotacion(ahora=tarde, historica=True, evidencia="commit abc")
        self.assertEqual((o["momento"], o["evidencia"], o["registrado_en"]), ("historica", "commit abc", tarde.isoformat()))

    def test_rotacion_sin_confirmar_es_desconocida_y_necesita_equipo(self):
        self.assertEqual(_rotacion(rotacion=None)["rotacion"], "desconocida")
        self.assertEqual(_rotacion(rotacion="continuidad_confirmada", signos="")["signos_sugeridos"], [])
        for k in ({"equipo": None}, {"rotacion": "seguro"}, {"tipo": "baja"}, {"signos": "1Z"}):
            with self.assertRaises(ValueError):
                _rotacion(**k)

    def test_se_anade_sin_borrar_ni_repetir(self):
        with tempfile.TemporaryDirectory() as tmp:
            self.assertEqual(op.cargar("2026_2027", 30, tmp), [])
            self.assertTrue(op.guardar(_rotacion(), "2026_2027", 30, CORTE, tmp))
            self.assertFalse(op.guardar(_rotacion(ahora=AHORA + timedelta(minutes=5)), "2026_2027", 30, CORTE, tmp))
            self.assertTrue(op.guardar(_rotacion(rotacion="confirmada_en_el_once"), "2026_2027", 30, CORTE, tmp))
            guardadas = op.cargar("2026_2027", 30, tmp)
            self.assertEqual([o["rotacion"] for o in guardadas], ["anunciada", "confirmada_en_el_once"])
            self.assertEqual(guardadas[0]["registrado_en"], AHORA.isoformat())
            op.ruta("2026_2027", 30, tmp).write_text("{roto", encoding="utf-8")
            with self.assertRaises(ValueError):                       # un fichero roto no se pisa
                op.guardar(_rotacion(), "2026_2027", 30, CORTE, tmp)


class OrdenObservarTests(unittest.TestCase):
    """La orden completa, en una carpeta temporal y con una jornada por jugar y otra jugada."""

    def _lanzar(self, tmp, inicio, *argv):
        data = Path(tmp) / "data"
        pred = _prediccion()
        madrid = inicio.astimezone(timezone(timedelta(hours=1)))       # invierno
        jornada = {"jornada": 30, "partidos": [{"num": p["num"], "local": p["local"], "visitante": p["visitante"],
                                                "fecha": madrid.strftime("%Y-%m-%d"), "hora": madrid.strftime("%H:%M")} for p in pred["partidos"]]}
        foto = {"jornada": 30, "temporada": "2026_2027", "primer_partido_utc": inicio.isoformat()}
        for ruta, d in (("predicciones/ultima_prediccion.json", pred), ("jornadas/jornada_30.json", jornada), ("fotos/jornada_30.json", foto)):
            (data / ruta).parent.mkdir(parents=True, exist_ok=True)
            (data / ruta).write_text(json.dumps(d), encoding="utf-8")
        salida = io.StringIO()
        salida.reconfigure = lambda **k: None
        import marcador_meta_14 as mm
        with mock.patch.multiple(db, DATA=data, PREDICCION=data / "predicciones" / "ultima_prediccion.json", FOTOS=data / "fotos",
                                 cuotas_reales=lambda p: (None, "sin cuotas")), \
                mock.patch.object(mm, "corte_de", lambda snap, jornada=None: inicio), \
                mock.patch.object(op, "DIR_OBSERVACIONES", data / "observaciones"), contextlib.redirect_stdout(salida):
            codigo = db.main(["observar", *argv])
            return codigo, salida.getvalue(), op.cargar("2026_2027", 30)

    ORDEN = ("3", "rota entero", "--fuente", "prensa", "--equipo", "visitante", "--tipo", "rotacion", "--rotacion", "anunciada", "--signos", "1X")

    def test_por_jugar_se_guarda_con_las_cuotas_del_momento(self):
        futuro = datetime(2099, 12, 15, 20, 0, tzinfo=timezone.utc)
        with tempfile.TemporaryDirectory() as tmp:
            codigo, texto, guardadas = self._lanzar(tmp, futuro, *self.ORDEN)
        self.assertEqual((codigo, len(guardadas)), (0, 1), texto)
        self.assertEqual((guardadas[0]["momento"], guardadas[0]["cuotas"], guardadas[0]["fuente_cuotas"]),
                         ("antes_del_cierre", {"1": 19.0, "X": 22.0, "2": 59.0}, "consenso (mercado_losilla)"))

    def test_la_orden_guarda_al_jugador_confirmado_disponible(self):
        """23/12/2026: la orden aceptaba --disponible y no lo pasaba; el contexto no veia la contradiccion."""
        futuro = datetime(2099, 12, 15, 20, 0, tzinfo=timezone.utc)
        with tempfile.TemporaryDirectory() as tmp:
            codigo, texto, guardadas = self._lanzar(tmp, futuro, "3", "vuelve", "--fuente", "prensa", "--equipo", "local", "--tipo", "baja",
                                                    "--disponible", "Josh Campbell", "--disponible", "Otro Jugador")
        self.assertEqual((codigo, guardadas[0]["disponibles"]), (0, ["Josh Campbell", "Otro Jugador"]), texto)

    def test_ya_jugado_se_niega_salvo_como_historica(self):
        pasado = datetime(2020, 12, 15, 20, 0, tzinfo=timezone.utc)
        with tempfile.TemporaryDirectory() as tmp:
            codigo, texto, guardadas = self._lanzar(tmp, pasado, *self.ORDEN)
            self.assertEqual((codigo, guardadas), (1, []))
            self.assertIn("NO SE GUARDA", texto)
            codigo, texto, guardadas = self._lanzar(tmp, pasado, *self.ORDEN, "--historica", "--evidencia", "cuaderno del dia 14")
            self.assertEqual((codigo, guardadas[0]["momento"]), (0, "historica"), texto)
            self.assertIsNone(guardadas[0]["cuotas"])                 # las de ahora no son las de entonces


class PronosticoDelOjeadorTests(unittest.TestCase):
    """23/12/2026: la seleccion del ojeador para el pronostico de sorpresas es una observacion mas."""
    def _obs(self, **k):
        base = dict(partido=P3, que_se_vio="El Sevilla rota y el Cartagena no pierde en casa", fuente="prensa", ahora=AHORA, corte=CORTE, inicio=INICIO,
                    cuotas=TERNA, signos="X")
        return op.construir(**{**base, **k})

    def test_se_guarda_con_su_confianza(self):
        o = self._obs(pronostico="x", confianza="alta")
        self.assertEqual((o["pronostico"], o["confianza"], o["signos_sugeridos"], o["momento"]), ("x", "alta", ["X"], "antes_del_cierre"))
        self.assertNotIn("pronostico", self._obs())                      # una observacion normal no cambia
        self.assertNotEqual(o["id"], self._obs()["id"])

    def test_necesita_confianza_y_el_signo_que_toca(self):
        for mal in (dict(pronostico="x"), dict(pronostico="x", confianza="segura"), dict(pronostico="otra", confianza="alta"),
                    dict(pronostico="x", confianza="alta", signos="1"), dict(pronostico="sorpresa", confianza="alta", signos="1X"),
                    dict(confianza="alta")):
            with self.assertRaises(ValueError):
                self._obs(**mal)
        self.assertEqual(self._obs(pronostico="favorito_dudoso", confianza="baja", signos="")["signos_sugeridos"], [])

    def test_se_comprueba_con_las_cuotas_del_momento(self):
        """Codex 23/12/2026. Cuotas de la prueba: 19 / 22 / 59."""
        for mal in (dict(pronostico="sorpresa", confianza="alta", signos="2"),      # el 2 es el favorito
                    dict(pronostico="x_fija", confianza="alta"),                    # el partido tiene dueno
                    dict(pronostico="profunda", confianza="alta", signos="X")):     # la X esta al 22 %
            with self.assertRaises(ValueError):
                self._obs(**mal)
        self.assertEqual(self._obs(pronostico="profunda", confianza="baja", signos="1")["pronostico"], "profunda")
        self.assertEqual(self._obs(pronostico="sorpresa", confianza="baja", signos="X")["pronostico"], "sorpresa")
        with self.assertRaises(ValueError):                                          # favorito al 43 %: no es 'aparentemente seguro'
            self._obs(pronostico="favorito_dudoso", confianza="media", signos="", cuotas={"1": 0.43, "X": 0.27, "2": 0.30})
        self.assertEqual(op.elegible("sorpresa", "1", {"1": 0.43, "X": 0.28, "2": 0.29})[0], False)

    def test_un_jugador_confirmado_disponible_se_guarda_aparte_del_texto(self):
        """Codex 23/12/2026, caso Josh Campbell: para que el contexto lo enfrente a una ausencia anterior."""
        o = self._obs(equipo="local", tipo="baja", disponibles=["Josh Campbell", " "])
        self.assertEqual(o["disponibles"], ["Josh Campbell"])
        self.assertNotEqual(o["id"], self._obs(equipo="local", tipo="baja")["id"])
        self.assertNotIn("disponibles", self._obs(equipo="local", tipo="baja"))
        with self.assertRaises(ValueError):                                          # sin equipo no se sabe de quien es
            self._obs(disponibles=["Josh Campbell"])

    def test_un_pronostico_no_se_puede_guardar_despues(self):
        with self.assertRaises(ValueError):
            self._obs(pronostico="x", confianza="alta", ahora=INICIO + timedelta(hours=3), historica=True, evidencia="acta")


if __name__ == "__main__":
    unittest.main()
