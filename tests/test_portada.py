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
        carpetas = set(re.findall(r"leer(?:Estado)?\(`(data/[^`$]+)/\$\{E\.temporada\}", PORTADA))
        carpetas |= set(re.findall(r"leer(?:Estado)?\(`(data/[^`$]+)/jornada_\$\{", PORTADA))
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

    def test_los_fijos_expuestos_estan_en_la_portada(self):
        # 23/12/2026: boton en la columna izquierda, linea en la ficha del partido y ventana con todos.
        for trozo in ('id="verFijos"', 'id="verFijos2"', "function ventanaFijos()", "function fijoHtml(", "function fijosDe(b, todos)",
                      "Protegerlo al mismo precio", "ningún fijo queda prohibido", "El aviso es el mismo para un 1, una X o un 2"):
            self.assertIn(trozo, PORTADA)
        self.assertIn("fijosDe", bloques_puros())                      # la cuenta es pura: se ejecuta en las pruebas

    def test_el_pronostico_de_sorpresas_y_la_segunda_familia_se_ven_en_la_portada(self):
        for trozo in ('id="verPronostico"', "function ventanaPronostico()", "E.pronostico = E.contexto ? (ctx.pronostico_de_sorpresas || null) : null",
                      "tipo_de_sorpresa", "Se abstienen:", "no cambia el boleto ni el motor"):
            self.assertIn(trozo, PORTADA)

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


# --------------------------------------------------------------------------------------
# Las cuentas de la portada, ejecutadas de verdad. Los bloques marcados /* PURO:inicio */
# ... /* PURO:fin */ de index.html no tocan la pagina: se sacan y se ejecutan con Node (en
# la integracion continua lo hay; sin Node estas pruebas se omiten y quedan las de texto).
# Los datos son los de la J31, los mismos de tests/test_intercambios_boleto.py.

CUOTAS_J31 = [[66, 19, 15], [43, 29, 28], [30, 26, 44], [83, 10, 7], [60, 22, 18], [26, 27, 47],
              [53, 26, 21], [9, 13, 78], [31, 30, 39], [66, 20, 14], [28, 28, 44], [49, 28, 23],
              [47, 29, 24], [41, 30, 29]]

ARNES = r"""
let E = {p: %s.map(c => ({1: c[0] / 100, X: c[1] / 100, 2: c[2] / 100})), obs: []};
const sellado = '1 1X2 12 1 1 2 1 2 1X 1 X2 1X 1 1'.split(' '), ocho = [1, 2, 3, 4, 5, 6, 7, 8];
const TABLA = {'1T+4D': {signos: sellado.join(' ')}, '0T+0D': {signos: '1 1 2 1 1 2 1 2 1 1 2 1 1 1'},
               '3T+1D': {signos: '1 1X2 12 1 1 2 1 2 1X2 1 2 1 1 1X2'}, 'rota': {}};
const m = medidas(sellado, ocho), t = intercambios(sellado, ocho);
const actual = {bet: sellado, e8: ocho, pleno: ['1', '1']};
const TXT_EV = 'Everton sin Garner (sancionado; titular en 15 de 16) y con seis jornadas de liga sin ganar. El Sunderland llega con dos victorias seguidas fuera y sin bajas nuevas en la convocatoria.';
const TXT_MU = 'Manchester United es ultimo (20.o, 11 puntos) y no gana en casa desde octubre. El Bournemouth ha puntuado en sus cuatro ultimas salidas y recupera a su delantero titular.';
const TXT_SJ = 'En contra de quitar el 2 (2): St. Johnstone, 6.o, solo ha ganado dos de sus ocho partidos en casa. El Aberdeen ha ganado tres de sus cuatro ultimas salidas y llega con una semana entera de descanso.';
const rec = estadoDeVariante({nombre: 'sin Elige 8', bet: sellado, e8: [], pleno: ['1', '1']}, actual);
const salida = {
  cols: m.cols, quiniela: m.quiniela, elige8: m.elige8, total: m.total, p14: m.p14, p13: m.p13,
  n: t.length, mejoran: t.filter(x => x.mejora).length, mueven: t.filter(x => x.cambiaE8).length,
  primero: [t[0].k, t[0].s, t[0].d, t[0].f], tercero: [t[2].k, t[2].s, t[2].d, t[2].f], tercero_p14: t[2].p14,
  recuperada_e8: rec.e8, recuperada_total: medidas(rec.bet, rec.e8).total,
  solo_signos_e8: estadoDeVariante({bet: sellado, e8: [], soloSignos: true}, actual).e8,
  pleno_recuperado: estadoDeVariante({bet: sellado, e8: [], pleno: ['0', 'M']}, actual).pleno,
  no_comparte_memoria: rec.bet !== sellado && rec.e8 !== actual.e8,
  dif_iguales: diferenciasDe(actual, {bet: sellado, e8: ocho, pleno: ['1', '1']}).total,
  dif: diferenciasDe(actual, {bet: sellado, e8: [1, 2, 3, 4, 5, 6, 7, 9], pleno: ['0', 'M']}),
  dif_sin_e8: diferenciasDe(actual, {bet: sellado, e8: [], pleno: ['1', '1']}),
  dif_solo: diferenciasDe(actual, {bet: mover(sellado, 14, 'X', 12, 'X'), soloSignos: true}),
  dif_e8_precio: (d => ({signos: d.signos, costes: d.costes, costeActual: d.costeActual, costeOtra: d.costeOtra, p14: [d.p14Actual > 0, d.p14Otra > 0]}))(
    diferenciasDe(actual, {bet: mover(sellado, 14, 'X', 3, '2'), soloSignos: true})),
  exceso: [excesoDe(108.5, 20), excesoDe(19.5, 20), excesoDe(20, 20), excesoDe(30, null), excesoDe(30, NaN)],
  resumen: [resumenDe(TXT_EV, 110), resumenDe(TXT_MU, 110), resumenDe(TXT_SJ, 110), resumenDe('Texto corto.', 110), resumenDe(TXT_SJ, 40), resumenDe(null), resumenDe(TXT_EV)],
  balance: [cifrasDeBalance(null), cifrasDeBalance({medible: {jornadas: 0}}),
            cifrasDeBalance({medible: {jornadas: 2, invertido_eur: 40, recuperado_eur: 10, neto_eur: -30, recuperacion: 0.25, recuperado_por_origen: {confirmado: 10}}}),
            cifrasDeBalance({medible: {jornadas: 3, invertido_eur: 100, recuperado_eur: 40, neto_eur: -60, recuperacion: 0.4, confirmado_eur: 25, calculado_sin_confirmar_eur: 15,
                                       jornadas_con_premio_sin_confirmar: [5], estimado: true}})],
  presupuestos: ['0', '', '   ', '-5', 'abc', '0.5', '0,74', '0.75', '18', '18,5', 'Infinity', 'NaN', null]
    .map(x => { const r = leerPresupuesto(x); return r.ok ? r.valor : false; }),
  caben_0: estructurasQueCaben(TABLA, 0, null, ocho).length,
  caben_nan: estructurasQueCaben(TABLA, NaN, null, ocho).length,
  caben_negativo: estructurasQueCaben(TABLA, -5, null, ocho).length,
  caben_36: estructurasQueCaben(TABLA, 36, null, ocho).map(x => [x.k, x.coste, x.total]),
  caben_36_max_38: estructurasQueCaben(TABLA, 36, 38, ocho).map(x => x.k),
  caben_48: estructurasQueCaben(TABLA, 48, null, ocho).map(x => x.k),
  fijos: fijosDe(sellado, t).map(f => ({num: f.num, fijo: f.fijo, p: f.p, descartados: f.descartados, segundo: f.segundo, diferencia: f.diferencia,
    empate: f.empate, contrario: f.contrario, riesgos: f.riesgos, expuesto: f.expuesto,
    proteccion: f.proteccion.map(x => [x.s, x.d, x.f, x.p14, x.mejora])})),
  fijo_x: fijosDe('1 1 1 1 1 1 1 1 1 1 1 1 1 X'.split(' '), []).filter(f => f.fijo === 'X').map(f => [f.empate, f.contrario, f.riesgos, f.fuera.map(x => x.s)]),
};
const TIT = {titulares: [
  {titulo: 'Chelsea - Aston Villa, en directo', url: 'https://ejemplo.test/a', temas: [], ambito: 'otro_equipo', otros: ['Chelsea']},
  {titulo: 'El Aston Villa renueva a su capitan', url: 'https://ejemplo.test/c', temas: [], ambito: 'equipo', otros: []},
  {titulo: 'Sin enlace valido', url: 'javascript:alert(1)', temas: ['bajas'], ambito: 'partido'},
  {titulo: 'Emery pierde a su central para recibir al Leeds', url: 'https://ejemplo.test/b', temas: ['bajas', 'otra'], ambito: 'partido', otros: []},
  {titulo: 'Fichero antiguo, sin ambito', url: 'https://ejemplo.test/d'}]};
const FICHA = {estado: 'ok', nombre_fuente: 'Aston Villa', liga: 'Premier League', pos: 7, de: 20, pts: 25, pj: 16,
  ultimos: [{fecha: '2026-12-21', casa: false, rival: 'Chelsea', gf: 2, gc: 0, r: 'V'}, {fecha: '2026-12-05', casa: true, rival: 'Crystal Palace', gf: 3, gc: 3, r: 'E'}],
  en_su_campo: {donde: 'casa', balance: {pj: 8, g: 2, e: 4, p: 2, gf: 11, gc: 11}, ultimos: [{fecha: '2026-12-05', casa: true, rival: 'Crystal Palace', gf: 3, gc: 3, r: 'E'}]},
  balance: {pj: 16, g: 6, e: 7, p: 3, gf: 29, gc: 23}, descanso_dias: 5,
  ultimo_partido: {fecha: '2026-12-21', casa: false, rival: 'Chelsea', gf: 2, gc: 0, r: 'V', competicion: 'Premier League'},
  otros_recientes: [{fecha: '2026-12-17', casa: false, rival: 'Cádiz', gf: 1, gc: 1, r: 'E', competicion: 'Copa', prorroga: true, penaltis: true, pasa: true},
                    {fecha: '2026-12-10', casa: true, rival: 'Lille', gf: 2, gc: 1, r: 'V', competicion: 'Europa League', prorroga: true}]};
const ROT = {estado: 'ok', habituales: 12, habituales_nombres: ['Uno', 'Dos'], descanso_habituales_dias: 8.2,
  entre_semana: [{fecha: '2026-12-16', competicion: 'Carabao Cup', estado: 'ok', habituales_de_inicio: 5, cambios: 7},
                 {fecha: '2026-12-09', competicion: 'Champions', estado: 'ok', habituales_de_inicio: 11, cambios: 1},
                 {fecha: '2026-12-02', competicion: 'Copa', estado: 'sin_alineacion'}],
  minutos: {7: {partidos: 1, sin_alineacion: 0, media_por_habitual: 74}, 14: {partidos: 3, sin_alineacion: 1, media_por_habitual: 175}}};
const eq = (g, e, p, extra) => Object.assign({estado: 'ok', pos: 9, de: 20, balance: {pj: 16, g: 6, e: 6, p: 4},
  en_su_campo: {balance: {pj: g + e + p, g, e, p}}, ultimos: []}, extra || {});
const cinco = r => [1, 2, 3, 4, 5].map(() => ({r}));
const REAL = {porc_15L_0: 42, porc_15L_1: 36, porc_15L_2: 16, porc_15L_M: 6, porc_15V_0: 13, porc_15V_1: 26, porc_15V_2: 27, porc_15V_M: 34};
Object.assign(salida, {
  tit_orden: titularesDe(TIT, 9).map(x => x.url.slice(-1)),
  tit_tres: titularesDe(TIT).length,
  tit_vacio: titularesDe(undefined, 3).length,
  tit_etiquetas: titularesDe(TIT, 9).map(x => etiquetasDeTitular(x).map(e => e.texto + (e.fuera ? ' (fuera)' : ''))),
  forma: formaDe(FICHA),
  forma_nula: [formaDe(null), formaDe({estado: 'sin_fuente'}), formaDe({estado: 'ok'})],
  forma_vieja: formaDe({estado: 'ok', nombre_fuente: 'A', pos: 1, de: 2, pts: 3, pj: 1, g: 1, e: 0, p: 0, gf: 2, gc: 0}),
  sen_hull: senalesDe(eq(3, 5, 0), 'local', {1: 0.15, X: 0.22, 2: 0.63}),
  sen_colista_favorito: senalesDe(eq(2, 2, 3, {pos: 20}), 'local', {1: 0.45, X: 0.26, 2: 0.29}),
  sen_colista_no_favorito: senalesDe(eq(2, 2, 3, {pos: 20}), 'visitante', {1: 0.45, X: 0.26, 2: 0.29}),
  sen_decimoseptimo: senalesDe(eq(2, 2, 3, {pos: 17}), 'local', {1: 0.45, X: 0.26, 2: 0.29}),
  sen_pocos_partidos: senalesDe(eq(1, 3, 0), 'local', null),
  sen_mitad_justa: senalesDe(eq(2, 4, 2), 'visitante', null),
  sen_sin_ganar_fuera: senalesDe(eq(0, 2, 4), 'visitante', null),
  sen_rachas: [senalesDe(eq(2, 1, 2, {ultimos: cinco('V')}), 'local', null), senalesDe(eq(2, 1, 2, {ultimos: cinco('E')}), 'local', null),
               senalesDe(eq(2, 1, 2, {ultimos: cinco('V').slice(1)}), 'local', null)],
  sen_descanso: senalesDe(eq(2, 1, 2, {descanso_dias: 3, ultimo_partido: {prorroga: true}}), 'local', null),
  sen_descansado: senalesDe(eq(2, 1, 2, {descanso_dias: 7, ultimo_partido: {prorroga: true}}), 'local', null),
  sen_liga: [senalesDe(eq(2, 1, 2, {balance: {pj: 16, g: 4, e: 8, p: 4}}), 'local', null), senalesDe(eq(2, 1, 2, {balance: {pj: 16, g: 5, e: 7, p: 4}}), 'local', null)],
  sen_nada: [senalesDe(null, 'local', null), senalesDe({estado: 'sin_fuente'}, 'local', null)],
  pleno: (p => ({mejor: p.mejor, pMejor: p.pMejor, pTuyo: p.pTuyo, suma: Object.values(p.local).reduce((a, x) => a + x, 0)}))(plenoDe(REAL, ['1', 'M'])),
  pleno_sin_marcador: plenoDe(REAL, null).pTuyo,
  pleno_roto: [plenoDe(null, ['1', '1']), plenoDe({porc_15L_0: 1}, ['1', '1'])],
  rot: rotacionDe(ROT),
  rot_insuficiente: rotacionDe({estado: 'datos_insuficientes', motivo: 'hay alineacion de 1'}),
  rot_minima: rotacionDe({estado: 'ok', habituales: 10}),
  rot_nada: [rotacionDe(null), rotacionDe(undefined)],
  rot_en_ficha: [formaDe(Object.assign({}, FICHA, {rotacion: ROT})).rotacion.frases[0], formaDe(FICHA).rotacion, formaDe(FICHA).contraste],
  rot_base: rotacionDe(Object.assign({}, ROT, {partidos_de_liga: 5, entre_semana: [], descanso_habituales_dias: null,
    minutos: {7: {media_por_habitual: 60}, 14: {media_por_habitual: 150, sin_alineacion: 0, apariciones_sin_minuto: 2}}})).frases,
  rot_ausencias: rotacionDe(Object.assign({}, ROT, {ausencias: {partido: {fecha: '2026-12-20'}, acumulacion: ['defensa'], expulsados: ['Rojo'],
    habituales: [{n: 'Van Dijk', linea: 'defensa', titular: 4, de: 5, goles: 1, asistencias: 0, partidos_seguidos_sin_jugar: 3},
                 {n: 'Gomez', linea: 'defensa', titular: 3, de: 5, goles: 2, asistencias: 0, partidos_seguidos_sin_jugar: 1}]}})).ausencias,
  rot_sin_ausencias: [rotacionDe(Object.assign({}, ROT, {ausencias: {partido: {fecha: '2026-12-20'}, habituales: [], acumulacion: [], expulsados: []}})).ausencias, rotacionDe(ROT).ausencias],
  sen_contexto: [senalesDeContexto({senales: [{lado: 'local', equipo: 'Hull', texto: 'Invicto en casa (3-5-0)', a_favor_de: ['1', 'X'], en_contra_de: ['2']},
                                              {lado: 'partido', equipo: null, texto: 'El motor y las cuotas no dan el mismo favorito', a_favor_de: [], en_contra_de: []}]}),
                 senalesDeContexto(null), senalesDeContexto({})],
  con: [contrasteDe({estado: 'coincide', coinciden: 16, comparados: 16}),
        contrasteDe({estado: 'fecha_distinta', coinciden: 15, comparados: 16, diferencias: ['contra Rayo (5-0): 2026-12-09 aqui, 2026-10-10 en la segunda fuente']}),
        contrasteDe({estado: 'difiere', coinciden: 15, comparados: 16, diferencias: ['2026-08-22 contra X: 1-2 aqui, 1-1 en la segunda fuente']}),
        contrasteDe({estado: 'sin_datos'}), contrasteDe(null)],
});
// ---- Generador integrado (25/12/2026): elige entre boletos ya publicados, no calcula nada nuevo.
const MOTOR = '1 1X 1X2 1 1 2 1X 2 1X2 1 X2 1 1X 1'.split(' ');
const DAT = {porEstructura: TABLA, motor: MOTOR};
const gd = (cfg, datos) => { const r = generarDe(Object.assign({por: 'presupuesto', metodo: 'optimizador', presupuesto: '', maxTotal: '', ocho: []}, cfg), datos || DAT);
  return r.ok ? [r.clave, r.signos.join(' '), r.cols, r.coste, r.elige8, r.total, r.exceso, r.otras] : r.causa; };
// ---- Motor a medida (1/01/2027): con la tabla del motor, las mismas opciones que el optimizador.
const TM = {'2T+4D': {signos: MOTOR.join(' '), P14_motor: 0.0097}, '0T+6D': {signos: '1 1X 1X 1 1 2 1X 2 1X 1 X2 1 1X 1', P14_motor: 0.0031},
            '3T+1D': {signos: '1 1 1X2 1 1 2 1 2 1X2 1 1X2 1 1X 1', P14_motor: 0.0056}, '1T+4D': {signos: '1 1X 1X2 1 1 2 1X 2 1X 1 X2 1 1 1', P14_motor: 0.0033},
            '0T+0D': {signos: '1 1 1 1 1 2 1 2 1 1 2 1 1 1', P14_motor: 0.0001}, 'rota': {}};
const DM = {porEstructura: TABLA, motor: MOTOR, motorEstructura: TM};
const gm = cfg => { const r = generarDe(Object.assign({por: 'presupuesto', metodo: 'motor', presupuesto: '', maxTotal: '', ocho: []}, cfg), DM);
  return r.ok ? [r.clave, r.signos.join(' '), r.cols, r.coste, r.total, r.pm, r.original, r.otras] : r.causa; };
const colsDe = c => c.columnas.map(x => x.signos ? [x.id, x.signos.join(' '), x.estructura, x.cols, x.coste, x.empates, x.fijos, x.expuestos, x.dif, x.igual] : [x.id, null, x.falta]);
const igualQueAntes = (pres, max, o8) => { const antes = estructurasQueCaben(TABLA, leerPresupuesto(pres).valor, max === '' ? null : leerPresupuesto(max).valor, o8)[0];
  const r = generarDe({por: 'presupuesto', metodo: 'optimizador', presupuesto: pres, maxTotal: max, ocho: o8}, DAT);
  return antes ? r.ok && r.signos.join(' ') === antes.signos.join(' ') && r.coste === antes.coste && r.total === antes.total && r.p14 === antes.p14 : !r.ok; };
Object.assign(salida, {
  precios: [[0, 0], [1, 0], [2, 0], [3, 0], [4, 0], [3, 1], [5, 0], [2, 2], [4, 1], [1, 3], [6, 0], [3, 2], [4, 3]]
    .map(([d, t]) => { const p = precioDe(d, t); return [d, t, p.fijos, p.cols, p.coste]; }),
  precios_imposibles: [precioDe(15, 0), precioDe(8, 7), precioDe(-1, 0), precioDe(1.5, 0), precioDe('3', 1)],
  pasos: [pasoDe(3, 1, 'd', 1), pasoDe(0, 0, 'd', -1), pasoDe(13, 1, 'd', 1), pasoDe(13, 1, 't', 1), pasoDe(14, 0, 't', 1), pasoDe(2, 3, 't', -1)],
  cuentas: [cuentasDe(sellado, ocho, 50), cuentasDe(sellado, ocho, 20), cuentasDe(sellado, [], null), cuentasDe(sellado, [1, 2, 3], null)]
    .map(c => [c.cols, c.fijos, c.dobles, c.triples, c.empates, c.apuestas8, c.quiniela, c.elige8, c.total, c.exceso, c.disponible]),
  cuentas_iguales_a_medidas: (c => c.p14 === m.p14 && c.p13 === m.p13 && c.total === m.total)(cuentasDe(sellado, ocho, null)),
  gen_presupuesto: [gd({presupuesto: '36'}), gd({presupuesto: '36', ocho}), gd({presupuesto: '36', ocho, maxTotal: '38'}), gd({presupuesto: '48'}),
                    gd({presupuesto: '0,5'}), gd({presupuesto: ''}), gd({presupuesto: 'abc'}), gd({presupuesto: '-5'}),
                    gd({presupuesto: '36', maxTotal: 'xx'}), gd({presupuesto: '36', ocho, maxTotal: '1'}), gd({presupuesto: '36'}, {porEstructura: {}, motor: MOTOR})],
  gen_igual_que_antes: ['0.75', '6', '18', '36', '48', '1000'].every(p => ['', '20', '38'].every(mx => [[], ocho].every(o => igualQueAntes(p, mx, o)))),
  gen_estructura: [gd({por: 'estructura', d: 4, t: 1}), gd({por: 'estructura', d: 1, t: 3, ocho}), gd({por: 'estructura', d: 0, t: 0}),
                   gd({por: 'estructura', d: 3, t: 1}), gd({por: 'estructura', d: 15, t: 0}), gd({por: 'estructura', d: 1.5, t: 0}),
                   gd({por: 'estructura', d: 4, t: 1, maxTotal: '20'})],
  gen_motor: [gd({metodo: 'motor', presupuesto: '18'}), gd({metodo: 'motor', presupuesto: '108'}), gd({metodo: 'motor', presupuesto: '108', ocho, maxTotal: '108'}),
              gd({metodo: 'motor', por: 'estructura', d: 3, t: 1}), gd({metodo: 'motor', por: 'estructura', d: 4, t: 2}),
              gd({metodo: 'motor', presupuesto: '108'}, {porEstructura: TABLA, motor: null})],
  gen_motor_medida: [gm({presupuesto: '48'}), gm({presupuesto: '36'}), gm({presupuesto: '108'}), gm({presupuesto: '0,75'}), gm({presupuesto: '0,5'}),
                     gm({presupuesto: '48', ocho, maxTotal: '41'}), gm({presupuesto: '48', ocho, maxTotal: '1'}),
                     gm({por: 'estructura', d: 6, t: 0}), gm({por: 'estructura', d: 4, t: 2}), gm({por: 'estructura', d: 3, t: 2}), gm({por: 'estructura', d: 15, t: 0})],
  gen_optimizador_con_tabla_del_motor: [JSON.stringify(gd({presupuesto: '48'}, DM)) === JSON.stringify(gd({presupuesto: '48'})),
                                        JSON.stringify(gd({por: 'estructura', d: 4, t: 1}, DM)) === JSON.stringify(gd({por: 'estructura', d: 4, t: 1})),
                                        (() => { const antes = JSON.stringify(TM); gm({presupuesto: '48', ocho}); gm({por: 'estructura', d: 6, t: 0}); return JSON.stringify(TM) === antes; })()],
  orden_motor: [estructurasQueCaben(TM, 48, null, [], 'motor').map(x => x.k), estructurasQueCaben(TM, 48, null, []).map(x => x.k)],
  cmp_metodos: (() => { const c = compararMetodos(sellado, {porEstructura: TABLA, motorEstructura: TM, motor: MOTOR, pMotor: E.p}, [{nombre: 'mio', bet: TABLA['0T+0D'].signos.split(' ')}, {nombre: 'roto', bet: ['1']}]);
    const sin = compararMetodos(sellado, {porEstructura: TABLA, motor: MOTOR});
    return {clave: c.clave, cols: colsDe(c), misma_referencia: c.columnas[0].p14 === m.p14 && c.columnas[0].p13 === m.p13, motor_aparte: c.columnas[0].pm === c.columnas[0].p14,
            sin_tabla: colsDe(sin), sin_pm: sin.columnas[0].pm}; })(),
  gen_no_toca_la_tabla: (() => { const antes = JSON.stringify(TABLA); gd({presupuesto: '48', ocho}); gd({por: 'estructura', d: 4, t: 1}); return JSON.stringify(TABLA) === antes; })(),
  mixta: [mezclaMixta(sellado, TABLA['3T+1D'].signos.split(' '), [9]), mezclaMixta(sellado, TABLA['3T+1D'].signos.split(' '), [3]),
          mezclaMixta(sellado, sellado, [1, 2]), mezclaMixta(sellado, TABLA['0T+0D'].signos.split(' '), []), mezclaMixta(sellado, TABLA['0T+0D'].signos.split(' '), [0, 15, 2])]
    .map(x => [x.signos.join(' '), x.conservados, x.clave, x.pedida, x.igual]),
});
"""


def bloques_puros():
    trozos = re.findall(r"/\* PURO:inicio \*/(.*?)/\* PURO:fin \*/", PORTADA, flags=re.S)
    return "\n".join(trozos)


def guion_node():
    return bloques_puros() + (ARNES % json.dumps(CUOTAS_J31)) + "\nconsole.log(JSON.stringify(salida));\n"


class PortadaCuentasTextoTest(unittest.TestCase):
    """Lo que se puede vigilar sin ejecutar JavaScript."""

    def test_hay_bloques_puros_y_no_tocan_la_pagina(self):
        puro = bloques_puros()
        for funcion in ("function medidas(", "function intercambios(", "function mover(",
                        "function estadoDeVariante(", "function diferenciasDe(",
                        "function leerPresupuesto(", "function estructurasQueCaben(",
                        "function excesoDe(", "function resumenDe(", "function cifrasDeBalance(",
                        "function precioDe(", "function pasoDe(", "function cuentasDe(", "function generarDe(",
                        "function mezclaMixta(", "function compararMetodos("):
            self.assertIn(funcion, puro)
        for prohibido in ("document.", "localStorage", "$(", "fetch(", "window."):
            self.assertNotIn(prohibido, puro)

    def test_fallo_1_la_variante_se_recupera_con_la_funcion_exacta(self):
        # Auditoria de Codex 22/12: al recuperar una variante sin Elige 8 se quedaba el anterior.
        self.assertNotIn("length === 8 ? v.e8 : e8", PORTADA)
        self.assertIn("cargarBoleto(estadoDeVariante(v, copia())", PORTADA)   # desde el 23/12 pasa por el aviso del maximo

    def test_fallo_2_la_comparacion_usa_todas_las_diferencias(self):
        self.assertIn("diferenciasDe(copia(), comparar)", PORTADA)
        self.assertNotIn("comparar.bet.filter((x, n) => x !== bet[n]).length} diferencias", PORTADA)

    def test_fallo_3_el_presupuesto_no_tiene_valor_por_defecto_escondido(self):
        self.assertNotIn("|| 36", PORTADA)
        self.assertNotIn("parseFloat(", PORTADA)
        self.assertIn("const pr = leerPresupuesto(presTxt)", PORTADA)

    def test_pendiente_no_es_error(self):
        self.assertIn("if (r.status === 404) return {estado: 'ausente', datos: null};", PORTADA)
        self.assertIn("Pendiente en la J", PORTADA)
        self.assertIn("Error de carga o de actualización", PORTADA)

    def test_la_forma_y_los_titulares_salen_de_funciones_puras(self):
        puros = bloques_puros()
        for funcion in ("function titularesDe(", "function etiquetasDeTitular(", "function formaDe(", "function senalesDe(", "function plenoDe(",
                        "function rotacionDe(", "function contrasteDe(", "function senalesDeContexto("):
            self.assertIn(funcion, puros)
        self.assertIn("leer('data/memoria_ia/forma_equipos.json')", PORTADA)
        self.assertIn("forma.jornada === E.jornada && !E.historica", PORTADA)   # nunca la forma de otra jornada
        self.assertNotIn("(d.titulares || []).filter", PORTADA)                 # los dos sitios pasan por titularesDe
        self.assertEqual(PORTADA.count("titularesHtml(d)"), 4)                  # la definicion y sus tres usos

    def test_el_pleno_al_15_se_puede_elegir(self):
        """Auditoria de Codex (22/12/2026): al pulsar el pleno la columna derecha seguia en el partido 14."""
        self.assertIn("function enfocarPleno()", PORTADA)
        self.assertIn("if (n > 13) return enfocarPleno();", PORTADA)
        self.assertIn("if (t.closest('#pleno'))", PORTADA)
        self.assertIn("if (enPleno) { E._cambio = null; $('detalle').innerHTML = conmutador('Ficha del pleno', 'Pleno al 15') + plenoHtml(); return; }", PORTADA)
        self.assertNotIn("foco = Math.max(0, Math.min(13, n))", PORTADA)       # el tope que lo impedia
        self.assertIn("pr.jornada === E.jornada", PORTADA)                      # la tabla de goles, solo la de esta jornada
        self.assertIn("no está medido que mejoren a las cuotas", PORTADA)       # las senales solo informan

    def test_maximo_total_con_elige_8(self):
        self.assertIn('id="maxTotal"', PORTADA)
        self.assertIn("Supera tu máximo de", PORTADA)

    def test_simular_un_intercambio_no_toca_el_boleto(self):
        """Auditoria funcional de Codex (23/12/2026): «Simular» en la lista de intercambios aplicaba el cambio
        (el boleto de 19,50 EUR pasaba a 19 EUR). Solo «Aplicar cambio» puede modificarlo."""
        ini = PORTADA.index("function ventanaIntercambios()")
        cuerpo = PORTADA[ini:PORTADA.index("\nfunction ", ini + 10)]
        self.assertNotIn("poner(", cuerpo)
        self.assertNotIn("alternar(", cuerpo)
        self.assertNotIn("data-aplicar", PORTADA)                               # el boton que aplicaba desde la lista
        self.assertIn('data-llevar="', cuerpo)
        self.assertIn("Esta ventana no cambia el boleto", cuerpo)
        # el manejador de «Simular» prepara y enfoca; no aplica
        ini = PORTADA.index("if (t.dataset.llevar)")
        manejador = PORTADA[ini:PORTADA.index("\n", PORTADA.index("enfocar(", ini))]
        self.assertNotIn("poner(", manejador)
        self.assertIn("preparado = ", manejador)
        self.assertIn("El boleto no ha cambiado", PORTADA)
        # un solo nombre para la accion: ni «Preparar» ni «Probar» como botones
        self.assertNotRegex(PORTADA, r">\s*(Preparar|Probar)\s*</button>")
        self.assertIn("Simular un intercambio", PORTADA)

    def test_solo_aplicar_cambia_el_boleto_y_se_puede_deshacer(self):
        for trozo in ('id="aplicar"', "Aplicar cambio", 'id="btnCancelar"', 'id="btnDeshacer2"', 'id="btnDeshacer3"',
                      "PARTIDO QUE RECIBE COBERTURA", "PARTIDO QUE CEDE COBERTURA", "Ver argumentos de fútbol",
                      'class="pie-sim"', 'class="cuerpo-sim"'):
            self.assertIn(trozo, PORTADA)
        self.assertRegex(PORTADA, r"\.pie-sim\{flex:none")            # Aplicar y Cancelar no se van con el desplazamiento

    def test_la_comparacion_ensena_el_coste_al_cargar(self):
        """Codex 23/12: «mismo coste» y al cargarla el total bajaba 0,50 EUR por el Elige 8."""
        self.assertIn('id="franjaComparar"', PORTADA)
        self.assertNotIn("mismo coste", PORTADA)
        ini = PORTADA.index("function diferenciasDe(")
        cuerpo = PORTADA[ini:PORTADA.index("\nfunction ", ini + 10)]
        self.assertIn("estadoDeVariante(otra, actual)", cuerpo)                 # el coste es el de la propuesta YA cargada
        for trozo in ("al cargarla", "Total a pagar", "Al cargarla pagarías"):
            self.assertIn(trozo, PORTADA)

    def test_todas_las_cargas_de_un_boleto_entero_respetan_el_maximo(self):
        """Codex 23/12: con maximo de 20 EUR se cargaba el boleto del motor de 108,50 EUR sin avisar."""
        self.assertIn("function cargarBoleto(est, que)", PORTADA)
        ini = PORTADA.index("function cargarBoleto(est, que)")
        cuerpo = PORTADA[ini:PORTADA.index("\nfunction ", ini + 10)]
        self.assertIn("excesoDe(", cuerpo)
        self.assertIn("Ese boleto supera tu máximo", cuerpo)
        for boton in ('id="noCargar"', 'id="cargarIgual"'):
            self.assertIn(boton, PORTADA)
        self.assertGreaterEqual(PORTADA.count("cargarBoleto("), 6)              # definicion, estructura, referencia, motor, variante, restaurar
        self.assertIn("cargarBoleto(estadoDeVariante(v, copia())", PORTADA)
        # fuera de cargarBoleto, nadie carga un boleto entero saltandose el aviso
        self.assertNotIn("poner(estadoDeVariante(", PORTADA)
        self.assertNotIn("poner(E.ref", PORTADA)
        self.assertNotIn("poner(E.motor", PORTADA)

    def test_las_observaciones_no_se_cortan_en_el_primer_punto(self):
        """Codex 23/12: «Everton sin Garner (sancionado», «Manchester United es ultimo (20.», «…(2): St.»."""
        self.assertNotIn("split(/[.;]/)[0]", PORTADA)
        self.assertIn("function resumenDe(texto, max)", PORTADA)
        self.assertIn("function textoObs(", PORTADA)
        self.assertIn("data-vermas", PORTADA)
        self.assertIn("ver entera", PORTADA)

    def test_balance_y_resumen_son_pestanas_propias(self):
        bloque = PORTADA[PORTADA.index("const SECCIONES = {"):PORTADA.index("const vistaDe")]
        self.assertIn("['balance', 'Balance', null]", bloque)
        self.assertIn("['resumen', 'Resumen', null]", bloque)
        self.assertIn("leer('data/memoria_ia/resumen_web.json')", PORTADA)
        for et in ("INVERTIDO", "RECUPERADO", "BALANCE NETO", "RECUPERACIÓN", "sin anotar", "No se cuenta como cero ni como cobrado",
                   "¿Estamos mejorando frente al mercado?", "¿Acertamos los empates?", "¿Detectamos las sorpresas?",
                   "¿Colocamos bien los dobles?", "¿Quién predice mejor?", "¿Qué hemos aprendido?", "¿Hemos ganado dinero?"):
            self.assertIn(et, PORTADA)

    def test_la_clasica_no_compara_el_motor_con_una_referencia_generica(self):
        """Codex 23/12: «Mercado (referencia) ≈0.207» junto al RPS del motor parecia una comparacion directa."""
        self.assertNotIn("0.207", CLASICA)
        self.assertNotIn("Mercado (referencia)", CLASICA)
        self.assertNotIn("referencia mundial", CLASICA)
        self.assertIn('id="rpsMismosPartidos"', CLASICA)
        self.assertIn("getJson('data/memoria_ia/resumen_web.json'", CLASICA)
        self.assertIn("En los mismos ${m.partidos} partidos", CLASICA)

    def test_el_consenso_no_se_llama_cuotas_reales(self):
        """Revision de Codex del commit 9481daaf4a: 'mercado_losilla' es el consenso (media de las cuatro columnas
        de Losilla), no la columna de cuotas reales. Las tres referencias se ensenan por separado y con su muestra."""
        for pagina in (PORTADA, CLASICA):
            self.assertNotIn("motor_frente_a_cuotas", pagina)
            self.assertIn("motor_frente_al_mercado", pagina)
            self.assertIn("con_cuotas_reales", pagina)
        for trozo in ("Consenso de Losilla", "Serie mixta", "Cuotas reales", "no son las cuotas reales",
                      "Muestra pequeña: con ${mr.partidos} partidos no se puede decir quién es mejor",
                      "captura_posterior_a_la_prediccion", "¿Estamos mejorando frente al mercado?"):
            self.assertIn(trozo, PORTADA)
        self.assertNotIn("Las cuotas van por delante", PORTADA)
        self.assertNotIn("Las cuotas van por delante", CLASICA)
        self.assertIn("Muestra pequeña: no permite decir quién es mejor", CLASICA)

    def test_el_balance_distingue_lo_confirmado_de_lo_calculado(self):
        """Revision de Codex del commit 9481daaf4a: la perdida es ESTIMADA mientras haya dinero sin verificar."""
        for trozo in ("PÉRDIDA ESTIMADA", "GANANCIA ESTIMADA", "Solo con lo confirmado", "calculado · sin confirmar",
                      "pendiente de confirmar", 'class="reparto"', "La cifra es una estimación"):
            self.assertIn(trozo, PORTADA)
        # la clasica usa el mismo criterio que el balance nuevo: aciertos y premio del boleto jugado
        for trozo in ("function filaDelBalance(row)", "calculado, sin confirmar", "pendiente de confirmar",
                      "Pendientes de confirmar (no suman)"):
            self.assertIn(trozo, CLASICA)
        ini = CLASICA.index("function rowPrize(row)")
        self.assertIn("filaDelBalance(row)", CLASICA[ini:ini + 200])
        self.assertIn("Temporada ${escapeHtml(temp(fila)", CLASICA)             # el historial separa temporadas

    def test_los_paneles_no_desbordan_en_escritorio(self):
        """Codex 23/12: 1920x1080, 1536x864, 1366x768 y 1180x757 sin textos cortados ni desplazamiento horizontal."""
        self.assertIn("@media (max-width:1600px),(max-height:900px)", PORTADA)  # columna izquierda como franja
        self.assertIn("@container (max-width:470px)", PORTADA)                  # la forma se pliega en fichas estrechas
        self.assertRegex(PORTADA, r"--fila:clamp\(26px")                        # 25/12: el generador ocupa una banda encima
        self.assertIn("var(--gen)", PORTADA)                                    # y su altura se descuenta de las 14 filas

    def test_el_generador_esta_en_mi_boleto_con_sus_controles(self):
        """25/12/2026, excepcion de interfaz a la congelacion: el generador integrado en la portada."""
        ini = PORTADA.index('id="pest-boleto"')
        boleto = PORTADA[ini:PORTADA.index('id="pest-analisis"')]
        for trozo in ('id="generador"', 'data-gen-por="presupuesto"', 'data-gen-por="estructura"', 'id="presupuesto"',
                      'data-paso="d:-1"', 'data-paso="d:1"', 'data-paso="t:-1"', 'data-paso="t:1"', 'id="gD"', 'id="gT"',
                      'role="switch" class="sw" id="e8Sw"', 'id="maxTotal"', 'id="genMetodo"', 'data-gen-modalidad="auto"',
                      'data-gen-modalidad="mixta"', 'data-gen-modalidad="manual"', 'id="genResumen"', 'id="genOtras"',
                      'id="btnGenerar"', 'id="menuGenerar"', 'id="resumen"', 'id="origen"'):
            self.assertIn(trozo, boleto)
        self.assertRegex(boleto, r'<button class="verde" id="btnGenerar"[^>]*>Generar quiniela</button>')
        for metodo in ('<option value="optimizador">', '<option value="motor">'):
            self.assertIn(metodo, boleto)

    def test_generar_pasa_por_el_aviso_y_no_calcula_nada_nuevo(self):
        ini = PORTADA.index("function generar()")
        cuerpo = PORTADA[ini:PORTADA.index("\nfunction ", ini + 10)]
        self.assertIn("cargarBoleto(", cuerpo)                                  # maximo total y consentimiento
        self.assertNotIn("poner(", cuerpo)
        self.assertIn("El boleto mixto no es el que pediste", cuerpo)
        self.assertIn("La web no recoloca el resto", cuerpo)
        # las funciones del generador solo eligen entre boletos publicados: ni azar ni probabilidades propias
        ini = PORTADA.index("function precioDe(")
        puras = PORTADA[ini:PORTADA.index("function titularesDe(")]
        for prohibido in ("Math.random", "E.p", "probabilidad", ".sort("):
            self.assertNotIn(prohibido, puras)
        self.assertIn("estructurasQueCaben(tabla, pr.valor, tope, ocho)", puras)
        self.assertIn("No se sustituye por otra", PORTADA)
        # 1/01/2027: el motor ya publica su boleto por estructura; una prediccion anterior solo trae el original, y se dice
        self.assertIn("y del motor solo trae su boleto original", PORTADA)

    def test_el_elige_8_es_independiente_y_se_recuerda(self):
        for trozo in ("function conmutarE8()", "'quinihub:generador'", "function guardarGen()", "if (!e8On) return",
                      "gen.e8 === false ? [] : E.ocho.slice()", "desactivado"):
            self.assertIn(trozo, PORTADA)
        # una variante guardada se recupera con SU Elige 8, este como este el interruptor
        ini = PORTADA.index("function poner(")
        cuerpo = PORTADA[ini:PORTADA.index("\nfunction ", ini + 10)]
        self.assertIn("e8On", cuerpo)
        self.assertNotIn("gen.e8", cuerpo)
        ini = PORTADA.index("function conmutarE8()")
        cuerpo = PORTADA[ini:PORTADA.index("\nfunction ", ini + 10)]
        self.assertIn("E.ocho", cuerpo)                                         # al encender: los ocho que publica la web

    def test_el_resumen_tu_quiniela_esta_completo(self):
        ini = PORTADA.index("function pintar()")
        cuerpo = PORTADA[ini:PORTADA.index("\nfunction ", ini + 10)]
        for etiqueta in ("TU QUINIELA", "Quiniela directa", "Elige 8", "Columnas", "Fijos", "Dobles", "Triples",
                         "Empates cubiertos", "Probabilidad de 14", "Probabilidad de 13 o más", "Presupuesto máximo",
                         "Disponible", "Supera tu máximo de"):
            self.assertIn(etiqueta, cuerpo)
        self.assertIn("cuentasDe(bet, e8, max)", cuerpo)


class PortadaMotorAMedidaTextoTest(unittest.TestCase):
    """Excepcion funcional del 1/01/2027: el motor predictivo con las mismas opciones que el optimizador."""

    def test_lee_la_tabla_del_motor_y_solo_si_esta_bien(self):
        self.assertIn("const bm = pred.boletos_motor_por_estructura || {};", PORTADA)
        self.assertIn("E.motorEstructura = bm.estado === 'ok' && bm.tabla ? bm.tabla : {};", PORTADA)
        self.assertIn("motorEstructura: E.motorEstructura", PORTADA)

    def test_no_se_sustituye_un_metodo_por_otro(self):
        generar = PORTADA[PORTADA.index("function generarDe("):PORTADA.index("function compararMetodos(")]
        motor = generar[generar.index("if (cfg.metodo === 'motor' && hayTablaM) {"):]
        self.assertNotIn("tabla[", motor.split("const clave = `${cfg.t}T+${cfg.d}D`, fila = tabla[clave];")[0].replace("tablaM[", ""))
        self.assertIn("causa: 'motor_no_publica'", generar)
        self.assertIn("No se sustituye por otra.", PORTADA)

    def test_la_procedencia_dice_metodo_estructura_y_si_es_el_original(self):
        self.assertIn("`Motor predictivo · ${estr(r.t, r.d)} · ${r.original ? 'original' : 'a medida'}`", PORTADA)
        self.assertIn("`Optimizador de cuotas · ${estr(r.t, r.d)}`", PORTADA)
        self.assertIn("Boleto original del motor · ${estr(mo.triples, mo.dobles)}", PORTADA)
        self.assertNotIn("'Generado por: ' + METODOS_GEN", PORTADA)

    def test_la_comparacion_usa_una_sola_referencia_y_aparta_la_del_motor(self):
        ventana = PORTADA[PORTADA.index("function ventanaMetodos()"):PORTADA.index("function ventanaMarco(")]
        for fila in ("'Columnas y coste'", "'Empates cubiertos'", "'Fijos expuestos'", "'14 aciertos'", "'13 o más'", "'14 según el propio motor'"):
            self.assertIn(fila, ventana)
        self.assertIn("usan la misma referencia para todos", ventana)
        self.assertIn("Esta ventana no cambia el boleto", ventana)
        self.assertIn("no para compararla con las filas de cuotas", ventana)

    def test_los_contadores_no_se_apagan_sin_explicacion(self):
        self.assertNotIn("b.disabled = manual || porPres ||", PORTADA)
        self.assertIn("Pulsa + o − para elegir tú los dobles y triples", PORTADA)
        self.assertIn("Modalidad manual: el boleto es el que marcas tú. Método, presupuesto y estructura no se usan.", PORTADA)
        self.assertNotIn("<button disabled>Cargar</button>", PORTADA)

    def test_el_motor_publica_la_tabla_sin_tocar_el_reparto(self):
        fuente = (ROOT / "motor_prediccion_quiniela.py").read_text(encoding="utf-8")
        self.assertIn('salida["boletos_motor_por_estructura"] = bloque_boletos_por_estructura(', fuente)
        # el reparto original sigue escrito igual
        self.assertIn('    por_triple = sorted(evaluados, key=prioridad_triple, reverse=True)\n'
                      '    triples_set = {p["num"] for p in por_triple[:triples]}\n', fuente)
        self.assertIn('    dobles_set = {p["num"] for p in por_doble[:dobles]}\n', fuente)


class PortadaCuentasNodeTest(unittest.TestCase):
    """Las mismas cuentas que intercambios_boleto.py, ejecutadas en JavaScript."""

    @classmethod
    def setUpClass(cls):
        import shutil
        import subprocess
        node = shutil.which("node")
        if not node:
            raise unittest.SkipTest("sin Node en esta maquina")
        res = subprocess.run([node, "-e", guion_node()], capture_output=True, text=True,
                             encoding="utf-8", timeout=60)
        if res.returncode != 0:
            raise AssertionError("el JavaScript de la portada no se ejecuta: " + res.stderr[-800:])
        cls.s = json.loads(res.stdout)

    def test_paridad_con_python_en_la_j31(self):
        s = self.s
        self.assertEqual((s["cols"], s["quiniela"], s["elige8"], s["total"]), (48, 36, 3, 39))
        self.assertAlmostEqual(s["p14"] * 100, 0.2033, places=4)
        self.assertEqual((s["n"], s["mejoran"]), (156, 10))
        self.assertEqual(s["primero"], [9, "2", 2, "2"])          # el que hacia 12
        self.assertEqual(s["tercero"], [14, "X", 12, "X"])        # el que daba el 14
        self.assertAlmostEqual(s["tercero_p14"] * 100, 0.2240, places=4)

    def test_los_fijos_expuestos_son_los_de_python_en_la_j31(self):
        import intercambios_boleto as ib
        probs = [{g: v / 100 for g, v in zip("1X2", c)} for c in CUOTAS_J31]
        py = ib.fijos_expuestos("1 1X2 12 1 1 2 1 2 1X 1 X2 1X 1 1".split(), probs)["lista"]
        js = self.s["fijos"]
        self.assertEqual([f["num"] for f in js], [f["num"] for f in py])                 # mismo orden: el expuesto primero
        self.assertEqual([f["riesgos"] for f in js], [f["riesgos"] for f in py])
        for a, b in zip(js, py):
            self.assertAlmostEqual(a["p"], b["prob_fijo"], places=4)
            self.assertAlmostEqual(a["descartados"], b["prob_descartados"], places=4)
            self.assertEqual(a["segundo"], b["segundo"]["signo"])
            self.assertAlmostEqual(a["diferencia"], b["diferencia_primero_segundo"], places=4)
            self.assertAlmostEqual(a["empate"], b["riesgo_de_empate"], places=4)
            self.assertAlmostEqual(a["contrario"], b["riesgo_de_victoria_del_contrario"], places=4)
            self.assertEqual([x[:3] for x in a["proteccion"]], [[p["entra"], p["donante"], p["sale"]] for p in b["proteccion"]])
            for x, p in zip(a["proteccion"], b["proteccion"]):
                self.assertAlmostEqual(x[3], p["p14_despues"], places=6)
                self.assertEqual(x[4], p["mejora_el_14"])
        self.assertEqual((js[0]["num"], js[0]["expuesto"], sum(f["expuesto"] for f in js)), (14, True, 1))    # Tenerife, el unico fallo

    def test_una_x_fija_no_tiene_riesgo_de_empate_sino_los_dos_signos_que_deja_fuera(self):
        empate, contrario, riesgos, fuera = self.s["fijo_x"][0]
        self.assertIsNone(empate)
        self.assertIsNone(contrario)
        self.assertEqual(riesgos, ["signo_poco_probable", "favorito_fuera", "favorito_debil"])
        self.assertEqual(fuera, ["1", "2"])

    def test_fallo_1_recuperar_sin_elige_8_no_cambia_el_precio(self):
        s = self.s
        self.assertEqual(s["recuperada_e8"], [])
        self.assertEqual(s["recuperada_total"], 36)               # y no 39
        self.assertEqual(s["solo_signos_e8"], [1, 2, 3, 4, 5, 6, 7, 8])
        self.assertEqual(s["pleno_recuperado"], ["0", "M"])
        self.assertTrue(s["no_comparte_memoria"])

    def test_fallo_2_pleno_y_elige_8_cuentan_como_diferencias(self):
        s = self.s
        self.assertEqual(s["dif_iguales"], 0)
        d = s["dif"]
        self.assertEqual((d["signos"], d["elige8"], d["pleno"], d["total"]), ([], [8, 9], True, 2))
        self.assertEqual((d["costeActual"], d["costeOtra"]), (39, 42))
        self.assertEqual(s["dif_sin_e8"]["total"], 1)
        self.assertEqual((s["dif_sin_e8"]["costeActual"], s["dif_sin_e8"]["costeOtra"]), (39, 36))
        self.assertEqual((s["dif_solo"]["signos"], s["dif_solo"]["soloSignos"]), ([12, 14], True))

    def test_fallo_3_presupuestos_no_validos(self):
        s = self.s
        self.assertEqual(s["presupuestos"],
                         [False, False, False, False, False, False, False, 0.75, 18, 18.5, False, False, False])
        self.assertEqual((s["caben_0"], s["caben_nan"], s["caben_negativo"]), (0, 0, 0))

    def test_los_titulares_de_otro_partido_van_al_final_y_marcados(self):
        """Auditoria de Codex (22/12/2026): "Chelsea - Aston Villa" en la ficha del Aston Villa - Leeds."""
        s = self.s
        self.assertEqual(s["tit_orden"], ["c", "b", "d", "a"])     # sin el enlace no valido; el ajeno, el ultimo
        self.assertEqual((s["tit_tres"], s["tit_vacio"]), (3, 0))
        self.assertEqual(s["tit_etiquetas"], [[], ["Este partido", "Bajas"], [],
                                              ["No es de este partido: nombra a Chelsea (fuera)"]])

    def test_la_forma_ensena_el_ultimo_partido_a_la_derecha(self):
        f = self.s["forma"]
        self.assertEqual((f["puesto"], f["corto"], f["puntos"], f["liga"]), ("7.º de 20", "7.º", 25, "Premier League"))
        self.assertEqual(f["ultimos"], [{"r": "E", "texto": "05/12 · Aston Villa 3–3 Crystal Palace"},
                                        {"r": "V", "texto": "21/12 · Chelsea 0–2 Aston Villa"}])
        self.assertEqual((f["donde"], f["balance"], len(f["suyos"])), ("Casa", "2-4-2 · goles 11:11", 1))
        self.assertEqual(self.s["forma_nula"], [None, None, None])

    def test_la_forma_ensena_balance_descanso_y_copas_sin_pasar_el_raton(self):
        f = self.s["forma"]
        self.assertEqual((f["total"], f["descanso"], f["ultimo"]), ("6-7-3 · goles 29:23", 5, "21/12, Premier League"))
        self.assertEqual(f["otros"], ["17/12 Copa: Cádiz 1–1 Aston Villa (penaltis, pasa)",
                                      "10/12 Europa League: Aston Villa 2–1 Lille (prórroga)"])
        vieja = self.s["forma_vieja"]      # fichero de antes de anadir descanso y copas: no rompe
        self.assertEqual((vieja["total"], vieja["descanso"], vieja["ultimo"], vieja["otros"]), ("1-0-0 · goles 2:0", None, "", []))

    def test_las_senales_llamativas(self):
        """Codex 22/12/2026: invictos en casa, favoritos en los ultimos puestos, equipos que empatan mucho."""
        s = self.s
        self.assertEqual(s["sen_hull"], ["Invicto en casa (3-5-0)", "Empata mucho en casa: 5 de 8"])
        self.assertEqual(s["sen_colista_favorito"], ["Favorito de las cuotas (45 %) y 20.º de 20"])
        self.assertEqual(s["sen_colista_no_favorito"], [])           # el colista que no es favorito no llama la atencion
        self.assertEqual(s["sen_decimoseptimo"], [])                 # solo los tres ultimos
        self.assertEqual(s["sen_pocos_partidos"], [])                # cuatro partidos no son una racha
        self.assertEqual(s["sen_mitad_justa"], [])                   # la mitad justa no es "mucho"
        self.assertEqual(s["sen_sin_ganar_fuera"], ["Sin ganar fuera (0-2-4)"])
        self.assertEqual(s["sen_rachas"], [["Cinco victorias seguidas en liga"], ["Cinco partidos de liga sin ganar"], []])
        self.assertEqual(s["sen_descanso"], ["Solo 3 días de descanso", "Viene de jugar una prórroga"])
        self.assertEqual(s["sen_descansado"], [])
        self.assertEqual(s["sen_liga"], [["Empata mucho: 8 de 16 en liga"], []])
        self.assertEqual(s["sen_nada"], [[], []])

    def test_las_rotaciones_se_cuentan_en_frases_cortas(self):
        """Codex 22/12/2026: titulares entre semana, minutos y descanso de los jugadores, no solo del equipo."""
        r = self.s["rot"]
        self.assertEqual(r["frases"], ["12 habituales", "16/12 Carabao Cup: 5 de 12 de inicio, 7 cambios",
                                       "09/12 Champions: 11 de 12 de inicio, 1 cambio", "02/12 Copa: sin alineación",
                                       "74 min por habitual en 7 días, 175 en 14 (falta la alineación de 1)",
                                       "los habituales llevan 8,2 días sin jugar de media"])
        self.assertEqual((r["insuficiente"], r["nombres"]), (False, "Uno, Dos"))
        self.assertEqual(self.s["rot_insuficiente"], {"insuficiente": True, "frases": ["datos insuficientes"], "nombres": "hay alineacion de 1"})
        self.assertEqual(self.s["rot_minima"]["frases"], ["10 habituales"])
        self.assertEqual(self.s["rot_nada"], [None, None])
        self.assertEqual(self.s["rot_en_ficha"], ["12 habituales", None, None])     # una ficha de antes, sin rotacion, no rompe

    def test_los_habituales_dicen_sobre_cuantas_alineaciones_y_los_minutos_que_faltan(self):
        """Codex 22/12/2026: un minuto desconocido no es un cero, y el habitual lo es sobre N alineaciones."""
        self.assertEqual(self.s["rot_base"], ["12 habituales (sobre 5 alineaciones de liga)",
                                              "al menos 60 min por habitual en 7 días, 150 en 14 (2 apariciones sin minuto conocido, no contadas)"])

    def test_las_ausencias_dicen_quien_falta_y_cuanto_pesa(self):
        self.assertEqual(self.s["rot_ausencias"], [
            "No jugaron la última de liga (20/12; motivo sin confirmar): Van Dijk (defensa, titular 4 de 5, 1 gol, 3 partidos sin jugar); "
            "Gomez (defensa, titular 3 de 5, 2 goles)",
            "Se juntan ausencias en: defensa", "Expulsado en la última de liga (probable sanción, sin confirmar): Rojo"])
        self.assertEqual(self.s["rot_sin_ausencias"], [["Todos los habituales jugaron la última de liga (20/12)"], []])

    def test_las_senales_guardadas_antes_del_cierre_llevan_su_direccion(self):
        con, nulo, vacio = self.s["sen_contexto"]
        self.assertEqual(con, [{"lado": "local", "equipo": "Hull", "texto": "Invicto en casa (3-5-0)", "favor": "1X", "contra": "2"},
                               {"lado": "partido", "equipo": "", "texto": "El motor y las cuotas no dan el mismo favorito", "favor": "", "contra": ""}])
        self.assertEqual((nulo, vacio), ([], []))
        self.assertIn("leer('data/memoria_ia/contexto_partidos.json')", PORTADA)
        self.assertIn("ctx.jornada === E.jornada && !E.historica", PORTADA)       # nunca el contexto de otra jornada
        self.assertIn("return senalesDeContexto(E.contexto[String(num)])", PORTADA)

    def test_el_contraste_con_la_segunda_fuente_distingue_fecha_de_marcador(self):
        c = self.s["con"]
        self.assertEqual(c[0], {"ok": True, "texto": "16 de 16 coinciden"})
        self.assertEqual((c[1]["ok"], c[1]["texto"].startswith("15 de 16 coinciden y uno cambia de fecha (contra Rayo")), (True, True))
        self.assertEqual(c[2], {"ok": False, "texto": "no coinciden: 2026-08-22 contra X: 1-2 aqui, 1-1 en la segunda fuente"})
        self.assertEqual(c[3:], [{"ok": None, "texto": "sin segunda fuente"}, None])

    def test_el_pleno_sale_de_la_tabla_de_goles(self):
        """Regla del 11/12/2026: el pleno al 15 sale de la tabla de Losilla (columna real)."""
        p = self.s["pleno"]
        self.assertEqual(p["mejor"], ["0", "M"])
        self.assertAlmostEqual(p["pMejor"], 0.42 * 0.34, places=6)
        self.assertAlmostEqual(p["pTuyo"], 0.36 * 0.34, places=6)
        self.assertAlmostEqual(p["suma"], 1.0, places=9)
        self.assertIsNone(self.s["pleno_sin_marcador"])
        self.assertEqual(self.s["pleno_roto"], [None, None])

    def test_presupuesto_de_quiniela_y_maximo_total(self):
        s = self.s
        self.assertEqual(s["caben_36"], [["1T+4D", 36, 39], ["0T+0D", 0.75, 1.25]])
        self.assertEqual(s["caben_36_max_38"], ["0T+0D"])
        self.assertEqual(s["caben_48"], ["3T+1D", "1T+4D", "0T+0D"])

    def test_el_coste_de_una_propuesta_es_el_que_tendria_al_cargarla(self):
        """Codex 23/12: una propuesta de solo signos se queda con nuestro Elige 8, y su precio cambia si
        mueve una cobertura dentro de los ocho partidos. Mismo precio de Quiniela, total distinto."""
        d = self.s["dif_e8_precio"]
        self.assertEqual(d["signos"], [3, 14])
        self.assertEqual(d["costes"]["actual"], {"quiniela": 36, "elige8": 3, "total": 39})
        self.assertEqual(d["costes"]["otra"], {"quiniela": 36, "elige8": 1.5, "total": 37.5})
        self.assertTrue(d["costes"]["distinto"])
        self.assertEqual(d["costes"]["conElige8"], [True, True])
        self.assertEqual((d["costeActual"], d["costeOtra"]), (39, 37.5))
        self.assertEqual(d["p14"], [True, True])

    def test_la_tabla_de_precios_del_generador(self):
        """Marc 25/12/2026: precios al directo, sin Elige 8. [dobles, triples, fijos, columnas, euros]."""
        self.assertEqual(self.s["precios"], [
            [0, 0, 14, 1, 0.75], [1, 0, 13, 2, 1.5], [2, 0, 12, 4, 3], [3, 0, 11, 8, 6], [4, 0, 10, 16, 12],
            [3, 1, 10, 24, 18], [5, 0, 9, 32, 24], [2, 2, 10, 36, 27], [4, 1, 9, 48, 36], [1, 3, 10, 54, 40.5],
            [6, 0, 8, 64, 48], [3, 2, 9, 72, 54], [4, 3, 7, 432, 324]])
        self.assertEqual(self.s["precios_imposibles"], [None] * 5)
        self.assertEqual(self.s["pasos"], [{"d": 4, "t": 1}, {"d": 0, "t": 0}, {"d": 13, "t": 1}, {"d": 13, "t": 1},
                                           {"d": 14, "t": 0}, {"d": 2, "t": 2}])

    def test_el_resumen_economico_cuenta_lo_mismo_que_medidas(self):
        # columnas, fijos, dobles, triples, empates, apuestas del Elige 8, Quiniela, Elige 8, total, exceso, disponible
        self.assertEqual(self.s["cuentas"], [
            [48, 9, 4, 1, 4, 6, 36, 3, 39, 0, 11],
            [48, 9, 4, 1, 4, 6, 36, 3, 39, 19, 0],
            [48, 9, 4, 1, 4, 0, 36, 0, 36, 0, None],
            [48, 9, 4, 1, 4, 0, 36, 0, 36, 0, None]])
        self.assertTrue(self.s["cuentas_iguales_a_medidas"])

    def test_generar_por_presupuesto_da_lo_mismo_que_la_portada_anterior(self):
        """El generador no elige: devuelve la primera de estructurasQueCaben, como hacia el menu «Generar»."""
        s, sellado = self.s, "1 1X2 12 1 1 2 1 2 1X 1 X2 1X 1 1"
        self.assertTrue(s["gen_igual_que_antes"])
        g = s["gen_presupuesto"]
        self.assertEqual(g[0], ["1T+4D", sellado, 48, 36, 0, 36, 0, 1])
        self.assertEqual(g[1], ["1T+4D", sellado, 48, 36, 3, 39, 0, 1])
        self.assertEqual(g[2][0], "0T+0D")                                      # con maximo total de 38 no cabe la de 39
        self.assertEqual(g[3][0], "3T+1D")
        self.assertEqual(g[4:], ["presupuesto", "presupuesto", "presupuesto", "presupuesto", "maximo", "ninguna_cabe", "sin_tabla"])
        self.assertTrue(s["gen_no_toca_la_tabla"])

    def test_generar_por_estructura_no_sustituye_la_que_no_esta(self):
        g, sellado = self.s["gen_estructura"], "1 1X2 12 1 1 2 1 2 1X 1 X2 1X 1 1"
        self.assertEqual(g[0], ["1T+4D", sellado, 48, 36, 0, 36, 0, 0])
        self.assertEqual(g[1][:6], ["3T+1D", "1 1X2 12 1 1 2 1 2 1X2 1 2 1 1 1X2", 54, 40.5, 3, 43.5])   # Elige 8: 6 apuestas
        self.assertEqual(g[2][:4], ["0T+0D", "1 1 2 1 1 2 1 2 1 1 2 1 1 1", 1, 0.75])
        self.assertEqual(g[3:6], ["no_publicada", "imposible", "imposible"])
        self.assertEqual(g[6][:7], ["1T+4D", sellado, 48, 36, 0, 36, 16])       # la estructura es la pedida; el exceso se avisa aparte

    def test_el_motor_solo_tiene_su_boleto(self):
        g, motor = self.s["gen_motor"], "1 1X 1X2 1 1 2 1X 2 1X2 1 X2 1 1X 1"
        self.assertEqual(g[0], "motor_no_cabe")
        self.assertEqual(g[1], ["2T+4D", motor, 144, 108, 0, 108, 0, 0])
        self.assertEqual(g[2], "motor_supera_maximo")
        self.assertEqual(g[3], "motor_otra")
        self.assertEqual(g[4][:4], ["2T+4D", motor, 144, 108])
        self.assertEqual(g[5], "sin_motor")

    def test_el_motor_a_medida_tiene_las_mismas_opciones_que_el_optimizador(self):
        """1/01/2027: con la tabla del motor se genera por presupuesto, por estructura, con Elige 8 y con maximo."""
        g, motor = self.s["gen_motor_medida"], "1 1X 1X2 1 1 2 1X 2 1X2 1 X2 1 1X 1"
        # por presupuesto manda la estimacion del propio motor, no el numero de columnas
        self.assertEqual(g[0], ["3T+1D", "1 1 1X2 1 1 2 1 2 1X2 1 1X2 1 1X 1", 54, 40.5, 40.5, 0.0056, False, 3])
        self.assertEqual(g[1][:4], ["1T+4D", "1 1X 1X2 1 1 2 1X 2 1X 1 X2 1 1 1", 48, 36])
        self.assertEqual(g[2], ["2T+4D", motor, 144, 108, 108, 0.0097, True, 4])     # su boleto original, marcado
        self.assertEqual(g[3][:4], ["0T+0D", "1 1 1 1 1 2 1 2 1 1 2 1 1 1", 1, 0.75])
        self.assertEqual(g[4], "presupuesto")
        self.assertEqual(g[5][:5], ["0T+0D", "1 1 1 1 1 2 1 2 1 1 2 1 1 1", 1, 0.75, 1.25])   # el maximo cuenta el Elige 8
        self.assertEqual(g[6], "ninguna_cabe")
        self.assertEqual(g[7], ["0T+6D", "1 1X 1X 1 1 2 1X 2 1X 1 X2 1 1X 1", 64, 48, 48, 0.0031, False, 0])
        self.assertEqual(g[8][:2] + g[8][6:7], ["2T+4D", motor, True])
        self.assertEqual(g[9:], ["motor_no_publica", "imposible"])                   # no se sustituye por otra

    def test_la_tabla_del_motor_no_cambia_el_optimizador(self):
        self.assertEqual(self.s["gen_optimizador_con_tabla_del_motor"], [True, True, True])
        por_motor, por_cuotas = self.s["orden_motor"]
        self.assertEqual(por_motor, ["3T+1D", "1T+4D", "0T+6D", "0T+0D"])
        self.assertEqual(sorted(por_motor), sorted(por_cuotas))

    def test_comparacion_justa_entre_metodos(self):
        """Misma estructura que la pantalla, misma referencia de cuotas y la estimacion del motor aparte."""
        c, sellado = self.s["cmp_metodos"], "1 1X2 12 1 1 2 1 2 1X 1 X2 1X 1 1"
        self.assertEqual(c["clave"], "1T+4D")
        self.assertEqual([x[0] for x in c["cols"]], ["pantalla", "optimizador", "motor", "original", "l0"])
        self.assertEqual(c["cols"][0], ["pantalla", sellado, "1T+4D", 48, 36, 4, 9, 1, [], True])
        self.assertEqual(c["cols"][1], ["optimizador", sellado, "1T+4D", 48, 36, 4, 9, 1, [], True])
        self.assertEqual(c["cols"][2], ["motor", "1 1X 1X2 1 1 2 1X 2 1X 1 X2 1 1 1", "1T+4D", 48, 36, 5, 9, 1, [2, 3, 7, 12], False])
        self.assertEqual(c["cols"][3][:5], ["original", "1 1X 1X2 1 1 2 1X 2 1X2 1 X2 1 1X 1", "2T+4D", 144, 108])
        self.assertEqual(c["cols"][4][:5], ["l0", "1 1 2 1 1 2 1 2 1 1 2 1 1 1", "0T+0D", 1, 0.75])
        self.assertTrue(c["misma_referencia"])
        self.assertTrue(c["motor_aparte"])
        # una prediccion anterior, sin tabla: la columna del motor se queda vacia y dice por que
        self.assertEqual(c["sin_tabla"][2], ["motor", None, "esta predicción solo trae su boleto original"])
        self.assertEqual(c["sin_tabla"][3][0], "original")
        self.assertIsNone(c["sin_pm"])

    def test_la_mixta_conserva_lo_marcado_y_no_recoloca(self):
        x = self.s["mixta"]
        # el partido 9 a mano (1X) dentro de un boleto 3T+1D que ahi llevaba triple: queda 2T+2D, y se dice
        self.assertEqual(x[0], ["1 1X2 12 1 1 2 1 2 1X 1 2 1 1 1X2", 1, "2T+2D", "3T+1D", False])
        self.assertEqual(x[1], ["1 1X2 12 1 1 2 1 2 1X2 1 2 1 1 1X2", 1, "3T+1D", "3T+1D", True])
        self.assertEqual(x[2][1:], [2, "1T+4D", "1T+4D", True])
        self.assertEqual(x[3], ["1 1 2 1 1 2 1 2 1 1 2 1 1 1", 0, "0T+0D", "0T+0D", True])
        self.assertEqual(x[4], ["1 1X2 2 1 1 2 1 2 1 1 2 1 1 1", 1, "1T+0D", "0T+0D", False])   # numeros fuera de 1-14, ignorados

    def test_el_exceso_sobre_el_maximo(self):
        self.assertEqual(self.s["exceso"], [88.5, 0, 0, 0, 0])

    def test_un_texto_acortado_acaba_en_un_final_de_frase(self):
        r = self.s["resumen"]
        self.assertEqual(r[0], {"texto": "Everton sin Garner (sancionado; titular en 15 de 16) y con seis jornadas de liga sin ganar.", "cortado": True})
        self.assertEqual(r[1], {"texto": "Manchester United es ultimo (20.o, 11 puntos) y no gana en casa desde octubre.", "cortado": True})
        self.assertEqual(r[2], {"texto": "En contra de quitar el 2 (2): St. Johnstone, 6.o, solo ha ganado dos de sus ocho partidos en casa.", "cortado": True})
        self.assertEqual(r[3], {"texto": "Texto corto.", "cortado": False})
        self.assertEqual(r[4], {"texto": "En contra de quitar el 2 (2)…", "cortado": True})   # sin frase que quepa: palabra entera, nunca «St.»
        self.assertEqual(r[5], {"texto": "", "cortado": False})
        self.assertEqual(r[6], r[0])                                            # el tope por defecto
        for x in r:
            self.assertFalse(x["texto"].endswith(("St.", "St.…", "(20.", "(sancionado")), x)

    def test_sin_coste_y_premio_no_hay_cifras_de_balance(self):
        b = self.s["balance"]
        self.assertEqual(b[:2], [None, None])
        self.assertEqual(b[2], {"jornadas": 2, "invertido": 40, "recuperado": 10, "neto": -30, "recuperacion": 0.25,
                                "confirmado": 10, "calculado": 0, "estimado": False, "sinConfirmar": [],
                                "netoConfirmado": -30, "recuperacionConfirmada": 0.25})
        # con dinero calculado el neto es una estimacion, y lo firme es lo confirmado: 25 - 100
        self.assertEqual(b[3], {"jornadas": 3, "invertido": 100, "recuperado": 40, "neto": -60, "recuperacion": 0.4,
                                "confirmado": 25, "calculado": 15, "estimado": True, "sinConfirmar": [5],
                                "netoConfirmado": -75, "recuperacionConfirmada": 0.25})


if __name__ == "__main__":
    unittest.main()
