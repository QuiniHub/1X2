"""Segunda comprobacion de resultados con football-data.co.uk (22/12/2026, a propuesta de Codex)."""
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import contraste_resultados as cr

CSV = """\ufeffDiv,Date,Time,HomeTeam,AwayTeam,FTHG,FTAG,FTR
E0,01/08/2026,15:00,Man United,Nott'm Forest,2,1,H
E0,08/08/2026,15:00,Nott'm Forest,Hull,0,0,D
E0,15/08/26,20:00,Hull,Man United,1,3,A
E0,22/08/2026,15:00,Man United,Hull,1,1,D
E0,29/08/2026,15:00,Hull,Nott'm Forest,2,0,H
E0,05/09/2026,15:00,Nott'm Forest,Man United,,,
"""


def _p(fecha, local, visitante, gl, gv):
    return {"fecha": fecha, "local": local, "visitante": visitante, "gl": gl, "gv": gv}


NUESTROS = [_p("2026-08-01", "Manchester United", "Nottingham Forest", 2, 1), _p("2026-08-08", "Nottingham Forest", "Hull City", 0, 0),
            _p("2026-08-16", "Hull City", "Manchester United", 1, 3),          # ESPN en UTC: un dia despues
            _p("2026-08-22", "Manchester United", "Hull City", 1, 1), _p("2026-08-29", "Hull City", "Nottingham Forest", 2, 0)]


class ContrasteTest(unittest.TestCase):
    def test_lee_el_csv_con_las_dos_formas_de_fecha_y_salta_lo_no_jugado(self):
        filas = cr.leer_csv(CSV)
        self.assertEqual(len(filas), 5)
        self.assertEqual(filas[0], _p("2026-08-01", "Man United", "Nott'm Forest", 2, 1))
        self.assertEqual(filas[2]["fecha"], "2026-08-15")
        self.assertEqual(cr.leer_csv(""), [])

    def test_los_equipos_se_casan_por_lo_que_han_jugado_no_por_el_nombre(self):
        self.assertEqual(cr.emparejar(NUESTROS, cr.leer_csv(CSV)),
                         {"Manchester United": "Man United", "Nottingham Forest": "Nott'm Forest", "Hull City": "Hull"})
        self.assertEqual(cr.emparejar(NUESTROS[:1], cr.leer_csv(CSV)), {})       # un partido en comun no basta

    def test_coincide(self):
        suyos = cr.leer_csv(CSV)
        c = cr.contraste_equipo("Hull City", cr.emparejar(NUESTROS, suyos), NUESTROS, suyos)
        self.assertEqual((c["estado"], c["nombre_en_fuente"], c["comparados"], c["coinciden"], c["diferencias"]), ("coincide", "Hull", 4, 4, []))
        hasta = cr.contraste_equipo("Hull City", cr.emparejar(NUESTROS, suyos), NUESTROS, suyos, hasta="2026-08-20")
        self.assertEqual((hasta["comparados"], hasta["coinciden"]), (2, 2))        # solo lo jugado antes de su partido

    def test_un_marcador_distinto_se_ensena(self):
        suyos = cr.leer_csv(CSV)
        nuestros = [dict(p) for p in NUESTROS]
        nuestros[3]["gl"] = 2                                                     # nuestra fuente dice 2-1 y fue 1-1
        parejas = cr.emparejar(nuestros, suyos)
        c = cr.contraste_equipo("Hull City", parejas, nuestros, suyos)
        self.assertEqual((c["estado"], c["comparados"], c["coinciden"]), ("difiere", 4, 3))
        self.assertEqual(c["diferencias"], ["2026-08-22 contra Manchester United: 1-2 aqui, 1-1 en la segunda fuente"])
        self.assertEqual(cr.contraste_equipo("Nottingham Forest", parejas, nuestros, suyos)["estado"], "coincide")

    def test_un_partido_que_falta_o_que_sobra_se_ensena(self):
        suyos = cr.leer_csv(CSV)
        parejas = cr.emparejar(NUESTROS, suyos)
        falta = cr.contraste_equipo("Hull City", parejas, NUESTROS[:-1], suyos)
        self.assertEqual((falta["estado"], falta["diferencias"]), ("difiere", ["2026-08-29: 2-0 contra Nott'm Forest esta en la segunda fuente y no aqui"]))
        sobra = cr.contraste_equipo("Hull City", parejas, NUESTROS, [p for p in suyos if p["fecha"] != "2026-08-08"])
        self.assertEqual((sobra["estado"], sobra["diferencias"]), ("difiere", ["2026-08-08: 0-0 contra Nottingham Forest no aparece en la segunda fuente"]))

    def test_el_mismo_partido_con_otra_fecha_no_es_un_marcador_distinto(self):
        """Caso real (J31): Rayo-Athletic, suspendido en octubre y reanudado el 09/12; cada fuente lo fecha a su manera."""
        suyos = cr.leer_csv(CSV)
        nuestros = [dict(p) for p in NUESTROS]
        nuestros[1]["fecha"] = "2026-10-09"
        parejas = cr.emparejar(NUESTROS, suyos)
        c = cr.contraste_equipo("Hull City", parejas, nuestros, suyos)
        self.assertEqual((c["estado"], c["coinciden"]), ("fecha_distinta", 3))
        # si no se sabe quien es el rival en la otra fuente, no se da por bueno: sigue siendo una diferencia
        self.assertEqual(cr.contraste_equipo("Hull City", {"Hull City": "Hull"}, nuestros, suyos)["estado"], "difiere")
        self.assertEqual(c["diferencias"], ["contra Nottingham Forest (0-0): 2026-10-09 aqui, 2026-08-08 en la segunda fuente"])

    def test_lo_que_la_segunda_fuente_aun_no_ha_publicado_no_es_una_diferencia(self):
        suyos = cr.leer_csv(CSV)
        nuestros = NUESTROS + [_p("2026-09-05", "Nottingham Forest", "Manchester United", 0, 2)]
        c = cr.contraste_equipo("Manchester United", cr.emparejar(nuestros, suyos), nuestros, suyos)
        self.assertEqual((c["estado"], c["comparados"], c["coinciden"], c["sin_publicar"], c["publicado_hasta"]), ("coincide", 3, 3, 1, "2026-08-29"))

    def test_sin_pareja_o_sin_fichero_dice_sin_datos(self):
        self.assertEqual(cr.contraste_equipo("Celtic", {}, NUESTROS, cr.leer_csv(CSV))["estado"], "sin_datos")
        ficha = lambda n, c: {"estado": "ok", "codigo": c, "nombre_fuente": n}
        forma = {"partidos": {"1": {"fecha": "2026-09-01", "local": ficha("Hull City", "eng.1"), "visitante": ficha("Manchester United", "eng.1")},
                              "2": {"fecha": "2026-09-01", "local": ficha("Raro", "xxx.1"), "visitante": {"estado": "sin_fuente"}}}}
        pedidas = []

        def pedir(codigo, temporada):
            pedidas.append((codigo, temporada))
            return CSV
        linea = cr.enriquecer(forma, {"temporada": "2026_2027", "competiciones": {"eng.1": {"partidos": NUESTROS}}}, pedir)
        self.assertEqual(pedidas, [("eng.1", "2026_2027")])                       # una descarga por liga, y solo de las que existen
        self.assertEqual(linea, "Contraste con football-data.co.uk: 2 equipos coinciden, 0 con una fecha distinta, 0 difieren, 1 sin datos.")
        self.assertEqual(forma["partidos"]["1"]["local"]["contraste"]["coinciden"], 4)
        self.assertEqual(forma["partidos"]["2"]["local"]["contraste"]["estado"], "sin_datos")
        self.assertNotIn("contraste", forma["partidos"]["2"]["visitante"])

    def test_si_la_segunda_fuente_no_responde_la_ficha_sigue(self):
        def pedir(codigo, temporada):
            raise RuntimeError("sin red")
        forma = {"partidos": {"1": {"local": {"estado": "ok", "codigo": "eng.1", "nombre_fuente": "Hull City"}, "visitante": {}}}}
        cr.enriquecer(forma, {"temporada": "2026_2027", "competiciones": {"eng.1": {"partidos": NUESTROS}}}, pedir)
        self.assertEqual(forma["partidos"]["1"]["local"]["contraste"]["estado"], "sin_datos")

    def test_la_direccion_lleva_la_temporada_en_cuatro_cifras(self):
        self.assertEqual(cr.URL.format(temporada="2026_2027"[2:4] + "2026_2027"[7:9], fichero=cr.FICHEROS["sco.1"]),
                         "https://www.football-data.co.uk/mmz4281/2627/SC0.csv")


if __name__ == "__main__":
    unittest.main()
