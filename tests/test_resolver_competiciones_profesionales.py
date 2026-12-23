import sys
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from resolver_competiciones_profesionales import normalizar, resolver


class ResolverCompeticionesProfesionalesTests(unittest.TestCase):
    def test_abreviaturas_espanolas_no_caen_en_liga_extranjera(self):
        cats = {
            "primera": {"girona", "rayo vallecano madrid", "oviedo", "villarreal"},
            "segunda": set(),
            "mundial": set(),
            "selecciones": set(),
        }

        self.assertEqual(normalizar("R. Vallecano"), "rayo vallecano madrid")
        self.assertEqual(normalizar("R. Oviedo"), "oviedo")
        self.assertEqual(
            resolver({"local": "Girona", "visitante": "R. Vallecano"}, cats)["competicion"],
            "primera_division",
        )
        self.assertEqual(
            resolver({"local": "Villarreal", "visitante": "R. Oviedo"}, cats)["competicion"],
            "primera_division",
        )

    def test_liga_f_se_detecta_por_el_propio_nombre_del_club(self):
        # Aviso de Marc el 2026-08-25, antes de que empiece la Jornada 3:
        # la Quiniela va a incluir partidos de Liga F (futbol femenino). El
        # pipeline no tiene clasificacion/historico/forma propios para esa
        # competicion -debe reconocerla (no caer en liga_extranjera con
        # confianza 0.62 como si fuera una liga extranjera cualquiera) y
        # marcar confianza baja de verdad.
        cats = {"primera": set(), "segunda": set(), "mundial": set(), "selecciones": set()}
        info = resolver({"local": "Athletic Club Femenino", "visitante": "Real Madrid Femenino"}, cats)
        self.assertEqual(info["competicion"], "liga_f")
        self.assertLess(info["confianza"], 0.5)

    def test_liga_f_no_colisiona_con_el_club_masculino_homonimo(self):
        # "Real Madrid Femenino" comparte nombre de club con "Real Madrid CF"
        # (Primera) -si el club masculino estuviera en el catalogo de Primera,
        # el partido NO debe clasificarse como primera_division solo porque
        # las palabras "real"/"madrid" coincidan.
        cats = {"primera": {"madrid", "barcelona"}, "segunda": set(), "mundial": set(), "selecciones": set()}
        info = resolver({"local": "Real Madrid Femenino", "visitante": "FC Barcelona Femeni"}, cats)
        self.assertEqual(info["competicion"], "liga_f")

    def test_liga_f_formato_real_con_sufijo_f_entre_parentesis(self):
        # Formato REAL confirmado en data/jornadas/jornada_3.json (fuente
        # quinielafutbol.info): los partidos de Liga F llevan un sufijo
        # "(F)" -ej. "Athletic Club (F)", "Real Madrid (F)"- no la palabra
        # "Femenino" completa como se habia asumido al principio (commit
        # 7b9aa6d12). Sin este caso, el fix original no habria funcionado
        # con los datos reales de la propia Jornada 3.
        cats = {"primera": {"athletic", "madrid"}, "segunda": set(), "mundial": set(), "selecciones": set()}
        info = resolver({"local": "Athletic Club (F)", "visitante": "Badalona (F)"}, cats)
        self.assertEqual(info["competicion"], "liga_f")
        info2 = resolver({"local": "Real Madrid (F)", "visitante": "Atlético de Madrid (F)"}, cats)
        self.assertEqual(info2["competicion"], "liga_f")
        self.assertNotEqual(info2["competicion"], "primera_division")
        self.assertNotEqual(info["competicion"], "primera_division")

    def test_celta_b_no_cae_en_liga_extranjera(self):
        # Bug real (jornada 1 de LaLiga 26/27, 2026-08-11): la fuente de
        # quinielafutbol.info usa el nombre antiguo "Celta B" para el filial
        # del Celta en Segunda -sin el alias, no coincidia con "RC Celta
        # Fortuna" (el nombre real en clasificaciones.json) y el partido
        # caia en liga_extranjera, activando el modelo equivocado.
        cats = {
            "primera": set(),
            "segunda": {"cadiz", "celta fortuna"},
            "mundial": set(),
            "selecciones": set(),
        }

        self.assertEqual(normalizar("Celta B"), "celta fortuna")
        self.assertEqual(
            resolver({"local": "Cadiz CF", "visitante": "Celta B"}, cats)["competicion"],
            "segunda_division",
        )


class TorneoTests(unittest.TestCase):
    """Codex 23/12/2026: Castellon-Albacete y Cadiz-Sporting de la J30 eran de Copa del Rey y
    contaban como Segunda Division porque los dos equipos son de Segunda."""
    CATS = {"primera": {"osasuna", "valencia", "athletic", "levante"}, "segunda": {"castellon", "albacete", "cadiz", "sporting gijon", "las palmas"},
            "mundial": set(), "selecciones": set(),
            "calendario": {"segunda_division": [{"local": "CD Castellon", "visitante": "Albacete Balompie", "fecha": "2026-09-06", "jugado": True},
                                                {"local": "Cadiz CF", "visitante": "Real Sporting de Gijon", "fecha": "2026-10-11", "jugado": True},
                                                {"local": "Albacete Balompie", "visitante": "UD Las Palmas", "fecha": "2027-03-14", "jugado": False}],
                           "primera_division": [{"local": "Levante UD", "visitante": "Athletic Club", "fecha": "2026-10-21", "jugado": True}]}}

    def _anotar(self, local, visitante, fecha):
        import resolver_competiciones_profesionales as r
        return r.anotar_partido({"local": local, "visitante": visitante, "fecha": fecha}, self.CATS)

    def test_si_su_partido_de_liga_ya_se_habia_jugado_es_copa_y_la_etiqueta_del_motor_no_cambia(self):
        import resolver_competiciones_profesionales as r
        p = self._anotar("CD Castellon", "Albacete Balompie", "2026-12-16")
        self.assertEqual(p["competicion_resuelta"], "segunda_division")          # lo que lee el motor, intacto
        self.assertEqual((p["torneo"]["competicion"], p["torneo"]["partido_de_liga"]), ("copa_del_rey", "2026-09-06"))
        self.assertEqual(r.competicion_de(p), "copa_del_rey")
        self.assertEqual(r.competicion_de(self._anotar("Cadiz CF", "Real Sporting de Gijon", "2026-12-17")), "copa_del_rey")

    def test_el_partido_de_liga_en_su_fecha_es_liga(self):
        import resolver_competiciones_profesionales as r
        p = self._anotar("Cadiz CF", "Real Sporting de Gijon", "2026-10-12")
        self.assertNotIn("torneo", p)
        self.assertEqual(r.competicion_de(p), "segunda_division")

    def test_una_fecha_de_calendario_posterior_no_prueba_nada(self):
        """Levante-Athletic salio en la quiniela el 16/09 y el calendario lo fecha el 21/10: es un
        aplazado, no un partido de copa. Y un partido de liga aun sin jugar tampoco prueba nada."""
        self.assertNotIn("torneo", self._anotar("Levante UD", "Athletic Club", "2026-09-16"))
        self.assertNotIn("torneo", self._anotar("Albacete Balompie", "UD Las Palmas", "2026-12-01"))

    def test_un_nombre_parecido_no_cuenta_como_el_mismo_partido(self):
        """Malaga-Barcelona de liga (J29) casaba con el Malaga-Espanyol 'de Barcelona' ya jugado en octubre."""
        cats = dict(self.CATS, primera={"malaga", "barcelona", "espanyol barcelona"},
                    calendario={"primera_division": [{"local": "Malaga CF", "visitante": "RCD Espanyol de Barcelona", "fecha": "2026-10-09", "jugado": True},
                                                     {"local": "Malaga CF", "visitante": "FC Barcelona", "fecha": "2026-12-13", "jugado": True}]})
        import resolver_competiciones_profesionales as r
        self.assertNotIn("torneo", r.anotar_partido({"local": "Malaga CF", "visitante": "FC Barcelona", "fecha": "2026-12-12"}, cats))

    def test_uno_de_primera_contra_uno_de_segunda_es_copa(self):
        import resolver_competiciones_profesionales as r
        p = self._anotar("Cadiz CF", "Valencia CF", "2026-12-16")
        self.assertEqual((p["competicion_resuelta"], r.competicion_de(p)), ("liga_extranjera", "copa_del_rey"))

    def test_sin_fecha_o_sin_calendario_no_se_afirma_nada(self):
        import resolver_competiciones_profesionales as r
        self.assertNotIn("torneo", self._anotar("CD Castellon", "Albacete Balompie", None))
        sin = dict(self.CATS, calendario={})
        self.assertNotIn("torneo", r.anotar_partido({"local": "CD Castellon", "visitante": "Albacete Balompie", "fecha": "2026-12-16"}, sin))
        self.assertEqual(r.competicion_de({"competicion_resuelta": "liga_f"}), "liga_f")


if __name__ == "__main__":
    unittest.main()
