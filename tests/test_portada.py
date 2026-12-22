# -*- coding: utf-8 -*-
"""Contratos de la portada (index.html) tras el rediseno del 22/12/2026.

La portada es la pagina de tres columnas; la web anterior vive en clasica.html y la
portada la ensena dentro de un marco, ocultando su cabecera y pulsando una de sus
pestanas. Si clasica.html cambia esos selectores, la portada se queda sin Liga, IA,
Historial, Quinielas Jugadas, Aprendizaje o Laboratorio sin que nada mas falle: por eso
se comprueba aqui.
"""
import json
import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PORTADA = (ROOT / "index.html").read_text(encoding="utf-8")
CLASICA = (ROOT / "clasica.html").read_text(encoding="utf-8")


class PortadaTest(unittest.TestCase):

    def test_las_cuatro_pestanas(self):
        self.assertEqual(re.findall(r'role="tab" data-pest="(\w+)"', PORTADA),
                         ["boleto", "analisis", "resultados", "aprendizaje"])

    def test_las_tres_columnas_de_la_maqueta(self):
        self.assertIn("minmax(0,22fr) minmax(0,49fr) minmax(0,29fr)", PORTADA)

    def test_las_pestanas_heredadas_existen_en_la_clasica(self):
        bloque = PORTADA[PORTADA.index("const SECCIONES = {"):PORTADA.index("const vistaDe")]
        pedidas = set(re.findall(r"\['\w+', '[^']+', '(\w+)'\]", bloque))
        pedidas |= set(re.findall(r'data-marco="(\w+)"', PORTADA))
        pedidas.add("chat")  # boton IA de la cabecera
        self.assertEqual(pedidas, {"liga", "chat", "historial", "jugadas", "aprendizaje",
                                   "laboratorio", "prediccion"})
        for pest in sorted(pedidas):
            self.assertRegex(CLASICA, r'class="tab-btn[^"]*"[^>]*data-tab="%s"' % pest,
                             "la clasica ya no tiene la pestana " + pest)

    def test_la_clasica_conserva_lo_que_la_portada_oculta(self):
        self.assertIn('class="hero"', CLASICA)
        self.assertRegex(CLASICA, r'<nav class="tabs"')
        self.assertIn(".hero,.tabs{display:none!important}", PORTADA)

    def test_la_portada_no_se_enlaza_a_si_misma_como_marco(self):
        self.assertNotIn("src=\"index.html\"", PORTADA)
        self.assertNotIn("v.src = 'index.html'", PORTADA)
        self.assertEqual(PORTADA.count("clasica.html\"></iframe>"), 1)

    def test_los_ficheros_fijos_que_lee_existen_y_son_json(self):
        rutas = set(re.findall(r"leer\('(data/[^'`$]+\.json)'\)", PORTADA))
        self.assertGreaterEqual(len(rutas), 3, rutas)
        for ruta in sorted(rutas):
            with open(ROOT / ruta, encoding="utf-8") as fh:
                json.load(fh)

    def test_las_carpetas_de_las_rutas_por_jornada_existen(self):
        carpetas = set(re.findall(r"leer\(`(data/[^`$]+)/\$\{E\.temporada\}", PORTADA))
        carpetas |= set(re.findall(r"leer\(`(data/[^`$]+)/jornada_\$\{", PORTADA))
        self.assertGreaterEqual(len(carpetas), 5, carpetas)
        for carpeta in sorted(carpetas):
            self.assertTrue((ROOT / carpeta).is_dir(), carpeta)

    def test_la_tipografia_esta_en_el_repo(self):
        self.assertIn("url(fuentes/Inter.woff2)", PORTADA)
        self.assertEqual((ROOT / "fuentes" / "Inter.woff2").read_bytes()[:4], b"wOF2")

    def test_nada_se_envia_fuera(self):
        # La portada solo lee ficheros del propio sitio: ni APIs ni recursos externos.
        codigo = PORTADA[PORTADA.index("<script>"):]
        self.assertNotRegex(codigo, r"fetch\(\s*['\"`]https?://")
        self.assertNotRegex(PORTADA, r"<(script|link|img)[^>]+(src|href)=\"https?://")

    def test_los_borradores_avisan_de_que_no_miden(self):
        self.assertIn("no mide", PORTADA)
        self.assertIn("Borrador local", PORTADA)

    def test_probar_un_cambio_tiene_los_dos_modos_y_sus_botones(self):
        for trozo in ('data-modo-cambio="auto"', 'data-modo-cambio="manual"', 'id="manA"',
                      'id="manB"', 'data-man-s', 'data-man-f', 'id="btnComparar"',
                      'id="aplicar"', 'id="btnCancelar"', 'id="btnDeshacer2"'):
            self.assertIn(trozo, PORTADA)
        for fila in ("14 aciertos", "13 o más", "Quiniela", "Elige 8"):
            self.assertIn("<td>%s</td>" % fila, PORTADA)

    def test_comparar_dos_partidos_no_toca_el_boleto(self):
        # La ventana solo calcula: no puede llamar a poner() ni a alternar().
        ini = PORTADA.index("function ventanaComparar()")
        cuerpo = PORTADA[ini:PORTADA.index("function ventanaAvisos()")]
        self.assertNotIn("poner(", cuerpo)
        self.assertNotIn("alternar(", cuerpo)
        self.assertIn("Esta ventana no cambia el boleto", cuerpo)

    def test_el_reenvio_de_la_pagina_de_prueba(self):
        viejo = (ROOT / "nueva.html").read_text(encoding="utf-8")
        self.assertIn("location.replace('index.html'", viejo)


if __name__ == "__main__":
    unittest.main()
