# RESUMEN — Quiniela IA (1X2)

Escrito el 14/12/2026 para poder seguir en otro ordenador. Cubre la conversación del 11 al 14 de diciembre de 2026
(cierre de la J29 y análisis de la J30) y lo que hace falta saber del proyecto para continuar.

**Lo urgente:** la J30 cierra el **martes 15/12/2026 a las 20:00 peninsular (19:00 en Canarias)**. Marc todavía no ha
elegido boleto. Ver la sección 6.

---

## 1. Objetivo

- Proyecto: predecir y jugar La Quiniela. Repo `QuiniHub/1X2` (público), web en https://quinihub.github.io/1X2/.
- Marc sella él los boletos. Claude analiza, propone y registra; nunca ejecuta una apuesta.
- **Meta: ir siempre a por el 14** con la estructura que se juegue. Los 18 € son una referencia mínima, no un tope.
- Dirección de Marc: **la web tiene que saber ver todo esto sola**; luego Marc y Claude valoran encima.
- Lo aprendido se aplica en código o en el skill, no se queda en una nota.

## 2. Reglas de trabajo (las que Marc ha fijado)

1. **Contrastar antes de afirmar.** Ningún dato de memoria; cada dato con su fuente; lo que no se puede comprobar
   se marca "sin verificar".
2. **Fútbol primero.** La corazonada de Marc es una evidencia; no se rebate con un porcentaje, se discute como fútbol.
3. **Boletos siempre en vertical**, una línea por partido con su nombre.
4. **Un solo boleto.** Nada de carteras.
5. **Todo boleto pasa por `python revisar_boleto.py` antes de proponerlo.** Los avisos altos se corrigen o se
   explican en voz alta.
6. **Dar siempre el 14 del boleto y decir con qué vara** (cuotas reales de Losilla, consenso del revisor o cálculo propio).
7. **Decir TODOS los empates que el boleto deja fuera** y relayar el aviso R09 del revisor.
8. **Lo que se nombra con señal, se cubre.** Si no cabe por dinero, se dice al sellar, no después.
9. **El pleno al 15 sale de la tabla de goles de Losilla**, no de la intuición.
10. **Registrar el boleto ANTES del cierre** con `decisiones_boleto.py registrar` (sección 4).
11. Dentro del pipeline versionado: commit y push en cuanto algo está verificado. Fuera (Cloudflare Worker, cron
    externo): solo informar y esperar el visto bueno.
12. Sin servicios de pago. Sin falsear el navegador en las descargas (cliente `quiniela-ia-pipeline/1.0 (python-requests)`).
13. El repo es público: nada privado ni sensible en los ficheros (el código del resguardo no se guarda).
14. Guardar en memoria lo útil sin que Marc lo pida.

El método completo, paso a paso, está en `.claude/skills/analizar-jornada/SKILL.md`. La contraseña **"ANALISIS J30"**
(ANALISIS + J + número) pide el ojeo exhaustivo equipo por equipo.

## 3. Qué se hizo en esta conversación

### 3.1 El registro de decisiones aprende solo (12/12)

- Marc pidió que, antes de sellar, la web genere sola un boleto con el mismo número de dobles y triples (y Elige 8) y
  lo guarde aunque no se selle: "es la única manera de que aprenda por sí sola".
- Hecho en `decisiones_boleto.py`: cada registro guarda el boleto de solo cuotas con la misma estructura, en qué se
  aparta el boleto real, el motivo de cada signo nombrado a mano y el Elige 8 propio de la web.
- Una nota externa detectó que el marcador podía etiquetar una lectura como "candidata" aunque el boleto real llevara
  menos aciertos. Corregido: la unidad es el partido (el 1 y la X del mismo partido cuentan una vez), se exige saldo
  de aciertos a favor, se cuentan los 14 de cada boleto y se excluyen los registros que no coinciden con el resguardo.
- Umbral para sacar conclusiones: 40 partidos con signos entrados por información. Ahora va 1 de 40.

### 3.2 Lector de sanciones (12/12)

- `actualizar_fuente_sanciones_laliga.py` pisaba la jornada en juego con la siguiente cuando la fuente cambiaba de
  jornada el viernes. Ahora conserva los datos mientras la jornada guardada tenga partidos pendientes.

### 3.3 J29: sellada y cerrada

- Sellada el 12/12: 2 triples + 3 dobles, 72 apuestas, 54,50 € con Elige 8, pleno 2-1 (decisión de Marc).
- Resultado: **10 de 14, sin premio** (el 10 pagó 0 €). Elige 8: 6 de 8.
- Fallos: Levante–Alavés (X nombrada y sin cubrir), Betis (X), Atlético (X) y el P13 (X). Seis X en la jornada.
- Comparación al mismo precio: sellado 10, boleto de solo cuotas de la web 9.
- Lección anotada: la X nombrada del Levante–Alavés se quedó fuera al mover el triple a Riazor, y el revisor lo
  había avisado ofreciendo el cambio al mismo precio.
- Marc: "con las nuevas mejoras no hicimos nada mejor". Respuesta honesta: lo de esa semana mide, no predice.

### 3.4 J30: análisis hecho, boleto sin decidir (14/12)

- Jornada: P1 a P11 son dieciseisavos de Copa del Rey a partido único; P12 a P14 y el pleno, última jornada de la
  fase de liga de la Conference. Sin bote. Cierre martes 15/12 a las 20:00 peninsular.
- **Hallazgo principal: en Copa la prórroga cuenta para el signo** (los penaltis no). Medido con 418 partidos de Copa
  (ESPN, 2023/24 a 2026/27): empatan a los 90 minutos el 24 %, pero la X de quiniela sale el 9 %. La X de Copa vale
  alrededor de 0,39 veces la que marcan las cuotas a 90 minutos; el resto se reparte entre el 1 y el 2.
- Consecuencia: en Copa los dobles van 12, no 1X ni X2. **La web todavía no lo aplica.**
- "La Copa es un rompe-quinielas" (Marc): confirmado. En los dieciseisavos de las tres últimas temporadas el de casa
  ganó o pasó por penaltis 3, 5 y 6 veces de 16. De esas 14 sorpresas, 11 fueron derrota del favorito y 3 penaltis.
  No cayeron ni Madrid, ni Barça, ni Atlético; Sevilla y Villarreal cayeron dos veces cada uno.
- "Va a haber tandas de penaltis" (Marc): probable. Una tanda por año en dieciseisavos; con las cuotas corregidas,
  al menos una X en los 11 de Copa el 61 % de las veces.
- Marc enseñó tres pantallas de reducidas al Super 13 de Losilla (5 triples a 20,25 €; 6 triples a 54,75 €;
  5 triples + 1 doble a 40,50 €). Conclusión: al mismo precio, el directo da varias veces más opciones de 14.
  No conocemos las columnas exactas de Losilla, así que las cifras de la reducida son un rango.

## 4. Archivos importantes y dónde están

Todo relativo a la raíz del repo (`C:\Users\marcr\1X2` en el PC de Marc).

| Qué | Dónde |
|---|---|
| Método de análisis de una jornada | `.claude/skills/analizar-jornada/SKILL.md` |
| Lectura futbolística de cada jornada | `CUADERNO_OJEADOR.md` (últimas entradas: cierre J29 y ojeo J30) |
| Porqué técnico de cada decisión | `DECISION_LOG.md` (últimas: 12/12 registro y revisión externa; 14/12 prórroga en Copa) |
| Reglas que aplica el revisor | `data/memoria_ia/reglas_boleto.json` |
| Revisor de boletos | `revisar_boleto.py` |
| Registro de decisiones y marcador | `decisiones_boleto.py`, `data/memoria_ia/decisiones_boleto/2026_2027/`, `data/memoria_ia/marcador_decisiones.json` |
| Boletos sellados | `data/quinielas_jugadas.json` (la J29 ya está con su cierre) |
| Predicción vigente | `data/predicciones/ultima_prediccion.json` (generada; no se versiona a mano) |
| Foto del cierre | `data/backtesting/pre_cierre/jornada_N.json` |
| Cuotas y tabla del pleno | `data/memoria_ia/fuente_losilla.json` |
| Lo que juega la masa | `data/memoria_ia/porcentajes_lae/2026_2027/jornada_N.json` |
| Memoria del chat de la web | `data/memoria_ia/memoria_socio.json` (bloque del chat: máximo 2.600 caracteres) |
| Identificar la jornada por fecha | `cronologia_jornadas.py` |
| Lector de sanciones | `actualizar_fuente_sanciones_laliga.py` |
| Estudio de la prórroga en Copa (datos y cálculos de la sesión) | `research_notes/copa_prorroga_2026_12_14/` |
| Pruebas | `tests/` (`python -m unittest discover -s tests`) |
| Automatización | `.github/workflows/main.yml` (pipeline) y `latido.yml` (latido) |

**Ojo, esto NO viaja con git:** la memoria de Claude está en
`C:\Users\marcr\.claude\projects\C--Users-marcr-1X2\memory\` (47 ficheros, índice en `MEMORY.md`) y las instrucciones
globales en `C:\Users\marcr\.claude\CLAUDE.md`. Para continuar en otro ordenador hay que copiar esa carpeta y ese
fichero a mano. Sin ellos se pierden las reglas de Marc, el estado del proyecto y las referencias.

Notas de memoria creadas o actualizadas en esta conversación: `reference_copa_prorroga_x.md` (nueva),
`reference_registro_decisiones_boleto.md`, `project_state.md`, `project_cierre_j27.md`.

## 5. Órdenes que se usan

```
# Jornada activa por fecha (nunca por número)
python -c "import cronologia_jornadas as cj; a=cj.jornada_en_curso_o_proxima(); print(a['numero'], a['fecha'], a['temporada'])"

# Revisar un boleto antes de proponerlo
python revisar_boleto.py "<14 signos>" --apuestas N --presupuesto X --sorpresa 6:1 --cubrir 9:X

# Registrar el boleto elegido, ANTES del cierre
python decisiones_boleto.py registrar "<14 signos>" --pleno M-0 --elige8 1,3,... --nota '6:X:motivo|fuente|tipo'

# Pruebas
python -m unittest discover -s tests
```

Costumbres de git: `git restore data/predicciones/` antes de hacer commit; `git pull --rebase` y luego `git push`.
Si hay conflicto en un fichero generado (`marcador_decisiones.json`, `fuente_sanciones_laliga.json`), se coge la
versión remota y se regenera con su script.

Estado de las pruebas: la última pasada completa fue el 12/12 con 1.554 pruebas correctas (4 saltadas). Desde
entonces solo se han tocado documentos, no código.

## 6. Qué falta por hacer

### Antes del cierre de la J30 (martes 15/12, 20:00 peninsular)

1. **Marc tiene que elegir boleto.** Última propuesta sobre la mesa (2 triples + 3 dobles, 72 columnas, 54 €):

   - P1 Antequera – Villarreal: 2
   - P2 Zaragoza – Barcelona: 2
   - P3 Cartagena – Sevilla: 2
   - P4 Castellón – Albacete: 1
   - P5 Arosa – Atlético: 2
   - P6 Rayo Majadahonda – Osasuna: 2
   - P7 Sant Andreu – Valencia: 2
   - P8 Mirandés – Deportivo: 1 2
   - P9 Cádiz – Sporting: 1 X 2
   - P10 Granada – Athletic: 1 2
   - P11 Real Ávila – Real Madrid: 2
   - P12 Panathinaikos – Brighton: 1 X 2
   - P13 Atalanta – Mjällby: 1
   - P14 Gent – Brann: 1 X
   - Pleno al 15, Ajax – Getafe: M-0 (tabla de Losilla casi plana: M-0 12,4 %, M-1 11,5 %)

   14 de ese boleto: 6,2 % con la prórroga corregida (cálculo de la sesión), 1,5 % con las cuotas a 90 minutos de
   Losilla, 2,8 % con el consenso del revisor. Deja fuera: las otras diez X de Copa; el 1 del Cartagena, del
   Majadahonda, del Sant Andreu y del Antequera; el 2 del Albacete y del Brann; la X del Atalanta. El revisor marca
   en alto Cartagena y Majadahonda sin cubrir y la X del Mirandés que nombra la web.

   Pregunta abierta a Marc: en qué partidos ve él las tandas de penaltis, y si prefiere Cartagena o Sant Andreu.
2. **Registrar el boleto elegido antes del cierre** con `decisiones_boleto.py registrar` y sus `--nota`.
3. **Cuando Marc mande el resguardo:** añadir la J30 a `data/quinielas_jugadas.json` y comprobar que coincide con el
   registro.
4. Datos que salen tarde: la lista del Barça (martes por la mañana) y las alineaciones (después del cierre).

### Pendiente de respuesta de Marc

- **¿Se mete ya en la web la regla de la prórroga en Copa?** Habría que detectar la Copa a partido único y corregir
  la vara de referencia, el optimizador y el revisor, con su prueba y su backtest. Preguntado dos veces el 14/12,
  sin respuesta todavía. Además, el clasificador de competiciones etiqueta mal estos partidos de Copa.
- **¿Entregar los boletos con el cambio del revisor ya aplicado** cuando hay una X nombrada sin cubrir y existe el
  cambio al mismo precio? Preguntado el 14/12, sin respuesta. Mientras tanto: se cubre lo nombrado y se dice en voz
  alta lo que queda fuera.

### Al cerrar la J30

- Apuntar aciertos y premio, actualizar `project_state.md`, `CUADERNO_OJEADOR.md` y `memoria_socio.json`.
- Comprobar si la corrección de la prórroga acertó: cuántas X hubo en los 11 de Copa y cuántos favoritos cayeron.

### Deuda que sigue abierta

- `marcador_decisiones.json` no se enseña todavía en la web.
- El registro de señales de todos los partidos sigue siendo manual.
- Los calendarios de Liga van con retraso en algunos resultados del fin de semana.
- La reducida al Super 13 de Losilla no se puede calcular exacta sin sus columnas (lupa de la página).
- Tarea de Marc, fuera del repo: rotar las claves de Groq y Tavily (ya anotado en `DECISION_LOG.md`).
- Comprobar al empezar cada sesión que la cadena automática (`latido.yml`) sigue viva.
