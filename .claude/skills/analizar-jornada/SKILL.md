---
name: analizar-jornada
description: >
  Analiza la jornada activa de La Quiniela LAE (fútbol español) antes de que cierre
  el plazo de apuestas: lee la memoria del proyecto, cruza la predicción automática
  del motor (data/predicciones/ultima_prediccion.json) contra datos reales de HOY
  (clasificaciones, lesiones, contexto competitivo, noticias) y prepara una
  recomendación de boleto siguiendo el método que Marc y Claude ya han validado en
  jornadas anteriores. Úsala SIEMPRE que Marc escriba /analizar-jornada, o pida cosas
  como "analiza la jornada", "prepara la quiniela de esta semana", "qué jugamos",
  "mira los partidos de esta semana", "vamos a decidir el boleto" -incluso si no da
  rutas de archivo ni explica contexto, porque este skill ya sabe dónde está todo.
  También se dispara si una tarea programada (cron/schedule) pide "ejecuta el
  análisis pre-cierre de la quiniela". CONTRASEÑA DE MARC (04/12/2026): si escribe
  "ANALISIS J27", "analisis j 28" o parecido (ANALISIS + J + número), es la orden de
  hacer el OJEO EXHAUSTIVO equipo por equipo de esa jornada (sección "ANALISIS J<N>")
  sin que tenga que volver a explicar qué quiere.
---

# Analizar la jornada de La Quiniela IA

Este skill existe para que no haga falta explicar desde cero, cada vez que se abre
un chat nuevo, qué es este proyecto y cómo se decide una quiniela. Todo lo necesario
ya está guardado -el trabajo aquí es leerlo, no adivinarlo ni reconstruirlo de memoria.

Método vigente desde el 26/11/2026 (revisado el 27/11/2026). Si la memoria trae una
decisión posterior a esa fecha que contradiga algo de aquí, manda la memoria.

## "ANALISIS J<N>": el ojeo exhaustivo que Marc ya no tiene que explicar

Marc, 04/12/2026: "para no repetir siempre este escrito cada viernes, jueves o sábado:
si te escribo ANALISIS J y la jornada, tú ya sabes que se trata de analizar todo eso
equipo por equipo y sus enfrentamientos". Cuando llegue esa orden se hacen TODOS los
pasos de este skill y, además, para CADA equipo de los 14 partidos y del pleno:

1. **Liga:** posición, puntos, goles a favor y en contra (`data/clasificaciones_oficiales.json`).
2. **Rachas:** últimos 5 en general, últimos 5 EN CASA del local y últimos 5 FUERA del
   visitante (calendarios del repo; Paso 3.1).
3. **Lo último que jugó entre semana:** Copa del Rey o Europa, con resultado, si hubo
   prórroga, si jugaron titulares y cuántos días de descanso tiene.
4. **Lo que viene después:** si juega Europa o Copa la semana siguiente y si se juega
   algo allí (puede rotar o reservar el fin de semana).
5. **Banquillo:** entrenador nuevo, entrenador en la cuerda floja o ultimátum
   (`data/memoria_ia/ceses_actuales.json` + prensa).
6. **Bajas y altas:** lesionados, sancionados y quién vuelve (fuentes de lesiones del
   repo + prensa de las últimas 48 horas, convocatorias si ya han salido).
7. **Motivación:** qué se juega (título, Europa, descenso, derbi, ascenso).
8. **El sábado:** aplicar R11 y R12 (revisar el primer partido de Primera del sábado: desde el
   09/12/2026 NO obliga a triple; si se piensa en cubrirlo se mira qué signo saldría del
   otro partido y qué cobertura vale más;
   no fijar Segunda del sábado con favorito por debajo del 55%) y decir en voz alta qué
   fijos del sábado quedan expuestos.

Reglas del ojeo: cada dato con su fuente (obligación de contrastar del CLAUDE.md
global); lo que no se pueda comprobar se marca "sin verificar"; nada de memoria. Se
entrega partido a partido, con los dos equipos, y al final el boleto pasado por
`revisar_boleto.py`. Si la predicción del motor sale "bloqueada" o sin mercado, se dice
y se lanza el pipeline (`gh workflow run main.yml`) antes de dar el boleto. Ojo con la
hora: el reloj del PC de Marc va en hora canaria; Losilla y los partidos, en peninsular.

## J33 a J41: el pronóstico de fútbol va ANTES que las cuotas

Instrucción estratégica de Marc del 27/12/2026 (redactada con Codex). Nace de la J32:
en Hull–Liverpool (1-1) e Ipswich–Brentford (0-0) había argumentos de fútbol anotados
desde el 22/12 y se descartaron por las cuotas. Mientras dure, manda sobre el orden de
trabajo de los Pasos 2 a 4 (la web sigue siendo la estrategia matemática, sin cambios).
No se toca el motor, no se programa nada y no se gasta más: solo se usan `observar`,
`alternativa` y `registrar`, que ya existen.

1. **Columna de fútbol antes de las cuotas.** Con el ojeo hecho y SIN abrir las capturas
   de mercado, la predicción del motor ni la portada, se escribe una columna sencilla de
   14 signos por fútbol: estado deportivo y anímico, casa y fuera, bajas y su peso,
   estilos y cruce táctico, necesidad clasificatoria, cambio de entrenador, desgaste y
   calendario, capacidad de reacción, circunstancias excepcionales e intuición razonada.
   Se guarda en el momento:
   `python decisiones_boleto.py alternativa "<14 signos>" --autor claude --estrategia futbol_antes_de_cuotas --motivo "..."`
2. **Libertad total.** 1, X y 2 valen igual como fijos: X fija contra un gran favorito,
   victoria visitante inesperada, caída de un favorito. Sin cupo de sorpresas: ni se
   fuerzan ni se evitan.
3. **Se le pide a Marc su columna antes de enseñarle la mía o las cuotas**, y se guarda
   con `--autor marc`. La de Codex, con `--autor codex` cuando Marc la pegue.
4. **Después se miran las cuotas** y, en cada partido donde la columna de fútbol y las
   cuotas no coinciden, se guarda el motivo:
   `python decisiones_boleto.py observar <partido> "..." --fuente "..." --tipo lectura_de_futbol --signos X --pronostico x_fija --confianza media`
   Las cuotas no borran la columna inicial: queda en el fichero aunque el boleto final
   lleve otra cosa.
5. **Decisión final y riesgo asumido:** `registrar` con sus `--nota` y `--fuera`, como
   siempre. Si se abandona un signo de la columna de fútbol, se dice en voz alta a
   cambio de qué.
6. **Cinco estrategias guardadas antes del cierre y comparadas al mismo presupuesto:**
   web, claude, codex, marc y experimental.
7. **Al cierre se cuenta a mano** (no hay contador automático ni se programa hasta la
   J41): aciertos contra las cuotas, intuiciones acertadas que abandonamos, intuiciones
   equivocadas que las cuotas corrigieron, qué circunstancias avisaban del empate o la
   sorpresa, aciertos ganados al liberar dobles con fijos atrevidos y falsas alarmas.
8. **Evaluación al acabar la J41**, sabiendo que nueve jornadas pueden no bastar para
   demostrar nada.

Límite que se dice tal cual: no abrir las cuotas es comprobable por la hora del
registro, pero nadie «desconoce» quién es el grande y la prensa del ojeo también habla
de favoritos. La columna es independiente de las cuotas, no ciega.

**Añadido del 27/12/2026 (tres instrucciones de método, sin programar nada):**

- **Independencia entre los tres.** Marc, Claude y Codex cierran su columna sin conocer
  la de los otros. Orden: 1) Marc, 2) Claude, 3) Codex, 4) web y cuotas, 5) comparar
  coincidencias y discrepancias, 6) debatir dónde van fijos, dobles y triples,
  7) registrar la decisión, 8) evaluar todas las versiones al terminar. En la práctica:
  - Mi columna se guarda ANTES de que Marc escriba la suya o pegue la de Codex en el
    chat. Si llegan antes, lo digo: mi columna ya no es independiente y se anota así.
  - El repositorio es público y Codex lo lee: hasta que las tres columnas estén
    cerradas NO se sube nada de esa jornada que lleve signos míos (la columna, los
    `--signos` y los `--pronostico` de las observaciones). Se guarda y se hace el commit
    en local, con su hora, y se sube cuando Marc diga que las tres están cerradas. Los
    hechos del ojeo sin signo (bajas, banquillos, calendario) sí se pueden subir.
- **Convicción de fútbol por signo, de 1 a 5 estrellas,** independiente de las cuotas:
  5 muy convencido, 4 bastante, 3 pronóstico razonable, 2 muchas dudas, 1 corazonada
  arriesgada. Va en el `--motivo` de la columna, partido a partido (`1:1(4) 2:X(2) ...`),
  y al cierre se cuenta el acierto por nivel de estrellas.
- **La pregunta incómoda,** contestada por cada uno antes del cierre: «¿qué resultado
  creo que va a producirse aunque casi nadie lo espere, y por qué?». Se guarda con
  `observar <partido> "..." --pronostico profunda --confianza ...`. Se puede contestar
  «ninguno» (se anota en el `--motivo` de la columna): no se fabrican sorpresas.

**Las diez preguntas de fútbol (28/12/2026).** Antes de poner el signo de la columna, en
CADA uno de los 14 partidos y no solo en los que huelen a sorpresa:

1. ¿Quién necesita más ganar?
2. ¿A quién le sirve empatar?
3. ¿Qué ambiente hay en cada vestuario?
4. ¿Cómo llega de ánimo cada equipo?
5. ¿Qué entrenador puede plantear mejor este cruce?
6. ¿Qué estilo de juego puede neutralizar al favorito?
7. ¿Cuánto pesa de verdad cada ausencia?
8. ¿Qué partido juega después cada equipo?
9. ¿Cómo sería el partido si marca primero el menos favorito?
10. ¿Qué estamos pasando por alto porque todos dan por ganador al mismo?

Tres cautelas, para que esto no sea contar cuentos:
- Cada respuesta lleva su fuente; lo que no se pueda comprobar (ambiente, ánimo) se
  escribe como «sin verificar» o se deja en blanco. No se inventa relato.
- Las preguntas valen igual cuando la respuesta favorece al favorito: también se anota.
- Una circunstancia no es una regla (colista que reacciona, grande que rota, interino,
  empate que sirve a los dos): se investiga en ese partido, no se aplica en automático.
  Lo medido hasta el 28/12: las lecturas de fútbol anotadas antes del cierre han salido
  más o menos lo que decían las cuotas (13 nombradas fuera en tres jornadas, salieron 3
  con 3,5 esperadas). El experimento de la J33 a la J41 es para ver si eso cambia.

**El guion del partido y la doble comprobación (28/12/2026).** De las diez preguntas
sale, en dos o tres frases y antes de mirar una cuota, cómo creo que va a transcurrir
cada partido, y de ahí el signo con sus estrellas. Se escribe en términos que luego se
puedan comprobar: quién tendrá el balón, quién marca primero, si será de pocos o muchos
goles y qué pasa si llega igualado al tramo final. Va en la observación del partido
(`--tipo lectura_de_futbol`). Al cierre se miran DOS cosas por separado, con la crónica
y las estadísticas de ESPN (posesión, tiros, minuto de los goles):
- si acerté el resultado;
- si acerté la lectura del partido.
Se puede acertar el signo habiendo leído mal el partido y fallarlo habiéndolo leído
bien: se anotan las dos cosas. Lo que el guion diga y no se pueda comprobar después
(ambiente, intención) no cuenta como acierto de lectura.

Criterio propio: la columna de fútbol es de cada uno. No se copia la intuición de Marc
ni se le da la razón por sistema: si hay argumentos de fútbol para llevarle la
contraria, se le lleva y se registra. No se prometen aciertos de más ni se dan cifras
de cuánto es azar: eso es lo que el experimento tiene que medir.

La «memoria futbolística» de la web (partidos parecidos y cuántas veces acertó la
lectura) es desarrollo: queda para después de la J41. Mientras, la memoria son las
observaciones y las columnas guardadas con su resultado.

Durante estas jornadas no se piden ni se hacen más desarrollos: lo que se comprueba es
si la lectura de fútbol aporta algo que las matemáticas no captan, sin gastar más.
Dato que Codex quiere ver al final: cuántas veces la primera intuición de Marc mejora a
todas las recomendaciones posteriores.

## Repositorio

Todo esto vive en `C:\Users\marcr\1X2` (repo QuiniHub/1X2, publicado en
https://quinihub.github.io/1X2/). Si no se está ya en ese directorio, situarse ahí
antes de leer nada -las rutas de abajo son relativas a esa raíz.

## Las siete reglas que no se discuten

1. **El mercado manda en la probabilidad.** El motor mezcla su número con el mercado
   de Losilla con un peso mínimo de 0,85 (`PESO_MERCADO_MANDA` en
   `motor_prediccion_quiniela.py`). No rebatir una probabilidad con narrativa: lo que
   se decide a mano es QUÉ SE CUBRE, no cuánto vale cada signo.
2. **La predicción se congela al cierre.** Desde el primer partido de la jornada, la
   foto buena es `data/backtesting/pre_cierre/jornada_N.json` (campo `prediccion`).
   `data/predicciones/jornada_N.json` y `ultima_prediccion.json` se regeneran después
   y solo se usan ANTES del primer partido.
3. **Una jornada no se identifica por su número.** La numeración se reinicia cada
   temporada (a mediados de agosto). Siempre se comprueba la fecha (Paso 2).
4. **La estructura del optimizador es la base del boleto** (`optimizador_boleto` en la
   predicción). Se parte de ahí y se ajusta con fútbol, no al revés.
5. **Lo que se nombra con señal, se cubre.** Prohibido "lo avisamos y no lo cubrimos".
6. **Fútbol primero.** A Marc se le habla de fútbol; los porcentajes son cuaderno
   interno y solo salen si él los pide, o en una línea al final.
7. **Nunca se ejecuta la apuesta.** Jugar dinero real lo hace siempre Marc.

## Paso 1: cargar lo ya aprendido (memoria)

Antes de mirar un solo partido, leer la memoria persistente en
`C:\Users\marcr\.claude\projects\C--Users-marcr-1X2\memory\`:

- `MEMORY.md` -el índice; dice qué hay y por qué importa cada archivo.
- `project_state.md` -estado del proyecto y jornada activa a fecha de la última sesión
  (lo más reciente está arriba).
- `feedback_metodo_prediccion_manual.md` -las reglas aprendidas con aciertos y fallos
  reales (incluye los compromisos de la última milla 12 -> 13 y dónde va el 4º doble).
- `feedback_cubrir_lo_que_se_nombra.md`, `feedback_sorpresa_nombrada.md`,
  `feedback_rachas_casa_fuera.md`, `feedback_futbol_primero.md`,
  `feedback_impacto_fallo_temprano.md` -las reglas de Marc que gobiernan los Pasos 3 a 5.
- `project_protocolo_bote.md` -presupuesto según el bote (Paso 4.5).
- `reference_jornadas_europeas.md` -solo si la jornada trae Champions o Europa League.
- `feedback_metodo_auditoria.md`, `feedback_no_pagar_mas.md`, `user_profile.md` -por
  si afectan a esta jornada concreta.

En el repo: `CUADERNO_OJEADOR.md` (la lectura futbolística de cada jornada) y
`DECISION_LOG.md` (el porqué técnico), por si hay algo reciente que la memoria no
haya resumido todavía.

## Paso 2: identificar la jornada POR FECHA y leer lo que dice el motor

**No abrir `data/jornadas/jornada_N.json` "con el número que toque" sin comprobar la
fecha.** En `data/jornadas/` conviven las J1-J27 de la temporada 26/27 con las J28-J76
de la 25/26; cuando la jornada real llegue a la 28, su fichero será todavía el de
diciembre de 2025 hasta que el pipeline lo sobrescriba. Es el error que más veces se
ha repetido en este proyecto.

Cómo hacerlo bien (módulo común `cronologia_jornadas.py`, solo lectura, sin red):

```
python -c "import cronologia_jornadas as cj; a=cj.jornada_en_curso_o_proxima(); c=cj.ultima_jornada_cerrada(); print('activa', a['numero'], a['fecha'], a['temporada']); print('ultima cerrada', c['numero'], c['fecha'], c['temporada'])"
```

- La jornada activa es la que devuelve `jornada_en_curso_o_proxima()`; la última
  jugada, `ultima_jornada_cerrada()`. Las dos por fecha real, nunca por número.
- Antes de usar cualquier `jornada_N.json`, mirar que la fecha de sus partidos es de
  ESTA semana y de la temporada actual. Si la fecha es de otra temporada, ese fichero
  no es la jornada que se está analizando: parar y decirlo.
- Para saber qué se dijo antes del cierre de una jornada ya empezada o cerrada:
  `cj.prediccion_del_cierre(N)` (devuelve la foto pre-cierre solo si es de la misma
  jornada real). No leer `data/predicciones/jornada_N.json` para eso.

Con la jornada confirmada, leer `data/predicciones/ultima_prediccion.json`:

- Comprobar que su `jornada` es la activa y que `generado_en` es reciente.
- **Si la jornada ya ha empezado**, la predicción está congelada (banda de candado en
  la web): es la foto del cierre y ya no se rehace el boleto. Losilla pasa a la
  jornada siguiente en cuanto arranca la actual; unas probabilidades planas (todo
  alrededor del 33%) significan que el motor se quedó sin mercado, no que los partidos
  estén igualados. En ese caso no analizar sobre esos números: avisar a Marc.
- Por partido: `probabilidades` (ya mezcladas con el mercado al 0,85),
  `mercado_losilla`, `signo_final`, `tipo`, `calidad_datos`.
- Bloques de decisión, todos en la misma predicción:
  - `optimizador_boleto` -**la base del boleto**: `signos` (los 14), `triples`,
    `dobles`, `columnas`, `coste_eur`, `alternativas_por_presupuesto` y
    `lectura_contra_masa`. Objetivo publicado: llegar a 13 o más.
  - `sorpresa_nombrada` -la sorpresa que el módulo nombra esta jornada (franja
    20-33%), con sus `senales` y si ya está `cubierta_por_boleto`.
  - `favoritos_en_riesgo`, `radar_tormenta`, `tercero_valor`, `valiente`,
    `columna_valiente` -módulos en sombra: son avisos para leer, no órdenes.
  - `elige8_ev` y `elige8_modos` -la calculadora del Elige 8 (Paso 4.6).
  - `boleto_ev_premio` -lectura del premio esperado; orienta, no decide.
- `data/memoria_ia/porcentajes_lae/<temporada>/jornada_N.json` -lo que juega la masa.
  La masa es el PRECIO de un acierto, nunca el motivo de un signo.

## Paso 3: cruzar contra la realidad de ahora mismo

El motor no tiene ojos fuera de su propio pipeline -el valor de este paso es traerle
lo que a él se le escapa.

**3.1 Tabla de rachas en casa y fuera (obligatoria, regla de Marc 26/11).** Para cada
partido de Primera y Segunda, con `data/calendario_primera.json` y
`data/calendario_segunda.json`: los últimos 5 partidos del local EN CASA y los
últimos 5 del visitante FUERA (puntos por partido y resultados). Cómo se lee:

- Favorito local claro (55% o más) que viene sumando 2,2 puntos o más por partido en
  casa: es el fijo más seguro de la jornada, más de lo que dice el mercado. **No se
  gasta cobertura en él.**
- Una gran racha FUERA del visitante NO es señal de sorpresa (medido: no añade nada
  sobre las cuotas; las rachas fuera regresan).
- Un favorito local en mala racha en casa no cae más de lo que ya dicen las cuotas:
  por sí solo no justifica un doble.

**3.2 Lo demás:**

- `data/clasificaciones_oficiales.json` y `data/memoria_ia/contexto_competitivo.json`
  -clasificación real y qué se juega cada equipo.
- `data/memoria_ia/ceses_actuales.json` (banquillos nuevos) y las fuentes de lesiones
  ya conectadas (LaLiga 1ª/2ª).
- WebSearch de noticias de los equipos de esta jornada: bajas de última hora,
  sanciones, convocatorias, rotaciones por partido europeo entre semana.
- En jornada europea, las señales previas de `reference_jornadas_europeas.md`
  (rotación y bajas, rival en racha, favorito que rinde mal en Europa, césped
  artificial). En Champions la X sale bastante menos que en Liga.
- Abrir la web en vivo con el Browser pane en https://quinihub.github.io/1X2/ y mirar
  qué está mostrando de verdad. Desde el 22/12/2026 la portada es la de tres columnas
  (Mi boleto, Análisis, Resultados, Aprendizaje); la web anterior, con Predicción,
  Historial, Quinielas Jugadas, Liga 26/27 y Laboratorio, sigue en `/1X2/clasica.html`. No es opcional: ya se han encontrado bugs donde el JSON era correcto
  y la web no. Usar siempre la URL completa con `/1X2/`, y si parece cacheada, forzar
  recarga con un parámetro nuevo (`?_cb=<numero>`).

## Paso 4: decidir el boleto

1. **Punto de partida: la estructura del optimizador** (`optimizador_boleto.signos`)
   para el presupuesto que diga Marc (ver `alternativas_por_presupuesto`). Si Marc no
   ha dado presupuesto, es el base (Paso 4.5).
2. **Nombrar las sorpresas ANTES de cerrar.** Dos o tres por jornada, siempre en la
   franja del 20 al 30% (el tercer signo de un doble o el signo descartado de un
   fijo), nunca la de postal al 8%. Cada una con su señal futbolística: rival
   empatador, visitante que solo gana fuera, H2H adverso reciente en ese campo,
   banquillo nuevo, favorito en semana de tres partidos. Partir de la que ya nombra
   el bloque `sorpresa_nombrada` y de `favoritos_en_riesgo`.
3. **Cubrir lo que se nombra.** Todo signo nombrado con señal entra en el boleto como
   doble ANTES de poner ningún triple en un partido sin dueño. Orden del dinero: 1X
   en un gigante con señal, y después el triple en el sin dueño. Con un cuarto doble,
   mejor el 2 de un visitante despreciado al 20-25% que una X sobrejugada.
4. **Si el presupuesto no llega para cubrirlo, se dice AL SELLAR** ("la X del Arsenal
   queda fuera por dinero") y se elige a conciencia. Nunca se descubre en la
   retrospectiva.
5. **No gastar cobertura** en los fijos de casa del punto 3.1.
6. **La hora cuenta.** Fallar un fijo que se juega pronto baja el techo a 13 para toda
   la jornada: a lecturas parecidas, la cobertura va antes al partido del sábado
   temprano que al del domingo. Es una lectura manual; como bono automático en el
   motor se probó y se rechazó.
7. **No pelear con narrativa un partido igualado** (`calidad_datos: "baja"`): ahí ni
   el motor ni el análisis tienen ventaja, y desviarse sin motivo es de donde vinieron
   la mayoría de los fallos de las retrospectivas.
8. **Un solo boleto.** Marc no quiere carteras de dos boletos: lo que no cabe en una
   única estructura, no se juega.
9. **OBLIGATORIO antes de proponer cualquier boleto: pasarlo por el revisor.**
   `python revisar_boleto.py "<14 signos>" --apuestas N --presupuesto X --bote Y`
   Desde el 09/12/2026 el revisor da también el 13 o más del boleto directo, y con
   `--cubrir 7:X` dice qué signo saldría de otro partido para cubrir ese sin gastar más
   y si el 13 o más mejora o empeora. Cada vez que se proponga mover un doble o un
   triple, se le dice a Marc qué entra y qué sale.
   (y `--sorpresa P:signo` por cada sorpresa nombrada a mano). Aplica las reglas de
   `data/memoria_ia/reglas_boleto.json`, que son la fuente única de lo aprendido con
   Marc. Cada aviso ALTO se corrige o se le explica a Marc en voz alta por qué se deja.
   Regla nueva que salga de una jornada = entrada nueva en ese fichero (con su dato y
   su comprobación en el revisor), no solo una línea en el cuaderno. Origen: Marc,
   27/11/2026, "se anota y no se aplica".

   Desde el 23/12/2026 el revisor lista además los FIJOS del boleto, los expuestos primero
   (signo por debajo del 45 %, favorito fuera o partido sin dueño), con lo que dejan fuera y
   el cambio al mismo precio que los protege. La R13 avisa igual de un 1, una X o un 2 fijo
   por debajo del 45 %: la X fija no tiene riesgo propio (3 de 12 con 3,4 esperadas). Los
   fijos expuestos se le leen a Marc; no están prohibidos.

10. **El pleno al 15 sale de la tabla de Losilla, no de la intuición.** Marcador más
    probable según `data/memoria_ia/fuente_losilla.json` → `probabilidades.pleno_al_15`
    → `fuentes_detalle.real` (goles 0/1/2/M de cada equipo). Solo se cambia con un
    motivo de fútbol dicho en voz alta, y diciendo cuánto vale cada marcador. Origen:
    J29 (11/12/2026), propuse 2-0 sin motivo cuando la tabla daba M-0 cuatro veces más
    probable; Marc lo vio ("me chirría el pleno").

11. **Cuando Marc elige boleto, se registra ANTES del cierre lo que deja fuera:**
    `python decisiones_boleto.py registrar "<14 signos>" --pleno M-0 --elige8 1,3,...
    --nota '6:X:motivo de fútbol|fuente|tipo'` (una `--nota` por signo nombrado a mano, esté
    dentro o fuera del boleto; tipo: baja, rotacion, corazonada, lectura_de_futbol). También
    guarda el boleto de solo cuotas con la misma estructura y en qué se aparta el real.
    Añadir un `--fuera 'partido:signo:presupuesto'` o `--fuera 'partido:signo:criterio:por qué'` por cada
    lectura guardada (observación, nota o sorpresa de la web) que el boleto NO cubre: el registro lista las que
    faltan por declarar (FALTA DECLARAR) y se repite hasta que no quede ninguna. Sin eso, al cierre no se puede
    separar lo que quedó fuera por dinero de lo que se descartó.
    Guarda cuotas, lo nombrado con su motivo y fuente, y el cambio al mismo precio que
    lo habría cubierto. Tras el cierre se niega: un registro posterior no mide nada. Si
    Marc cambia el boleto antes de sellar, se vuelve a lanzar.

    **Antes, cada hecho que se ve en el ojeo se guarda como observación, vaya o no al boleto**
    (16/12/2026): `python decisiones_boleto.py observar 3 "qué se vio" --fuente "..."
    --equipo visitante --tipo rotacion --rotacion anunciada --signos 1X --hora <ISO con zona>`.
    Si una fuente confirma que un jugador que faltó el último partido SÍ está disponible, se guarda
    con `--equipo local --tipo baja --disponible "Nombre Apellido"` (23/12/2026): el contexto deja
    de contarlo como ausencia y enseña las dos evidencias.
    Estados: `anunciada`, `confirmada_en_el_once`, `continuidad_confirmada`, `desconocida`.
    Guardar también la continuidad y lo que no sugiere ningún signo: sin esos casos no hay
    con qué comparar. Las selecciones propias para el pronóstico de sorpresas se guardan igual,
    añadiendo `--pronostico x|sorpresa|favorito_dudoso|x_fija|profunda --confianza alta|media|baja`
    (hasta tres X y tres sorpresas; si no se ve nada, no se guarda nada: abstenerse cuenta).
    `registrar` copia las observaciones junto al boleto. El once oficial sale
    tras el cierre en casi todos los partidos: se puede guardar hasta que empiece cada uno
    (queda como `antes_del_partido`). Después, solo `--historica --evidencia "..."`, que no mide.

    **Cada boleto que se maneje se guarda como alternativa, y antes de sellar se mira la lista
    entera de intercambios** (22/12/2026, J31: el intercambio que daba el 14 estaba en la lista
    y dos boletos descartados lo llevaban; nadie los miró):
    - `python decisiones_boleto.py alternativa "<14 signos>" --autor marc|claude|codex|web|revisor
      --motivo "..." [--recomendada]`. Una sola recomendada por autor antes del cierre: solo esa
      cuenta en su histórico. El autor del asistente es siempre `claude`, sea cual sea el modelo.
    - `python decisiones_boleto.py intercambios "<14 signos>" --elige8 1,2,...` enseña los diez
      primeros intercambios al mismo precio con las observaciones a favor y en contra y el
      aviso si mueven el coste del Elige 8. El revisor ya enseña los cinco que más suben el 14.
      Los marcados CANDIDATO A REVISION (suben el 14 y hay una observación a favor del signo que
      entra) se le leen a Marc uno a uno antes de sellar, con lo que va en contra.
    - El primero de la lista no es una orden: en la J31 el primero hacía 12 y el tercero 14.
    - El boleto FINAL que selle Marc pasa por el revisor y por `registrar` aunque queden minutos.

12. **Al entregar un boleto se dicen TODOS los empates que deja fuera, no solo los
    nombrados.** Cada doble 12 deja fuera una X: se lista con su porcentaje, junto a
    cuántas X cubre el boleto en total, y se relaya el aviso R09 del revisor tal cual.
    Origen: J29 (11/12/2026), entregué un boleto con los tres dobles en 12 diciendo solo
    las dos X nombradas; Marc tuvo que añadir las de Córdoba–Castellón y Espanyol F–Sevilla F.

El listón de diseño es el 13 o más: lo que recupera dinero. El "entrar en premio" con
10 u 11 no se usa como argumento.

## Paso 4.5: presupuesto y protocolo de bote

Mirar primero el bote que publica LAE (la cifra "un único acertante puede ganar").

- Sin bote, presupuesto base: lo que Marc diga esa semana (la referencia acordada
  es de 27 a 40 EUR; hay semanas de 18).
- Bote de 2 millones o más: referencia de unos 108 EUR. Bote de 4 millones o más:
  referencia de unos 180 EUR.
- El dinero extra compra COBERTURA DE SEÑALES (las sorpresas nombradas, las X con
  señal, los partidos de caos), jamás más favoritos.
- Es una referencia para la conversación, no una regla que se imponga: se cita el
  dato y decide Marc. Y siempre dentro de UN boleto.

`boleto_millonario` sigue existiendo en la predicción como lectura "a por la
sorpresa" (señal solo de LaLiga y Segunda; con `total_cambios: 0` no hay nada que
contar). Ya no es la alternativa principal: se menciona solo si trae un cambio con
evidencia real que no esté ya entre las sorpresas nombradas.

## Paso 4.6: Elige 8, solo como calculadora

El Elige 8 no participa del bote y solo paga el 8 de 8; el jueves de jornada europea
ha pagado unos 2 EUR. Por eso:

- `elige8_ev` y `elige8_modos` son una CALCULADORA informativa: dicen cuánto cuesta y
  qué cabría esperar de cada regla. No son una recomendación de jugarlo. Si
  `bandera_recomendado_publicable` es falso o `alguna_recomendada` es falso, se dice
  tal cual y no se empuja.
- Jugarlo o no lo decide Marc. Si lo juega, siempre modesto, y antes de darlo por
  bueno se cruzan los 8 partidos elegidos con los avisos del Paso 3 y con las
  sorpresas nombradas: si un partido elegido tiene aviso, se le dice a Marc ANTES de
  confirmar (no se excluye en automático; se decide sabiéndolo). Si ninguno lo
  tiene, se dice también.
- Recordar que cada doble o triple DENTRO de los 8 elegidos multiplica el coste del
  Elige 8.

## Paso 4.7: pedir la corazonada de Marc

Antes de cerrar un partido igualado, o cualquier sorpresa nombrada, preguntar a Marc
qué ve él -primera pregunta: "¿qué viste?"-, sin esperar a que lo saque por su cuenta.
Si su corazonada choca con el dato, no se le rebate con un porcentaje: se discute como
fútbol y cuenta como una entrada real en la decisión. Caso fundacional (J76, 07/08):
Marc propuso dos veces un signo, se le convenció dos veces con datos de que no, y
salió su signo. Esto no autoriza a Claude a inventarse una narrativa sobre la marcha:
la corazonada de quien lleva décadas viendo fútbol es evidencia; la ocurrencia del
momento, no.

## Paso 5: presentar la recomendación (fútbol primero)

Sin tablas de porcentajes. El orden es este:

```
JORNADA <N> (<fechas>) -bote <cifra o "sin bote"> -cierra <día y hora>

Cómo viene la jornada: <3 o 4 frases de fútbol: qué partidos tienen dueño, cuáles
no, qué equipo llega tocado y por qué>

Las sorpresas que nombro:
1. P<n> <local>-<visitante>, <signo>: <la señal, en fútbol>  -> CUBIERTA con <1X / X2 / triple>
2. P<n> ...                                                   -> CUBIERTA con ...
3. P<n> ...                                                   -> FUERA POR DINERO (lo decido ahora, no después)

Los fijos de casa que no toco: P<n> <equipo> (<racha en casa en una frase>), ...

Boleto (<T> triples + <D> dobles, <columnas> columnas, <coste> EUR):
P1 <local>-<visitante>: <signos>
...
P14 ...
Pleno al 15: <marcador>

Respecto a la estructura del optimizador: <"igual" o qué cambio y por qué, en fútbol>

Elige 8: <"no lo aconsejo esta semana" / "si lo quieres jugar: P.., coste .., y
P<n> tiene este aviso">

¿Qué ves tú en <los 2 o 3 partidos abiertos>?
```

Los números (probabilidad de 13 o más, masa, premio esperado) se dan solo si Marc los
pide, o en una única línea final. La tabla de rachas del Paso 3.1 es trabajo interno:
se enseña si la pide; lo que se le cuenta es lo que significa.

## Regla dura: nunca ejecutar la apuesta de verdad

Esto es una recomendación para que Marc decida. Jugar dinero real es una acción que
SIEMPRE hace él manualmente -nunca ejecutarla ni dar a entender que ya está jugada.
Si Marc confirma después (normalmente con una captura del boleto real) que la jugó,
entonces sí: añadir la entrada a `data/quinielas_jugadas.json` con
`"origen": "confirmado_por_marc_en_chat"`, con el mismo formato que las anteriores, y
anotar en ella las sorpresas nombradas y cuáles quedaron cubiertas.

## Paso 6: cuando una jornada ya jugada cierra

- Confirmar por FECHA que el `jornada_N.json` que se lee es el de la jornada jugada
  (Paso 2), y comparar lo jugado (`data/quinielas_jugadas.json`) con `signo_oficial`.
- Lo que "dijo el sistema" es la foto pre-cierre (`cj.prediccion_del_cierre(N)`), no
  el fichero de `data/predicciones/`, que se reescribe después.
- La retrospectiva habla claro: si cayó algo nombrado y sin cubrir, es "vista y no
  pagada" y cuenta como error de método propio. Prohibido "ningún dato lo daba". Solo
  si todo lo nombrado estaba cubierto y cayó otra cosa fue una sorpresa de verdad.
- **Cada fallo, en su tipo (desde la J32, 23/12/2026).** Tras `python decisiones_boleto.py marcador`, leer en
  `data/memoria_ia/marcador_decisiones.json` los `fallos` de la jornada y contarle a Marc cada uno por separado:
  error de predicción, colocación de coberturas, decisión condicionada por el presupuesto o resultado sin
  evidencia previa. De cada uno, qué se sabía antes del cierre (`sabiamos`) y qué habría costado cubrirlo
  (`sacrificio`: qué signo salía, de qué partido, y si ese signo salió). No mezclar los cuatro tipos en una frase.
- No se fuerza ningún empate ni ninguna sorpresa por jornada, y una X fija se valora como cualquier otro fijo:
  por su probabilidad, sin penalización por ser una X.
- Tras una jornada loca no se toca nada del motor: se anota y se sigue.
- Si se mide algo con las fotos pre-cierre: las de J9, J15 y J21 de la 26/27 llevan el
  mercado de la jornada anterior y se excluyen (`estudio_recalibracion.cargar()`).
- Apuntar `premio_eur` (0 si no hubo), los aciertos, y actualizar la memoria:
  `project_state.md`, `feedback_metodo_prediccion_manual.md` si se confirma o corrige
  una regla, `CUADERNO_OJEADOR.md` con el porqué futbolero, y
  `data/memoria_ia/memoria_socio.json` (alimenta el chat de la web; máximo 2.600
  caracteres en el bloque del chat).

## Nota sobre cómo se invoca esto

Este skill debe funcionar igual si Marc lo escribe a mano un sábado por la mañana en
un chat recién abierto que si lo dispara una tarea programada sin que él esté
delante. En ambos casos, empezar SIEMPRE por el Paso 1 -no asumir que se conoce el
contexto por una conversación anterior. En una ejecución sin Marc delante no se le
puede preguntar la corazonada: se deja escrita la pregunta al final del informe. Lo
único que nunca cambia: la decisión de jugar dinero real es siempre de Marc.
