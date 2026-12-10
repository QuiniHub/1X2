"""Ultima hora por partido (10/12/2026)."""
import sys
import unittest
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import actualizar_ultima_hora as uh

AHORA = datetime(2026, 12, 10, 9, 0, tzinfo=timezone.utc)
RSS = b"""<?xml version="1.0" encoding="utf-8"?><rss version="2.0"><channel>
<item><title>El Atl\xc3\xa9tico pierde a su delantero por lesi\xc3\xb3n</title><link>https://ejemplo.test/a</link><pubDate>Wed, 09 Dec 2026 22:21:00 +0100</pubDate></item>
<item><title>En el Bar\xc3\xa7a creen en De Jong como central</title><link>https://ejemplo.test/b</link><pubDate>10 Dec 2026 05:10:00 +0100</pubDate></item>
<item><title>F\xc3\xa1bregas: el Como quiere seguir arriba</title><link>https://ejemplo.test/c</link><pubDate>10 Dec 2026 05:10:00 +0100</pubDate></item>
<item><title>El Inter Miami ficha a un delantero</title><link>https://ejemplo.test/d</link><pubDate>10 Dec 2026 05:10:00 +0100</pubDate></item>
<item><title>El Atl\xc3\xa9tico femenino gana</title><link>https://ejemplo.test/e</link><pubDate>10 Dec 2026 05:10:00 +0100</pubDate></item>
<item><title>El PSV ya gano hace un mes</title><link>https://ejemplo.test/f</link><pubDate>Mon, 02 Nov 2026 10:00:00 +0100</pubDate></item>
<item><title>Sin enlace valido</title><link>javascript:alert(1)</link><pubDate>10 Dec 2026 05:10:00 +0100</pubDate></item>
</channel></rss>"""
PREDICCION = {"jornada": 28, "partidos": [
    {"num": 6, "local": "Real Betis Balompie", "visitante": "Como"},
    {"num": 7, "local": "Borussia Dortmund", "visitante": "Inter de Milán"},
    {"num": 8, "local": "Psv", "visitante": "Club Atletico de Madrid"},
]}


class UltimaHoraTests(unittest.TestCase):
    def test_frases(self):
        self.assertIn("atletico", uh.frases_de("Club Atletico de Madrid"))
        self.assertEqual(uh.frases_de("Real Madrid CF"), ["real madrid"])
        self.assertIn("betis", uh.frases_de("Real Betis Balompie"))
        self.assertEqual(uh.frases_de("Real Madrid (F)"), [])

    def test_emparejado(self):
        datos = uh.construir(PREDICCION, ahora=AHORA, pedir=lambda url: RSS)
        p = datos["partidos"]
        self.assertEqual([f["url"] for f in p["8"]], ["https://ejemplo.test/a"])
        self.assertEqual(p["8"][0]["temas"], ["bajas"])
        self.assertEqual(p["8"][0]["fecha"], "2026-12-09T21:21:00+00:00")
        self.assertEqual([f["url"] for f in p["6"]], ["https://ejemplo.test/c"])  # "como central" no es el Como
        self.assertNotIn("7", p)  # Inter Miami no es el Inter de Milan
        self.assertTrue(all(c["estado"] == "ok" for c in datos["canales"]))

    def test_conserva_lo_ya_visto_de_la_misma_jornada(self):
        primero = uh.construir(PREDICCION, ahora=AHORA, pedir=lambda url: RSS)
        vacio = b'<rss version="2.0"><channel></channel></rss>'
        segundo = uh.construir(PREDICCION, anterior=primero, ahora=AHORA, pedir=lambda url: vacio)
        self.assertEqual([f["url"] for f in segundo["partidos"]["8"]], ["https://ejemplo.test/a"])
        otra = uh.construir({**PREDICCION, "jornada": 29}, anterior=primero, ahora=AHORA, pedir=lambda url: vacio)
        self.assertEqual(otra["partidos"], {})

    def test_canal_caido_no_rompe(self):
        def pedir(url):
            raise OSError("sin red")
        datos = uh.construir(PREDICCION, ahora=AHORA, pedir=pedir)
        self.assertEqual(datos["partidos"], {})
        self.assertTrue(all(c["estado"].startswith("fallo") for c in datos["canales"]))


if __name__ == "__main__":
    unittest.main()


class AuditoriaCodexTests(unittest.TestCase):
    def test_femeninos_y_filiales_no_se_buscan(self):
        for nombre in ("Arsenal W", "Real Madrid (F)", "Real Sociedad B"):
            self.assertEqual(uh.frases_de(nombre), [], nombre)

    def test_real_madrid_television_no_es_el_real_madrid(self):
        tn = uh.normalizar("La respuesta del Atleti al vídeo del Athletic protestando por Real Madrid Televisión")
        self.assertFalse(uh.nombra(tn, uh.frases_de("Real Madrid CF")))
        self.assertTrue(uh.nombra(uh.normalizar("El Real Madrid gana en Londres"), uh.frases_de("Real Madrid CF")))
        # el equipo es el sujeto y el canal solo el medio: el titular no se pierde
        tn = uh.normalizar("El Real Madrid recupera a su central, según contó en Real Madrid Televisión")
        self.assertTrue(uh.nombra(tn, uh.frases_de("Real Madrid CF")))
        self.assertFalse(uh.nombra(uh.normalizar("El Sporting de Gijón gana"), uh.frases_de("Sporting Lisboa") + ["sporting"]))

    def test_titular_fechado_en_el_futuro_no_entra(self):
        futuro = RSS.replace(b"Wed, 09 Dec 2026 22:21:00 +0100", b"Fri, 11 Dec 2026 22:21:00 +0100")
        datos = uh.construir(PREDICCION, ahora=AHORA, pedir=lambda url: futuro)
        self.assertNotIn("8", datos["partidos"])
