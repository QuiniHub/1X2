"""Contraste de las cronicas de ESPN con football-data (23/12/2026)."""
import sys
import unittest
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import validar_cronicas_espana as vc  # noqa: E402

CSV = """Div,Date,Time,HomeTeam,AwayTeam,FTHG,FTAG,FTR,HTHG,HTAG,HTR,HR,AR
SP1,11/08/2023,18:30,Almeria,Vallecano,0,2,A,0,2,A,1,0
SP1,12/08/2023,16:00,Sociedad,Girona,1,1,D,1,0,H,0,0
SP1,18/08/2023,20:30,Vallecano,Sociedad,2,1,H,0,0,D,0,1
SP1,19/08/2023,20:30,Girona,Almeria,3,0,H,2,0,H,0,0
SP1,,,,,,,,,,,,
"""


def _partido(fecha, local, visitante, final, goles, rojas=(), fase="2023-24-laliga", estado="ok"):
    return {"f": fecha, "l": local[1], "v": visitante[1], "li": local[0], "vi": visitante[0], "fase": fase, "estado": "terminado", "duracion": 90,
            "cr": {"estado": estado, "final": list(final), "descanso": None,
                   "goles": [{"m": m, "x": 0, "per": 1 if m <= 45 else 2, "lado": lado} for m, lado in goles], "rojas": list(rojas)}}


ALM, RAY, RSO, GIR = ("1", "Almería"), ("2", "Rayo Vallecano"), ("3", "Real Sociedad"), ("4", "Girona")


class ContrasteTests(unittest.TestCase):
    def setUp(self):
        self.filas = vc.filas_del_csv(CSV)
        self.partidos = {
            "a": _partido("2023-08-11T17:30Z", ALM, RAY, (0, 2), [(20, "visitante"), (36, "visitante")],
                          [{"m": 40, "lado": "local"}, {"m": 80, "lado": "visitante", "sin_jugador": 1}]),
            "b": _partido("2023-08-12T15:00Z", RSO, GIR, (1, 1), [(5, "local"), (72, "visitante")]),
            # el descanso no cuadra (un gol apuntado en la segunda parte) y una roja de menos
            "c": _partido("2023-08-18T19:30Z", RAY, RSO, (2, 1), [(44, "local"), (60, "local"), (88, "visitante")]),
            # aplazado: ESPN lo fecha tres dias despues que el CSV
            "d": _partido("2023-08-22T19:30Z", GIR, ALM, (3, 0), [(10, "local"), (30, "local"), (70, "local")]),
            "e": _partido("2024-06-08T19:00Z", ALM, GIR, (0, 0), [], fase="promotion-semifinals"),
        }

    def test_lee_el_csv_y_descarta_las_filas_vacias(self):
        self.assertEqual(len(self.filas), 4)
        self.assertEqual((self.filas[0]["fecha"], self.filas[0]["descanso"], self.filas[0]["rojas"]), (date(2023, 8, 11), [0, 2], [1, 0]))

    def test_empareja_los_equipos_sin_alias(self):
        mapa = vc.emparejar_equipos([p for p in self.partidos.values() if p["fase"] == "2023-24-laliga"], self.filas)
        self.assertEqual(mapa, {"1": "Almeria", "2": "Vallecano", "3": "Sociedad", "4": "Girona"})

    def test_informe(self):
        i = vc.contrastar(self.partidos, self.filas)
        self.assertEqual((i["partidos_de_liga"], i["emparejados"], i["sin_emparejar"], i["filas_del_csv_sin_partido"]), (4, 4, [], []))
        self.assertEqual((i["final"]["coinciden"], i["final"]["difieren"]), (4, []))
        self.assertEqual((i["descanso"]["coinciden"], [d["partido"] for d in i["descanso"]["difieren"]]), (3, ["Rayo Vallecano - Real Sociedad"]))
        self.assertEqual(i["descanso"]["difieren"][0]["espn"], [1, 0])
        # la roja sin jugador (un entrenador) no cuenta; al Rayo-Real le falta la del visitante
        self.assertEqual((i["expulsiones"]["coinciden"], [(d["espn"], d["csv"]) for d in i["expulsiones"]["difieren"]]), (3, [([0, 0], [0, 1])]))
        self.assertEqual((i["fecha"]["mismo_dia"], [d["csv"] for d in i["fecha"]["difieren"]]), (3, ["2023-08-19"]))
        self.assertEqual([p["fase"] for p in i["promocion"]], ["promotion-semifinals"])

    def test_la_cronica_incompleta_se_lista_y_no_se_le_compara_el_descanso(self):
        self.partidos["b"]["cr"]["estado"] = "incompleta"
        self.partidos["b"]["cr"]["motivo"] = "los goles no dan el marcador"
        i = vc.contrastar(self.partidos, self.filas)
        self.assertEqual([c["partido"] for c in i["cronicas_incompletas"]], ["Real Sociedad - Girona"])
        self.assertEqual(i["descanso"]["coinciden"] + len(i["descanso"]["difieren"]), 3)


if __name__ == "__main__":
    unittest.main()
