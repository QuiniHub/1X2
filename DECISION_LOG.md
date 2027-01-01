# Registro de decisiones — Quiniela IA (1X2)

Por qué se tomaron las decisiones técnicas importantes de este proyecto. El objetivo
de este archivo es que el motivo quede en el propio repositorio, no solo en la
memoria de una sesión de IA concreta — para que si alguien (o alguna sesión futura)
lee el código y algo le parece raro o "mejorable", compruebe aquí primero si ya se
decidió así a propósito antes de cambiarlo.

Formato: fecha, qué se decidió, por qué. Entradas nuevas siempre al final.

---

### 2026-07-03/04 — Los scripts que "parcheaban" el motor por regex quedaron eliminados

Había ~7 scripts (`aplicar_patrones_motor.py`, `reforzar_patrones_motor.py`, etc.)
que reescribían con regex el código fuente de `motor_prediccion_quiniela.py` o de
`index.html` en cada ejecución del pipeline, en vez de tener el cambio ya
permanente en el archivo. Se verificó uno a uno que lo que aplicaban ya vivía de
forma permanente en el motor (por eso ya no hacían nada real) antes de borrarlos.
**Por qué importa:** si en el futuro un script vuelve a "auto-parchear" otro
archivo de código en cada run, es una señal de alarma — ese patrón ya causó
confusión y se decidió activamente evitarlo.

### 2026-07-04 — El `>` en `evaluar_descenso()` es correcto, no un bug

`generar_contexto_competitivo.py`: `salvado = equipo["puntos"] > equipo_descenso["maximo_puntos"]`.
Un script ya borrado proponía cambiarlo a `>=`. Se confirmó que `>` es correcto
por consistencia interna del propio archivo: la lógica de título de liga ya
distingue `>` (matemáticamente garantizado) de `>=` (depende de desempates, no
garantiza nada). Empatar a puntos con el equipo de descenso NO salva a nadie
automáticamente.
**Por qué importa:** parece "obviamente" un `>=` a primera vista. No lo cambies
sin releer esto.

### 2026-07-04 — Se quitaron las comprobaciones hardcodeadas de Oviedo/Racing/Deportivo

`control_calidad_actualizacion.py` tenía afirmaciones fijas sobre cómo terminó la
temporada 2025/26 (quién subió/bajó), sin guarda de fecha. Iban a marcar "crítico"
falso en cuanto arrancara la Liga 26/27 con esos mismos equipos ya en otra
categoría.
**Por qué importa:** cualquier comprobación que dé por hecho "quién juega dónde
esta temporada" caduca solo. Si se necesita algo así, debe llevar guarda de
fecha/temporada, no ser permanente.

### 2026-07-04 — El precio real de la Quiniela es 0.75€/apuesta (no 1.50€)

`motor_prediccion_quiniela.py` y `aplicar_elige8_seguro.py` tenían
`PRECIO_APUESTA = 1.50`, pero el precio real de La Quiniela LAE es 0.75€ por
apuesta/columna (mínimo 2 apuestas = 1.50€). `alinear_boleto_con_analisis.py` ya
tenía el valor correcto desde antes — como varios scripts escriben el coste en
distintos momentos del pipeline, el número final mostrado dependía de cuál
hubiera corrido último. Corregido en los 3 sitios + `index.html`, usando siempre
`max(apuestas * 0.75, 1.50)` (0.75€/apuesta con suelo de 1.50€ mínimo).
**Por qué importa:** si alguna vez el coste mostrado no cuadra con 0.75€/apuesta,
es un regreso de este mismo bug, no un cambio de precio real.

### 2026-07-04 — Al cambiar una constante con datos ya comprometidos en git, el pipeline se puede autobloquear

El workflow ejecuta "Ejecutar pruebas" ANTES de "Actualizar datos" en el mismo
job. Si un test empieza a exigir un valor nuevo (p. ej. el precio de arriba) pero
el dato ya guardado en el repo se generó con el valor viejo, el test falla en
cada ejecución programada — y como nunca llega al paso que regeneraría ese dato,
el pipeline queda bloqueado indefinidamente, no solo una vez.
**Regla:** antes de cambiar una constante usada en un test de calidad, comprobar
si el dato real ya en git pasaría el test nuevo. Si no, corregir el dato VIVO
(nunca el histórico/inmutable) en el mismo cambio que el código.

### 2026-07-04 — Los snapshots de `data/backtesting/pre_cierre/*.json` nunca se tocan a toro pasado

Están marcados `"inmutable": true` a propósito: sirven para comparar honestamente
qué predijo el motor ANTES de saber el resultado, tal cual pasó en su momento.
Cuando se corrigió el bug de precio de arriba, esos snapshots se quedaron con el
precio viejo (216€ en vez de 108€) — y se dejaron así aposta, en vez de
"corregirlos" con el precio nuevo.
**Por qué importa:** reescribir un snapshot inmutable para que cuadre con un fix
posterior sería revisionismo — perdería el sentido de tener snapshots honestos.
Si algún día hace falta re-evaluar backtesting con el precio correcto, se hace en
un cálculo aparte, sin tocar el archivo original.

### 2026-07-04 — El aprendizaje general del motor compara predicción vs realidad, no "lo jugado" vs realidad

`actualizar_aprendizaje_ia.py` (pesos dinámicos, patrones) siempre gradúa la
predicción CRUDA del motor contra el resultado real, no lo que el usuario haya
confirmado jugar. Esto es intencional, confirmado explícitamente por Marc: quiere
que el motor aprenda de sus propios aciertos/fallos/sorpresas para mejorar la
predicción en sí, independientemente de si alguna vez el usuario ajusta algo a
mano en modo Manual/Mixta.
**La única excepción real:** `ajustar_aprendizaje_elige8.py` sí usa
`data/quinielas_jugadas.json` (lo REALMENTE jugado) porque ahí se trata de dinero
real (premio cobrado/escapado), no de mejorar el modelo.
**Por qué importa:** no "arregles" esto para que use `quinielas_jugadas.json` en
todos los sitios — sería cambiar una decisión de diseño ya confirmada.

### 2026-07-04 — `data/quinielas_jugadas.json` es la pieza que faltaba para que todo el aprendizaje real funcionara

El botón "Confirmar quiniela jugada" llevaba tiempo sin guardar nada de verdad
(leía datos vía la API de GitHub, los reconstruía... y los tiraba). Se arregló
para que abra un Issue de GitHub prellenado con el payload exacto que ya procesa
`.github/workflows/importar-memoria-quinielas.yml` (guardado seguro, sin token en
el navegador). Esto desbloqueó una maquinaria de aprendizaje que ya estaba bien
construida (`construir_memoria_ia.py:analizar_nuestras_quinielas()` →
`construir_pesos_dinamicos()`) pero llevaba tiempo sin recibir datos reales.
**Por qué importa:** sin jugadas confirmadas de verdad en ese archivo, el
Elige 8 nunca aprende de lo realmente jugado, por muy bien construido que esté el
resto del sistema.

### 2026-07-04 — Los umbrales de muestra mínima (28 partidos, 100 partidos) son deliberados

`construir_pesos_dinamicos()` no ajusta pesos con menos de 28 partidos validados.
`calibrar_probabilidades.py` y `evaluar_valor_senales.py` no sacan conclusiones
con menos de 100 partidos evaluados. Son barreras a propósito para no
sobrerreaccionar a una sola jornada rara o a una racha corta.
**Por qué importa:** si un panel dice "sin muestra suficiente" no es un fallo del
sistema — es la protección funcionando. No bajar estos umbrales para "que salga
antes" un resultado.

### 2026-07-04 — El calendario de Liga 26/27 con resultados en vivo se aparcó a propósito

`data/calendario_1a_2627.json`/`calendario_2a_2627.json` es un snapshot estático
de un solo commit (1 jul 2026, cuando se publicó el sorteo oficial). No tiene
ningún campo de resultado ni script que lo actualice. Se investigó laliga.com
como posible fuente (JS-heavy, sin API pública gratuita conocida) y se descartó.
Decisión consciente de Marc: dejarlo así hasta que se acerque agosto 2026, ya que
hasta entonces no hay resultados reales que mostrar de todos modos.
**Por qué importa:** no es un bug sin arreglar, es una decisión de prioridad.

### 2026-07-04 — 2 scripts huérfanos y una referencia a rama muerta, eliminados

`actualizar_calendario.py` (parche manual de un resultado concreto, jornada 35
2025/26, ya superado) y `registrar_actualizacion_ok.py` (heartbeat de fin de
pipeline, nunca conectado) no tenían ninguna referencia externa en todo el repo
— confirmado con búsqueda exhaustiva antes de borrar. `ci-pr.yml` referenciaba la
rama `fix/invisible-stability`, ya borrada hace tiempo.

### 2026-07-04 — Comparativa con Rastipunk/Quiniela-Platform (Picks4All): no es código reutilizable

Es una plataforma social de quinielas entre amigos (pagos, multi-idioma, sin IA
predictiva) — un producto distinto al nuestro, no comparable directamente.
Licencia propietaria ("all rights reserved... educational purposes only"): nada
de su código puede copiarse. Se aprovechó solo una idea de formato (este mismo
archivo) y se verificó una lección suya (versionado de resultados / bloqueo de
fase ante correcciones) contra nuestro `aplicar_correcciones_resultados.py` — ya
estamos cubiertos (dejamos rastro con `corregido_en`/`correccion_motivo` y el
script corre antes que el aprendizaje en cada pasada del pipeline).

### 2026-07-06 -- El Historial llevaba semanas mostrando aciertos y premios equivocados

Marc reporto que la jornada 70 mostraba 9 aciertos/0e cuando en realidad fueron
12 aciertos/41,90e. La causa raiz: calcular_premios.py ya tenia la logica para
priorizar data/quinielas_jugadas.json (lo realmente jugado) sobre la
prediccion cruda del motor, pero main() nunca recalculaba un registro ya
existente si tenia los 14 partidos completos, sin importar de que fuente
habia salido. Si un registro se calculo ANTES de que la jugada real llegara a
quinielas_jugadas.json (el orden temporal real en casi todas las jornadas
59-70), se quedaba protegido para siempre con el dato equivocado. Este mismo
bug ya se habia arreglado una vez a mano el 29 de junio (commit e76264eba) y
habia regresado silenciosamente.
Fix: nuevo campo origen_prediccion en cada registro + funcion
puede_mejorarse_con_jugada_real() que fuerza el recalculo cuando el registro
existente no viene de la jugada real aunque esta ya exista. Autocurativo: si
vuelve a pasar, se corrige solo en la siguiente ejecucion.

### 2026-07-06 -- El calculo multicolumna necesita limites de plausibilidad, y el Pleno al 15 necesita uno distinto al resto

Al arreglar lo anterior, la jornada 70 paso a mostrar un premio de
244.034,14e (disparate). Causa: buscar_tabla_premios_loteriaanta() considera
"premio de la categoria 12" a cualquier fila de tabla que contuviera el
digito "12" en cualquier parte de una pagina con muchas tablas no
relacionadas. La combinatoria multicolumna (correcta) multiplicaba ese numero
erroneo por el numero de columnas ganadoras, amplificando el error.

Verificacion real: Marc mostro el escrutinio oficial de eduardolosilla.es
para la jornada 70 (15:17.119,56e 14:3.043,48e 13:63,17e 12:8,77e 11:2,03e
10:0,00e). Con la distribucion real del boleto (30 columnas a 10 aciertos, 12
a 11, 2 a 12): 30x0 + 12x2,03 + 2x8,77 = 41,90e exacto -- confirma que la
matematica combinatoria multicolumna siempre fue correcta; el problema era
solo la fuente de precios.

Fixes: buscar_premio_losilla() usaba una URL equivocada desde siempre (le
faltaba /ayudas/); nueva buscar_tabla_premios_losilla() como fuente principal
(loteriaanta.com de respaldo); fila_contiene_categoria() comparaba etiquetas
numericas ("11") como simple subcadena sin limites de palabra -"11" coincidia
dentro de "17.119,56"- (detectado porque los tests nuevos fallaron en CI
contra la tabla real); limite de plausibilidad por categoria (5.000e)
separado para la categoria 15 (3.000.000e, es un bote acumulable que puede
ser legitimamente mucho mayor). Limite del total subido de 20.000e a 500.000e
por la misma razon.
Por que importa: cualquier limite de plausibilidad sobre datos scrapeados
debe revisarse contra casos reales conocidos antes de darlo por bueno -un
limite "razonable" a ojo puede rechazar un premio legitimo tan facil como
aceptar uno absurdo.

### 2026-07-06 -- Jornada 71: sin jugada real confirmada, Marc la dio directamente en el chat

A diferencia de las jornadas 59-70 (ya en quinielas_jugadas.json), la 71
nunca se confirmo (ni boton ni Issue de GitHub). Marc dio los 14 signos de
memoria en el chat; se verificaron a mano contra data/jornadas/jornada_71.json
antes de guardarlos (10 aciertos, coincide con lo que recordaba) y se
anadieron directamente a data/quinielas_jugadas.json con origen
"confirmado_por_marc_en_chat" para distinguirlo del origen normal via Issue.

### 2026-07-06 -- Tercera colision en la extraccion de precios: la parte decimal de OTRA fila

Con los aciertos ya en 10, la jornada 71 seguia mostrando un premio de
8.132,10e en vez de 0,00e. Causa nueva y distinta a las dos anteriores:
extraer_premio_html() buscaba la categoria "10" con una regex de limites de
palabra sobre el TEXTO COMPLETO de cada fila. Esa regex evita que "10"
coincida dentro de un numero mayor como "110", pero no evita que coincida con
la parte decimal de un importe de OTRA fila: "8.132,10 e" (el premio real de
la categoria 14) tiene una coma antes del "10" y un espacio despues, asi que
el limite de palabra se cumple igual.

Verificacion real: escrutinio oficial de eduardolosilla.es para la jornada 71
(15:24.777,51e 14:8.132,10e 13:158,32e 12:17,09e 11:3,08e 10:0,00e
elige8:28,82e). Marc confirmo por chat: "en la 71 hemos hecho 10, 0 euros".

Fix: nueva primera_celda_es_categoria(celdas, aciertos), que compara SOLO la
primera celda <td>/<th> de la fila (la columna "Aciertos" de una tabla de
escrutinio bien formada) contra la categoria buscada, sin mirar el resto de
la fila. extraer_premio_html() la prueba primero, y solo si ninguna fila
cumple ese criterio estricto cae a los metodos antiguos (mas laxos, por
compatibilidad con tablas peor formadas). Esto evita de raiz cualquier
colision con importes de otras filas, sean subcadenas o partes decimales.

El registro ya guardado de la jornada 71 (con el 8.132,10e erroneo) no se
autocorrige solo: aciertos_confirmados=true y origen_prediccion ya apuntaba a
quinielas_jugadas.json, asi que el bucle principal lo trata como "protegido"
y "no mejorable" (el mecanismo de auto-sanado existente solo recalcula por
aciertos desactualizados o premios en estado "pendiente"/implausible-
multicolumna, no por un premio ya "resuelto" con una fuente que en su momento
parecia valida). Se corrigio el valor a mano en
data/premios/historial_premios.json (premio_eur: 0.0, fuente_premio:
"confirmado_usuario"), el mismo mecanismo ya usado en las jornadas 66 y 67
para bloquear un valor verificado y evitar que se vuelva a tocar.
Por que importa: un mecanismo de "proteccion contra recalculo" que solo mira
si el dato esta "completo" o "confirmado" puede proteger igual de bien un
valor correcto que uno incorrecto congelado antes de arreglar el bug que lo
genero -por eso siempre hay que revisar a mano los datos ya guardados tras
corregir un bug de extraccion, no solo confiar en que el proximo run los
arregle solo.

### 2026-07-06 -- Cuarta capa: el limite de plausibilidad de la categoria 14 tambien era demasiado bajo

Al desplegar el fix anterior, el propio test nuevo lo detecto en CI: con la
tabla real de la jornada 71, extraer_premio_html() encontraba bien el premio
real de la categoria 14 (8.132,10e, solo 13 acertantes a nivel nacional) pero
buscar_tabla_premios_losilla() lo descartaba por superar
PREMIO_CATEGORIA_MAXIMO_PLAUSIBLE (5.000e) -el mismo tipo de problema que ya
habiamos resuelto para la categoria 15, sin darnos cuenta de que tambien
afecta a la 14.

Motivo real: a diferencia del Pleno al 15 (que es un bote acumulable), la
categoria 14 no acumula, pero su premio tambien es el fondo semanal de esa
categoria repartido entre los acertantes -si una jornada tiene muy pocos
acertantes de 14 (13 en este caso), el premio por acertante puede dispararse
muy por encima de lo habitual sin que haya ningun error de extraccion.

Fix: nueva PREMIO_CATEGORIA_14_MAXIMO_PLAUSIBLE = 50.000e (10x el valor real
observado, con margen, y muy por debajo del limite de la categoria 15 y del
incidente original de 244.034e), gestionada junto con la de la categoria 15
en un diccionario LIMITES_POR_CATEGORIA en vez de un if/else especial.
Por que importa: un limite de plausibilidad "generico para todas menos la
15" asumia sin comprobarlo que solo el Pleno al 15 podia dispersarse por
pocos acertantes; los datos reales de la jornada 71 demuestran que esa
suposicion era incorrecta tambien para la categoria 14 -de nuevo, cualquier
limite heuristico necesita contrastarse con casos reales, no solo con la
intuicion de "esta categoria no deberia crecer tanto".

### 2026-07-06 -- Quinta capa: dos scripts distintos bloqueaban un premio "verificado a mano" con dos etiquetas distintas

Al desplegar los fixes anteriores y comprobar el resultado real en produccion,
la jornada 71 volvio a aparecer con fuente_premio="eduardolosilla" en vez de
"confirmado_usuario" (aunque, por suerte, con el importe correcto: 0,00e).
Causa: actualizar_aprendizaje_ia.py tambien escribe en
data/premios/historial_premios.json (con su propia estimacion, mucho mas
simple, basada en TABLA_PREMIOS_ESTIMADOS) y solo respetaba su propio
bloqueo, fuente_premio=="manual" -no reconocia "confirmado_usuario", el
bloqueo que usa calcular_premios.py para premios verificados a mano contra el
escrutinio oficial. Al ejecutarse en la misma tanda de automatizacion, este
script reemplazo el registro bloqueado por su propia estimacion (pendiente,
por tener dobles/triples), y calcular_premios.py, al ejecutarse despues,
volvio a recalcularlo el mismo dia -esta vez bien, porque el bug ya estaba
arreglado, pero sin la proteccion "no lo vuelvas a tocar nunca" que se le
habia puesto adrede.

Fix: nueva constante compartida FUENTES_PREMIO_PROTEGIDAS = ("manual",
"confirmado_usuario") en actualizar_aprendizaje_ia.py; debe_reemplazar_registro_premios()
y actualizar_historial_premios() ahora reconocen ambas etiquetas y conservan
la etiqueta original (no la fuerzan siempre a "manual").
Por que importa: dos scripts que escriben el mismo archivo de datos con dos
convenciones de "esto esta verificado, no lo toques" distintas es una trampa
silenciosa -funciona mientras la causa raiz este arreglada, pero en cuanto
vuelva a haber un bug de extraccion (o un valor que no se pueda re-derivar
automaticamente), el bloqueo manual desaparece sin ningun aviso. Cualquier
"flag de proteccion" nuevo debe revisarse en TODOS los sitios que escriben
ese mismo archivo, no solo en el script donde se origino la idea.

### 2026-07-07 -- Sexta capa: el mismo problema, pero con los ACIERTOS, no el premio

El fix anterior (FUENTES_PREMIO_PROTEGIDAS) solo protegia premio_eur/
fuente_premio/notas. En la siguiente tanda de automatizacion, la jornada 71
volvio a mostrar 13 aciertos en vez de 10 en la web (Marc lo vio directamente
en la pestaña Historial, con captura). Causa: actualizar_aprendizaje_ia.py
SIEMPRE reconstruye aciertos/fallos/boleto/detalle_partidos comparando la
prediccion CRUDA del motor contra el resultado real (13 aciertos, boleto
"1X1XX11X1111X1X21X1X21") -esto es intencional para el aprendizaje general
(ver la entrada del 2026-07-04 sobre "prediccion vs realidad, no lo jugado
vs realidad")-, pero lo escribe en el MISMO archivo y las MISMAS claves
(aciertos/boleto) que calcular_premios.py usa para los aciertos de la
quiniela REALMENTE jugada (10, boleto "1X21X22111X2X2112221"). El bloqueo de
premio protegia el importe pero dejaba pisar por completo los aciertos y el
boleto reales con los del motor.

Fix: nueva aciertos_verificados_con_jugada_real(actual), que devuelve True
si el registro ya tiene aciertos_confirmados=true o
fuente_aciertos=="quinielas_jugadas" (las mismas marcas que ya usa
calcular_premios.py). debe_reemplazar_registro_premios() ahora devuelve
False de entrada si esto es cierto -se salta el registro entero, ni premio
ni aciertos ni boleto-, tomando prioridad sobre el bloqueo de premio
"manual"/"confirmado_usuario" (que solo protege el importe, no los
aciertos). Se corrigio tambien el dato ya corrompido en
data/premios/historial_premios.json (jornada 71: aciertos 13->10, boleto y
detalle_partidos restaurados a los de la quiniela realmente jugada).
Por que importa: un "flag de proteccion" que protege un campo (premio) no
protege automaticamente los demas campos relacionados (aciertos, boleto) si
otro script los reconstruye por una via completamente distinta. Cada campo
compartido entre dos scripts con semanticas distintas necesita su propia
comprobacion explicita, revisada campo por campo -no basta con "ya arregle
el archivo la vez pasada".

### 2026-07-08 -- seleccionar_pleno15.py sustituia el Pleno al 15 por otro partido del boleto

Detectado al comparar a mano un pronostico de la jornada 72 con el que genero
el propio motor: el bloque `pleno15` de `data/predicciones/jornada_72.json`
tenia `num: 8, local: "Fredrikstad", visitante: "Lillestrøm"` -el partido 8
real- en vez del partido 15 (Sarpsborg 08 - Viking). Revisando jornadas
anteriores, el mismo patron aparecia en la 70 (num: 2) y la 71 (num: 9); solo
"acerto" por casualidad en la 65 y la 68.

Causa: `candidatos_prediccion()` metia los 14 partidos normales de la jornada
MAS el partido 15 real en una misma lista de "candidatos", los puntuaba a
todos por seguridad (probabilidad, margen, incertidumbre, calidad de datos,
riesgo de sorpresa) y `actualizar_pleno15()` sustituia num/local/visitante
enteros por los del candidato que ganara esa puntuacion -aunque fuera un
partido normal del boleto, no el 15. El Pleno al 15 en la Quiniela real
SIEMPRE es el partido 15 del boleto oficial -no se puede jugar el marcador
exacto de otro partido en esa casilla-, asi que esto no es una cuestion de
gustos: cualquier resultado distinto de num=15 es, por definicion,
imposible de apostar de verdad.

El frontend (`extractPleno15()` en index.html) ya tenia un fallback
defensivo que buscaba `num===15` dentro de `candidatos_evaluados`, asi que
los NOMBRES de equipo mostrados en la web probablemente seguian siendo
correctos (Sarpsborg-Viking) -pero el SIGNO recomendado
(`pleno15Sign()` lee `pleno15Recommendation().signo_recomendado`, que es la
recomendacion cruda sin filtrar por num) si quedaba mal: el de otro
partido, no el del 15.

Fix: `candidatos_prediccion()` ahora devuelve UNICAMENTE el partido 15 (desde
`data.pleno15` si existe con equipos, si no desde `partidos` buscando
`num==15`), nunca los partidos 1-14. Con un solo candidato posible,
`evaluar_partido()` solo puede decidir que signo/marcador recomendar PARA el
15, no sustituir su identidad. Test nuevo (`tests/test_seleccionar_pleno15.py`)
reproduce el bug real: un partido normal con probabilidades mucho mas
seguras que el 15 (igual que paso en la 70/71/72) y confirma que la
recomendacion final sigue siendo siempre el partido 15.

No hizo falta corregir a mano las jornadas 70/71 (ya cerradas, sin impacto
en dinero real -el premio ya se calcula desde quinielas_jugadas.json, no
desde este archivo de prediccion). La jornada 72 (abierta) se autosana sola
en la siguiente ejecucion del pipeline, porque `seleccionar_pleno15.py`
corre sin ningun flag de "protegido" que bloquee su recalculo.
Por que importa: una funcion de "elegir el candidato mas seguro" es
peligrosa en cuanto se generaliza a una lista con partidos de naturaleza
distinta (un partido normal 1X2 y el marcador exacto del Pleno al 15 no son
intercambiables, aunque ambos tengan forma de "partido con probabilidades").
Cualquier funcion de seleccion/ranking debe preguntarse primero si TODOS
los candidatos son realmente sustituibles entre si antes de puntuarlos
juntos.

### 2026-07-13 -- Nuevo archivo: comparativa manual de % de mercado vs resultado real (jornada 72)

Marc y yo armamos a mano una quiniela para la jornada 72 usando los
porcentajes reales de eduardolosilla.es (jugados/LAE/probables) en vez de
fiarnos del motor -precisamente porque ya sabiamos que el motor no tiene
datos reales para ligas nordicas/Mundial esta temporada baja. Acerto 12 de
14 (fallando solo en dos empates, partidos 9 y 13, que ningun indicador de
mercado anticipo). Se guardo como jugada real en `data/quinielas_jugadas.json`
(confirmado por Marc, incluido el Elige 8: 1,2,7,8,10,11,12,14, los 8
aciertos).

Ademas, a peticion explicita de Marc ("por si le sirve de aprendizaje"), se
creo `data/memoria_ia/comparativa_mercado_vs_resultado.json`: guarda, partido
a partido, los 3 porcentajes de mercado capturados ANTES del partido junto
al resultado real y si cada indicador acerto. Primera conclusion real:
jugados/probables acertaron 10/14 (71.4%), el modelo propio de LAE 9/14
(64.3%) -pero en el partido 6 el modelo de LAE acerto CONTRA el consenso
del publico, asi que no es simplemente "peor que la gente" en todos los
casos.

Este archivo NO esta conectado a ningun script todavia -es un punto de
partida manual, no un pipeline automatico-. Si con mas jornadas se confirma
que el consenso de mercado es una señal fiable, seria la base para decidir
si merece la pena integrar datos de mercado en vivo como señal real del
motor (la fuente `QUINIHUB_PRO_DATA_URL` de cuotas profesionales sigue sin
configurarse, ver pendientes).
Por que importa: antes de automatizar una señal nueva, conviene acumular
varios casos reales confirmados a mano (como este) para saber si de verdad
aporta antes de invertir en conectarla al pipeline.

### 2026-07-14 -- Se decidio conectar fuente_losilla.json de verdad, con peso real en las probabilidades

Se investigo primero (sin tocar codigo) que haria falta para dar mas peso
real al consenso de mercado en el motor. Hallazgos clave:
- El pipeline de `datos_profesionales.py` (API-Football) ya esta completo,
  probado y conectado de punta a punta -pero los secrets SI estan
  configurados (desde el 12 de julio) y aun asi todas las peticiones fallan
  con 403 Forbidden (token invalido/plan que no cubre temporada 2026 o
  estas ligas), y ademas `QUINIHUB_PRO_DATA_LEAGUES` sigue con los valores
  por defecto (La Liga/Segunda/Mundial) mientras se juegan ligas nordicas
  de verano -asi que aunque se arreglara el 403, tampoco encontraria los
  partidos correctos. Arreglar esto requiere que Marc revise su cuenta de
  API-Football; queda pendiente, fuera del alcance de este cambio.
- En cambio, `actualizar_fuente_losilla.py` YA scrapea automaticamente los
  mismos % de jugados/probables/cuotas de eduardolosilla.es que usamos a
  mano para la jornada 72, y el motor YA carga ese archivo
  (`FUENTE_LOSILLA`, motor_prediccion_quiniela.py) -pero solo lo usaba para
  un disparador estrecho (`calcular_ajuste_motivacion`: si el consenso
  supera 80% Y ya hay una alerta motivacional, fuerza doble/triple). Nunca
  se mezclaba con las probabilidades 1X2 en si, a diferencia de las cuotas
  de API-Football (que si se integran con `ajustar_por_datos_profesionales`,
  peso 0.14-0.30 segun el overround).

Fix: nueva `ajustar_por_mercado_losilla(probs, mercado)`, mismo patron que
`ajustar_por_datos_profesionales` pero para el consenso publico de Losilla:
mezcla las probabilidades del motor con las de mercado con peso fijo 0.18
(entre el nivel bajo y medio de las cuotas de bookmaker), y suma riesgo
extra si el favorito de mercado no coincide con el del motor. Se llama en
el bucle principal de `predecir()` justo despues de
`ajustar_por_datos_profesionales` y antes de `calcular_ajuste_motivacion`
(que sigue haciendo, ademas, su disparador de cobertura ya existente sobre
las probs ya mezcladas). El riesgo extra se suma a la incertidumbre total
del partido, y se guarda un bloque `mercado_losilla`/`ajuste_mercado_losilla`
en cada partido evaluado, igual que ya se hace con `datos_profesionales`.

Peso de 0.18 elegido por analogia con las cuotas de bookmaker (0.14-0.30
segun calidad), no por un calculo estadistico formal -es un punto de
partida razonable dado el 71.4% de acierto verificado en la jornada 72, se
puede recalibrar con mas jornadas de datos reales (ver el archivo de
comparativa de la entrada anterior).
Por que importa: es la via barata y ya verificada (sin depender de una
cuenta externa rota) para que el motor aproveche una señal que ya
demostro ser mejor que sus propias probabilidades en ligas sin datos
propios -en vez de dejarla usada solo para un disparador de cobertura.

### 2026-07-14 -- El fix anterior no se veia en produccion: segundo dict de salida con lista fija de campos

Al desplegar el fix de `ajustar_por_mercado_losilla` y comprobar el
resultado real en `data/predicciones/ultima_prediccion.json`, los campos
nuevos (`mercado_losilla`, `ajuste_mercado_losilla`) no aparecian en
absoluto, aunque el codigo estaba bien subido, los tests pasaban, y el
campo hermano `ajuste_datos_profesionales` (añadido junto al mio) si
aparecia con contenido real.

Causa: dentro de la misma `predecir()`, hay DOS diccionarios distintos por
partido. El primero (`evaluado`, donde añadi mis campos) solo se usa para
calculos internos (cobertura automatica, prioridad de dobles/triples,
etc.) -nunca se guarda en disco tal cual-. Un SEGUNDO bucle mas adelante
reconstruye el objeto que de verdad se serializa a `partidos[i]` copiando
campo a campo, uno a uno, con una lista fija de ~45 claves escritas a
mano. Cualquier campo nuevo que no se añada tambien en esa segunda lista
se descarta en silencio, sin error ni aviso.

Fix: añadidas las mismas dos claves (`partido["mercado_losilla"]`,
`partido["ajuste_mercado_losilla"]`) en esa segunda lista, justo donde ya
estaba `ajuste_datos_profesionales`.
Por que importa: en este archivo, un campo nuevo en el diccionario de
trabajo NO llega automaticamente a la prediccion final -hay que añadirlo
tambien en la lista de salida de la segunda pasada-. Cualquier campo
nuevo que se añada a `evaluado` en el futuro debe revisarse contra esta
segunda lista antes de darlo por conectado, y conviene verificar contra el
archivo real generado en produccion, no solo contra el codigo o los tests
unitarios (que no ejercitan `predecir()` de punta a punta).

### 2026-07-15 -- Por que `fuente_losilla.json` estaba vacio: eduardolosilla.es paso a ser una SPA de Angular

Con el blend de mercado ya conectado, `data/memoria_ia/fuente_losilla.json`
seguia con `"probabilidades": {}` en produccion real. Investigado a fondo
(sin tocar codigo primero): `actualizar_fuente_losilla.py` descarga HTML
estatico con `requests.get()`, pero la parrilla de partidos y porcentajes
de la pagina de boletos ahora se pinta enteramente en el cliente
(Angular) -el HTML que devuelve el servidor no contiene esas filas en
absoluto, asi que ningun scraper de HTML estatico puede verlas. Confirmado
descargando la pagina real con curl (mismos headers que el scraper) y
comparando contra el HTML real.

Buena noticia encontrada en la misma investigacion: tanto la pagina de
boletos como la de cuotas incrustan el estado inicial completo (equipos,
jornada, y los porcentajes jugados/LAE/probables de los 14 partidos + Pleno
al 15) en un `<script id="eduardo-losilla-state" type="application/json">`
server-renderizado, con un escapado propio no estandar (`&q;` -> `"`,
`&l;` -> `<`, `&g;` -> `>`, `&a;` -> `&`) en vez de entidades HTML
normales. Leer este bloque es mas fiable que raspar el DOM.

Tambien se confirmo la causa exacta del desfase "jornada 76 en vez de 73"
que ya habiamos visto: `extraer_jornada()` hace `max()` sobre TODAS las
apariciones de "JORNADA N" en el texto entero de la pagina, incluido el
selector de temporada (que lista las jornadas 1-76 de toda la temporada) -
siempre devuelve el numero total de jornadas de la temporada, no la que se
esta mostrando. El propio JSON embebido trae `datosGeneralesQuiniela.jornada`
sin ninguna ambiguedad.

Fix: nueva `extraer_estado_embebido()` (decodifica y parsea el JSON
incrustado) + `extraer_probabilidades_desde_estado()` (construye los
partidos 1X2 y el Pleno al 15 directamente desde ahi). `extraer_probabilidades()`
la intenta primero y solo cae al scraping de HTML antiguo si el bloque
no esta disponible -mismo espiritu defensivo que ya tenia el archivo.
`extraer_cuotas()` usa la misma jornada fiable (aunque las cuotas de
bookmaker en si siguen sin publicarse para esta jornada -confirmado en la
propia web, "Todavia no se dispone de las cuotas de los partidos"- eso no
es un bug, es que Winvictus.com aun no las tiene).

Bug secundario corregido de paso: los valores del JSON embebido son
numeros nativos (no texto con "%"), y la funcion `numero()` existente trata
un 0 legitimo como vacio (`str(0 or "") == ""`) y lo convierte en None -se
usa `float()` directo en vez de `numero()` para estos valores, para no
perder un porcentaje real de 0%.

Bug secundario mas: `fusionar_con_anterior()` reemplazaba TODO el bloque de
`cuotas` en cuanto el scrape nuevo devolvia cualquier cosa truthy (aunque
fueran solo nombres de equipo sin ninguna cuota real), pudiendo borrar
datos buenos de una semana anterior. Nueva `fusionar_cuotas()`, con el
mismo patron partido-a-partido que ya usaba `fusionar_probabilidades()`.

Tests nuevos en `tests/test_actualizar_fuente_losilla.py` (antes esta parte
del scraper no tenia ningun test) con HTML sintetico que reproduce el
escapado real y el bug del "JORNADA 76", verificando que la jornada activa
se lee del JSON y no del texto de la pagina.
Por que importa: cuando una fuente externa deja de funcionar, la primera
pregunta no es "como reparo el scraper de HTML" sino "esta pagina sigue
siendo HTML renderizado en servidor de verdad, o ha cambiado de
arquitectura". Aqui cambiar a SPA no rompio el dato -lo escondio del
scraper- pero dejo un atajo mucho mas fiable (el estado embebido) que ni
siquiera existia cuando se escribio el scraper original.

### 2026-07-15 -- Auditoria de todas las fuentes externas: resultados de liga sin respaldo real

Marc pidio que ninguna fuente de datos (memoria del motor, chat, web
predictiva) dependa de un solo sitio sin alternativa. Auditoria completa de
las ~22 fuentes externas que usa el pipeline: la mayoria de categorias ya
tienen un fallback real (calendario, clasificacion domestica, contexto/
lesiones via Google News->Bing News, premios con hasta 5 fuentes), pero se
encontraron 2 huecos reales:

1. **Resultados de liga**: en la practica dependen solo de quiniela15.com
   (`actualizar_boleto_vivo.py`, `FUENTES` con una unica entrada). La fuente
   "oficial" (`actualizar_fuente_lae.py`, loteriasyapuestas.es), aunque
   corre primero y esta etiquetada como prioritaria, no tiene ni un solo
   resultado marcado como `lae_oficial` en todo el historico -no hay
   evidencia de que funcione nunca-.
2. Descubrimiento colateral: `actualizar_resultados_libres.py` ya descarga
   resultados de ESPN + TheSportsDB + OpenFootball cada ciclo
   (`data/resultados_libres.json`), pero **nada en el resto del sistema lee
   ese archivo** -pura redundancia ya pagada en tiempo de ejecucion y nunca
   aprovechada-.

Fix: nuevo respaldo en `actualizar_boleto_vivo.py` -
`aplicar_resultados_libres_a_jornada()`- que, tras la pasada normal de
quiniela15.com, revisa las casillas que sigan sin `signo_oficial` valido y
las completa con `data/resultados_libres.json` si encuentra el partido por
nombre de equipo (`coincide_equipo()`: coincidencia por token, exige >=60%
de cobertura del nombre MAS CORTO para no penalizar sufijos genericos como
"CF"/"FC", y descarta un solo token compartido si es una palabra ambigua de
club -"real", "athletic", "united"...-, para no aplicar nunca un resultado
por una coincidencia de nombre falsa). Solo toca casillas ya resueltas por
quiniela15 si estas quedan en "Pendiente"; nunca sobrescribe un resultado ya
bueno.

Se reordeno `SCRIPTS_ACTIVOS` en `actualizar_todo.py`: `actualizar_resultados_libres.py`
corria muy despues de `actualizar_boleto_vivo.py` en el pipeline (con datos
del ciclo anterior, no del actual). Se movio justo antes.

Tests nuevos en `tests/test_actualizar_boleto_vivo.py`: coincidencia de
nombres (con sufijo, con token ambiguo, sin relacion), busqueda del
resultado correcto entre varios candidatos, y el caso completo -una casilla
pendiente se completa con el respaldo, una ya resuelta por quiniela15 NO se
sobrescribe aunque el respaldo traiga un marcador distinto, y un placeholder
sin equipos reales se ignora-.
Por que importa: una fuente de respaldo que ya se descarga pero no se usa
da una falsa sensacion de redundancia -parece que hay 2 fuentes, pero solo
una esta conectada de verdad-. Antes de dar por bueno "esto tiene
fallback", hay que comprobar que el dato de respaldo realmente llega a
alguna parte que lo consuma.

### 2026-07-15 -- El chat no encontraba los horarios de LaLiga porque no tenia query propia para ella

Marc pregunto en el chat "YA HAY LOS HORARIOS DE LA 1A JORNADA DE LIGA DE 1A
Y 2A DE ESPAÑA?" (LaLiga ya los habia publicado, confirmado con busqueda
real) y la IA contesto que no habia informacion, remitiendo a Marca/AS en
vez de mirarlo ella misma.

Causa: `necesitaBusquedaWeb()` SI detectaba la intencion de busqueda
(matchea "horario"), pero `construirQueryBusqueda()` (index.html) tiene
casos especiales para Mundial, Allsvenskan, Veikkausliiga, Eliteserien,
Superligaen, Premier, Bundesliga, Serie A, Ligue 1 y Champions -pero NINGUNO
para La Liga/Segunda de España, la competicion principal de esta app-. Sin
un caso propio, la consulta caia al fallback generico
(`futbol {texto} {fecha}`), una query demasiado debil y ruidosa para que
Tavily encontrara algo tan especifico como unos horarios recien publicados.

Fix: nuevo caso especial `esLigaEspanola` en `construirQueryBusqueda()`,
detectado por marca (laliga/hypermotion/"ea sports"/"1a division"/"2a
division") o por la combinacion generica liga+division+jornada+calendario+
horario junto con "españa" (porque el usuario no siempre nombra la marca
oficial). Genera `LaLiga EA Sports Hypermotion España calendario horarios
{texto} {fecha}`, mucho mas especifico. Verificado en el navegador real
(sin servidor, funcion pura): la consulta de Marc ahora genera esa query
especifica; consultas de equipos concretos (Real Madrid) y de otras ligas
(Veikkausliiga) siguen sin verse afectadas, sin falsos positivos.
Por que importa: la competicion mas importante de la app (La Liga/Segunda)
era la unica sin ruta de busqueda dedicada -un descuido facil de cometer
cuando se van añadiendo ligas extranjeras una a una y se da por hecho que
"la de casa" ya esta cubierta-.

### 2026-07-15 -- clasificaciones_mundial_2026.json: confirmado inerte y sin riesgo, no se toca

`motor_prediccion_quiniela.py` espera `data/memoria_ia/clasificaciones_mundial_2026.json`
pero ningun script lo genera nunca. Comprobado que esto NO es un bug activo:
`buscar_equipo_mundial()`/`es_ya_clasificada()`/`es_eliminada()` degradan
con total seguridad a `{}`/`None`/`False` sin excepciones, asi que el unico
efecto es que los ajustes de motivacion especificos del Mundial (casos A y
C de `calcular_ajuste_motivacion`) nunca se disparan.

Comprobado tambien que ya no hace falta: las jornadas 73 y 74 (las unicas
con partidos reales pendientes) son 100% ligas nordicas, sin ningun partido
de Mundial real -las menciones a "Mundial" que aparecen en esos JSON son
solo texto fijo del clasificador de competicion ("No encaja en
Primera/Segunda ni en Mundial..."), no partidos reales-. Ademas
`data/estado_temporada_2026_2027.json` ya tiene `modo_pretemporada_activo:
true`, confirmando que el sistema ya esta en modo de transicion a Liga
26/27.

Decision: no invertir en construir un scraper de clasificaciones del
Mundial para una funcionalidad que ya no tiene partidos reales que cubrir.
Tampoco se retira el codigo que la usa -esta inerte, no roto, y quitarlo
significaria tocar varias funciones de motor_prediccion_quiniela.py sin
ningun beneficio real ahora mismo-.
Por que importa: no toda referencia a un archivo que "nunca se genera" es
un bug que arreglar -a veces es una funcionalidad que ya cumplio su
proposito y esperar a que la temporada real la haga irrelevante es mas
seguro que tocar codigo sin necesidad.

### 2026-07-15 -- auditar_fuentes_profesionales.py: dos diagnosticos desactualizados corregidos

Ultimo punto de la auditoria de fuentes: `auditar_fuentes_profesionales.py`
(el propio panel de diagnostico del sistema) tenia dos inexactitudes:

1. `porcentajes_publicos_quiniela` seguia marcada a mano como
   "pendiente_fuente" sin comprobar nunca el estado real de
   `fuente_losilla.json` -que ya lleva desde el 2026-07-08 scrapeando datos
   reales y desde el 2026-07-14 integrada de verdad en el motor
   (`ajustar_por_mercado_losilla`)-. El diagnostico decia "pendiente" de
   algo que ya estaba en produccion.
2. Cuando API-Football falla con 403 (token configurado pero rechazado,
   ver entrada de "conectar Losilla" mas arriba), `cuotas_mercado`,
   `lesiones_sanciones` y `alineaciones_probables` se quedaban en su estado
   por defecto ("pendiente_api"/"pendiente_fuente") -identico a como se ven
   cuando nunca se configuro nada-. Un token roto y un token nunca puesto
   eran indistinguibles en este diagnostico.

Fix: `aplicar_estado_conector()` ahora recibe tambien `fuente_losilla` y
marca `porcentajes_publicos_quiniela` como "conectado_scraper" si hay al
menos 10 partidos reales. Nuevo estado `error_conexion` (token/URL
configurados pero la API no entrega ni un partido, con el error real de
API-Football en el mensaje) para las 3 fuentes que dependen de ella,
distinto de "pendiente_secret" (nunca configurado).

Bug de paso, encontrado al escribir el test: `criticas_pendientes` en
`main()` solo miraba si el estado empezaba por "pendiente" -con el nuevo
`error_conexion`, una fuente critica rota (token invalido) desaparecia de
esa lista sin estar resuelta, y `estado_global` podia decir
"base_critica_cubierta" con API-Football completamente caida. Corregido
para que `error_conexion` tambien cuente como pendiente.

Tests nuevos en `tests/test_auditar_fuentes_profesionales.py` (antes sin
ningun test): estado correcto con/sin datos reales de Losilla, distincion
error_conexion vs pendiente_secret vs conectado, y el caso que reproduce
el bug de `criticas_pendientes` encontrado de paso.
Por que importa: un panel de diagnostico que dice "todo pendiente" cuando
en realidad ya funciona (o dice "todo cubierto" cuando en realidad esta
roto) es peor que no tener panel -genera confianza falsa en cualquier
direccion. Cualquier cambio en como una fuente se marca como
resuelta/rota debe revisarse tambien contra los resumenes agregados que
dependen de ese estado, no solo contra el campo individual.

### 2026-07-15 -- El fix de La Liga en el chat se quedaba corto: Marc reprodujo el mismo bug con otra frase

Justo despues de desplegar el fix de `esLigaEspanola`, Marc probo en la web
real con una frase ligeramente distinta ("sabes los horarios de los
partidos de 1a y 2a de la 1a jornada?") y volvio a fallar igual -sin decir
"España" ni "LaLiga" en ningun momento, solo "1a"/"2a"/"jornada"/"horarios".

Causa: la primera version de `esLigaEspanola` exigia o bien el nombre de
marca, o bien la palabra "España" junto a un termino de calendario. No
cubria el caso, muy real, de preguntar por "1a y 2a" sin mencionar el pais
-logico en una app que ya es enteramente sobre fútbol español-.

Fix: nueva condicion `mencionaDivisionEspanola` (frase completa "primera/
segunda división" o "1a/2a división", inequivoca por si sola) + condicion
mas laxa "1a"/"2a"/"primera"/"segunda" sueltos junto a un termino de
calendario (liga/jornada/calendario/horario/clasificacion/tabla/posicion).
Verificado en el navegador real, con recarga forzada tras cada cambio (el
primer intento de verificacion dio un falso positivo de bug por cache del
navegador, no del codigo -lo confirme ejecutando el mismo regex aislado
antes de tocar nada, y solo tras un reload real coincidio con el resultado
de la funcion completa-), contra las dos frases reales de Marc y contra
todos los casos ya cubiertos antes (Real Madrid, Veikkausliiga, Champions,
bajas/lesionados, generico).

Efecto secundario detectado y corregido en el mismo pase: la version
anterior de esta condicion (con "españa" obligatorio) SI cubria
"clasificacion de segunda division" gracias a un patron de marca que
luego quite al reescribirla -sin querer, deje de cubrir ese caso al
endurecer el fix. Se recupero con la nueva `mencionaDivisionEspanola`,
que no depende de ningun otro termino.
Por que importa: verificar con UNA frase real no es suficiente cuando el
usuario puede reformular la misma pregunta de varias formas -y cualquier
endurecimiento de una condicion de deteccion debe re-probarse contra TODOS
los casos ya cubiertos antes, no solo contra el caso nuevo que se esta
arreglando.

### 2026-07-16 -- El Pleno al 15 no se autorellenaba al generar quiniela (España-Argentina, jornada 73)

Marc genero la quiniela con "Automática IA" y las 14 casillas normales se
rellenaron bien, pero el Pleno al 15 (partido 15, España vs Argentina -un
amistoso de selecciones, no una liga) se quedo sin ningun 0/1/2/M
seleccionado en ninguno de los dos lados.

Dos causas distintas, encontradas y arregladas juntas:

1. `pleno15Sign()` (la funcion que decidia que casilla marcar) buscaba un
   signo generico 1/X/2 -pensado para partidos normales de liga-, pero este
   partido es una "seleccion" fuera del pipeline habitual y nunca llega a
   tener probabilidades 1/X/2 calculadas por el motor (confirmado en
   `data/predicciones/pleno15_jornada_actual.json`: `"recomendacion": null`,
   `"candidatos_evaluados": []`). El pronostico real SI existia, pero en
   otro campo que nadie leia:
   `marcador_probable_losilla: {local:"1", visitante:"1"}` (estimacion via
   eduardolosilla.es) y `pronostico_marcador: "1-1"`.
2. Al arreglar el punto 1 y seguir sin funcionar en el navegador real, se
   encontro una segunda causa: `extractPleno15()` prioriza
   `state.jornadaActual` (el fixture crudo: equipos/fecha/resultado) sobre
   `state.prediccion`, y como el primero YA tiene un pleno15 valido (aunque
   incompleto, sin `marcador_probable_losilla`), el operador `||` nunca
   llegaba a mirar la prediccion, que es donde vive el pronostico real.

Fix: nueva `pleno15AutoCategoria(pleno, teamKey, probsTeam)` -POR LADO, no
un signo compartido-, con prioridad probabilidades_goles ya calculadas >
marcador_probable_losilla > pronostico_marcador "X-Y" > pleno15Sign() como
ultimo recurso. Y en `renderPleno15()`, un `plenoCompleto` que rellena
`marcador_probable_losilla`/`pronostico_marcador`/`probabilidades_goles`
desde `state.prediccion` si el pleno15 resuelto por `jornadaActual` no los
trae, sin perder los datos (equipos/fecha) que si trae ese primero.

Verificado en navegador real con los datos reales de la jornada 73: antes
del fix, ninguna celda se marcaba tras generar; despues, ambos lados
(España y Argentina) marcan correctamente "1", igual que el pronostico real
de la predicción.
Por que importa: cuando un mismo dato (aqui, el pleno15 de un partido)
vive en mas de un objeto de estado con contenido parcialmente distinto, un
`||` que se queda con el "primero que encuentre" puede devolver
silenciosamente una version incompleta -verificar solo con datos de
prueba en consola (que usan un solo objeto plano) no habria detectado
este segundo bug; hizo falta reproducir el flujo completo en el
navegador real con el estado real cargado.

### 2026-07-17 — El scraper de Losilla solo leia 1 de 4 fuentes, y el peso al mercado era fijo (0.18) sin importar la calidad del prior propio

Marc noto que el boleto publicado de la jornada 73 no se parecia a los
porcentajes de eduardolosilla.es y pregunto si no convendria promediar
directamente los indicadores de Losilla (tecnicos/jugados/LAE/probables).
Se investigo con una peticion real a la web (no solo lectura de codigo):

1. El bloque de estado embebido de eduardolosilla.es trae 4 tablas
   independientes por partido: `tecnicos`, `quinielista`, `lae`, `real`.
   Verificado en vivo para la jornada 73, partido 1 (Bodø/Glimt-
   Fredrikstad): tecnicos 78/16/6, quinielista 93/6/1, LAE 77/13/10, real
   83/10/7 -los 4 coinciden en algo contundente (77-93% para el "1").
2. `actualizar_fuente_losilla.py` (`extraer_probabilidades_desde_estado()`)
   solo leia `quinielista` y tiraba las otras 3 tablas, pese a venir en la
   misma respuesta.
3. `motor_prediccion_quiniela.py` (`ajustar_por_mercado_losilla()`)
   mezclaba ese unico indicador con el prior propio del motor a un peso
   FIJO de 0.18, sin importar si el prior propio era bueno o puro
   "fallback". Para la jornada 73 (ligas noruega/sueca, casi sin
   historico), el motor marcaba `calidad_datos: "baja"` en casi todos los
   partidos, y con esa base tan floja el 18% de mercado real no bastaba
   para corregir nada: el boleto publicado daba 43.0/29.6/27.4 para el
   partido 1, muy lejos de los 4 indicadores reales de Losilla (todos
   sobre 77% para el "1").

Fix en dos partes:
- `actualizar_fuente_losilla.py`: `extraer_probabilidades_desde_estado()`
  ahora lee las 4 tablas y promedia aritmeticamente las que traigan dato
  para cada partido concreto (no todas cubren siempre los 14 partidos),
  tanto para el 1X2 como para el Pleno al 15. Se guarda ademas
  `fuentes_detalle` por partido con los valores crudos de cada fuente, sin
  consumirse todavia por nadie mas, por transparencia.
- `motor_prediccion_quiniela.py`: `ajustar_por_mercado_losilla(probs,
  mercado, calidad_datos=None)` ahora busca el peso en
  `PESO_MERCADO_LOSILLA_POR_CALIDAD` (profesional=0.15, alta=0.20,
  media=0.35, media_baja=0.45, baja=0.65), con 0.18 como valor de
  seguridad si no se reconoce `calidad_datos`. El calculo de
  `trazabilidad_datos_partido()` (que produce `calidad_datos`) se adelanto
  en el bucle de `predecir()` para estar listo antes de la llamada a
  `ajustar_por_mercado_losilla`, en vez de despues como estaba.

Por que importa: un peso fijo de mercado tiene sentido si el prior propio
del motor es siempre igual de bueno, pero no lo es -para ligas con poco
historico (fallback puro) el mercado deberia pesar mucho mas que para
LaLiga con datos ricos. Y usar solo 1 de 4 fuentes de Losilla tira
señal real a la basura cuando las 4 suelen coincidir en lo esencial,
como en este caso.

### 2026-07-18 — Nueva fuente real de lesionados de LaLiga (FutbolFantasy), tras descartar Sofascore y aparcar BeSoccer

Marc compartio capturas de varias webs candidatas a nuevas fuentes de datos
(Sofascore, FotMob, BeSoccer, FutbolFantasy) y pidio analizarlas a fondo
antes de tocar nada ("no hagas nada hasta que te diga"). Se investigo con
peticiones HTTP reales, no solo lectura de las paginas:

- **Sofascore**: `robots.txt` devuelve 403 Forbidden incluso para esa
  peticion basica -proteccion anti-bot activa. Descartado para scraping de
  backend; solo tendria sentido como widget visual embebido (tarea de
  interfaz, no de datos), fuera de alcance.
- **BeSoccer**: `robots.txt` permite `Allow: /` y responde 200 con el mismo
  patron de cabeceras que ya usa `actualizar_fuente_losilla.py`
  (`User-Agent` + `Accept-Language`). Tecnicamente viable, pero su valor
  añadido es menor porque ya hay cobertura de calendario/resultados -se
  deja aparcado como fuente redundante futura, no se construyo.
- **FutbolFantasy** (`futbolfantasy.com/laliga/lesionados`): `robots.txt`
  permite todo, responde 200 con cabeceras minimas, y cubre exactamente el
  hueco que `lesiones_sanciones` tenia roto desde hace sesiones porque
  API-Football (de pago) no da datos en el plan Free para la temporada
  configurada. Estructura HTML verificada byte a byte via `curl`.

Se construyo solo esta ultima, siguiendo la disciplina de "un cambio a la
vez":
- `actualizar_fuente_lesiones_laliga.py` (nuevo): scraper que extrae, por
  equipo, cada jugador lesionado/duda/disponible (categoria leida del
  icono, no del texto -el texto varia mas que el icono-), con gravedad,
  probabilidad de disponibilidad, tipo de lesion y dias de baja. Mismo
  patron de resiliencia que Losilla: si la web falla, conserva el ultimo
  dato local valido y nunca detiene el pipeline.
- `motor_prediccion_quiniela.py`: `buscar_lesiones_equipo()` (reutiliza el
  matcher difuso `puntuacion_nombre_equipo` ya usado por Losilla) y
  `ajustar_por_lesiones_laliga()`, un ajuste pequeño y acotado (maximo
  ±6 puntos, tope de riesgo 8) que cuenta bajas en categoria "lesionado"
  por equipo y favorece ligeramente al que tiene menos -declarado a
  proposito como señal gruesa, porque no hay forma de pesar por
  titularidad/importancia real del jugador sin datos de alineaciones
  probables.
- `auditar_fuentes_profesionales.py`: `lesiones_sanciones` pasa a
  `conectado_scraper` en cuanto `fuente_lesiones_laliga.json` tiene al
  menos 10 equipos, independientemente de si API-Football sigue en
  `error_conexion` -resuelve de verdad una de las 3 `criticas_pendientes`
  sin depender de pagar el plan de API-Football.
- `index.html`: el chat recibe un bloque de lesionados solo de los equipos
  que aparecen en la prediccion actual o en la ultima jornada jugada (no
  las 20 plantillas completas), mismo criterio de contexto selectivo ya
  usado para "lo jugado".

Por que importa: es la unica de las 4 fuentes candidatas con alcance
tecnico viable, valor real confirmado (llena un hueco que llevaba tiempo
roto) y sin depender de un plan de pago -Sofascore esta bloqueado de raiz
y BeSoccer es redundante con lo que ya funciona.

Bug real detectado tras el primer run en produccion: `actualizar_fuente_
lesiones_laliga.py` se habia colocado en `SCRIPTS_ACTIVOS` justo antes de
`motor_prediccion_objetivo.py` (seccion "Motor predictivo"), pero
`auditar_fuentes_profesionales.py` corre bastante antes, en la seccion de
"datos profesionales". Resultado verificado en el primer
`fuentes_profesionales.json` generado: 19 equipos reales ya en
`fuente_lesiones_laliga.json`, pero `lesiones_sanciones` seguia en
`error_conexion` porque el diagnostico habia leido el archivo ANTES de
que el scraper lo escribiera en ese mismo ciclo. Fix: mover el scraper
junto a `actualizar_fuente_losilla.py` (seccion "Datos base"), antes de
`auditar_fuentes_profesionales.py` y por supuesto antes tambien de
`motor_prediccion_objetivo.py` -mismo principio que Losilla: si otro
script depende de tu salida en el mismo ciclo, tu posicion en
`SCRIPTS_ACTIVOS` importa, no solo estar "antes del motor".

### 2026-07-18 (mismo dia) — El scraper de lesiones solo cubria 1a division, y el chat mezclaba datos reales con alucinaciones

Marc probo el chat en produccion con dos preguntas reales ("que bajas
tiene el Athletic" y "que lesionados tiene el Espanyol ahora mismo") y
encontro dos fallos:

1. Para el Athletic, la respuesta mezclaba nombres reales de
   `fuente_lesiones_laliga.json` (Egiluz, Maroan) con nombres que NO
   aparecen ahi (Nico Williams, Paredes, Beñat Prados) -verificado
   comparando linea a linea con una captura real de
   futbolfantasy.com/laliga/lesionados que Marc envio.
2. Para el Espanyol, el chat dijo directamente "no tengo informacion
   actualizada", pese a que Espanyol SI esta en `fuente_lesiones_laliga.json`.

Causa raiz real (no la que se penso al principio): el bloque de
lesionados que se añadio en `construirContextoIA()` solo incluia equipos
que aparecieran en la prediccion ACTIVA del motor (ahora mismo Noruega/
Suecia, jornada 74) o en la ultima jornada REALMENTE jugada (el Mundial,
jornada 73). Con LaLiga sin empezar, ese filtro nunca incluye NINGUN
equipo de LaLiga -el bloque llevaba siendo un no-op completo desde que se
construyo, y la verificacion en vivo de esa misma tarde con el Athletic
"parecio" funcionar solo porque la busqueda web generica encontro por
suerte un par de nombres reales, mezclados con alucinaciones del modelo.
Leccion: una respuesta que "suena bien" no prueba que el mecanismo
disenado se este usando de verdad -habia que comprobar que el bloque de
contexto realmente se poblaba, no solo leer la respuesta final.

Fix (`index.html`): nuevo bloque `bloqueLesionesEquipo`, construido en
`enviarMensajeChat()` con el texto real de la pregunta (no dentro de
`construirContextoIA()`, que no lo conoce), buscando por nombre de equipo
mencionado en el mensaje -mismo patron que `bloqueCalendario`. Se añadio
tambien la regla critica #7 al system prompt: si aparece el bloque de
lesionados, citar EXCLUSIVAMENTE esos nombres, nunca mezclar con la
busqueda web o con "conocimiento previo" del modelo.

Aprovechando esta investigacion, Marc pidio ademas cobertura completa de
1a y 2a division y comparto 4 webs candidatas mas
(jornadaperfecta.com/lesionados y /sancionados, comuniazo.com,
futbolfantasy.com/laliga2/lesionados). Verificado en vivo con `curl` que
`futbolfantasy.com/laliga2/lesionados` es la pagina de Hypermotion (2a)
del mismo sitio, con el mismo HTML/CSS exacto -el scraper original solo
pedia la URL de 1a. Decision (con Marc, eligiendo entre opciones): ampliar
`actualizar_fuente_lesiones_laliga.py` para pedir tambien esa URL
(cobertura real 1a+2a con el mismo codigo de extraccion), y añadir
`actualizar_fuente_lesiones_jornadaperfecta.py` como fuente de RESPALDO
(estructura HTML distinta, verificada por separado) -se consulta solo
cuando la fuente principal no tiene datos de un equipo concreto
(encadenado con `or` en `buscar_lesiones_equipo`, tanto en el motor como
en el chat). jornadaperfecta.com/sancionados (dato nuevo: sanciones, no
lesiones) y comuniazo.com quedaron fuera de esta ronda, documentados como
opcion futura si hace falta.

Verificacion en vivo tras el deploy (probando varios equipos, no solo
Athletic/Espanyol, a peticion explicita de Marc) encontro 2 bugs reales
mas de contaminacion cruzada, cada uno arreglado y reverificado antes de
dar la tarea por cerrada:

1. **La busqueda web generica pisaba la fuente estructurada.** Pregunta
   real sobre el Girona: con el bloque de FutbolFantasy en el contexto Y
   la busqueda web (Tavily) tambien disparada en paralelo, el modelo
   ignoraba la instruccion "cita exclusivamente" y mezclaba nombres reales
   de prensa (Reinier, Borja Garcia...) que no estan en nuestra fuente.
   Fix: cuando se encuentra el equipo en la fuente estructurada, se vacia
   el bloque de busqueda web del todo para esa pregunta -mas fiable que
   confiar solo en una instruccion de "ignora la otra fuente" cuando
   ambas conviven en el mismo prompt.
2. **Un equipo del turno anterior "ganaba" al de la pregunta actual.**
   El buscador de equipo miraba `textoTotal` (pregunta + historial
   reciente de chat), quedandose con el nombre de equipo normalizado MAS
   LARGO encontrado. Preguntar por el Espanyol justo despues del Real
   Oviedo citaba al Real Oviedo ("real oviedo", con espacio, es mas largo
   que "espanyol"). Peor aun: preguntar por el "Barça" (apodo que no es
   substring de "Barcelona", el nombre oficial en FutbolFantasy) no
   encontraba equipo en el mensaje actual y caia al historial, rescatando
   por error el equipo de la pregunta ANTERIOR. Fix: se elimino el
   fallback a historial por completo -es mas seguro que la IA admita "no
   tengo datos de este equipo" a que cite el equipo equivocado con
   confianza- y se añadio un mapa pequeño de apodos comunes (Barça/Barsa
   -> Barcelona, Atleti -> Atletico) para que esos casos frecuentes si
   encuentren el equipo correcto en el mensaje actual.

Por que importa: una respuesta que "suena bien" no prueba que los datos
sean correctos -los 3 bugs de esta tarea (el original de contexto vacio,
la contaminacion con la busqueda web, y la contaminacion con el turno
anterior) solo salieron a la luz probando varios equipos reales en
secuencia en el navegador, no leyendo el codigo ni probando un unico caso
suelto.

## 2026-07-18 (mismo dia) — `prioridad_elige8` en el motor: bug real pero codigo muerto en produccion

Una auditoria externa (otra sesion de Claude Code, desde cero) encontro
que `prioridad_elige8()` en `motor_prediccion_quiniela.py` sumaba un
valor artificial gigante segun el tipo de cobertura del partido
(`10000/20000/30000` para fijo/doble/triple) que hacia ganar SIEMPRE al
tipo de cobertura sobre la probabilidad real (`probabilidad_cubierta`,
que solo contribuia hasta ~300 puntos). Verificado en el propio codigo:
cierto, y contradice directamente la regla que Marc valido a mano en la
jornada 73 (`feedback_metodo_prediccion_manual.md`, regla 1: "sumar el %
real de los signos marcados y ordenar por ese numero, no asumir que
'tiene doble' = 'es mas seguro'").

Pero antes de arreglarlo a ciegas, se rastreo la cadena completa del
pipeline y aparecio un hecho que cambia la urgencia real:
`motor_prediccion_objetivo.py` (el script que de verdad corre en el
pipeline automatico) llama a `predecir(jornada=objetivo)` **sin pasar
`elige8=True`** -y el valor por defecto de ese parametro en `predecir()`
es `False`. El bloque que usa `prioridad_elige8()` esta dentro de un
`if elige8:` que, con ese default, **nunca se ejecuta en produccion
real** (confirmado que ningun otro script en `SCRIPTS_ACTIVOS` llama a
`predecir(..., elige8=True)`). La seleccion de Elige8 que de verdad se
publica siempre vino de `aplicar_elige8_seguro.py`, que corre despues
en la seccion "Cierre final" y SOBRESCRIBE por completo la seleccion del
motor con su propio ranking -uno que ya estaba bien hecho desde el
principio (`probabilidad_acierto_elige8()`, sin ningun bono artificial
por tipo de cobertura).

Conclusion: el bug era real como defecto de codigo, pero no afectaba (ni
ha afectado nunca) al Elige8 realmente jugado -de ahi que a Marc "le
fuera perfecto" pese a que el otro informe lo describiera como el
hallazgo mas urgente por dinero real en juego. Se arreglo igual
(`prioridad_elige8()` ahora usa solo `probabilidad_cubierta -
penalizacion`, sin el bono artificial, con test de regresion nuevo para
el caso "doble flojo cubriendo una sorpresa contra un gran favorito vs
fijo solido en otro partido") por higiene y para proteger cualquier uso
futuro de ese parametro, pero sin la urgencia que se le atribuyo al
principio.

Leccion: antes de calificar un bug de codigo como "activo en produccion
con dinero real en juego", rastrear si el camino de codigo donde vive
realmente se ejecuta con los parametros que usa el pipeline automatico
-no basta con encontrar la funcion y ver que su logica esta mal.

### 2026-07-19 — Auditoria externa: 3 bugs reales en el chat, encontrados solo probando en vivo (pendientes de revision)

Otra sesion de Claude Code (auditoria completa del repo y de la web
pestaña por pestaña, a peticion de Marc, sin tocar codigo) encontro 3
bugs reales en produccion, verificados en el navegador real -no solo
leyendo codigo. Se documentan aqui para que la sesion principal los
revise con su propio criterio antes de decidir como y cuando
arreglarlos, mismo patron que ya funciono con el hallazgo de
`prioridad_elige8()` de la entrada anterior.

1. **El chat inventa partidos y equipos completos al preguntar por el
   Elige 8.** Pregunta real probada: "De los 14 partidos de esta
   jornada, ¿cuales elegirias para el Elige 8?" (jornada 74, solo
   equipos nordicos: Kristiansund-Start, Brann-Valerenga, etc.).
   Respuesta real del chat: recomendo los partidos "8, 9, 13 y 14"
   describiendolos como "Celta vs Barcelona", "Huesca vs Andorra",
   "Granada vs Real Zaragoza", "Cadiz vs Valladolid" -ninguno de estos
   partidos existe en la jornada real, son equipos españoles inventados
   con razonamiento plausible pero ficticio. Causa no confirmada (no se
   toco codigo), pero encaja con el mismo patron ya documentado el
   18/07: cuando el contexto estructurado no cubre lo preguntado, el
   modelo rellena el hueco con conocimiento general en vez de admitir
   que no lo tiene.

2. **Esa invencion queda guardada como "memoria aprendida" permanente,
   y el mecanismo que decide guardarla tiene un bug real.**
   `esIntencionAprender(textoTotal)` (index.html) decide si el usuario
   "quiere que la IA aprenda algo" buscando palabras como
   "aprende"/"recuerda"/"memoriza" -pero `textoTotal` incluye el
   historial reciente de la conversacion, incluidas las respuestas
   ANTERIORES del propio chat. Verificado en vivo: una respuesta previa
   del chat uso la palabra "aprender" de forma normal ("...para poder
   aprender de ellos..."), y eso basto para autoactivar el guardado de
   memoria en el turno siguiente, sin que Marc pidiera memorizar nada.
   Confirmado en `localStorage['quinihub_ia_memoria']`: el Elige8
   inventado del punto 1 quedo guardado como entrada real, tipo
   "web+usuario". Esa memoria se reinyecta literal en el prompt de
   TODAS las conversaciones futuras (`construirContextoIA()`, bloque
   "MEMORIAS QUE HAS APRENDIDO (persistentes entre sesiones)") -la
   fabricacion ya esta contaminando el contexto de cualquier chat
   futuro en ese navegador.

3. **Dos "jornada 73" distintas comparten el mismo numero, y no solo el
   chat las confunde -el propio widget "Ultima jornada" de la pestaña
   Aprendizaje tambien.** `data/predicciones/ultima_prediccion.json`
   real: `jornada: 74`, `estado: "bloqueada"`, `motivo_bloqueo: "...la
   jornada 73 solo tiene 10 de 14 resultados oficiales..."` -esto es
   correcto y esperado (el motor no debe predecir la jornada siguiente
   sin cerrar y aprender de la anterior con la clasificacion ya
   actualizada; confirmado con Marc que es diseño intencional, no bug).
   Pero `data/jornadas/jornada_73.json` (la "jornada 73" que bloquea el
   ciclo automatico) son partidos NORDICOS (Bodo/Glimt-Fredrikstad,
   Ham-Kam-Tromsø...) -completamente distintos de la "jornada 73" que
   Marc jugo de verdad y esta en `quinielas_jugadas.json`
   (España-Argentina, final del Mundial: signos, elige8 y una PREVISION
   de pleno15 "1-1", `validado_en: 2026-07-17`, pero **sin ningun campo
   de resultado real** -confirmado leyendo el JSON entero de esa
   entrada- porque, como aclaro Marc en vivo, el partido del Pleno al
   15 -España-Argentina- **todavia no se ha jugado**). Son dos eventos
   reales distintos con el mismo numero de jornada.

   Correccion sobre la primera version de esta entrada: aqui se dijo
   que la jornada 73 de Marc estaba "ya cerrada, 7 aciertos/3 fallos".
   Es incorrecto, y es exactamente el mismo tipo de error que se le
   achaca al chat -mezclar las dos jornada-73. Ese "7 aciertos/3
   fallos, 10 partidos jugados" no sale de `quinielas_jugadas.json`
   (que no tiene ningun campo de resultado), sino de
   `data/memoria_ia/diario_aprendizaje.json` via `latestLearningEntries()`
   (index.html:1170-1183): coge el `Math.max()` de los numeros de
   jornada con algun signo cerrado en el diario del MOTOR (que compara
   su propia prediccion cruda contra la realidad, ver entrada del
   2026-07-04 -"prediccion vs realidad, no lo jugado vs realidad"-), sin
   distinguir si esa jornada coincide con una jugada real de Marc. El
   widget "ULTIMA JORNADA / PARTIDOS JUGADOS / ACIERTOS / FALLOS" de la
   pestaña Aprendizaje (`renderLearning()`, index.html:1185-1198) usa
   ese mismo numero -73- y esos mismos "7 aciertos/3 fallos", pero le
   pertenecen al ciclo automatico nordico, no a la jugada real del
   Mundial. Un usuario mirando esa pestaña razonablemente lee "mi
   ultima jornada jugada fue 7/10" cuando eso no tiene relacion con lo
   que de verdad jugo.

   Probado en vivo (dos preguntas distintas, mismo patron): preguntar
   "¿cuantos aciertos y fallos llevamos en la jornada 73?" devolvio "10
   aciertos y 4 fallos" -numero que no corresponde a ninguna fuente
   real (el diario dice 7/3 de la Nordica; la jugada de Marc no tiene
   ningun resultado todavia). Y preguntar "¿que opinas de la Quiniela
   73 que hicimos?" devolvio el Elige8 y el Pleno15 CORRECTOS (1, 3, 4,
   6, 7, 9, 12, 14 / pleno "1-1" -esos si vienen bien de
   `quinielas_jugadas.json`), pero mezclados en la misma respuesta con
   "en partidos como el Bodo-Glimt vs Fredrikstad, apostamos por el 1 y
   salio bien... Ham-Kam vs Tromsø IL, apostamos por el 2, tambien
   acertamos" -partidos que Marc nunca jugo, son la jornada-73
   nordica- y ademas afirmando que el Pleno al 15 (España-Argentina)
   "fue un resultado dificil de predecir, pero al final nos salio
   bien", **inventando un resultado para un partido que todavia no se
   ha jugado**. Esta ultima respuesta tambien disparo el bug de memoria
   del punto 2, contaminando aun mas el contexto persistente.

   Observacion adicional sin confirmar del todo (no se investigo el
   codigo a fondo): en la tabla "Historial Quinielas LAE" de la pestaña
   Aprendizaje, al desplegar el detalle de la jornada 73 (automatica,
   nordica) no aparece ninguna fila de Pleno al 15/P15, solo los
   partidos 1-14. El codigo si soporta pintarlo
   (`renderHistoricoQuinielas()`, index.html:1383,1396-1401, bloque
   `${p15 ? ... : ''}`), asi que puede ser simplemente que esa jornada
   nordica no tenga un partido 15 en `historico_quinielas_lae.json` (lo
   mas probable, no seria un bug) o que la busqueda de `p15` no lo
   encuentre por algun otro motivo -queda pendiente de que la sesion
   principal lo revise, no se afirma como bug aqui.

4. **"Analisis IA" (el boton que cruza ESPN/TheSportsDB/Losilla/
   noticias y pide a la IA un analisis cualitativo partido a partido)
   se cuelga sin avisar.** Probado en vivo: mas de 90 segundos en
   "Analizando los 15 partidos..." sin resolver ni mostrar error. Cada
   pieza individual probada por separado desde la propia pagina (fetch
   directo) responde rapido: TheSportsDB 0.2s, el Worker de futbol
   1.9s, Tavily 0.4s, y hasta la llamada real a Groq (70B, prompt
   grande, 3500 tokens) responde en 3.6s -ninguna pieza individual es
   lenta, asi que el problema esta en como se combinan las ~11 llamadas
   en paralelo (`Promise.all` en `analizarJornada()`, index.html), no
   en ningun proveedor externo. No se investigo la causa exacta linea a
   linea (no se toco codigo).

Por que importa: los 3 primeros bugs solo salieron a la luz probando la
interfaz real con preguntas reales, no leyendo el codigo -mismo patron
ya confirmado el 18/07 con los bugs de contaminacion cruzada del chat.
El punto 2 es el mas urgente de los cuatro: la fabricacion del Elige8
ya esta persistida y reinyectandose en conversaciones futuras,
empeorando activamente con cada uso hasta que se corrija. El punto 3
es el que mas debe preocupar a nivel de confianza: el chat llego a
inventar el resultado de un partido real que **todavia no se ha
jugado** (el propio Marc lo detecto en vivo), que es justo el tipo de
fallo que Marc definio como "imposible" en la conversacion original de
esta auditoria -y aqui se confirma que la causa no es solo un prompt
mal escrito, sino una ambiguedad real en el modelo de datos (dos
eventos distintos comparten el campo "jornada") que tambien afecta a
una pantalla de la web sin pasar por ningun chat ni ninguna IA.

### 2026-09-06 — Mejoras de motor validadas por backtest ANTES de desplegarse (método nuevo estándar)

A raíz de la autopsia de la J4 26/27 (los 4 fallos de riesgo compartían firma: motor
más extremo que el mercado Losilla en la misma dirección, con tabla de solo pj=3),
Marc pidió explícitamente que ninguna mejora de motor se aplicara sin probar antes
si habría ayudado en las jornadas ya jugadas. El método quedó montado y se queda
como estándar: reconstruir con `git archive` el estado de datos exacto pre-cierre de
cada jornada (commits dd29768/b9a7820/0707aee/f8275be para J1-J4), copiar encima el
código actual del motor, ejecutar `predecir(jornada=N)` con la persistencia anulada,
y comparar variantes contra los signos oficiales. Tres cambios pasaron la prueba:

1. **Suelo 0.45 al peso del mercado con pj<6** (`PJ_MINIMO_CONFIANZA_ESTADISTICA`,
   commit `a483feb3d`): la etiqueta calidad "alta" no protege del ruido de tabla a
   principio de temporada.
2. **Strength of schedule** (`ajustar_equipo_por_calendario`, commit `1e49fe000`):
   puntos virtuales K·pj·(ppg medio de rivales − media liga), K=1.0. Juntas, 1+2
   pasan de 17/48 a 19/48 signos top y +1.0pt de probabilidad media al signo real,
   sin empeorar ninguna jornada. La curva de K (0.5→17, 1.0→19, 1.5→20, 2.0→19) no
   se afinó más allá de 1.0: con n=48 sería sobreajuste.
3. **Desacuerdo con el mercado en la colocación de dobles/triples**
   (`PESO_PRIORIDAD_DESACUERDO_MERCADO=80` en `prioridad_cobertura`): con
   presupuesto fijo 5D+1T (las 96 apuestas reales de Marc), el boleto pasa de 27/48
   a 29/48 signos cubiertos (meseta estable de peso 80 a 160); en la J4 el doble se
   movía de un partido ya acertado como fijo al P8 Sociedad B-Tenerife (X real).

**Además quedó medido el hándicap de presupuesto** (queja real de Marc: "aconseja
triples, y para eso no hace falta ser muy predictivo"): la sugerencia automática del
motor en J1-J3 costaba 108€ y aun así dejaba 4-5 fallos sin cubrir; pasar de 72€ a
108€ solo compraba ~medio acierto por jornada. Conclusión operativa: presupuesto
moderado + mejor puntería con las dudas, no más dudas.

### 2026-10-02 — Dixon-Coles (peso 0,7) como prior estadístico del motor + devig de Shin

Tras la investigación mundial de métodos (INVESTIGACION_METODOS_MUNDIALES.md), Marc
aprobó los candidatos 1 y 2. Se integró `modelo_dixon_coles.py` (Dixon & Coles 1997:
Poisson con corrección ρ de marcadores bajos y decaimiento temporal, ajuste CONJUNTO
de 1ª y 2ª para que los equipos que suben/bajan conserven su fuerza) y el devig de
Shin para cuotas crudas. **Backtest previo obligatorio** (backtest_dixon_coles.py,
resultados en data/memoria_ia/backtest_dixon_coles.json): en los 81 partidos
españoles reales de la quiniela 26/27 (J1-J9, walk-forward sin fuga de futuro),
D-C dio RPS 0,201 y 53,1% de acierto de signo contra 0,222 / 44,4% del motor; en
25/26 contra el mercado (833 partidos con cuotas) el mercado no se bate, como dice
la literatura, y Shin mejora a la normalización simple.
**Decisiones de diseño:** peso 0,7 (el barrido daba óptimo en 1,0 pero n=81 — mismo
criterio anti-sobreajuste que el K del calendario); se aplica ANTES del ajuste de
mercado Losilla para respetar la lógica prior-vs-mercado existente; cobertura solo
clubes españoles (Liga F/selecciones/Champions quedan intactos); el proveedor traga
cualquier excepción (el motor no puede caerse por esta señal); ρ aprendido con datos
reales: −0,014 (sube 0-0 y 1-1 — la corrección anti-X que motivó todo, ver Regla 15).
**Pendiente consciente:** el peso 0,7 se revisará con más jornadas; Shin queda listo
para cuando se conecte una fuente de cuotas en vivo (football-data.co.uk fixtures es
candidata gratuita).

### 2026-10-03 — Pi-ratings: PROBADO Y NO DESPLEGADO (candidato 4)

Experimento aprobado por Marc con criterio prerregistrado: integrar solo si batía a la
configuración en producción (0,7 Dixon-Coles + 0,3 motor) por ≥0,002 de RPS en el
benchmark de 83 partidos españoles 26/27 (walk-forward sin fugas). Resultado: pi-ratings
solo dio RPS 0,2086 (peor que Dixon-Coles solo, 0,2013); el mejor blend con pi
(0,55 DC + 0,25 pi + 0,2 motor) dio 0,2025 — mejora de solo 0,0010 sobre producción,
POR DEBAJO del umbral, y además peor que el D-C puro. La mejora aparente venía de
bajar el peso del motor viejo, no de añadir pi. Conclusión: señal correlacionada con
el D-C que no aporta información nueva suficiente en nuestra escala de datos.
`modelo_pi_ratings.py` queda en el repo como artefacto del experimento (implementación
completa del paper de Constantinou & Fenton 2013 con logit ordenado calibrado
walk-forward), reutilizable si en el futuro hay más datos o features.
**Nota recurrente para la próxima revisión:** el D-C PURO vuelve a salir mejor que el
mix 0,7 en el mismo benchmark (0,2013 vs 0,2035) — tercera vez que apunta igual; se
mantiene 0,7 por disciplina anti-sobreajuste (n=83), pero cuando haya ~150 partidos
26/27 toca re-evaluar el peso con datos frescos.

### 2026-10-06 — Señal revulsivo integrada al motor (ajustar_por_revulsivo)

Marc: "es necesaria esa info de revulsivo, en casa o fuera... todo cuenta". El motor era
ciego a los banquillos: lo de Aguirre (debut fuera, J12) se aplicaba a mano. Ahora:
`data/memoria_ia/ceses_actuales.json` (ceses de MITAD de temporada, mantenido a mano en
los análisis semanales — los proyectos de verano NO cuentan) + `ajustar_por_revulsivo()`
tras el ajuste de lesiones. Efecto del estudio de 70 casos (efecto_revulsivo.json):
debut FUERA +5 pts al equipo del técnico nuevo (infravalorado: +0,26 sobre cuotas, 36%
de victoria); debut EN CASA −3,5 (sobrevalorado: −0,48). El 2º partido aplica la mitad;
del 3º en adelante, nada. Se exporta `ajuste_revulsivo` por partido y el panel de avisos
muestra el chip 🔄. 6 tests incluyendo el caso real P7 Racing-Valencia (Aguirre).
**Mantenimiento:** al detectar un cese en los análisis semanales, añadir la entrada al
JSON — sin entrada no hay señal. Candidato futuro: scraper de ceses.

## 2026-10-13 — Re-evaluacion del peso Dixon-Coles (0,7): SE MANTIENE, con datos

Tres backtests previos avisaban "el D-C puro gana al mix 0,7" — pero comparaban D-C
contra el motor VIEJO (sin D-C dentro). Barrido nuevo walk-forward sobre los 107
partidos espanoles de la 26/27 (J1-J12, scratchpad sweep_peso_dc.py, mezcla
(1-u)*probabilidades_finales + u*dc con D-C entrenado hasta la vispera de cada jornada):

- J1-J9 (final = motor viejo, 83 partidos): mas D-C siempre mejora; puro 0,20131/53,0%.
  Confirma lo ya sabido: el motor viejo era peor que el D-C.
- **J10-J12 (final = pipeline ACTUAL con D-C 0,7 + suelo de mercado + contexto, 24
  partidos): anadir mas D-C encima es PLANO** (0,18430 en u=0 vs 0,18395 en el optimo
  u=0,3; mejora 0,00035, muy por debajo del umbral prerregistrado 0,002) y el D-C puro
  encima EMPEORA (0,18519). El pipeline actual ya extrae casi todo el valor del D-C.

Decision: PESO_DIXON_COLES queda en 0,7. Los "3 avisos" quedan respondidos: median
una comparacion contra el motor retirado, no contra el actual. Re-evaluar cuando haya
~60 partidos de la era D-C (hoy 24; hacia la J18-J20).

### 2026-10-13 — Candidato 3 implantado: optimizador de EV del premio (estilo peña Q84), con backtest prerregistrado que deja la foto honesta

Marc pidió "ir perfeccionando la web predictiva para poco a poco ir recuperando" y la
investigación mundial (INVESTIGACION_METODOS_MUNDIALES.md) señalaba el candidato 3 como
"la grande": maximizar E[euros] en vez de P(aciertos), porque el reparto pari-mutuel paga
lo que la masa falla. Piezas: `actualizar_porcentajes_lae.py` (versiona el % de apostantes
LAE por jornada desde la columna "lae" de Losilla, ya presente en fuente_losilla.json, y
captura el escrutinio real de jornadas cerradas; histórico J1-J13 reconstruido del git
history con commits pre-cierre, sin fuga de futuro), `modelo_reparto_quiniela.py` (modelo
de reparto + evaluador de EV), `optimizador_ev_premio.py` (bloque `boleto_ev_premio` en
ultima_prediccion.json, tarjeta propia en la web junto al boleto conservador) y
`backtest_ev_premio.py`. La conservadora y el boleto millonario quedan intactos.

**Descubrimientos del reparto, calibrados EXACTOS contra 11 escrutinios reales 26/27**
(los cocientes premio×acertantes/recaudación clavan las fracciones): 14→16%, 13/12/11→7,5%,
10→9% (no el 6,5% que se suele citar), Pleno al 15→7,5%. Los premios publicados y cobrados
son NETOS del gravamen del 20% sobre el exceso de 40.000€ (J1: 273.214,44 brutos −20% del
exceso = 226.571,55 ✓ al céntimo; también J3, J6, J9). Premio por apuesta < ~1,5€ no se
paga (J8: 1,46€ calculado → 0,00€ pagado; el umbral real está entre 1,46 y 2,32).

**Lección técnica (quedó test permanente):** optimizar EV por Monte Carlo puro es una
trampa — el hill-climbing elige el candidato con suerte EN SUS MUESTRAS (winner's curse):
el primer "optimizado" marcaba 58€ en sus muestras y 3€ con muestras frescas. Solución:
categorías 12-14 EXACTAS por formas cerradas de la cola Poisson-binomial (simétricas
elementales de (1−q)/q; verificado contra la convolución de referencia), Monte Carlo solo
para 10-11, EV publicado sobre muestras independientes y salvaguarda final (si el
optimizado no supera a la conservadora con muestras frescas, se publica la conservadora).

**Backtest prerregistrado (data/memoria_ia/backtest_ev_premio.json):**
- TEST A (modelo de reparto vs escrutinios reales, umbral mediana modelo/real en
  [0,67-1,5] sobre celdas con ≥10 acertantes): **PASA** — mediana 1,042 en 47 celdas de
  11 jornadas. Sesgo conocido y documentado: subestima acertantes en jornadas de
  favoritos (la masa juega correlacionada: reducidas/peñas) y los sobreestima en
  jornadas de sorpresas.
- TEST B (walk-forward con snapshots pre-cierre inmutables y mismo presupuesto que lo
  realmente jugado, umbral de sanidad: simulado ≥50% de lo cobrado): **NO PASA** —
  39,64€ simulados vs 159,74€ reales en 11 jornadas. Es lo esperable de una estrategia
  de cola: suelta los premios pequeños frecuentes (los 4,64€/6,52€/39,52€/109,06€ que
  cobramos vienen de boletos "con la masa") a cambio de colas raras que en 11 jornadas
  no aparecen — pero el prerregistro es el prerregistro.

**Consecuencia honesta aplicada:** el bloque se publica en la web como
"experimental · contra la masa" CON la advertencia del backtest incrustada en rojo en la
propia tarjeta (el optimizador la lee del JSON del backtest y la incluye en el bloque; si
algún día el backtest mejora, la advertencia cambia sola). No sustituye ninguna
recomendación y jugar dinero real lo decide siempre Marc. **Cautela adicional sobre los
EV absolutos:** el EV de cola se apoya en la probabilidad conjunta de 14 signos de la
mezcla motor+Losilla — un pequeño optimismo por partido se compone a la 14ª potencia, así
que los €/jornada mostrados son techo, no promesa (los EV modelo de lo jugado promedian
~26€/jornada frente a los ~14,5€/jornada cobrados de verdad).

**Para la próxima revisión:** re-evaluar TEST B cuando haya ~25 jornadas con % LAE
capturados en vivo (hacia marzo 2027); candidato natural: corrección de correlación de
masa (overdispersión) y jugar el boleto EV solo en semanas de bote (protocolo de bote,
donde el EV de cola se dispara con fondo extra).

### 2026-10-14 — La Valiente en modo sombra: una sorpresa formal por jornada, publicada y medida, sin dinero hasta graduarse

Marc pidió "un peldaño de aprendizaje" para que la web se atreva a señalar resultados
sorpresa. La investigación mundial (INVESTIGACION_SORPRESAS.md) dice que nadie predice la
sorpresa concreta, y el experimento del mismo día lo confirmó en casa: el selector ingenuo
(máxima brecha modelo-vs-masa) acertó 1/13 (8%) declarando 28% — cosechaba las
sobreestimaciones de X del propio motor (winner's curse), no los errores de la masa. Las
valientes que SÍ pagaron (Regla 14a, 4 confirmaciones) tenían señal contextual dura detrás.
`senal_valiente.py` formaliza exactamente eso.

**Criterio prerregistrado (en el docstring del módulo; no se toca sin nuevo backtest):**
signo no-favorito con prob motor 18-45% que cumpla (a) al menos UNA señal contextual dura
— revulsivo con debut/2º partido FUERA (ceses_actuales + ajuste_revulsivo del motor),
empatador/némesis cuando el signo es X (equipos_x_fiabilidad), H2H caótico ≥50% de
sorpresas (historial_enfrentamientos, ≥2 casos con cuotas), o sobre-compra del público
(el rival favorito viene de ≥2 sorpresas positivas en sus últimos 3 partidos Y la masa
juega su signo ≥10 pts por encima del motor) — y (b) FILTRO de pago: % de apostantes LAE
del signo ≥8 pts por debajo de la prob del motor. Máximo UNA por jornada (mayor ventaja
sobre la masa; desempate por nº de señales y nº de partido). Si ninguna cumple, se declara
"no hay valiente": decirlo es parte del diseño.

**Backtest retrospectivo prerregistrado (`backtest_valiente.py`, ejecutado ANTES de
desplegar, snapshots pre-cierre inmutables + % LAE versionados, sin fuga de futuro):**
10 valientes en 13 jornadas (J5, J10 y J13 sin valiente — el criterio supo callarse),
**4 aciertos cuando se esperaban 3,08** (40% real vs 31% medio declarado); pago hipotético
36,16€ sobre 10€ apostados (1€/valiente a cuota pari-mutuel 100/%masa). Veredicto
prerregistrado: **VERDE** (aciertos ≥ esperados con ≥2 aciertos) — la señal merece la
sombra, sigue sin merecer dinero. Contraste con el selector ingenuo refutado el mismo día:
1/13 (8%) vs 28% declarado. Caveat honesto, documentado también en el JSON: las señales
empatador/némesis usan la foto de HOY de equipos_x_fiabilidad (los umbrales son históricos
23/24-25/26 y apenas se mueven, pero la columna 26/27 y la fiabilidad-némesis incorporan
jornadas ya jugadas → fuga leve); el H2H es de temporadas anteriores (limpio); revulsivo y
sobrecompra se reconstruyen con fechas (limpios). Y la muestra es 13: por eso sombra.

**Marcador de sombra (`data/memoria_ia/marcador_valiente.json`, enganchado al ciclo de
aprendizaje en generar_artefactos_compuerta_aprendizaje):** registra cada valiente al
cerrar su jornada (verificando nombres del fixture, no solo el nº — la numeración se
reinicia cada temporada) con prob declarada, % masa, señales, acierto y pago hipotético.
**Criterio de graduación prerregistrado (también escrito en el propio JSON):** con ≥12
valientes, si aciertos reales ≥ esperados (suma de probs declaradas) y ≥3 aciertos →
"candidata_a_dinero" y se avisa a Marc; si aciertos < 60% de lo esperado → "suspendida";
entre medias sigue en sombra. El criterio no se cambia después de ver los datos.

**Piezas:** `senal_valiente.py` (pipeline, tras el optimizador EV; bloque `valiente` en
ultima_prediccion.json y en el espejo de jornada; retirado por limpiar_prediccion_bloqueada
cuando la predicción se bloquea), `backtest_valiente.py` (bajo demanda), tarjeta
"🎯 La Valiente · modo sombra" en la pestaña Predicción (pick, señales, marcador acumulado,
advertencia del backtest incrustada y aviso "sin dinero hasta graduarse"; si no hay
valiente, la tarjeta lo dice). La recomendación conservadora, el boleto millonario y el
boleto EV quedan intactos. 37 tests nuevos (tests/test_senal_valiente.py).

**Nota:** el punto "tabla de calibración por bandas del favorito" de la misma petición ya
estaba implantado desde el candidato 5 (`calibracion_favorito` dentro de rps_calibracion en
metricas_probabilisticas.json + tabla en la tarjeta "Calidad probabilística"): no se duplica.

### 2026-10-14 — Vetos v2 de La Valiente: prerregistrados, probados y NO desplegados (el prerregistro manda)

Marc revisó el backtest v1 y su crítica era certera: "meterle sorpresa al Real Madrid no
es ser valiente, es suicidio colectivo; y al Betis-Osasuna tampoco" — los 6 fallos
compartían firma (X contra favorito claro) y nuestro propio estudio dice que los grandes
casi nunca empatan (Barcelona 9,8% X, Madrid 15,6%, Atleti 17,2%). Se aprobaron dos vetos:
**VETO GRANDES** (nada en partidos donde un equipo con <18% de X histórico en
equipos_x_fiabilidad.json sea el favorito del motor — cubre a los tres grandes y al
Cartagena 16,7% sin hardcodear nombres) y **VETO FAVORITO CLARO** (nada contra favoritos
del motor ≥55%). Regla de despliegue prerregistrada ANTES de re-ejecutar: v2 se despliega
solo si mantiene el veredicto VERDE y el ratio aciertos/esperados no baja del 1,30 de v1.

**Resultado del backtest v2 (mismos snapshots pre-cierre y % LAE):** 9 valientes,
**3 aciertos vs 2,87 esperados (ratio 1,05)** y 17,10€ hipotéticos sobre 9€ — frente a
los 10/4/3,08 (ratio 1,30) y 36,16€/10€ de v1. Sigue VERDE, pero empeora en las dos
métricas. El porqué, visto en el detalle: los vetos efectivamente quitan Madrid-Málaga
(J3, grandes), Elche-Madrid (J7, grandes) y Betis-Osasuna (J12, favorito 58%)... pero
también **2 de los 4 aciertos** (Athletic-Elche J6 con favorito 55,3% y Castellón-Ceuta
J11 con 55,8% — la X pagó en ambos), y los picks sustitutos que emergen al re-ranquear
las jornadas vetadas fallaron 3 de 4 (J3 Cádiz-Valladolid, J11 Almería-Burgos,
J12 Almería-Leganés; solo acertó J6 Valladolid-Oviedo). La intuición de "no desafíes al
Madrid" es correcta y el veto GRANDES solo quitó fallos; el umbral del 55% es el que
corta carne además de grasa — la zona 55-56% fue justo donde la X valiente pagó.

**Consecuencia aplicada (el prerregistro manda):** los vetos quedan en el código,
testeados y reproducibles, pero **desactivados** (`VETOS_V2_ACTIVOS = False` en
senal_valiente.py); el criterio vivo sigue siendo v1 y la advertencia de la web sigue
leyendo el backtest canónico (4/10). El experimento completo queda versionado en
`backtest_valiente.json` → `experimento_vetos_v2` (ratios, jornadas, decisión). Para la
próxima revisión, con ~25 jornadas: re-probar los vetos POR SEPARADO (el de grandes solo
quitó fallos y probablemente merece vivir; el del 55% necesita más muestra o un umbral
más alto), siempre con nuevo prerregistro — y nunca ajustando el umbral después de ver
los datos, que es exactamente el pecado que este log existe para impedir. 8 tests nuevos
(45 en el módulo, suite completa en verde).

### 2026-10-15 — Meta-aprendizaje por módulo + pestaña 🧪 Laboratorio (frenos prerregistrados; nada estructural se auto-cambia)

Marc aprobó que cada módulo con promesa propia lleve su cuaderno y que la web lo cuente
"a la 1ª y de manera clara". Pieza central: `aprendizaje_modulos.py`, enganchado al ciclo
de aprendizaje (`generar_artefactos_compuerta_aprendizaje.py`, mismo patrón que el
marcador de La Valiente: import tardío + try, un fallo suyo no tumba la compuerta).

**1) Cuaderno (`data/memoria_ia/aprendizaje_modulos.json`)**, por jornada cerrada de la
temporada (filtro anti-reinicio-de-numeración: % LAE versionados, como la Valiente), todo
con datos pre-cierre (snapshots inmutables + % LAE versionados):
- **Dixon-Coles**: re-entrenado a la víspera (patrón test_b del backtest), RPS propio vs
  motor completo vs mercado Losilla, aciertos y sesgo por signo. Foto J1-J12 (100
  partidos cubiertos): **RPS D-C 0,200 vs mercado 0,206 vs motor 0,213** — cumple su
  promesa de igualar/batir al mercado. La fila D-C se cachea por jornada (entrenar es
  caro); el resto se recalcula cada ciclo para recoger datos que llegan tarde
  (escrutinios).
- **Boleto EV**: signos (del snapshot pre-cierre desde la J14; para J1-J12, la
  reconstrucción walk-forward del backtest prerregistrado), aciertos y premio hipotético
  con la TABLA REAL del escrutinio (`calcular_premio_multicolumna`), vs conservadora y
  vs lo jugado. Foto: 39,67€ vs 64,63€ (conservadora) vs 159,74€ (jugado) — coherente
  con el TEST B (39,64€/159,74€); sigue bajo su umbral de sanidad y así se muestra.
- **La Valiente**: fila del marcador de sombra (o del backtest mientras se estrena) +
  **atribución POR SEÑAL** nueva en `marcador_valiente.json` (resumen.por_senal:
  valientes/aciertos/esperados por señal; una valiente con dos señales suma en ambas).
- **Revulsivo**: cada caso activado con resultado y veredicto prerregistrado por
  dirección del empuje (fuera sube el 2: ayudó=2, neutro=X, perjudicó=1; en casa recorta
  el 1: perjudicó=1, ayudó=X/2) + sorpresa_vs_mercado del caso (puntos reales − puntos
  esperados por el mercado Losilla del snapshot). Único caso 26/27: Valencia debut de
  Aguirre fuera (J12, salió X → neutro). Jornadas anteriores al módulo: "sin_traza",
  honesto.

**2) Auto-correcciones acotadas** (solo parámetros finos; el peso D-C y los
umbrales/vetos de la Valiente NUNCA se auto-cambian), cada freno escrito en el código:
- **Factor de overdispersión de acertantes** (reparto EV): mediana real/modelo sobre
  celdas con ≥10 acertantes reales, SOLO con ≥10 escrutinios, acotado [0,5x-2x]
  (`ajustes_automaticos.json` → lo lee `optimizador_ev_premio` y lo re-acota
  `EvaluadorEV` por si el JSON llegara corrupto). Reconstrucción walk-forward sin fuga:
  con 8-9 escrutinios NO dispara; con 10 → 0,94; con 11 → **0,96** (cuadra con el TEST A:
  mediana modelo/real 1,042 ⇒ real/modelo ≈0,96 — el modelo SOBRE-estima levemente los
  acertantes y el factor lo corrige hacia abajo, EV ligeramente más alto y más honesto).
- **Re-estimación del efecto revulsivo**: agrega los casos 26/27 al estudio base (70
  ceses) con su MISMO factor de conversión pts/sorpresa, SOLO con ≥10 casos nuevos por
  lado, acotado ±8 pts (bloque `reestimacion_2627` de `efecto_revulsivo.json`; el motor
  lo lee en `_efectos_revulsivo()` re-acotando). Hoy: 1 caso fuera, 0 en casa → freno
  activo, sin ajuste (verificado).
- **Suspensión por señal de La Valiente** (`senal_valiente.py`): una señal con ≥8
  valientes propias en el marcador REAL y aciertos <50% de esperados se suspende sola
  (deja de contar como señal dura en el bloque VIVO; el backtest canónico sigue
  evaluando v1 íntegro), se anuncia (`LA_VALIENTE_SENAL_SUSPENDIDA`) y reactivarla lo
  decide Marc. Hoy: 0 valientes reales → nada suspendido (verificado).

**3) Auto-auditoría con puerta** (`auditoria_automatica.json`, cada 5 jornadas
cerradas, SIN aplicar nada): barrido del peso D-C sobre la era-D-C acumulada (jornadas
cuyo snapshot ya traza dixon_coles; candidato solo con mejora RPS >0,002 y ≥60 partidos,
los umbrales del 13/10) y vetos v2 de la Valiente POR SEPARADO vía
`evaluar_criterio(tipos_vetos=...)` (candidato solo con ≥25 jornadas, VERDE y ratio ≥
vivo, la regla del 14/10). Primera ejecución (11 cerradas): **sin cambios** — mejor peso
extra 1,0 con mejora 0,0076 pero solo 14 partidos era-D-C (<60); veto grandes ratio 1,29
vs 1,30 del vivo y veto 55% ratio 1,03, ambos con 13 jornadas (<25). Próxima a las 16.
Los candidatos, cuando los haya, salen como banda "CANDIDATO A CAMBIO … decides tú" en
la pestaña Laboratorio y como bloque en el contexto del chat IA.

**Pestaña 🧪 Laboratorio** (tras Liga 26/27): portada SIN tablas — 4 tarjetas grandes
(icono, UN número titular, UN semáforo con texto corto: verde=cumple su promesa,
ámbar=en vigilancia, rojo=suspendido/bajo promesa), cada una desplegable (details) a su
tabla jornada a jornada con el "último ajuste automático" (fecha, magnitud, freno);
leyenda de colores al pie; si el cuaderno no existe aún, "el cuaderno se estrena al
cerrar la próxima jornada". Los semáforos/números se calculan en Python (testeados), la
web solo pinta. Verificado en navegador real (servidor estático): con datos, con los
JSON ausentes y en ancho móvil; consola limpia.

**Tests**: 38 nuevos (`tests/test_aprendizaje_modulos.py`) — cuaderno, cada freno
incluido que NO dispara bajo mínimos, clamps (2x, ±8), puerta de la auditoría, semáforos
y cableado web. Suite completa: **591 en verde**.

### 2026-10-17 — Fijos calibrados: la DECISIÓN de cobertura ve al favorito corregido por su banda real (prerregistro ANTES de ejecutar el backtest)

Petición de Marc (17/10, tras caer Villarreal 62% y Eibar 42% como fijos asumidos):
"saber dónde colocamos fijos acertables". El diagnóstico ya estaba medido: la tabla
`rps_calibracion.calibracion_favorito` (250 partidos) dice que el motor es INFRAconfiado
en favoritos (30-40→40,5% real, 40-50→56,4%, 50-60→64,6%, 60-70→74,1% con n=27), pero
las asignaciones fijo/doble/triple (`prioridad_cobertura/doble/triple` y los campos
`prioridad_cobertura_*` que consume `computeAssignments` en la web) seguían usando las
probabilidades CRUDAS. Esto NO toca las probabilidades publicadas, ni el RPS, ni la
recomendación conservadora, ni `ajustar_por_calibracion` (que corrige el número final
publicado con sus propios frenos): solo cambia QUÉ partidos se llevan los dobles/triples.

**Diseño** (`motor_prediccion_quiniela.py`): `puntos_calibracion_favorito` (solo bandas
con n≥30, mismo freno de muestra que `ajustar_por_calibracion`) +
`prob_calibrada_favorito` (interpolación lineal de la corrección ENTRE centros de banda
— nada de escalones — con decaimiento a 0 en una banda fuera de los centros medidos y
identidad más allá o sin datos) + `probs_calibradas_cobertura` (favorito a su tasa real,
los otros dos signos reescalados proporcionalmente: el orden 2º/3º no cambia y el doble
cubre los mismos signos; solo cambia la COLOCACIÓN). Entra por la clave interna
`_probs_cobertura`, que `prioridad_cobertura/doble/triple` leen con preferencia, detrás
del flag `USAR_CALIBRACION_EN_COBERTURA`. Nota consciente: en la zona de decaimiento el
mapa puede ser levemente no monótono (62%→64,4 vs 54,3%→64,6); afecta décimas de margen,
se asume y queda escrito antes de mirar resultados.

**PRERREGISTRO del backtest** (`backtest_fijos_calibrados.py`, escrito ANTES de la
primera ejecución): reconstruir la colocación de las jornadas 26/27 cerradas con
snapshots INMUTABLES pre-cierre, presupuesto = la estructura REALMENTE jugada por
jornada (`quinielas_jugadas.json`, solo lectura), tabla de bandas reconstruida
WALK-FORWARD por jornada (solo revisiones de jornadas cerradas antes de N; las de la
temporada anterior siempre cuentan como pasado), y comparar signos-cubiertos-acertados
crudo vs calibrado. La puntuación calibrada se calcula como prioridad exportada + delta
de las funciones REALES del motor con/sin `_probs_cobertura` (lo que la reconstrucción
no capte se cancela en la resta; el desvío reconstrucción-vs-exportado se reporta).
CAVEAT honesto: `probabilidades_usadas` de las revisiones vienen del espejo
`data/predicciones/` (la misma fuente de la tabla de producción); el corte walk-forward
es por jornada, no por commit.

**UMBRAL PRERREGISTRADO** (escrito aquí antes de ver ningún número): la colocación
calibrada debe (a) cubrir en el ACUMULADO al menos los mismos signos acertados que la
cruda y (b) ganar ≥1 acierto neto acumulado. Si no cumple AMBAS,
`USAR_CALIBRACION_EN_COBERTURA` se queda en `False` y el experimento queda documentado
con sus números (patrón vetos v2 de La Valiente: el prerregistro manda).

**RESULTADO** (ejecutado tras escribir lo de arriba; `data/memoria_ia/
backtest_fijos_calibrados.json`): 9 jornadas evaluables (J5-J13; J1-J4 quedan fuera
honestamente porque su snapshot pre-cierre es de un motor anterior al 06/09 y no exporta
`prioridad_cobertura_*`). **Signos cubiertos acertados: 88 calibrado vs 87 crudo (+1
neto)**, ninguna jornada empeora, y el desvío máximo entre la prioridad cruda
reconstruida y la exportada fue ≤0,01 (la reconstrucción es fiel). Los cambios de
colocación fueron pocos y quirúrgicos: en J13 el calibrado movió el doble a
Bodø/Glimt-Dortmund (1X2... crudo "2" falló, calibrado "12" acertó el 1) financiándolo
desde Celta-Juventus (quedó fijo "2", que igualmente acertó). **Cumple el umbral
prerregistrado al milímetro → `USAR_CALIBRACION_EN_COBERTURA = True`.** Lectura honesta:
+1 sobre 9 jornadas es señal débil; el prerregistro manda en ambas direcciones, así que
se activa, pero queda apuntado que el seguimiento vivo es la tarjeta "Fijos por banda"
del Laboratorio (abajo) y que si en ~10 jornadas más la colocación calibrada acumula
peor que la cruda, se re-ejecuta este mismo backtest y el flag vuelve a `False` con
nueva entrada aquí.

**Aviso web "FIJO FORZADO"** (misma sesión): en el panel de avisos de `index.html`,
cuando un partido queda FIJO en la jugada ACTUAL (selectedSigns, como los avisos
existentes) y la probabilidad calibrada de su favorito queda <60%, sale la fila
"🎯 FIJO FORZADO: <partido> fijo al N% (banda real M%) — candidato nºK si sueltas un
doble", ordenadas de más débil a menos (nº1 = el primero a cubrir). La web replica la
interpolación en JS (`probCalibradaFavorito`, mismas reglas: n≥30, decaimiento,
identidad sin datos) leyendo la tabla de `metricas_probabilisticas.json` que ya carga;
sin métricas no se muestra nada (identidad ⇒ sin falsa alarma). Se oculta en cuanto el
partido se cubre con doble/triple.

**Tarjeta Laboratorio "Fijos por banda"** (misma sesión): `aprendizaje_modulos.py` añade
al cuaderno la fila `fijos_banda` (por jornada cerrada, los FIJOS realmente jugados de
`quinielas_jugadas.json` con la probabilidad pre-cierre de su signo, agrupados por banda
y comparados con la promesa de la banda real) y el resumen con semáforo (verde si los
fijos aciertan ≥ lo que prometen sus bandas; ámbar en vigilancia/muestra <10; rojo por
debajo). Solo reporta: ninguna auto-corrección nueva.

## 2026-10-17 — Estudio "VER sorpresas": precursores en NUESTROS datos, prerregistrado

**Contexto**: Marc pidió estudiar si se puede "aprender a VER los resultados sorpresa, con
todo lo aprendido que sucede en varios partidos". La investigación mundial (14/10) dejó
cerrada la sorpresa concreta (nadie la predice) y abierto minar los datos propios con
prerregistro. Estudio on-demand nuevo: `estudio_ver_sorpresas.py` (patrón
`estudio_distribucion_signos.py`), salida `data/memoria_ia/estudio_ver_sorpresas.json`,
Parte 4 nueva en `INVESTIGACION_SORPRESAS.md`.

**PRERREGISTRO** (en el docstring del script, escrito ANTES de calcular): sorpresa = no
gana el favorito (motor: mayor probabilidad; cuotas: cuota mínima). 16 features en lista
cerrada (A1-A10 sobre 393 partidos del motor 25/26-26/27; B1-B6 sobre 2.525 partidos con
cuotas 23/24-25/26) + 6 tests de clustering (C1-C6 sobre 223 jornadas LAE con % público).
Veredicto: UTILIZABLE = n≥30 y |diff| ≥ 2 EE; DÉBIL ≥ 1 EE; clustering p<0,05
(permutación estratificada por banda de favorito, 2.000 permutaciones, semilla fija
20261017). Candidata a señal solo si UTILIZABLE, sube la tasa y es coherente entre
datasets. Sin fuga de futuro: rachas y H2H del dataset B recalculados acumulados; el
archivo H2H agregado solo se aplica a filas 26/27; fuga mínima declarada en
equipos_x_fiabilidad (incluye los pocos partidos 26/27 ya jugados).

**RESULTADOS** (tabla completa en la Parte 4):
- Clustering: NO hay. C1 p=0,29; C3 (favoritos claros) p=0,83; persistencia tras jornada
  loca z=0,5; dispersión motor 1,26 (28 jornadas, compatible con 1). La independencia de
  la literatura, confirmada en casa; "tras jornada loca no tocar nada" queda con número.
- Lo único que VE la sorpresa es la probabilidad misma (A1/B1, calibración pura).
- La brecha masa-motor mide el error del MOTOR (A4: masa ≥ motor+10 → 34,1% de sorpresa
  vs 60,4% sin; el motor espera 7,61 sorpresas/jornada y salen 6,39). Coherente con el
  selector ingenuo refutado el 14/10.
- Enterrados con número propio: racha del favorito (B4 z=0,5), H2H caótico (A8 z=0,55,
  B5 z=0,54 — la señal h2h_caotico de La Valiente queda bajo vigilancia de su freno),
  "Europa tumba favoritos" (B6: −11,3 pts, caen MENOS) y "entre semana hay más sorpresa"
  (C4: −5,1 pts, hay MENOS).
- **Candidatas (2)**, pendientes de backtest de señal con su propio prerregistro, SIN
  tocar `senal_valiente.py` hoy: `favorito_distinto_mercado` (64,3% de caída del favorito
  del motor cuando losilla no lo comparte, n=56, z=3,0) y `nemesis_en_partido` (+20,6
  pts, n=31, z=2,3, con circularidad in-sample declarada: exige walk-forward).

**Tests**: 13 nuevos (`tests/test_estudio_ver_sorpresas.py`): carga y definición de
sorpresa, veredictos sintéticos, racha sin fuga de futuro, fechas en los 4 formatos
reales, permutación detecta clustering extremo. Suite completa en verde antes del push.

## 2026-10-17 — PRERREGISTRO La Valiente v3: señal nueva, jubilación y pálpitos

Marc pidió que la máquina "sienta" las sorpresas con lo aprendido. Base: el estudio
propio del 17/10 (estudio_ver_sorpresas.py, commit 8822bc64b3) encontró la señal más
fuerte de la casa —favorito del motor ≠ favorito del mercado Losilla → el favorito
del motor cae el 64,3% (n=56, z=3,0)— y desmontó la señal h2h_caotico (sin soporte
en nuestros datos). Se prerregistran DOS cambios de criterio y uno de presentación,
con reglas de despliegue escritas ANTES de ejecutar el backtest (variantes por
separado, lección de los vetos v2):

- CAMBIO A (señal nueva `favorito_distinto_mercado`): para un candidato de signo S
  no-favorito del motor, dispara si el favorito del mercado Losilla del partido
  (mercado_losilla, presente en snapshots pre-cierre y en la predicción viva) es
  exactamente S. REGLA: se despliega solo si la variante v1+A mantiene el veredicto
  VERDE, su ratio aciertos/esperados es >= 1,15 y sus aciertos son >= los de v1 (4).
- CAMBIO B (jubilar `h2h_caotico`): REGLA: se jubila solo si la variante v1-B no
  reduce ni los aciertos ni el ratio respecto a v1 (es decir, la señal no aportaba).
- CAMBIO C (presentación, sin regla de datos): el bloque publica hasta 3 PÁLPITOS
  ordenados por el ranking ya prerregistrado (ventaja sobre masa, nº señales, num);
  el marcador de sombra y la graduación siguen midiendo SOLO el pálpito nº1 (la
  valiente); los nº2/3 se registran aparte como informativos, sin graduación.

El criterio vivo final = v1 + los cambios que pasen SU regla individual (verificando
también la variante combinada). Resultados y decisión: más abajo tras la ejecución.

**RESULTADO del prerregistro v3 (ejecutado 17-18/10/2026, backtest_valiente.json →
experimento_palpitos_v3):** v1 = 10 valientes, 4 aciertos, ratio 1,30 · v1+A = idéntico
(la señal nueva no cambió ningún pick en J1-J13: PASA su regla y se estrena en vivo) ·
v1−B = 9 valientes, mismos 4 aciertos, ratio 1,40 (la única valiente que aportaba el
h2h era un fallo: PASA, se jubila) · v1+A−B (criterio vivo nuevo) = 9/4/1,40, VERDE,
34,75€ hipotéticos sobre 9€. Aplicado: SENALES_RETIRADAS = {h2h_caotico} en
senal_valiente.py, señal favorito_distinto_mercado activa, y el bloque publica hasta
3 PÁLPITOS ordenados (el nº1 sigue siendo la única valiente que mide el marcador).
Nota de los datos vivos: equipos_x_fiabilidad y fiabilidad-némesis se regeneran cada
ciclo, así que los picks reconstruidos de v1 difieren levemente de la foto del 14/10
(caveat ya documentado entonces); los totales se mantienen (10/4/1,30).

## 2026-10-19 — X DE AUTOR: el fijo aprende a jugarse el empate

Marc señaló (con razón) que el motor JAMÁS pone una X fija: el signo del fijo era
argmax puro, así que la decisión "me juego el empate" no existía. Política nueva en
el punto de decisión del FIJO (motor_prediccion_quiniela.py, x_de_autor()): X FIJA
cuando la X está a <=3 puntos del signo máximo Y hay equipo empatador en el partido
(umbral 32% general / 40% en su rol). Backtest previo (18/10, 250 partidos
aprendidos): empata en aciertos totales con el argmax (137/250 ambas) y sus X fijas
aciertan el 50% (2/4) vs ~24% base de la X. Dispara ~4 veces por 250 partidos: rara
a propósito. Trazada en el bloque (campo x_de_autor con razón) y banda propia en la
web; la examinan cada jornada la calibración por signo y las estadísticas de X fija
de la Regla 15. Solo aplica al FIJO: dobles y triples ya cubren la X por su criterio.
6 tests nuevos (suite 647 OK).

## 2026-10-19 — PRERREGISTRO: chip "💎 Tercero de Valor" (monetizar el pari-mutuel de los terceros)

Hallazgo que lo motiva (datos propios 26/27, sesión del 19-20/10): el signo de MENOR
probabilidad del motor ("el tercero") salió 42 veces en 196 partidos — 3 por jornada
de media, NINGUNA jornada con cero — cuando el modelo esperaba 44. El motor está bien
calibrado EN CONJUNTO y no hay edge en predecir CUÁL tercero cae (nadie lo logra:
INVESTIGACION_SORPRESAS.md). La monetización posible está en el pari-mutuel: terceros
que la masa juega muy por debajo de su probabilidad calibrada pagan desproporcionado
al caer (J14: el 2 del Depor, 28% real vs 15% de masa, acertado).

ADVERTENCIA de diseño que condiciona todo: el selector ingenuo de máxima brecha
modelo-vs-masa ya fue refutado en casa (14/10: 1/13 aciertos vs 28% declarado —
cosechaba las sobreestimaciones de X del propio motor). Por eso aquí la probabilidad
del tercero va CALIBRADA antes de compararla con la masa.

PRERREGISTRO (escrito ANTES de ejecutar el backtest; umbrales solo ajustables en este
prerregistro inicial, jamás tras ver resultados):

- Tercero = signo de MENOR probabilidad cruda del motor por partido (desempate: el
  primero en el orden 1, X, 2).
- CORRECCIÓN DE CALIBRACIÓN ELEGIDA (documentación exigida por el encargo): para
  signos no-favoritos NO existe tabla por bandas (solo el favorito la tiene:
  rps_calibracion.calibracion_favorito). `calibracion_por_signo` de
  metricas_probabilisticas.json tampoco tiene bandas: es el sesgo GLOBAL por signo
  (hoy n=250; la X se pronostica de media al 30,3% y sale el 22,0%). Se usa factor
  MULTIPLICATIVO por signo: prob_calibrada = prob_cruda × (frecuencia_real_pct /
  prob_media_pronosticada). Multiplicativo y no aditivo porque el sesgo está medido
  en la media (~30 pts): restar 8,3 puntos planos a un tercero del 18% lo
  sobrecorrige (y puede dar negativo). Freno de muestra prerregistrado: con menos de
  100 partidos evaluados se usa la probabilidad CRUDA y se DECLARA en el bloque
  (calibracion.metodo = "cruda_sin_calibrar"). El bloque publicado declara siempre
  método, n y factores (campo `calibracion`).
- Umbrales del chip: prob_calibrada >= 18% Y ventaja (prob_calibrada − % masa LAE
  del tercero) >= 6 puntos.
- Ranking de los 14 terceros por ventaja desc (desempate: prob_calibrada desc, luego
  nº de partido). El chip = mejor clasificado que cumple AMBOS umbrales (único que
  mide el marcador de sombra); se publica además el top-3 del ranking como
  informativo con su flag cumple_umbrales. Sin candidatos → "sin_tercero_valor".
- Backtest (backtest_tercero_valor.py): snapshots pre-cierre inmutables + % LAE
  versionados; la calibración se RECONSTRUYE por jornada sin fuga de futuro (misma
  fórmula que el artefacto vivo, solo con partidos evaluados antes de cada jornada;
  por debajo del freno de 100, esa jornada va con prob cruda y así queda registrado).
  Criterios: VERDE = aciertos >= esperados (suma de prob CALIBRADAS declaradas) y
  >= 2 aciertos; ROJO = aciertos < 60% de esperados → se publica en sombra con
  advertencia ROJA incrustada (como el EV); NEUTRO entre medias. Se despliega en
  sombra DECIDA LO QUE DECIDA el backtest.
- Graduación del marcador de sombra (marcador_tercero_valor.json, enganchado al
  ciclo de aprendizaje, idempotente por temporada+jornada con verificación de
  nombres del fixture como La Valiente): con >=12 chips evaluados, aciertos >=
  esperados y >= 3 → candidata_a_dinero (avisar a Marc); < 60% de esperados →
  suspendida; en medio, en_sombra.
- NO toca la recomendación conservadora ni ningún boleto; jugar dinero lo decide
  siempre Marc. Resultados del backtest: más abajo tras la ejecución.

**RESULTADO del prerregistro (ejecutado 19/10/2026, backtest_tercero_valor.json):**
14 chips en 15 jornadas (J15 pendiente), **1 acierto vs 3,83 esperados calibrados**
(3,47 crudos) → **ROJO** (26% de lo esperado, muy por debajo del 60%). Pago
hipotético 4,76€ sobre 14€ (el único acierto: J7 Deportivo-Sevilla → 2, masa 21%).
J1-J4 fueron con probabilidad cruda declarada (muestra < 100); J5-J14 con factor
por signo (la calibración movió el chip de signo X hacia 1/2 en varias jornadas:
el factor X ~0,73 hace justo lo que debía). Lectura honesta: incluso CALIBRADO,
el tercero de máxima ventaja sobre la masa sigue cosechando errores del motor más
que errores de la masa — coherente con el selector ingenuo refutado el 14/10 y
con la investigación (la sorpresa concreta no se predice). El prerregistro manda:
SE DESPLIEGA EN SOMBRA IGUALMENTE con la advertencia ROJA incrustada en el bloque
y pintada en rojo en la tarjeta web (como el EV), y el marcador de sombra decidirá
con el criterio de graduación (suspensión automática si sigue < 60% con >=12
chips). Los umbrales NO se retocan tras ver estos resultados.

Desplegado: `tercero_valor.py` (pipeline, tras senal_valiente.py), bloque
`tercero_valor` en ultima_prediccion.json + espejo (retirado por
limpiar_prediccion_bloqueada si la predicción se bloquea), marcador
`marcador_tercero_valor.json` enganchado a generar_artefactos_compuerta_aprendizaje
(idempotente por temporada+jornada, verificación de nombres del fixture),
medidor "💎 Regla de los Terceros" junto a la Regla 15 del panel de avisos
(reactivo a selectedSigns; sin probabilidades no pinta nada) y tarjeta
"💎 Tercero de Valor" tras La Valiente (se oculta sin datos). Verificado en
navegador real: tarjeta con chip J15 (Liverpool-Villarreal → 2, 28,8% calibrada
vs 11% masa) y advertencia roja; medidor en los tres estados (sin jugada /
14 fijos → cae con los 14 / 3 dobles+1 triple → sobrevive a P12); ambas piezas
sin romperse con los JSON/probabilidades ausentes y consola sin errores.
39 tests nuevos (tests/test_tercero_valor.py); suite 686 OK.

## 2026-10-21 — Estudio TERCEROS España (J1-14 2026-27) + autopsia Oporto-PSV

Peticion de Marc tras el 0-1 del Oporto (tercero con 13% de masa): buscar patron en
TODOS los resultados de Primera/Segunda/Liga F que salieron con el signo menos
apostado. `estudio_terceros_espana.py` (prerregistrado, solo reporta), informe en
`data/memoria_ia/estudio_terceros_espana.json`. Dataset: 139 partidos, 25 terceros (18%).

Veredictos prereg: T1 valor oculto x0,8 DESCARTADA (winner's curse, coincide con
backtest rojo de Tercero de Valor); T2 sobrecompra x0,46 DESCARTADA para terceros
(la sobrecompra tumba al favorito hacia la X, no hacia el tercero); T3 favorito
motor!=Losilla x0,96 DESCARTADA para terceros (sigue viva para "favorito cae");
T4 calidad/incertidumbre x0,99 DESCARTADA; T7 revulsivo/alertas x0,57 DESCARTADA;
T5 partido sin dueño (top<45) x1,48 INDETERMINADA (unica que roza; 21,4% vs 14,5%),
a seguimiento prospectivo. T6: Segunda 20% > Primera 16%; Liga F 18%.

Hallazgos descriptivos solidos: el tercero NUNCA fue X (0/25): es el 2 de un
visitante despreciado (19) o el 1 de un local sin respeto (6). Y hay equipos
tercero-genicos: Eibar F en 4 de los 5 terceros de Liga F; Levante en casa 2 de
los 6 "unos"; Real Oviedo y Granada 3 apariciones cada uno (ganan fuera cuando
nadie los ve, caen en casa de favoritos). Athletic masculino 3.

Autopsia Oporto-PSV (agente web): la señal ex-ante real era FAVORITO INFLADO
(8/8 en liga blanda + 0 pts y 5 encajados en Champions + 2-1 tirado en Sevilla
6 dias antes) -> valor honesto ~50/22/28, partido de cubrir, no de fijar. El 2
concreto era impredecible (mercado movio la linea HACIA el Oporto; PSV con 3
derrotas fuera seguidas y 6-7 bajas). Nueva pregunta de ojeador para favoritos
europeos en casa: "¿su fama viene de su liga o de Europa?". Caso 1 del cuaderno:
Brujas-Lens J15 (farol a medias; veredicto esta noche).

## 2026-10-21 — Radar de Tormenta desplegado en MODO SOMBRA

Peticion de Marc ("¿no hay algoritmo que ayude a VISUALIZAR que partido tendra el
resultado que nadie vaticina?"). Respuesta honesta: el partido exacto no lo predice
nadie (3 estudios + bibliografia); lo que si se puede señalar es la ZONA. Nuevo
`radar_tormenta.py` (patron senal_valiente): hasta 3 partidos con score >= 2
(+2 favorito motor <45% "sin dueño", unica hipotesis que rozo umbral en el estudio
de terceros; +2 por equipo del caos en su contexto: Eibar F, Levante en casa,
Oviedo/Granada fuera, Athletic), cada uno con su "signo del rayo" = signo NO-X de
menor masa LAE (los 25 terceros de J1-14: 19 doses, 6 unos, 0 equis). Publica el
bloque `radar_tormenta` en ultima_prediccion + espejo; insignia ⛈️ en la web sobre
el partido y tarjeta propia en el Laboratorio. Marcador prospectivo
`marcador_radar_tormenta.json` (concentracion de terceros dentro/fuera de zona;
graduacion prerregistrada: >=10 jornadas, dentro >= 1,5x fuera y >=5 capturados;
despido si dentro <= fuera). Advertencia de circularidad declarada: la lista de
caos sale de J1-14, el examen solo cuenta jornadas posteriores al despliegue.
Umbrales y lista congelados: cambiarlos exige nueva entrada aqui. En pipeline tras
tercero_valor.py; marcador en la compuerta de aprendizaje. 20 tests nuevos
(tests/test_radar_tormenta.py), suite 706 OK. Dry-run J15 (sin publicar): zona
Celtic-Celta rayo 2, Como-United rayo 1, Bayern-Arsenal rayo 2.

## 2026-10-26 — Estudio Copa del Rey 1ª eliminatoria (J17 sera la primera quiniela de Copa)

`ESTUDIO_COPA_1A_ELIMINATORIA.md` (3 temporadas, 110 cruces federacion vs 1ª/2ª,
listados Wikipedia completos). Claves: (1) Norma 40ª SELAE: LA PRORROGA CUENTA en
el signo (penaltis no) — corrige la intuicion "signo a 90'"; la X de Copa es
rarisima (5%) y esta sobrecomprada por la masa que no conoce la regla. (2) Vs
Primera el pequeño no gano en el campo NI UNA VEZ en 3 años (96% de doses). (3)
El 1 (12%) dobla a la X (5%) y vive solo contra SEGUNDA: la cobertura de sorpresa
en Copa es 12, jamas 2X/X (coincide con la doctrina del no-X). (4) Base por boleto
de 14: ~11,6 doses / ~1,7 unos / ~0,7 equis. (5) Aplazamiento por meteo → sorteo.
Ojeador J17: 4 cruces NO son David-Goliat (Minera-Cartagena derbi+artificial,
Don Benito-Extremadura, Arosa-Pontevedra, Tudelano-Zaragoza post-descenso); el
motor esta ciego (equipos de federacion sin datos, competicion mal resuelta como
"liga_extranjera" — pendiente arreglo del resolutor para Copa).

## 2026-10-30 — Señal FORMA INVERTIDA FUERTE validada en holdout

Backtest formal prerregistrado (umbral >=4 pts declarado el 24/10 tras el 0-3 de
Vallecas): entreno 23/24+24/25 (zona n=128: favorito local 38%/X 34%/2 28%) y
examen en frio con 25/26 (n=57: 39%/33%/28%; fuera de zona el favorito gana 55%).
Criterio de despliegue (favorito <=45% y n>=30 en holdout) superado. DESPLIEGUE:
señal oficial del OJEADOR desde la J18 (se calcula en los barridos y pesa en la
decision: favorito en zona = nunca fijo, cobertura con el signo del rayo o triple).
Integracion en radar_tormenta.py pendiente de un feed de forma por equipo en el
motor (candidato tecnico; no se improvisa). La X sigue siendo la escapatoria mas
frecuente en zona (33-34%): la señal degrada al favorito, no elige el signo.

## 2026-11-16 — Dos bugs de la J21 (fin de semana sin prediccion en la web)

1. **Salto prematuro de jornada objetivo.** `ultima_jornada_aprendida()` daba por
   aprendida una jornada en cuanto tenia jugada registrada y su PRIMERA fecha era
   <= hoy. Marc valido la J21 por la web el miercoles 12/11; el viernes 14 a las
   03:02 (dia del primer partido) la J21 paso a "aprendida", el objetivo salto a la
   J22 (cargada esa misma noche, partidos martes-jueves) y la compuerta bloqueo la
   prediccion de la J22 "hasta cerrar la 21": la web se quedo sin prediccion
   durante todo el fin de semana de la J21. Fix: una jornada solo cuenta como
   aprendida si su ULTIMO partido es estrictamente anterior a hoy
   (`fecha_mas_tardia_jornada_cargada`). Verificado contra el repo real
   congelando la fecha: 14/11 03:00 -> objetivo 21 (antes 22), 15/11 23:00 -> 21,
   16/11 -> 22, 09/11 -> 21. 3 tests nuevos en test_jornada_objetivo_quiniela.
2. **Mercado Losilla de otra jornada casado por numero.** El 8/11 22:28 (primera
   prediccion de la J21) Losilla aun publicaba la J20 y
   `partido_losilla_por_numero_o_equipos` caso por numero: el Almeria-Andorra (P3)
   heredo el 7/11/81 del Valencia-Madrid con ajuste de mercado activo. Ese estado
   contaminado es ademas el que quedo congelado en el snapshot pre-cierre
   (inmutable desde la primera generacion). Fix: `fuente_losilla_para_jornada()`
   vacia el bloque de probabilidades si su jornada no es la objetivo (3 tests en
   test_fuente_losilla_por_jornada). Pendiente de decidir con Marc: si el snapshot
   pre-cierre debe refrescarse hasta el primer partido en vez de congelarse en la
   primera generacion (hoy el backtest "pre-cierre" de la J21 evalua la foto del
   8/11, 9/14, y no la del cierre, 10/14). Suite: 712 OK.

## 2026-11-16 — Auditoria de la web (OK de Marc): premios reales, partido suspendido y rachas por fecha

1. **Premios inflados en el Historial.** `calcular_premios.py` valoraba cada boleto
   como el desarrollo DIRECTO de sus dobles/triples, aunque la jugada fuera una
   reducida (J16: 285,70 EUR calculados vs 24,26 reales; J17 2,76 vs 0; J18
   672,54 vs 0 -Marc lo confirmo-; J20 103,98 vs 6,82). Total web 1.368,96 vs
   335,06 reales. Ahora: `premio_eur` declarado en quinielas_jugadas.json manda
   (fuente `confirmado_usuario`, incluido el 0), una `modalidad` reducida sin
   premio declarado queda `pendiente_reducida` (nunca se estima), y un registro
   desalineado con la jugada se rehace. 5 tests nuevos.
2. **0-0 fantasma del Rayo-Athletic (11/10, suspendido al 25').** Estaba "Jugado
   0-0" en calendario_primera y entraba en forma/rachas. Correccion de datos via
   correcciones_resultados.json (estado_calendario "Suspendido", sin tocar la
   jornada 12 de la Quiniela, cuyo signo oficial LAE fue X), y guardia en los dos
   sincronizadores de calendario para no volver a marcarlo "Jugado". 2 tests.
3. **Rachas por numero de jornada, no por fecha** (`construir_clasificacion` en
   actualizar_ligas_football_data y `historial_liga` en recalcular_dinamicas):
   el Levante-Athletic aplazado (J5 jugado el 21/10) se colaba al principio y el
   Athletic salia con "6 sin perder" (real: 3; forma_5 9 -> 8). Patron
   numero-vs-fecha, 9a correccion. 2 tests. Suite: 721 OK.
Pendientes de decision (analisis entregado a Marc): snapshot pre-cierre
congelado en la 1a generacion; pesos dinamicos saturados en sus topes;
generador con 1 doble que no lo pone en el toss; lista de empatadores fuera del
cierre de fijos; chat sin la prediccion activa; diagnostico con falso positivo de
"jornada activa"; escrutinio placebo en fuente_losilla; ceses manuales.

## 2026-11-16 — "Solucionalo todo" (OK de Marc): siete mejoras de lectura y prediccion

1. **Cobertura de autor (motor).** Nueva `cobertura_de_autor()`: si hay un equipo
   empatador (>=32% X hist., >=40% en su rol, o >=40% en 26/27 con >=8 pj) y la X del
   motor esta >=28, el partido suma +90 de prioridad de doble y, si se dobla, el
   doble lleva la X aunque sea tercer signo. Backtest retrospectivo sobre los
   snapshots pre-cierre J1-J21: en los fijos señalados salio X el 38% (6/16) frente
   al 20% (31/154) del resto; 9 de los 16 señalados fueron fallo. Exportado como
   `cobertura_autor` por partido; la web lo respeta al generar dobles.
2. **Pesos dinamicos congelados** (`modo: congelado` en pesos_dinamicos.json):
   saturados en sus topes, el bucle repetia la misma leccion sin moverse.
   Descongelar = quitar "modo" (decision de Marc tras backtest referencia vs acumulado).
3. **Snapshot pre-cierre refrescado** en cada ciclo hasta el primer partido
   (`primer_partido_utc`), inmutable desde entonces; `creado_en` conserva la 1a foto.
4. **Control de calidad** compara con la jornada objetivo real (jornada_objetivo_quiniela),
   no con la de fecha maxima; y `detectar_jornada_activa()` del motor usa la misma logica.
5. **Escrutinio placebo**: `escrutinio_plausible()` rechaza plantillas (acertantes ==
   categoria, premios iguales o crecientes); 27 registros placebo borrados de fuente_losilla.
6. **Web**: con menos dobles que partidos sin dueño (<40%), los dobles van primero a
   los sin dueño; el doble respeta la X de la cobertura de autor; el panel de coste
   muestra la reducida al 13 conocida (3T+3D 24, 2T+5D 36, 4T+4D 128...); el chat recibe
   la PREDICCION ACTUAL justo tras las reglas (antes la recortaba el limite de contexto).
7. **Datos manuales**: ceses_actuales con Cadiz (Borja Jimenez 22/10), Oviedo (Raul
   Gonzalez 9/11), Ceuta (Lobera 8/11), Leganes (Carrion) y Albacete (Etxeberria);
   memoria_socio con la J21 (2.510 caracteres). Suite: 729 OK.

## 2026-11-16 — Liga F real en el motor (scraper gratuito)

`actualizar_liga_f.py` (Wikipedia EN "2026–27 Liga F": clasificacion, 13 "Game day" y
tabla cruzada; fallback ES; conserva el fichero previo con aviso si falla) escribe
`data/liga_f/clasificacion.json` y `resultados.json` (16 equipos, 87 partidos a 16/11)
con alias a los nombres "(F)" de La Quiniela (`nombre_canonico_liga_f`). En el motor,
`ajustar_por_liga_f()` mezcla al 80% un modelo de fuerza casa/fuera + forma (X
decreciente con el desequilibrio, logistica con +0,25 de campo) con el prior del
motor, solo si ambos equipos son (F) con >=3 pj; la calidad_datos sube de "baja" a
"media_baja" y se exporta `ajuste_liga_f`. Efecto J23: Granada-R.Madrid 24/25/52,
Eibar-Atletico 29/26/45, Tenerife-Madrid CFF 61/24/15 (antes: favorito en casa por
defecto). En el pipeline va antes de contexto_equipos. 18+4 tests; suite 751 OK. El
smoke de predecir() ya no reescribe el snapshot pre-cierre real (guardar_json del
modulo de snapshot anulado como el del motor).

### 2026-11-22 — Sorpresa Nombrada (modo sombra) y bono de hora RECHAZADO

**Origen.** Marc, tras Athletic 0-1 Espanyol (20/11) y Rayo 0-1 Valencia (21/11): "te recuerdo
tus respuestas cuando se da el resultado contra todo pronóstico: 'ningún dato daba ese
resultado'... eso se ha de saber ver ya", y pidió que el aprendizaje llegara a la web y a sus
algoritmos. En J23 la sorpresa nombrada a mano fue Madrid-Celta X (8%) y la real fue Rayo 0-1
Valencia (23%) con señales a la vista (el Valencia solo ganaba fuera, banquillo nuevo, sábado).

**Qué se decidió.** Módulo nuevo `sorpresa_nombrada.py` (patrón radar/valiente): UNA sorpresa
por jornada, dicha ANTES del cierre, en la franja 20-33% (nunca los 8%), con señales calculables
sin fuga de futuro (especialista de rol, banquillo nuevo esta temporada, H2H adverso reciente en
ese campo, empatador solo X, mercado Losilla >=4 pts por encima). Desempate por hora (antes el
que juega antes: el fallo temprano mata el 14). Bloque `sorpresa_nombrada` en la predicción +
tarjeta en la web + marcador `marcador_sorpresa_nombrada.json` con graduación prerregistrada
(>=10 jornadas: candidata si aciertos >= 1,2x esperados y >=4; despido si < 0,6x) y freno por
señal (>=8 nombradas y < 50% de esperados → suspendida). NO toca ningún boleto.

**Backtest prerregistrado (J1-J22, `backtest_sorpresa_nombrada.json`).** 19 nombradas, 7
salieron vs 5,5 esperadas (ratio 1,27), 6 vistas y no pagadas. Pero a nivel de candidata las
señales apenas separan (24% con señal vs 23% sin); `empatador` va por debajo (3/25). Veredicto:
en sombra, vale la disciplina de nombrar; el marcador real decide. En J23 (vivo) nombró
P2 Rayo-Valencia 2 (25%) por especialista de rol + banquillo nuevo: la que salió.

**Bono de hora en la prioridad de triple: RECHAZADO.** Probado 40/80/120/200 pts a los partidos
del primer día sobre los snapshots J1-J22 con la estructura 3T+3D de la web: 14 cubiertos pasan
de 1 a 0 y los aciertos medios no mejoran. Por prerregistro no se despliega; la hora solo
desempata dentro de la sorpresa nombrada.

### 2026-11-22 — Cierre J23 (12/14) y "Madrid CFF" sin sufijo (F) en el ajuste de Liga F

Tenerife (F) 0-3 Madrid CFF: el visitante llegó de la fuente LAE como "Madrid CFF" (sin "(F)") y
`es_equipo_liga_f()` lo descartó, así que `ajustar_por_liga_f()` no actuó en el partido (ajuste
nulo en la traza). Ahora un nombre con "CFF" (Club de Fútbol Femenino) cuenta como Liga F. Con
los datos de Wikipedia (Tenerife F casa 2-1-1, Madrid CFF fuera 1-1-3 con 17 goles encajados) el
1 habría seguido siendo favorito: el fallo no era del motor, pero la traza tiene que ser veraz.
Cierre J23 en el cuaderno: las dos sorpresas (Valencia 25%, Madrid CFF 22%) fueron visitantes en
la franja 20-25% y ningún boleto (sellado, web, fusión 18 EUR, motor automático) las cubría.

### 2026-11-23 — Columna Valiente europea (modo sombra) tras la bronca de Marc
- **Qué**: `columna_valiente.py` en el pipeline (tras sorpresa_nombrada), bloque `columna_valiente`, tarjeta 🎲 en la web, `marcador_columna_valiente.json` con graduación prerregistrada (≥6 jornadas europeas, media ≥ +0,5 aciertos vs masa → candidata; ≤ −1 → suspendida). Tests en `tests/test_columna_valiente.py`. Suite 775 OK.
- **Por qué**: en las 4 Champions 26/27 la columna de la masa hizo 10, 8, 8, 10 y nunca lleva X; salen 2-3 X por jornada. Marc: "de qué sirve anotar lo aprendido si luego no lo aplico". Reglas medidas (56 partidos): favorito <40 acierta 1/6 y la X sale 3/6; ≥80 nunca cae; español favorito fuera <60 falla por X.
- **Qué NO se automatiza**: el gigante 65-79 que cae (6/19): el selector por duda del motor acertó 1/4 in-sample → solo lista `gigantes_en_riesgo`; lo nombra el ojeador con las señales verificadas en 12/14 sorpresas (rotación/bajas anunciadas, rival en racha, favorito mal en Europa, césped artificial).
- **Decisión consciente**: NO extender `ajustar_por_revulsivo` a banquillos extranjeros: en Europa el entrenador nuevo estuvo en 0 de 14 sorpresas y el efecto se midió solo en ligas españolas. Los 30 banquillos J24 quedan verificados en el cuaderno.
- Backtest in-sample 38 vs 36 (advertencia explícita en el JSON): solo cuenta el marcador prospectivo.

### 2026-11-26 — Laboratorio "Algoritmos contra nuestros fallos": 6 piezas con prerregistro, 4 no actúan
Marc: "solucionalos todo, necesitamos ser mas rigurosos". Informe en `reports/Algoritmos contra nuestros fallos 1X2.md` (6 investigadores, notas en `research_notes/`). Cada pieza escribió su criterio en su JSON ANTES de calcular; lo que no cumple, no actúa.
- **calibracion_x.py** → `backtest_calibracion_x.json`: DESPLEGAR (walk-forward 488 partidos, log-loss 1,0025→0,9923, 20 jornadas mejoran/14 empeoran). Hallazgo contrario a la hipótesis: el motor SOBREestima la X en partidos parejos (150,8 predichas vs 108 reales), sobre todo fuera de España; la franja 65-80 NO está descalibrada (3,6 vs 3). Shin NO recorta la X en nuestras cuotas (2.525 partidos). Integrado en el motor como **TRAZA en sombra** (`trazabilidad_datos.laboratorio_x`), sin tocar probs: una tanda de jornadas antes de mandar.
- **prior_europeo.py** → NO_DESPLEGAR (82 partidos; mejora al motor pero pierde con el mercado Losilla en RPS 0,1868 vs 0,1841). No-op.
- **mezcla_benter.py** → NO_DESPLEGAR: fuera de muestra el mercado solo (log-loss 0,9262) bate a Benter (0,9312) y al motor actual (0,9584). α>0 en 23/23 folds pero no sobrevive. Implicación: el motor debe pesar MENOS en la probabilidad; se queda como generador de dobles. Pendiente de decidir con Marc bajar PESO_MERCADO_LOSILLA_POR_CALIDAD (no tocado).
- **elige8_ev.py** → bloque `elige8_ev` informativo en la predicción + tarjeta 🧮; bandera "recomendado" NO_DESPLEGAR (premio condicional dentro de factor 3 solo en 4/15). Backtest: "8 más probables" 2/15 y −22 €; edge 2/15 y −3 €.
- **ranker_favoritos.py** → bloque `favoritos_en_riesgo` (uno nombrado por jornada) + tarjeta 🛡️ + `marcador_ranker_favoritos.json`; walk-forward NO_SEPARA (n=42).
- **modelo_metricas_1x2.py**: `log_score_por_clase` (X: 1,206 vs 1: 0,785) y `regla_de_potencia` (Δ RPS 0,002 exige ~15.000 partidos; la temporada lleva 250) en `metricas_probabilisticas.json`.
- Pipeline: ranker tras sorpresa_nombrada, elige8_ev tras aplicar_elige8_seguro, los tres cuadernos tras generar_artefactos; marcador del ranker y enriquecido de métricas en la compuerta. Pestaña Laboratorio: semáforo de los 6 veredictos. Suite 876 OK.
- Pendiente: optimizador_boleto.py (punto 3) en construcción con su backtest.

### 2026-11-26 (tarde) — Optimizador exacto de boleto (punto 3) publicado en sombra
- `optimizador_boleto.py` (P(k) exacta por Poisson-binomial sobre masa cubierta; premio 12-14 exacto con rivales ~Poisson(N·P_masa) a la Clair-Letscher; búsqueda: estructuras (t,d) ≤ presupuesto rellenadas por p2/p1 para dobles y 1/(p1+p2) para triples + hill-climbing a distancia 1 y 2). `publicar_optimizador_boleto.py` escribe el bloque `optimizador_boleto` (objetivo **P13plus**, 18 columnas, alternativas 9/16/24/32/48, lectura contra la masa) tras columna_valiente; tarjeta 🎯 en la web. Tests 16 + 2.
- Backtest prerregistrado (`backtest_optimizador_boleto.json`, 22 jornadas 26/27 jugadas, mismo presupuesto en columnas, snapshot y masa pre-cierre): nosotros 237,72 € reales y 2 jornadas de 13+; **P13plus 521,81 € simulados y 3 de 13+ (+9/−9 jornadas en aciertos): cumple C1 y C2**; P14 624 €/3; `premio_esperado` 338 €/0 treces → NO cumple C2, solo lectura de cola. Matiz: el escrutinio de J14 es placebo (premio estimado por modelo); sin J14, P13plus 143 € vs 205 € nuestros y P14 245 €. El premio simulado orienta, no decide; los aciertos de la mejor columna son la métrica fiable.
- J24 en vivo con 18 col: `1 12 1 1 2 2 2 2 1 1 1X2 1X2 2 1` (dos triples en los sin dueño, doble 12 en Feyenoord-Oporto): la misma estructura que selló Marc salvo el doble (él 1X en Inter).

### 2026-11-26 (noche) — Bug: los bloques en sombra se reescribían DESPUÉS del pitido inicial
- **Qué pasó**: a las 08:02 del 26/11 eduardolosilla.es ya servía la J25; el motor (que ignora el mercado si la jornada no coincide, fix del 16/11) se quedó sin mercado para la J24 EN JUEGO y publicó probabilidades planas (Arsenal 26/36/38 en vez de 50/26/24). Los módulos en sombra reescribieron sus bloques en `data/predicciones/jornada_24.json` con esas probabilidades (columna valiente pasó a `1 2 1 1 X 2 X 2 1 1 X 1 2 1` con P5 X por el bloque plano... y el ranker a "sin favoritos"). Los seis marcadores (valiente, radar, tercero, sorpresa nombrada, columna valiente, ranker) leen ese fichero al cerrar: habrían medido lo que nadie dijo antes del cierre.
- **Fix**: `congelar_bloques_sombra.py` al final de la cadena de predicción (ambas listas): si la jornada ha empezado (`primer_partido_utc` del snapshot ≤ ahora) restaura en el espejo y en `ultima_prediccion.json` los bloques en sombra tal y como están en el snapshot pre-cierre inmutable, y retira los que no existían al cierre (optimizador y Elige 8 EV nacieron después del cierre de la J24: no se miden esta jornada). Verificado en local sobre la J24 y 3 tests. Suite 881 OK.
- **Pendiente de decisión (solo reportar)**: congelar la predicción ENTERA al cierre (partidos y probabilidades desde el snapshot) para que la web no muestre probabilidades planas de una jornada en juego cuando Losilla cambia de jornada. Afecta al motor y a la web: no se toca sin OK de Marc.

### 2026-11-26 (noche) — "¿Nos hubiera ido mejor con estas decisiones?" Backtest por fuente de probabilidad
`backtest_optimizador_boleto.py --fuente mezcla|mercado|motor --rapido` (22 jornadas 26/27 jugadas, mismo presupuesto, snapshot y masa pre-cierre, J14 con escrutinio placebo → premio por modelo):
| fuente | variante | premio sim. | sin J14 | 13+ | jornadas +/− vs nosotros |
| nosotros (real) | — | 237,72 € | 204,98 € | 2 | — |
| mezcla 50/50 | P13plus | 522 € | 143 € | 3 | +9/−9 |
| solo Losilla | P13plus | 574 € | 194 € | 2 | +10/−8 |
| solo motor | P13plus | 181 € | 141 € | 2 | +7/−9 |
Lectura honesta: con el optimizador sobre el mercado solo habríamos quedado prácticamente IGUAL en dinero (194 vs 205 € sin la J14 dudosa) y un poco mejor en aciertos (+10/−8). El motor solo es claramente lo peor. La ganancia de "bajar el peso del motor" está en la calidad del número (log-loss), no en el signo top (motor 205 vs Losilla 207 aciertos de 376; en los 69 desacuerdos 22-24) ni en el boleto de esta temporada. No se cambia nada sin OK de Marc.

### 2026-11-26 (noche) — Las dos decisiones de Marc ("soluciona los 2 casos")
**1. El mercado manda en la probabilidad (`PESO_MERCADO_MANDA = 0.85`).** `ajustar_por_mercado_losilla` eleva a 0,85 cualquier peso por calidad inferior (la tabla 0,15-0,65 y el suelo 0,45 quedan como mínimo histórico). Medido sobre 376 partidos con mercado (`mezcla_benter.construir_dataset`): log-loss del publicado 0,9760 → 0,9465 con 0,85 (0,80: 0,9473; 0,90: 0,9465; 1,00: 0,9495; óptimo por calidad 0,80 baja/alta y 1,00 media_baja); RPS 0,2038 → 0,1969; acierto del signo top 205 → 208. La ganancia es el NÚMERO (dónde van dobles y triples), no el signo. El motor sigue aportando las capas posteriores (lesiones, revulsivo, motivación, calibración) y la estructura. Boleto: optimizador sobre solo-Losilla ≈ lo jugado (194 vs 205 € sin J14; +10/−8 jornadas en aciertos); solo-motor claramente peor (141 €). Tests del motor reescritos (3 nuevos sustituyen a los 6 de pesos antiguos). In-sample sobre una temporada: se re-mide con `mezcla_benter.py` en cada cierre.
**2. Predicción congelada al cierre.** `congelar_bloques_sombra.py` (ahora al FINAL de la cadena, tras `backtesting_pre_cierre.py`, en ambas listas) restaura desde el snapshot pre-cierre, cuando la jornada ha empezado, los 14 partidos (probabilidades, signos, coberturas, trazas), el pleno, los bloques de decisión (coste, resumen, EV, Elige 8, millonario, rankings, alertas) y los bloques en sombra; solo quedan vivos `resultado`/`signo_oficial` (y estado) por partido y pleno. Marca `prediccion_congelada_al_cierre` y banda 🔒 en la web. Verificado en local sobre la J24: Arsenal vuelve a 62,5/22,4/15,1 con el 1-1 real encima. Suite 878 OK.

### 2026-11-27 — Auditoría total del repositorio y 164 arreglos
- **Auditoría** (workflow, 574 agentes, solo lectura): 260 hallazgos, 255 confirmados por doble verificación (43 altos, 108 medios, 104 bajos). Informe por paquetes en `reports/auditoria_2611/`.
- **Base común**: `cronologia_jornadas.py` (fecha real, temporada, jornadas cronológicas, `prediccion_del_cierre`). Sustituye las ordenaciones por número en todos los módulos que lo necesitaban.
- **Arreglos por paquete** (cada uno con revisor independiente y segunda pasada): motor 16, memoria/orden 10, aprendizaje 32, marcadores/snapshot 17, premios 18, fuentes 27, pipeline/boleto 13, web 22, tests/docs 9. Destacados: el buscador de nombres ya no da a equipos extranjeros o de Copa los datos de clubes españoles; el Betis deja de recibir el perfil de "Bélgica"; un único dueño del reparto de dobles y triples (el motor), la web lo enseña tal cual; marcadores en sombra reconstruidos desde el snapshot del cierre; recaudación de J23 2.940.306,75 € (no 294 M); premios falsos de J8/J15/J19 y memoria_socio corregidos; resultado falso de Google retirado; el motor ya no escribe el snapshot; el aprendizaje usa la predicción del cierre (umbrales de ajuste recalculados).
- **Reparaciones de datos**: marcadores de sombra, memoria_socio, J23 de porcentajes_lae, mundial_2026_resultados, historial_premios, campo `temporada` en quinielas_jugadas (sin tocar signos ni premios).
- **Pendiente de decisión de Marc** (no tocado): calibraciones heredadas del motor antiguo con el mercado a 0,85 (inflan favoritos +4 a +18), riesgo del revulsivo en la incertidumbre, patrón por posición, motivos del boleto millonario, segunda mezcla 50/50 de los optimizadores, umbral de premios <1,5 €, aviso de Elige 8 doméstico, cron externo, archivar 25/26 antes de que la J28 de 26/27 pise jornada_28.json (~14/12), J19/J23 sin premio, J21 Elige 8.
- **Fuera del repo (solo informe)**: rotar las claves de Groq y Tavily que siguen en el historial git público; slug de OpenRouter retirado en el Worker.
- Suite: 1.431 tests OK. Web verificada en local sin errores de consola.

### 2026-11-28 — ¿Llevar al motor la regla del doble 1X? Medido: no
Marc: "aprendizaje para la memoria, pero para el algoritmo de uso para predecir". Backtest sobre los 140 dobles que puso el motor en jornadas cerradas (foto del cierre, `cronologia_jornadas.prediccion_del_cierre`): el 2 de sus 85 dobles 1X salió 23 veces frente a 20,5 esperadas por el motor (bien calibrado); corregir el 2 ×1,35 al elegir el compañero cambia 50 dobles, 17 ganan y 16 pierden. Con ×1,2: +1; con ×1,5: −1. El +38% de nuestros boletos (57 dobles) es sesgo de las elecciones a mano. Decisión: NO cambiar `doble_top` del motor; la regla R01 del revisor baja a severidad media y queda como aviso para boletos manuales (dato actualizado en `reglas_boleto.json`). En los dobles 12 del motor la X salió 1 vez frente a 5,1 esperadas: coherente con la sobreestimación de la X ya medida por `calibracion_x`.

## 2026-11-28 — J25 sellada y correcciones del historial

- J25 sellada por Marc en Losilla (operación 62425311, 28/11 10:35): 3T+3D a medida al Super 13, 24 apuestas, 18,00 €. Signos 1 · 2 · 2 · 1 · 1X · 2 · 1X2 · 12 · 1 · 1X2 · 1X · 1 · 1X2 · 1, pleno Espanyol-Getafe 2-1, sin Elige 8. Pasó por revisar_boleto.py antes de sellar.
- Correcciones desde el listado de operaciones de Losilla: premio J18 39,54 € (figuraba 0), premio J23 2,96 €, J19 sin premio, J21 costó 7,50 € (incluía Elige 8, figuraba 4,50). Actualizados quinielas_jugadas.json y memoria_socio.

## 2026-12-11 — La X sin cubrir y la colocación de los dobles (Marc: "con todos los boletos que llevamos ya debería saber leerlo")

Medido, con hipótesis escritas antes de ejecutar (`estudio_colocacion_dobles.py`, `estudio_x_pocos_goles.py`, informes en `reports/`):

- **Hecho:** 39 de nuestros 92 fallos sellados en 26/27 fueron una X sin cubrir (42 %; la X es el 23 % de los resultados). De 76 fijos caídos, 38 fueron con X. La auditoría externa del mismo día, con las 27 jugadas, da 46 de 112.
- **Colocación (lo que sí falla):** solo el 26 % de nuestros 76 dobles estaba en partidos sin dueño (favorito < 45 %); con la misma estructura colocada por mercado, el 49 %. Nuestros dobles salvaron acierto el 25 % de las veces; los del mercado, el 34 %. Aciertos con la misma estructura: 230 sellados frente a 244 (mercado gana 12 jornadas, empata 7, pierde 4).
- **No confirmado:** que la X salga más de lo previsto en partidos sin dueño. En 26/27, 32 de 87 con 25,3 esperados (z 1,57); en el histórico independiente 2023-26 (1.149 partidos), prevista 30,1 % y salió 30,1 %.
- **No confirmado:** que el mercado de menos de 2,5 goles mejore la X (2.525 partidos, z 1,35 con listón 1,64; la mejora de Brier fuera de muestra es de 0,0001-0,0002). En Primera sola z 1,89: descripción, no prueba.
- **Meter la X por meterla cuesta:** sobre la referencia, el cambio "entra la X con más opciones, sale el signo menos probable de otra casilla" habría ganado 3 jornadas y perdido 7 de 24.

Cambios en la web:

1. `revisar_boleto.py` + `reglas_boleto.json`: regla **R16** (doble en partido con favorito claro mientras un partido sin dueño va de fijo; enseña el intercambio al mismo precio).
2. `marcador_meta_14.py`: tres contadores con criterio escrito el 11/12 y medición prospectiva desde la J29: `colocacion_dobles` (sellado frente a mercado con la misma estructura), `x_sin_dueno` e `intercambio_x`.
3. `publicar_optimizador_boleto.py`: `desempatar_con_consenso`. Las cuotas reales vienen en enteros; con dos signos empatados el optimizador elegía por orden (1 antes que X). Ahora decide el consenso Losilla, sin cambiar la probabilidad publicada.
4. `index.html`: el aviso de empates restaba el número de casillas con X a los empates esperados (fallo señalado por la auditoría externa). Ahora suma la probabilidad de X de las casillas sin X, como el revisor, y enseña qué X entra, qué signo sale y cómo cambia el 14 al mismo precio.

Suite: 1.510 tests OK. Web verificada en local sin errores de consola.

## 2026-12-11 (tarde) — Segunda auditoría externa de los cambios de la X y los dobles

Auditoría en solo lectura sobre `c5a5bac`. Cada hallazgo se leyó en el código antes de tocar nada; todos los que siguen eran ciertos.

1. **Marcador (`marcador_meta_14.py`).** Una foto con el bloque del optimizador fechado después del cierre contaba como prospectiva; el cambio de X guardado se puntuaba sin comprobar que cuadrase con la referencia (y sin `donante` rompía con `KeyError`); una foto hecha 2 segundos antes del corte quedaba como retroactiva por el redondeo. Ahora: `horas_internas_coherentes`, `intercambio_guardado_valido` (rehace el cambio sobre la referencia) y clasificación con segundos exactos.
2. **Filtro de fotos contaminadas, por contador.** Con referencia hecha con cuotas fechadas, la colocación y la X en partidos sin dueño seguían leyendo un consenso que podía ser de otra jornada. Ahora ese consenso no se usa para esos dos contadores, y el cambio de X guardado vale aunque falte el consenso.
3. **Desempate.** Se sumaba una fracción mínima del consenso a las probabilidades; en un caso límite movía la cifra publicada. Ahora es una segunda clave de ordenación dentro de `optimizador_boleto.orden_signos` (parámetro `desempate`), solo entre signos con la misma probabilidad exacta; las probabilidades no se tocan. El paso del triple de P14 a P8 y luego a P1 en la J29 fue por el movimiento de las cuotas entre capturas, no por el desempate.
4. **R16 (`revisar_boleto.py`).** Avisaba aunque el cambio empeorase el 14, callaba cambios buenos con menos de 10 puntos de margen, fallaba en el margen exacto por coma flotante y nombraba un doble distinto del que usaba en la cuenta. Ahora, en boleto directo con las 14 probabilidades, decide la cuenta: avisa si mover el doble sube el 14 al menos un 10 % (`mejora_minima_relativa`) y nombra el doble del que sale el signo. El margen queda para reducidas y datos incompletos.
5. **R09 y aviso de la web.** Si la X con más opciones fuera no tenía donante, se decía «no hay cambio» aunque la siguiente sí lo tuviera: ahora se recorren (`primer_cambio_de_x`). «Al mismo precio» pasa a «con las mismas columnas» y se avisa si el cambio encarece el Elige 8. Una terna a medias ya no vale como mercado (`probs_mercado`).
6. **Aviso de empates de `index.html`.** El cálculo pasa a una función pura, `calcularAvisoEmpates`, con el mismo criterio que R09. Jugada incompleta o sin las 14 probabilidades: se dice y no se da cifra. Dice la fuente y «deja igual» cuando la diferencia no se ve con dos decimales. Prueba nueva que ejecuta ese JavaScript con Node y lo compara con el revisor (se omite donde no hay Node).
7. **Estudio de dobles.** `boleto_mercado` busca ya en las 14 casillas (el recorte no cambiaba ninguna de las 23 jornadas). Desglose nuevo: de los 14 aciertos de ventaja del mercado, 4 vienen de partidos que eran fijo en los dos boletos (102 frente a 106) y 10 de donde hay cobertura (128 frente a 138). La colocación explica 10, no 14. El criterio del marcador decide ahora solo con esa parte.
8. **Criterio del cambio de X.** 18 de 30 sale por azar el 18 % de las veces; el listón sube a 20 de 30 (5 %) y pasa de «aplicar» a «proponer a Marc».

Sin hacer, a decidir con Marc: el generador del boleto automático de la web (`planAssignments`) reparte los dobles con otra prioridad (umbral del 40 %) que la tarjeta «A por 14». Comprobado en la J29: deja Mallorca–Burgos a 1X y Espanyol F–Sevilla F de fijo; el propio aviso dice que mover esa X sube el 14 de 0,86 % a 0,98 %.

No verificable hoy: el cierre real de la J29 (sigue abierta) y la hora de cierre de ventas de las 23 jornadas históricas.

Suite: 1.524 tests OK (4 omitidas). Web verificada en local sin errores de consola.

## 2026-12-11 (noche) — «Siempre vamos a por 14»: el generador de la web coloca por probabilidad de 14

Decisión de Marc: «siempre vamos a por 14», y «acertar los 14 no tiene nada que ver con los 18 €: al final siempre vamos subiendo los dobles y triples». La meta es el 14 con la estructura que se juegue esa semana; los 18 € son la referencia mínima, no el límite.

- `publicar_optimizador_boleto.boletos_por_estructura`: para cada número de triples (0 a 7) y dobles (0 a 10), el boleto directo con más probabilidad de 14, con las mismas probabilidades que la tarjeta «A por 14» (cuotas reales de Losilla si están las 14). Búsqueda exacta. Se publica en `optimizador_boleto.meta_14.por_estructura`; la entrada de la propia referencia se copia tal cual.
- `index.html`: `boletoPor14()` y `planAssignments` usan esa tabla antes que el boleto del motor y su reparto por prioridades (que quedan de respaldo para fotos antiguas o estructuras fuera de la tabla). Los contadores arrancan con la estructura de la referencia (1 triple y 3 dobles). Línea nueva en los avisos: «A por 14», con la probabilidad de 14 del boleto que se está viendo.
- No cambia: el boleto del motor en los datos (`signo_final`), que es el que usan el historial y el aprendizaje. Unificarlo es tocar el motor y queda a decidir.

Comprobado en la J29 en local: 1T+3D 0,37 %; 1T+4D 0,64 %; 2T+4D 1,51 % (cuotas reales). Suite: 1.527 tests OK. Una ejecución anterior de la suite se quedó colgada sin causa identificada; la repetición pasó en 33 s.

## 2026-12-11 (noche) — Auditoría externa de mejora predictiva: nada cambia el boleto

Auditoría en solo lectura sobre `d4c7ac0da6`, con hipótesis y criterio escritos antes y corrección por contrastes múltiples (15 del boleto, 13 auxiliares). Resultado: **ninguna de las 15 hipótesis supera el criterio para cambiar el boleto**.

- Elegir signos y coberturas con el motor en vez de con las cuotas puras baja la probabilidad de 14 (0,223 % a 0,166 % en 24 jornadas, valorando los dos con las mismas cuotas). La referencia se queda con cuotas puras.
- No sirven: sobrerreacción a los últimos cinco partidos, reversión tras tres victorias, racha de casa del favorito local, recalibrar fijos de Segunda (empeora), visitante ≤ 15 %, quitar el margen con Shin.
- Faltan datos: seguir al motor cuando discrepa de las cuotas (16 casos desde el 18/10: 6 cuotas, 3 motor, 7 el tercer signo), Europa y Liga F.
- **Única señal que sobrevive, reproducida aquí** con `historico_ligas_espana.json`: favoritos de Primera con 70 % o más. En 2024/25 y 2025/26, 88 partidos, previsto 76,1 %, ganaron 79 (89,8 %). En las tres temporadas, 120 partidos: 75,8 % previsto, 87,5 % ganado (z 3,0). En Segunda solo hay 14 casos. No mueve ninguna columna (esos partidos ya van de fijo), pero confirma no gastar cobertura en ellos.
- Dato nuevo que propone archivar: quién falta del once habitual de cada equipo al cierre, con fuente y hora. La foto ya guarda las lesiones de LaLiga por partido (`lesiones_laliga_local/visitante`); faltan sanciones, Liga F y rotaciones anunciadas. Sin hacer, a decidir con Marc.

No reproducido aquí: la recuperación de las cuotas puras de 24 jornadas desde el historial de Git ni los intervalos por bloques.

## 2026-12-11 (noche) — La foto del cierre guarda quién falta en cada equipo

Marc: «todo lo que ayude a predecir más y mejor». Es la propuesta de la auditoría de mejora predictiva: archivar antes del cierre, con fuente y hora, quién falta, para medirlo cuando haya jornadas suficientes. **Solo archivo: no pesa en ninguna probabilidad ni mueve ningún signo.**

- `actualizar_fuente_sanciones_laliga.py` (nuevo): sancionados de Primera y Segunda desde futbolfantasy.com (`/laliga/sancionados`, `/laliga2/sancionados`; robots.txt sin restricciones; cliente identificado). Guarda la jornada de liga que dice la página. Si una división falla, conserva lo anterior de esa división. Salida: `data/memoria_ia/fuente_sanciones_laliga.json`.
- `actualizar_ultima_hora.py`: dos canales de fútbol femenino (AS y Marca) que solo se cruzan con los equipos «(F)». Los partidos de Liga F no tenían ningún titular.
- `publicar_disponibilidad.py` (nuevo): bloque `disponibilidad` dentro de la predicción, por partido (1 a 14 y el pleno): lesionados, dudas, sancionados y titulares. Las lesiones son del equipo; las sanciones solo se anotan si el partido es de liga. Equipo que la fuente no lleva (Liga F, rivales europeos): `sin_fuente`, que significa desconocido, no «sin bajas».
- Como va dentro de la predicción, la foto pre-cierre lo guarda y lo congela sin tocar `guardar_snapshot_prediccion.py`; añadido a `BLOQUES_SOMBRA` para que tras el primer partido se enseñe lo que guardó la foto.
- Pregunta escrita antes de tener datos (va dentro del bloque): en Primera y Segunda, el favorito de las cuotas con 3 o más bajas seguras, ¿gana menos de lo previsto? Se mira con 20 jornadas; z ≤ −1,64 pasa a candidata, cualquier otro resultado se cierra como ruido.

Sin fuente gratuita encontrada: bajas de Liga F y de rivales europeos; rotaciones anunciadas (solo las que salgan en titulares). J29 comprobada en local: 11 partidos con fuente para los dos equipos, 10 sancionados, 4 partidos de Liga F sin fuente. Suite: 1.538 tests OK.

## 2026-12-11 (noche) — Registro de lo que el boleto real deja fuera, antes del cierre

Marc pegó una propuesta externa (guardar qué se vio, qué se dejó fuera y por qué; al cerrar, comprobar qué habría cambiado; convertir lo aprendido en regla medible) y preguntó «¿esto lo hace la web?». Contrastado con el código: en parte.

- **Ya estaba:** la foto guarda cuotas, el boleto de la web con sus avisos, la sorpresa nombrada con sus señales, el cambio de X de la referencia de 18 € y, desde hoy, quién falta con fuente y hora. El marcador mide ese cambio de X solo sobre la referencia.
- **Faltaba:** el boleto que Marc va a jugar no entraba en ningún sitio hasta el resguardo, y lo que deja fuera quedaba en texto libre. No había forma de decir al cierre si cubrirlo habría ganado o perdido aciertos con su estructura real.
- **Nuevo `decisiones_boleto.py`:** `registrar` guarda, antes del cierre (después se niega), el boleto acordado y cada signo dejado fuera con 20 % o más: cuotas, si estaba nombrado (web o a mano, con motivo y fuente), bajas de cada equipo y el cambio al mismo precio (qué entra, qué sale, cuánto mueve el 14). Sin argumentos, evalúa las jornadas cerradas: acierto ganado, acierto perdido, saldo y si habría dado 14. Salida: `data/memoria_ia/decisiones_boleto/<temporada>/jornada_N.json` y `data/memoria_ia/marcador_decisiones.json`. En el flujo, tras `marcador_meta_14.py`.
- **Pregunta escrita antes de tener datos:** los cambios al mismo precio para cubrir un signo nombrado, ¿ganan más de lo que pierden? Con 30 cambios nombrados que muevan aciertos: 20 de 30 → proponerlo a Marc; si no, seguir colocando por probabilidad.
- **J29 registrada a las 19:56 UTC** (corte 12/12 12:00 UTC): 3T+1D de 40,50 €, 8 signos fuera, 2 nombrados (X de Dépor–Athletic y X de Mallorca–Burgos). El Elige 8 va anotado aparte y no entra en la comparación.

Sin hacer: enseñarlo en la página; el punto 3 de la propuesta (registro automático de una señal nueva en todos los partidos donde aparezca) sigue siendo manual, módulo a módulo.

## 2026-12-12 — Estudio «de abajo contra de arriba»: NO CONFIRMADA

Marc, tras los dos partidos del viernes (Elche 19º 0-0 Sevilla 5º, empate al 27 % en las cuotas de DraftKings vía ESPN; Almería 2º 3-3 Albacete 17º, empate al 26 %): quiere que la web ponga en valor la X o la sorpresa «contra las matemáticas». Probado su patrón con prerregistro (`estudio_x_abajo_contra_arriba.py`, informe en `reports/`): 1ª y 2ª, tres temporadas, cuotas Bet365, clasificación reconstruida antes de cada partido, los dos equipos con 8 o más jugados.

- De abajo (5 últimos) contra de arriba (6 primeros), 276 partidos: empate previsto 24,3 %, salió 22,1 % (z −0,86). Solo una de las tres temporadas por encima de lo previsto.
- De abajo en casa (caso Elche–Sevilla), 145: empate 28,3 % frente a 27,3 % previsto. Las cuotas aciertan.
- De arriba en casa (caso Almería–Albacete), 131: empate 15,3 % frente a 21,0 %; el favorito ganó el 75,6 % frente al 64,9 % previsto (z 2,63). Lo contrario de la sorpresa.
- Resto de partidos, 1.745: empate 27,6 % frente a 27,8 %; el favorito ganó 50,8 % frente a 47,6 % (z 2,73).

Veredicto escrito antes: no se toca nada. Dos lecturas descriptivas (no eran la pregunta): las cuotas clavan el empate en conjunto, y el favorito gana algo más de lo que dicen, en línea con la auditoría predictiva del 11/12. Lo que sí hace ya la web con la X: contar cuántas deja fuera cada boleto, decir cuál es gratis cubrir y medir si lo nombrado sale (`decisiones_boleto.py`).

## 2026-12-12 — El registro guarda también el boleto que la web hace sola

Marc: «antes de sellar la nuestra, necesitamos que genere una quini con la misma cantidad de dobles y triples y Elige 8, por sí sola, y guardar esa aunque no sea la que al final sellamos. Es la única manera de que aprenda por sí sola». Coincide con lo que una nota externa echaba en falta: medir si una información concreta ayuda frente al boleto de solo cuotas al mismo precio.

- `decisiones_boleto.py registrar` guarda ahora, junto al boleto acordado: el boleto de la web con la MISMA estructura (`meta_14.por_estructura`, solo cuotas), su pleno (tabla de Losilla) y su Elige 8 con el mismo número de apuestas (los 8 partidos con más probabilidad de 8 de 8 sobre su propio boleto).
- Cada signo en que el boleto real se aparta del de la web queda anotado con su sentido (entra/sale), su cuota y su motivo: `corazonada`, `baja`, `rotacion`, `lectura_de_futbol`; lo que sale para pagar el cambio, `paga_el_cambio`.
- Al cierre: aciertos de los dos boletos, si alguno hizo 14, qué signos entrados o salidos salieron, y los dos Elige 8.
- Pregunta escrita antes de tener datos: los signos que entran por una información, ¿salen más de lo que dicen sus cuotas? Con 40 signos: z ≥ 1,64 candidata; si no, ruido. El saldo de aciertos frente al boleto de la web es el dato que manda.
- J29 registrada de nuevo a las 08:10 UTC (corte 12:00 UTC): la web sola jugaría `12 1 2 1 1 2 1 1X2 12 1 2 2 12 1X2` (14 al 0,860 %); el nuestro, con el triple en Riazor, 0,817 %. Entran por información el 1 del Dépor (corazonada de Marc) y la X del Dépor (lectura mía); salen el 1 de la Real Sociedad F y la X de Espanyol F–Sevilla F. Elige 8 y pleno coinciden.

Suite: 1.550 tests OK.

## 2026-12-12 — Revisión externa del marcador de decisiones: tres correcciones antes de tener datos

Nota externa pegada por Marc. Reproducido con la versión anterior: con 40 signos entrados que salen todos y el boleto real en 400 aciertos frente a 420 del de solo cuotas, el estado decía «candidata».

- **La etiqueta exige el saldo.** «Candidata» solo si los signos que entran salen más de lo previsto (z ≥ 1,64) Y el boleto real suma más aciertos que el de solo cuotas al mismo precio. Con z alto y saldo en contra: «no_es_regla». Se cuenta cuántas veces llega a 14 cada boleto.
- **La unidad es el partido.** El 1 y la X del Dépor son dos signos, pero solo puede salir uno: se juntan (suma de cuotas; sale o no). Lo mismo en el contador de cambios nombrados: dos signos nombrados del mismo partido son un cambio. El desglose por motivo sigue por signo, como descripción.
- **El registro tiene que ser el boleto sellado.** Si hay resguardo en `quinielas_jugadas.json` y sus signos no coinciden con el registro, esa jornada no cuenta (`coincide_con_el_sellado`).

Criterio revisado el mismo día en que se escribió y con 0 jornadas evaluadas. J29 registrada de nuevo a las 08:27 UTC.

## 2026-12-14 — Copa del Rey: la X de la quiniela vale menos de la mitad de lo que marcan las cuotas

Qué se vio (análisis de la J30, once partidos de dieciseisavos de Copa a partido único): el signo de la quiniela
incluye la prórroga y no los penaltis (norma 40ª de SELAE, ya comprobada en octubre). Las cuotas de Losilla y las
del motor son de 90 minutos.

Medido con el marcador público de ESPN, 418 partidos de Copa de 2023/24 a 2026/27: 24 % acaban empatados a los 90
minutos, pero el signo X (empate tras la prórroga) sale el 9 %; la prórroga resuelve el 61 % de esos empates y más
de dos de cada tres veces a favor del visitante (el de mayor categoría). En dieciseisavos (48 partidos, tres
temporadas): 1 = 23 %, X = 6 %, 2 = 71 %.

Consecuencia: la X en Copa vale alrededor de 0,39 veces la de 90 minutos; el resto se reparte entre el 1 y el 2.
La web no lo aplica todavía: en la J30 nombra «si cae: X» en favoritos de Copa, pone dobles X2 y 1X en Copa y
su sorpresa nombrada es una X de Copa. Con las cuotas corregidas, el mejor boleto de 24 columnas da 4,6 % de 14
frente a 3,1 % del boleto de la web con la misma estructura (cálculo de la sesión, no versionado).

Estado: hallazgo aplicado a mano en el boleto de la J30. PENDIENTE convertirlo en código (detectar Copa a partido
único y corregir la vara de referencia, el optimizador y el revisor) con su prueba y su backtest. El estudio se
hizo en la sesión; al programarlo hay que versionar la descarga de ESPN.

## 2026-12-16 — Lo que se ve de un partido se guarda siempre, llegue o no al boleto

Qué pasó (J30, Cartagena–Sevilla, 1-1 y penaltis = X): la rotación del Sevilla se anotó antes del cierre y el
registro la perdió. `construir_registro` descartaba los signos por debajo del 20 % antes de mirar si tenían nota
(el 1 estaba al 19 %) y la X, al 22 %, quedó en la lista sin la rotación. Lo confirmó una revisión externa.

- **Módulo nuevo `observaciones_partido.py`** y orden `decisiones_boleto.py observar`. Una observación es un hecho
  del partido (qué, a qué equipo, fuente, hora) y aparte los signos que sugiere: ninguno, uno o varios. Se guarda
  aunque el signo esté al 5 %, ya cubierto o sin cuotas, en `data/memoria_ia/observaciones/<temporada>/`. Solo añade.
- **Rotación con cuatro estados**: anunciada, confirmada en el once, continuidad confirmada y desconocida. La
  continuidad da los partidos con que comparar.
- **El momento lo pone el reloj**: `antes_del_cierre`, `antes_del_partido` (onces que salen con el boleto ya
  cerrado) o `historica`. Con el partido empezado se niega, salvo como histórica y con evidencia escrita.
- **El registro del boleto** copia las observaciones con cada signo sugerido (cuota, cubierto, en la lista) y todas
  las notas a mano. El 20 % queda solo para la lista de alternativas. `nombrado` no cambia de significado: alimenta
  el criterio escrito el 11/12.
- **J30 reconstruida solo como histórica** (Cartagena y Castellón). El registro sellado no se toca.

No cambia probabilidades, signos, boletos ni marcadores. Siguiente fase, sin hacer: prórroga en la base de Copa y
boleto en sombra con la rotación; objetivo principal el 14, y 13 o más como secundaria. Suite: 1.564 tests OK.

## 2026-12-22 — Todos los intercambios al mismo precio y todas las propuestas, guardados antes del cierre

Origen: cierre de la J31 (13 de 14) y dos textos de una revisión externa, comprobados contra el repo.

**Qué pasó.** El boleto sellado tenía 156 intercambios posibles sin gastar más. Con las cuotas
reales de las 11:34 UTC, diez subían el 14; tres de esos diez daban el 14 (los tres metían la X
de Tenerife–Oviedo, que estaba observada) y el primero de la lista (2 del Girona por el 2 del
Espanyol) se quedaba en 12. Además, dos de los 18 boletos manejados en el chat daban el 14 y no
estaban guardados en ningún sitio.

**Fallo corregido.** `revisar_boleto.cambio_mismo_precio` elegía el donante con el mercado de la
predicción y `decisiones_boleto.construir_registro` valoraba el cambio con las cuotas reales. Con
una vara donaba Ceuta (0,514 % frente a 0,449 %) y con la otra Sabadell (0,224 % frente a
0,215 %). Ahora `cambio_mismo_precio` acepta `probs` y el registro elige y valora con la misma
vara. Sin `probs` se comporta como antes (lo usan el revisor, `marcador_meta_14` y el optimizador).
Los registros de J29 a J31 conservan el cambio que guardaron; la pregunta del 11/12 sobre los
cambios nombrados sigue igual, con el donante elegido con la vara nueva desde la J32.

**Qué hay nuevo.**
- `intercambios_boleto.py`: la lista entera, ordenada por el 14, con el 13 o más, el coste del
  Elige 8 antes y después, y las observaciones a favor (sugerían el signo que entra) y en contra
  (sugerían el signo que sale). «Candidato a revisión» = sube el 14 y tiene una observación a
  favor. `registrar` congela los diez primeros, la lista en corto y el boleto que recomienda cada
  una de tres estrategias: mejor intercambio matemático, X del ojeador, proteger un fijo con
  favorito por debajo del 45 %.
- `alternativas_boleto.py`: cada propuesta con autor, hora, precio, probabilidades, motivo y el
  boleto de solo cuotas de su misma estructura. Una recomendada por autor; lo guardado tras el
  cierre es histórico y no mide.
- `decisiones_boleto.py intercambios` y `alternativa`; el marcador añade `alternativas` y
  `resumen.estrategias_de_intercambio`. El revisor enseña los cinco intercambios que más suben el 14.

**Por qué así y no de otra forma.**
- La lista no decide. En una sola jornada el primero perdía un acierto; la pregunta de si alguna
  estrategia gana al sellado está escrita antes de tener datos (20 jornadas, 75 % de las decisivas).
- Solo cuenta la recomendada de cada autor, guardada antes del cierre. Quien propone cinco boletos
  no acierta por tener uno bueno entre los cinco.
- La J31 está cargada como histórica (19 boletos) para probar que la comparación funciona; no
  entra en ningún acumulado.
- Los premios de las alternativas van sin el pleno: no se sabe con qué columna habría ido.

**Lo que NO se ha hecho.** No se tocan probabilidades ni reglas del revisor. El simulador en la
página (JavaScript y almacenamiento local) es posible, pero una propuesta guardada solo en el
navegador no tiene hora fiable en el repo: para medir tiene que pasar por `alternativa` antes del
cierre. Ficha por equipo, buscador de partidos similares, especialista en empates y aprendizaje
automático quedan sin hacer: lo medido hasta hoy (rachas, pocos goles, 15 hipótesis del 11/12) no
ganó a las cuotas, y cualquiera de ellos entraría en sombra y con la hipótesis escrita antes.

## 2026-12-22 (tarde) — Los veredictos de estrategias y autores se deciden con jornadas decisivas

Revisión externa del código de la mañana, reproducida: con 20 jornadas, 19 iguales y una ganada,
`intercambios_boleto.resumen` decía «proponerlo_a_marc» y `alternativas_boleto.resumen` decía
«aporta». Pedía 20 jornadas, pero calculaba el 75 % solo sobre las que movían algún acierto: una
de una era el 100 %. Además, el premio de una jornada sin escrutinio se sumaba como 0 €.

Corregido antes de tener ningún dato (el acumulado estaba en 0 jornadas):
- **Deciden las jornadas decisivas** (gana o pierde algún acierto). Con menos de 20,
  `datos_insuficientes: N de 20 jornadas decisivas`. Las iguales se guardan y no acercan el veredicto.
- **Binomial exacta de una cola** sobre las decisivas (`p_binomial`), con el 0,05 repartido entre lo
  que se compara: tres estrategias (0,0167, es decir 16 de 20) o los autores que se miden.
- **Saldo de aciertos positivo** además de lo anterior: ganar 16 veces un acierto y perder 4 veces
  cuatro no es favorable.
- **Tres medidas separadas:** aciertos medios (la única que decide), frecuencia de 13 o más y
  frecuencia de 14, cada una frente a su referencia.
- **Premios:** `premio_estado` «confirmado» o «desconocido»; el neto solo sobre jornadas con
  escrutinio leído.
- **Elige 8:** cada intercambio lleva `cambia_el_coste_del_elige8` (None si no se dio el Elige 8)
  y los euros que mueve; se cuenta cuántos lo mueven y cuántos suben el 14 sin tocarlo; la
  recomendación de cada estrategia lo arrastra hasta el marcador. Uno que lo mueve ya no es
  «al mismo precio total» y así se dice en pantalla. No se excluye: se marca.

Sin decidir: si las estrategias deben recomendar solo intercambios que no muevan el Elige 8.

## 2026-12-22 (noche) — Rediseño de escritorio: página de prueba `nueva.html`, sin tocar `index.html`

Marc pidió el rediseño visual siguiendo la maqueta de Codex (tres columnas 22 / 49 / 29 a
1920 × 1080; pestañas Mi boleto, Análisis, Resultados y Aprendizaje) con una condición:
versión de prueba independiente antes de sustituir nada. Se entrega `nueva.html`; `index.html`
no cambia.

Qué hace la página de prueba:

- **Mi boleto** es nuevo y lee los datos del pipeline: predicción publicada, última captura
  de la columna real de Losilla anterior al cierre (si no hay, el mercado de la predicción, y
  lo dice), observaciones de la jornada, alternativas registradas, boleto sellado y la tabla
  `meta_14.por_estructura`. No calcula probabilidades nuevas.
- Las cuentas son las de `intercambios_boleto.py` pasadas a JavaScript: 14 = producto de
  coberturas, 13 o más, y todos los intercambios al mismo precio de la Quiniela, con lo que hay
  a favor y en contra y la marca de los que mueven el precio del Elige 8.
- Deshacer (también Ctrl + Z), Restaurar, teclado (flechas, 1 / X / 2, E para el Elige 8).
- Variantes: borradores locales (se quedan en el navegador y NO miden), alternativas
  registradas antes del cierre, históricas y boleto sellado, cada una con su etiqueta, y
  comparación signo a signo.
- Análisis, Resultados y Aprendizaje enseñan las herramientas de `index.html` dentro de un
  marco, tal cual (Liga, IA, Historial, Quinielas Jugadas, Aprendizaje, Laboratorio), más dos
  vistas nuevas: el ojeo de la jornada y el seguimiento por autor y estrategia.
- `nueva.html?jornada=31` carga una jornada pasada desde su foto pre-cierre.

Comprobado en el navegador el 22/12: con la J31 (48 columnas, 36 € + 3 €) mover la X del
Sabadell al Tenerife deja 39 € y el 14 pasa de 0,203 % a 0,224 %, y Deshacer lo recupera;
156 intercambios, 10 suben el 14 y 5 son candidatos, igual que el test de Python. Con la J32
el 14 y el 13 o más de la referencia coinciden con los publicados por el optimizador, y la
lista de intercambios coincide con `decisiones_boleto.py intercambios`. A 1920 × 1080 y a
1920 × 900 caben los 14 partidos y el Pleno sin desplazar la página.

Lo que NO está hecho: las tres pestañas heredadas no están redibujadas con el estilo nuevo;
el revisor completo sigue siendo el de Python (la página enseña sus avisos publicados y los
suyos propios, más sencillos); no hay prueba automática de que JavaScript y Python den lo
mismo (no hay Node en este PC): la comprobación es la de arriba, a mano. La tipografía es la
Inter que venía en la maqueta, guardada en `fuentes/`.

## 2026-12-22 (noche, después) — La página de tres columnas pasa a ser la portada

Marc vio la página de prueba y dio el OK ("Sí, sustitúyela"). Cambio:

- `index.html` es ahora la página de tres columnas (la que se probó como `nueva.html`).
- La web anterior está entera y sin cambios en `clasica.html`; la portada la enseña dentro de
  un marco en Análisis, Resultados y Aprendizaje, y hay un enlace a ella en el pie.
- `nueva.html` queda como reenvío a la portada, conservando `?jornada=` y la pestaña.
- Los tests que leían `index.html` como la web clásica (contratos P8, colocación de dobles,
  datos válidos, compuerta, fijos calibrados, tercero de valor, aprendizaje) y
  `corregir_emparejamiento_equipos.py` leen ahora `clasica.html`. No cambia qué comprueban.
- Nuevo `tests/test_portada.py`: la portada depende de `.hero`, `.tabs` y
  `.tab-btn[data-tab]` de la clásica; si alguien los cambia, falla ahí.

Para volver atrás: `git mv index.html nueva.html` y `git mv clasica.html index.html`, y deshacer
el cambio de ruta en esos tests. En el móvil la portada se apila en una columna y funciona,
pero está pensada para 1920 × 1080; la clásica sigue siendo más cómoda en pantalla pequeña.

Añadido el mismo día, a petición de Marc ("¿cómo elijo qué partidos quiero comparar?"): en
«Probar un cambio» se eligen los dos lados del intercambio. El partido pulsado puede recibir
un signo o cederlo; se elige el signo y, en un desplegable, el otro partido, con el 14 que
deja cada opción y la marca de las que mueven el Elige 8. Antes el otro partido lo ponía la
página. Comprobado con la J31: X al Tenerife quitándola del Ceuta 0,215 %, del Sabadell
0,224 %; el 2 al Tenerife quitando la X del Sabadell 0,221 % (las mismas cifras que Python).

Ampliado después con la petición completa de Marc: «Probar un cambio» tiene dos modos.
**Automático**: se pulsa el partido que se quiere proteger, se elige el signo y la página busca
de dónde quitarlo sin cambiar el precio. **Manual**: dos desplegables para los dos partidos y
botones para el signo que se añade y el que se quita; puede no ser al mismo precio y entonces
lo dice («Cambia el precio: +X €»). En los dos, antes de aplicar se ven las cuotas de ambos
partidos, la nota a favor y en contra, y el 14, el 13 o más, la Quiniela y el Elige 8 antes y
después. Botones Comparar, Aplicar, Cancelar y Deshacer. **Comparar** abre los dos partidos
lado a lado con todas sus notas y lo que pasaría al añadir o quitar cada signo o al moverlo de
uno a otro; esa ventana no cambia el boleto (hay un test que lo vigila) y sirve para cualquier
pareja de partidos. Su frase de resumen es solo de cuotas y así lo dice.

## 2026-12-22 — Auditoría funcional de Codex sobre la portada: tres fallos corregidos

Codex probó la web pública con un navegador y encontró tres fallos. Los tres estaban en el
código tal como los describía:

1. **Recuperar una variante cambiaba su precio.** Si la variante guardada no tenía Elige 8, se
   quedaba el del boleto anterior (18 € guardados, 19,50 € recuperados). Ahora
   `estadoDeVariante` recupera exactamente lo guardado, también un Elige 8 vacío y el pleno.
   Solo las propuestas que no traen Elige 8 ni pleno (alternativas del repositorio y referencia
   de la web, marcadas `soloSignos`) dejan los que hay en pantalla.
2. **La comparación decía «0 diferencias» con el pleno y el Elige 8 cambiados.** Solo contaba
   los 14 signos. Ahora `diferenciasDe` cuenta signos, Elige 8, pleno y coste, y la columna
   «Otra» marca los partidos que entran o salen del Elige 8.
3. **Un presupuesto de 0 € ofrecía boletos de 36 €** (`parseFloat(...) || 36`). Ahora
   `leerPresupuesto` rechaza vacío, texto, negativo, cero y menos de una columna, y lo dice.

Además, a propuesta de la misma auditoría:

- **Máximo total con Elige 8**, opcional, en el menú Generar (se guarda en el navegador). Filtra
  las estructuras y avisa en la tarjeta de coste y en «Probar un cambio» cuando se supera.
- **Pendiente no es error.** Un fichero de la jornada que aún no existe (404: ojeo, boleto
  registrado, alternativas) sale como «Pendiente en la J32» en el pie. Un fallo de lectura, una
  predicción con más de 3 horas sin actualizarse (el pipeline pasa cada hora) o la falta de la
  captura de cuotas salen en una banda ámbar como error de carga o de actualización.

Pruebas: las cuentas de la portada están en bloques `/* PURO */` que `tests/test_portada.py`
ejecuta con Node (en la integración continua lo hay; en este PC se omiten). Cubren los tres
fallos y, de paso, la paridad con Python en la J31 (156 intercambios, 10 suben el 14, 0,2033 % →
0,2240 %), que hasta hoy solo se comprobaba a mano. El mismo guion se ejecutó en el navegador
antes de subir y dio exactamente los valores que afirman las pruebas.

Sin hacer de lo que apuntó la auditoría: filtrar las noticias por partido (el arreglo va en el
pipeline, no en la página) y redibujar las pestañas heredadas.

## 2026-12-22 — Noticias que hablan de otro partido y forma de los equipos de ligas extranjeras

Tras verificar las tres correcciones, Codex propuso dedicar el trabajo a la calidad de la
información futbolística. Las dos prioridades altas:

**1. Noticias.** `actualizar_ultima_hora.py` emparejaba por nombre de equipo sin mirar de qué
hablaba el titular: «Chelsea - Aston Villa, en directo» salía en la ficha del Aston Villa – Leeds.
Medido en la J32: de 18 titulares, 11 eran la crónica de otro partido. Ahora cada titular lleva
`ambito`: `partido` (nombra a los dos equipos), `equipo` (a uno) u `otro_equipo` (nombra además a
un tercero, que va en `otros`). Los de un tercero van al final y la portada los marca «No es de
este partido: nombra a Chelsea»; también enseña la fecha y el tema (bajas, dudas, altas,
alineación, banquillo). No se borran: la crónica del último partido también informa.
De paso, un fallo viejo: las parejas inglesas de `CHOQUES` («Leeds United» no es el Manchester
United) tachaban la palabra de detrás y no la de delante, así que no hacían nada. Y «Villa» o
«Dundee» a secas ya no valen como nombre.

**2. Equipos británicos.** El repo solo tenía clasificación de Primera y Segunda; la J32 entera es
de Premier y liga escocesa. `actualizar_ligas_extranjeras.py` (ESPN, gratis, sin clave; la misma
fuente que las copas europeas) guarda clasificación y todos los resultados de liga, y escribe
`data/memoria_ia/forma_equipos.json`: puesto, puntos, últimos cinco y últimos cinco en casa del
local y fuera del visitante. Solo pide resultados de las ligas con equipos en la jornada, y nada
si no hay ninguna extranjera. Comprobación propia: en los 30 equipos de la J32 el número de
partidos de la fuente coincide con los jugados de la clasificación.

Límites, dichos en la página: solo partidos de liga (sin copas) y solo informa; no pesa en
ninguna probabilidad ni mueve ningún signo. Para Primera y Segunda la ficha todavía no enseña
puesto ni forma (el dato está en el repo; falta llevarlo a la portada).

Error mío por el camino: la primera versión leía el fichero de las copas europeas y diez equipos
(Liverpool, Arsenal, Celtic…) salían dos veces y se quedaban sin ficha. Hay prueba.

## 2026-12-22 — Pleno al 15 seleccionable, fichas de Primera y Segunda, descanso y señales llamativas

**Origen:** segunda verificación de Codex (22/12/2026). Confirmó las 30 fichas británicas y señaló que el
Pleno al 15 no se podía abrir (`enfocar` limitaba la selección a 14) y cinco mejoras más. Condición
expresa: «mantener estos indicadores como información deportiva hasta demostrar que mejoran la
predicción frente a las cuotas».

**Qué se ha hecho**

- **Pleno al 15 seleccionable** (`index.html`): pulsar la línea del pleno, cambiar sus goles, la flecha
  abajo desde el partido 14 o `?partido=15` abren su ficha en la columna derecha. Enseña la tabla de
  goles de Losilla (columna real, `fuente_losilla.json`, leída solo al abrirla y solo si es de esta
  jornada), el marcador más probable de la tabla y lo que vale el elegido (producto de las dos filas,
  dicho en pantalla que supone goles independientes), la forma, las notas del ojeo del 15 y los
  titulares. Botón «Usar 0 – M» que se puede deshacer. No cambia precio ni signos.
- **Fichas de Primera y Segunda** (`actualizar_ligas_extranjeras.py`): salen de
  `data/clasificaciones_oficiales.json` y de los calendarios del repo, no de ESPN. Los nombres de ESPN
  (para la Copa y Europa) se casan comparando las dos clasificaciones (`nombres_espn`): «Deportivo» de
  ESPN es el de La Coruña aunque la palabra esté en «Deportivo Alavés». Probado con la J31 sobre una
  copia temporal: 20 de 20 en Primera, 21 de 22 en Segunda (Real Sociedad B no juega copas).
- **Descanso y entre semana:** cada ficha lleva el último partido de cualquier competición, los días
  de descanso hasta su partido de la jornada y los partidos de copa o Europa de las dos últimas
  semanas, con prórroga, penaltis y quién pasó (copas inglesas, escocesas y españolas de ESPN).
- **Balance a la vista:** «Liga 6-6-4 · goles 22:16 · En casa 3-5-0 · goles 12:6», sin pasar el ratón.
- **Puestos en «Probar un cambio»** («9.º contra 4.º») además de en la ventana de comparar.
- **Señales llamativas** (`senalesDe`, función pura): favorito de las cuotas entre los tres últimos,
  invicto o sin ganar en su campo (5 partidos o más), empata más de la mitad en su campo (6 o más) o
  el 45 % en liga (10 o más), cinco victorias seguidas o cinco sin ganar, tres días o menos de
  descanso, prórroga reciente. Pastilla ámbar en la ficha y un punto junto al nombre.

**Lo que NO es:** los umbrales de las señales los he puesto yo, sin medir. No pesan en ninguna
probabilidad ni mueven ningún signo. Antes de usarlas para decidir hay que medirlas contra las cuotas.

**Lo que no se ha podido hacer:** distinguir los titulares utilizados entre semana. No hay alineaciones
en los datos; la página lo dice en la leyenda. Tampoco hay segunda fuente independiente para las rachas.

**Comprobado:** J32, 30 de 30 fichas y las 30 cuadran con la clasificación. En el navegador (1920 × 1080
y 1920 × 900): pleno Crystal Palace–Arsenal con tabla 42/36/16/6 y 13/26/27/34, más probable 0–M
(14,3 %) frente al 1–M que trae la página (12,2 %); Hull City «Invicto en casa (3-5-0)» y «Empata
mucho en casa: 5 de 8»; Manchester United «Favorito de las cuotas (45 %) y 20.º de 20». J31 intacta
(39,00 €, 0,203 %). 1.631 pruebas, 6 omitidas (las de Node: su guion se ejecutó a mano en el navegador
y dio los valores que afirman).

## 2026-12-22 — Alineaciones, rotaciones y desgaste real; segunda fuente de resultados; foto antes del cierre

**Origen:** Codex (22/12/2026) comprobó que ESPN da gratis la alineación de cada partido ya jugado
(`.../soccer/<competicion>/summary?event=<id>`) y pidió llevar a la ficha las rotaciones reales, los
minutos y el descanso de los jugadores, contrastar los resultados con una segunda fuente y guardarlo
todo antes del cierre. Condición: «No modificar todavía las probabilidades del motor».

**Qué se ha hecho**

- **`alineaciones_equipos.py`** (nuevo). Busca el identificador de cada partido reciente (marcador del
  día, con un día de margen porque el calendario español va en hora local y ESPN en UTC), descarga su
  alineación una sola vez y la guarda en `data/memoria_ia/alineaciones/<temporada>.json`. Por equipo
  calcula `rotacion`: habituales (titulares en el 60 % o más de sus últimos partidos de liga con
  alineación: 3 de 5), cuántos salieron de inicio en cada partido de copa o Europa de las dos últimas
  semanas, cambios respecto a la liga anterior, minutos por habitual en 7 y 14 días y días que llevan
  sin jugar los habituales. Con menos de tres partidos de liga con alineación: `datos_insuficientes`.
- **Minutos:** ESPN no da los minutos jugados; sí el minuto de cada cambio y de cada expulsión. Se
  estiman con eso (90, o 120 con prórroga) y no cuentan el descuento. Dicho en la página.
- **`contraste_resultados.py`** (nuevo). Compara partido a partido los resultados de liga con los CSV
  públicos de football-data.co.uk (gratis, sin clave; comprobado que publica la 26/27 de Inglaterra,
  Escocia y España). Los equipos se casan por lo que han jugado, no por el nombre («Man United»,
  «Nott'm Forest»). Estados: coincide, fecha_distinta, difiere, sin_datos. Lo jugado después del
  último partido publicado allí no cuenta como diferencia.
- **Foto antes del cierre:** `data/memoria_ia/fichas_pre_cierre/<temporada>/jornada_N.json`, copia de
  las fichas en cada pasada hasta el cierre de ventas (o el primer partido si no se conoce). Después
  no se toca. Es el material para medir luego si estas señales ayudan frente a las cuotas.
- **Portada:** línea «Rotación» por equipo (los nombres de los habituales, al pasar el ratón) y, en la
  leyenda, el resultado del contraste. Si los resultados no coinciden, aviso ámbar.
- Todo cuelga de `actualizar_ligas_extranjeras.py` (`completar`): si las alineaciones o la segunda
  fuente fallan, la ficha sale sin esa parte.

**Comprobado con datos reales (22/12/2026)**

- J32: 87 partidos con alineación, rotaciones de los 30 equipos, 30 de 30 coinciden con la segunda
  fuente. Segunda pasada: 0 descargas.
- Los casos de Codex salen igual: Liverpool 7 cambios en la Carabao Cup, Everton 3, Bournemouth 5;
  titulares en los tres últimos partidos: Everton 8, Liverpool 2, Bournemouth 5.
- España (J31, en una carpeta temporal): 119 partidos con alineación, 30 de 30 equipos con rotación,
  Copa del Rey y Europa incluidas. Escocia: los 6 equipos de la J32.
- El contraste encontró un caso real: Rayo 0-5 Athletic, que el calendario del repo fecha el 09/12
  (reanudación del partido suspendido en octubre, corrección ya documentada) y la segunda fuente en
  octubre. Sale como `fecha_distinta`, no como marcador distinto.
- 1.655 pruebas, 6 omitidas (las de Node; su guion se ejecutó en el navegador con los mismos valores).

**Lo que NO es:** no pesa en ninguna probabilidad ni mueve ningún signo. «Habitual» es una definición
mía (3 de 5), sin medir. No hay bajas ni sanciones británicas automáticas. Queda por demostrar, con
jornadas futuras y la foto pre-cierre, que algo de esto mejora a las cuotas.

## 2026-12-22 — Aprendizaje predictivo: contexto de todos los partidos antes del cierre y lo que se aprende al cerrar

**Petición (Codex, pegada por Marc):** minutos desconocidos como desconocidos; decir sobre cuántas
alineaciones sale «habitual»; pesar las ausencias; guardar antes del cierre el contexto de TODOS los
partidos (también los que no dan miedo); aprender tras cada jornada; tres boletos al mismo
presupuesto; no tocar el motor ni imponer reglas. Empezar a recoger desde la J32, con fuentes gratuitas.

**Qué existía ya y se reutiliza (no se duplica)**

- Boleto de solo cuotas e intercambios al mismo precio: `decisiones_boleto.py` y su marcador.
- Cuotas de referencia y colocación a por 14: `publicar_optimizador_boleto.py`.
- Bajas y sanciones conocidas: bloque `disponibilidad`; banquillos: `ceses_actuales.json`.
- Congelado al cierre: `guardar_foto` de las fichas (ahora sirve para cualquier fichero).

**Qué se hace**

- `alineaciones_equipos.py` (formato 2): cada jugador guarda línea, goles, asistencias y expulsión.
  Un suplente sin minuto conocido ya no cuenta como cero: `apariciones_sin_minuto` lo dice y la media
  sale solo de los minutos conocidos («al menos»). `partidos_de_liga_mirados` dice sobre cuántas
  alineaciones se define el habitual. `ausencias`: habituales que no jugaron el último partido de
  liga, con titularidades, % de minutos, línea, goles, asistencias y partidos seguidos sin jugar;
  suma en «titulares equivalentes», acumulación por línea (2 o más) y expulsados. El motivo NO se
  sabe (ESPN no lo da) y así se dice.
- `contexto_partidos.py` → `data/memoria_ia/contexto_partidos.json` y, congelado al cierre,
  `contexto_pre_cierre/<temporada>/jornada_N.json`. Por cada uno de los 15 partidos: cuotas, consenso
  de Losilla y motor por separado, resumen de las dos fichas, bajas conocidas (cruzadas con los
  habituales cuando hay fuente), banquillo, señales con los signos a los que favorecen y perjudican,
  y la lista de lo que no se sabe. Los partidos sin ninguna señal también se guardan.
- Hipótesis escritas de antemano (`HIPOTESIS`, versión 2026-12-22): 18 señales con su efecto. Boleto
  experimental EN SOMBRA: cada señal con dirección mueve 3 puntos de probabilidad (tope 8 por signo)
  y se coloca la misma estructura a por 14. Se guarda junto al de solo cuotas, medidos los dos con
  las cuotas, para 1T+3D y para la estructura del boleto que se registre.
- `aprendizaje_contexto.py` → `aprendizaje_contexto.json`: al cerrar la jornada, favoritos que
  fallaron (por empate o por derrota), qué señales tenían, favoritos avisados que ganaron (falsas
  alarmas), tabla acumulada por señal frente a lo esperado por cuotas, los tres boletos (aciertos,
  14, sorpresas cubiertas) y el saldo de los intercambios ya medidos. Solo entra lo guardado antes
  del cierre; lo retrospectivo iría aparte y hoy está vacío.
- Portada: las señales salen del contexto guardado (una sola definición, en Python) con su dirección
  («▸ 1X»), las ausencias bajo la rotación y una línea «No se sabe».
- `actualizar_todo.py`: los dos pasos nuevos tras `publicar_optimizador_boleto.py`.

**Comprobado (22/12/2026)**

- J32: 15 partidos guardados; 15 señales en 8 de ellos y 7 sin ninguna; los 15 con algo desconocido
  (las bajas británicas no tienen fuente). Ausencias de los 30 equipos; 0 apariciones sin minuto.
- Boletos en sombra de la J32 (1T+3D): se apartan en dos partidos (el triple pasa del Aston Villa–Leeds
  al Tottenham–Bournemouth, por las ausencias juntas en el medio del Tottenham).
- 1.685 pruebas, 6 omitidas (las de Node; su guion se ejecutó en el navegador con los mismos valores).

**Criterio, escrito antes de ver un resultado:** una señal no se valora con menos de 30 apariciones
registradas antes del cierre; el experimental se compara con el de solo cuotas a igual estructura.

**Lo que NO es:** no cambia ninguna probabilidad del motor, ni el boleto que propone la web, ni
ninguna regla. Los umbrales y los 3 puntos por señal son míos, sin medir. Aunque una señal pase de 30
apariciones, este fichero solo informa: decide Marc.

## 2026-12-22 — Cautelas de Codex sobre el aprendizaje: ausencia no es baja, una causa cuenta una vez, comparaciones múltiples

**Petición (Codex, pegada por Marc):** mantener lo hecho y no añadir módulos; distinguir la ausencia
en el último partido de la baja confirmada; que varias señales de la misma causa no multipliquen su
influencia; evaluar las hipótesis teniendo en cuenta las comparaciones múltiples (30 apariciones son
el mínimo para empezar a mirar, nunca una aprobación); conservar lo guardado antes del cierre; no
tocar el motor hasta demostrar mejoras fuera de muestra frente a las cuotas.

**Qué se hace** (sin módulos nuevos; todo dentro de `contexto_partidos.py` y `aprendizaje_contexto.py`)

- Cada señal lleva `certeza`: `vista_en_el_ultimo_partido_sin_confirmar_para_este` (las ausencias
  sacadas de las alineaciones y el expulsado), `baja_confirmada_por_la_fuente` (solo lo que dice la
  fuente de bajas) o `hecho_comprobado`. El texto de las ausencias dice «no se sabe si faltarán ahora».
- Cada señal lleva `causa` (resultados, desgaste, ausencias, banquillo, motor). En el boleto
  experimental cada causa de cada equipo mueve 3 puntos EN TOTAL, repartidos entre sus señales
  (antes, 3 por señal). Si hay baja confirmada, la ausencia vista no suma: es la misma noticia.
  Reglas versión `2026-12-22.2`, cambiadas antes de ningún resultado, con el historial guardado.
- `aprendizaje_contexto.py`: tabla por causa (una vez por equipo y partido); por hipótesis, cuenta
  exacta frente a lo que daban las cuotas y Holm-Bonferroni sobre las 14 hipótesis con dirección,
  tengan datos o no. Estados: `pocos_datos`, `sin_indicio`, `indicio_pendiente_de_confirmar`,
  `no_confirmado`, `confirmado_fuera_de_muestra`. Un indicio se confirma solo con apariciones de
  jornadas POSTERIORES a la que lo detectó (otras 30). `se_puede_valorar` pasa a llamarse
  `llega_al_minimo_para_mirarla`.
- Prueba nueva: lo guardado antes del cierre no se reescribe después, tampoco con otras reglas.

**Comprobado (22/12/2026)**

- Cifras de Codex contrastadas con la foto de la J32: 14 al 0,0926 % (solo cuotas) frente a 0,0883 %
  (experimental), los dos medidos con las cuotas; Tottenham sin Gray, Williams-Barnett y Bentancur.
- J32 con las reglas nuevas: 16 señales que son 14 causas (Hull y Rangers tenían dos señales de los
  mismos resultados); 5 señales de ausencias sin confirmar y 0 bajas confirmadas (no hay fuente
  británica). El boleto experimental no cambia.
- 1.696 pruebas, 6 omitidas (Node). La portada no se ha tocado.

**Lo que NO es:** ningún estado cambia nada por sí solo; el motor no se toca. Límite conocido: las
apariciones de una misma jornada no son del todo independientes. No se comprueba todavía, después del
partido, si el ausente jugó o no.

## 2026-12-22 — El veredicto de las hipótesis ya no se recalcula; seguimiento de los jugadores ausentes

**Fallo que encontró Codex (reproducido):** la detección y la confirmación se recalculaban en cada
jornada. Una señal simulada pasaba de no confirmada con 19/30 a confirmada con 22/33 y otra vez a no
confirmada con 22/36. Mirar hasta que salga bien fabrica aciertos falsos.

**Qué se hace** (`aprendizaje_contexto.py`)

- Momentos de evaluación fijados de antemano: cada hipótesis se mira solo al cerrar la jornada en que
  sus apariciones llegan a 30, a 60 y a 120. No hay más miradas. Cada una exige p ≤ 0,05 / (14 × 3):
  la exigencia repartida entre las 14 hipótesis con dirección y las tres miradas.
- La primera mirada que pasa deja un indicio con su fecha. La confirmación es UNA prueba (p ≤ 0,05)
  con las apariciones de las jornadas posteriores al indicio, hasta la jornada en que llegan a 30.
  Se calcula una vez y queda en `confirmacion` como veredicto original. Mientras la muestra no está
  completa no se adelanta ninguna cuenta.
- Lo que venga después va en `seguimiento_posterior`: se cuenta y se enseña, pero no cambia el
  veredicto. El total acumulado se rotula como descriptivo.
- Estados: `pocos_datos`, `sin_indicio`, `sin_indicio_tras_todas_las_miradas`,
  `indicio_pendiente_de_confirmar`, `no_confirmado`, `confirmado_fuera_de_muestra`.
- Seguimiento de ausentes: de cada habitual que no jugó la última de liga y de cada expulsado
  señalados antes del cierre se mira, con la alineación de ESPN del partido de la jornada, si fue
  `titular`, `suplente_que_jugo`, `suplente_sin_jugar` o `fuera_de_la_convocatoria`. Esto último solo
  se afirma si la fuente lista el banquillo de ese partido; si no, `no_jugo_sin_dato_de_banquillo`.
  Empieza tras el cierre, no repite lo comprobado y se rinde a la semana (`sin_datos`). Se guarda en
  `data/memoria_ia/seguimiento_ausencias/` y se resume en `ausencias_despues`.
- El contexto guarda el identificador de cada ausente y el nombre del equipo en la fuente.

**Comprobado (22/12/2026)**

- El caso de Codex es ahora una prueba: los tres pasos dan `no_confirmado` con el mismo veredicto
  (19/30) y lo posterior va aparte. Otra prueba recorre 30 jornadas al azar y comprueba que añadir
  jornadas no cambia ninguna mirada, indicio ni veredicto ya fijado.
- Seguimiento probado con un partido real ya jugado (Liverpool–Tottenham del 19/12, evento
  401879200): Van Dijk fuera de la convocatoria, Alisson titular; ESPN lista el banquillo.
- J32: 31 jugadores señalados con su identificador. 1.706 pruebas, 6 omitidas (Node).

**Lo que NO es:** todo sigue en observación; ni el motor ni la portada cambian.

## 2026-12-23 — Auditoría predictiva J1-J31 de Codex: comprobada, y lo que se ha añadido

**Qué pidió Codex (sobre el commit `97bbe607eb`, 31 jornadas cerradas):** comprobar sus cifras,
revisar lo que ya había y añadir lo que faltara sin duplicar módulos. Referencia: boleto directo
de 18 € (1 triple, 3 dobles, 10 fijos). El motor no se toca.

**Cifras reproducidas (guiones de solo lectura; todo coincide, con dos definiciones que hay que saber)**

- 27 jornadas con foto válida (378 partidos: fuera J9, J15 y J21, contaminadas, y J26, sin foto):
  signo principal, mercado 221 (58,5 %) y motor 218 (57,7 %); boleto 1T+3D, 268 y 265. Unos 145/128,
  empates 24/38, doses 99/99. Primeras 13: 126/120; siguientes 14: 142/145; últimas cuatro 38/41.
- **Definición 1: el «mercado» de Codex es mixto**: consenso `mercado_losilla` hasta la J27 y cuotas
  reales desde la J28. Con `mercado_losilla` en toda la serie salen 222 y 271, y motor y mercado
  **empatan** en las últimas 14 (145–145) y en las últimas cuatro (41–41). La «ventaja reciente del
  motor» es lo que el consenso de Losilla saca a las cuotas reales en J29 y J30, no un mérito propio:
  desde la J25 el motor es mercado en un 85 %.
- 26 jornadas con boleto (364 partidos, sin la J22): 100 fallos = 46 X, 31 doses, 23 unos. 220 fijos
  (137 aciertos, 83 fallos), 88 dobles (71/17), 56 triples. 44 de las 46 X falladas, en fijos; en 35
  la X era el segundo signo. Fijos con el favorito por debajo del 45 %: 27, con 6 aciertos.
- **Definición 2: Segunda son 80 partidos solo si se quitan dos de Copa de la J30** (P4
  Castellón–Albacete y P9 Cádiz–Sporting) que `competicion_resuelta` etiqueta `segunda_division`.
  Con las etiquetas del repo son 82. Pendiente: corregir esa etiqueta en origen.
- Otros matices: las fotos hasta la J21 no son de cierre; los boletos sellados no eran de 18 €
  (de 0T+3D a 7T+1D, 8,5 fijos de media); dos empates exactos de probabilidad (J18 P14 y J7 P7)
  mueven una unidad según el desempate.
- Pruebas de aceptación, exactas: J31 con la captura del 19/12 11:33:57 UTC, 156 intercambios, 10
  suben el 14, y hacían 12/13/14 aciertos 1/6/3; los tres del 14 meten la X del Tenerife (saliendo
  la X del Sabadell, la X del Ceuta o el 1 de Osasuna); el mejor matemático hacía 12. J29: uno
  mejoraba y perdía un acierto. J30: seis mejoraban y uno ganaba un acierto. Marcador 34–32.
  Descartados: 13 signos nombrados fuera, salieron 3; de diez cambios, 3 ganaban, 2 perdían, 5 igual.

**Los fijos, por tipo de riesgo (220 fijos sellados; esperado = suma de las cuotas)**

| Fijos | Cuántos | Entraron | Esperados |
|---|---|---|---|
| Todos | 220 | 137 | 133,3 |
| El favorito, al 45 % o más | 182 | 128 | 120,2 |
| El favorito, por debajo del 45 % | 18 | 5 | 7,5 |
| Favorito fuera, con favorito al 45 % o más | 11 | 3 | 2,9 |
| Favorito fuera, con favorito por debajo del 45 % | 9 | 1 | 2,8 |
| Los 27 de Codex (favorito por debajo del 45 %) | 27 | 6 | 10,3 |
| X fijas | 12 | 3 | 3,4 |
| Fijos al 1 o al 2 por debajo del 45 % | 26 | 6 | 9,8 |

Lectura: los fijos fallan lo que dicen las cuotas. Los de partidos sin dueño fallan algo más
(z −1,7: indicio, 27 casos, no supera ninguna corrección). **La X fija no tiene un riesgo propio**:
3 de 12 con 3,4 esperadas.

**Empates por competición (378 partidos, 86 empates; mercado mixto 87,97; motor 107,35)**

| | Partidos | Empates | Mercado | Motor | Brier X mercado / motor |
|---|---|---|---|---|---|
| Primera | 122 | 26 | 28,5 | 36,2 | 0,1595 / 0,1710 |
| Segunda (80, sin Copa) | 80 | 25 | 21,7 | 26,9 | 0,2170 / 0,2105 |
| Segunda (82, como está en el repo) | 82 | 25 | 22,2 | 27,3 | 0,2134 / 0,2067 |
| Liga F | 45 | 7 | 9,9 | 11,7 | 0,1288 / 0,1409 |
| Ligas extranjeras, Copa y Europa | 128 | 28 | 27,0 | 31,9 | 0,1667 / 0,1742 |

El motor sobrestima la X en todas menos en Segunda, donde queda más cerca que el mercado. Son 80
partidos y 3 empates de diferencia con el mercado (z 0,8): no se extrapola ni se toca nada.

**Qué había ya** — intercambios al mismo precio y su marcador, alternativas por autor, registro de
decisiones con lo nombrado fuera, contexto pre-cierre con 18 hipótesis y miradas fijas, observaciones
del ojeo. No se ha creado ningún módulo.

**Qué se ha añadido**

1. **Fijos expuestos** (`intercambios_boleto.fijos_expuestos`): por cada fijo, probabilidad del signo,
   lo que deja fuera, segundo signo y distancia, riesgo de empate y de victoria del contrario, contexto
   a favor y en contra, y la protección al mismo precio (qué signo sale, de qué partido, y cómo quedan
   el 14 y el 13 o más). Tres riesgos separados: `signo_poco_probable`, `favorito_fuera` y
   `favorito_debil` (por debajo del 45 %). No prohíbe nada. Sale en la portada (botón «N fijos · M
   expuestos», ventana «Fijos de este boleto» y línea en la ficha del partido), en el revisor y en
   `meta_14.fijos`. La cuenta de la portada es la misma de Python (prueba de paridad con la J31).
2. **R13 ya no es de la X**: `R13_x_fija` pasa a `R13_fijo_poco_probable`. Avisa de cualquier fijo
   (1, X o 2) cuyo signo no llega al 45 % y deja de avisar de una X que sea el signo más probable.
3. **Coste real al cierre** (`decisiones_boleto.py`): el registro guarda la hora y las ternas
   originales (`vara`) y los fijos; al cierre, unos/empates/doses ganados y perdidos frente a solo
   cuotas, aciertos netos, coberturas sacrificadas, fijos acertados y fallados por tipo de riesgo, el
   14 antes y después de cada cambio, y lo sellado de verdad (`sellado`: signos cubiertos frente a la
   mejor columna jugada cuando es reducida, premio, y Quiniela y Elige 8 por separado). Los signos
   nombrados fuera se cuentan signo a signo: recuperables, sacrificados, saldo, falsas alarmas, lo
   esperado por cuotas, y por tipo de señal y competición.
4. **Una intuición, una vez**: el mismo signo pagado quitando signos de tres partidos son tres
   intercambios y una sola intuición (`intuiciones_distintas`). J31: los 10 que subían el 14 eran 5
   intuiciones y acertó una.
5. **Alternativas con la misma captura** (`alternativas_boleto.evaluar`): cada propuesta conserva
   las cuotas con que se guardó y además se revalora con una captura común (`p14_misma_captura`).
6. **Segunda familia de hipótesis** (`contexto_partidos.HIPOTESIS_DE_TIPO`, versión `2026-12-23.1`):
   si el favorito cae, ¿empate o derrota? Ocho hipótesis escritas antes de ver un resultado. Al empate:
   favorito que marca poco, rival que encaja poco, favorito sin su goleador. A la victoria del rival:
   favorito sin su portero, con dos o más defensas fuera, que encaja mucho, rival que marca mucho,
   rival fuerte en su campo. Familia aparte: su propio reparto del 5 % (0,05 / 8 / 3 miradas), las
   mismas miradas a 30, 60 y 120 y confirmación posterior. No entran en `senales`, no mueven el boleto
   experimental y `hipotesis_version` de la primera familia no cambia (ningún veredicto se reabre).
   No se puede mirar con las fuentes que hay: la capacidad de remontada (haría falta el minuto de cada gol).
7. **Pronóstico de sorpresas** (`contexto_partidos.pronostico_de_sorpresas`, guardado en la foto
   pre-cierre): tres X, tres sorpresas concretas, el favorito seguro que más duda, la X fija más
   defendible y las sorpresas profundas, contestadas por las cuotas, el motor, el contexto y el
   ojeador. El ojeador entra con `decisiones_boleto.py observar ... --pronostico x --confianza media`;
   si no guarda nada, se abstiene. Cada selección lleva partido, signo, probabilidad, motivo, fuente,
   hora, confianza, si está cubierta y qué signo habría que quitar. Al cierre
   (`aprendizaje_contexto.py`): aciertos, falsas alarmas, lo esperado por cuotas y la comparación con
   las cuotas con el mismo número de selecciones. Solo cuenta lo guardado antes del cierre.

**Qué NO se ha hecho y por qué**

- Ninguna probabilidad del motor cambia. Los diez contrastes de Codex no superan la corrección
  múltiple y no pasan a regla.
- No se sube el presupuesto para tapar errores: todo lo nuevo compara al mismo precio.
- La etiqueta de competición de la Copa en `competicion_resuelta` sigue mal (dos partidos de la J30).
- Las cifras de fijos de J1-J27 usan el consenso de Losilla, no cuotas reales: solo hay capturas
  fechadas desde la J28.

**Comprobado:** 1.749 pruebas en verde, 6 omitidas por falta de Node; la cuenta de fijos de la portada
se ejecutó en el navegador con el mismo guion y da lo mismo que Python.

**Lo que NO es:** ninguna mejora predictiva está demostrada. Con tres jornadas de registro los
marcadores nuevos solo describen.

## 2026-12-23 (tarde) — Revisión de Codex del commit `fe94f0319b`: seis incidencias reproducidas y corregidas

Ninguna toca el motor ni el presupuesto. Cada una se reprodujo antes con datos reales y lleva su
prueba de regresión.

**1. Una sola vara para todo el boleto (`revisar_boleto.py`).** R13 leía el consenso de Losilla
(`mercado_losilla`) y la lista de fijos expuestos, las cuotas reales. Reproducido en la J32:
Tottenham–Bournemouth valía 52 % en el consenso y 43 % en las cuotas, así que R13 no saltaba y la
lista de fijos sí lo señalaba. Ahora `revisar()` recibe la terna de referencia (cuotas de la
captura fechada) y todas las reglas, el 14, el 13 o más y los intercambios salen de ella; la
salida dice qué vara es y a qué hora se tomó. Con el boleto de referencia de la J32: antes 14 =
0,281 % (consenso) y sin aviso; ahora 0,097 % (cuotas) y R13 en Tottenham (43 %) y Manchester
United (44 %). Si falta la terna de algún partido se usa el consenso para todo y se dice.

**2. Un signo solo se sacrifica una vez (`contexto_partidos.py`, `aprendizaje_contexto.py`).**
Las tres X del motor en la J32 (Falkirk, St. Johnstone y Dundee) proponían quitar la misma X del
Aston Villa, y al cierre se habrían sumado tres ganancias que no se pueden jugar a la vez.
Ahora hay dos cosas distintas: `signo_sacrificado` (cada cambio por separado, marcado como
hipotético y con `lo_usa_tambien_otra_seleccion`) y `conjuntos` (el boleto que cubre a la vez
todas las selecciones de un método, con estructura, columnas, coste y 14 recalculados). En la J32
el conjunto del motor queda en 1T+3D, 24 columnas, 18 € y 14 = 0,071 % frente a 0,097 % del
boleto. El acumulado ya no suma `saldo_de_cubrirlas_al_mismo_precio`: cuenta los cambios uno a
uno como «hipotéticos y no sumables» y, aparte, el saldo de aciertos del conjunto.

**3. Las mismas condiciones para cuotas, motor, contexto y ojeador (`observaciones_partido.py`).**
Se aceptaba como «sorpresa» del ojeador el signo favorito y como «favorito aparentemente seguro»
uno al 43 %. `elegible()` es ahora la única puerta, medida siempre con las cuotas: X y X fija
exigen el signo X; sorpresa, partido con dueño (≥45 %) y signo distinto del favorito; favorito
dudoso, favorito ≥55 %; X fija, partido sin dueño; profunda, signo por debajo del 20 %. Lo que
no cumple se rechaza al guardarlo y, si las cuotas se movieron después, queda en
`descartadas_del_ojeador` con su motivo. Cada método da como mucho una selección por partido (el
motor nombraba la X y el 2 del mismo encuentro). Versión del pronóstico `2026-12-23.2`.

**4. Los minutos de los goles sí están gratis en ESPN (`alineaciones_equipos.py`).** Lo que se
escribió el mismo día («ninguna fuente gratuita da el minuto de cada gol») era falso y no se
había comprobado. `cronica_de()` lee `keyEvents` del resumen: minuto, descuento, periodo, equipo
al que sube el gol, penalti y propia puerta, más las expulsiones. Solo da `ok` si la cuenta de
goles coincide con el marcador oficial; si no, `incompleta` con su motivo y sin lista de goles.
La tanda de penaltis no cuenta; la prórroga va en los periodos 3 y 4; el gol anulado no viene
como gol; el autogol sube al equipo beneficiado lo apunte la fuente a quien lo apunte.
Comprobado con los cinco partidos que citó Codex y con uno de Primera y otro de Segunda: los
siete cuadran. `guion_de()` resume los partidos de liga de cada equipo (marcó o encajó primero,
remontadas, ventajas desperdiciadas, descanso, goles por cuartos de hora y desde el 80) y va en
la ficha y en la foto pre-cierre. Solo se guarda: no es una hipótesis ni mueve nada. El registro
por partido pasa a la versión 3, así que el pipeline volverá a pedir los resúmenes guardados
(220 por pasada).

**5. Copa del Rey con equipos de la misma división (`resolver_competiciones_profesionales.py`).**
Castellón–Albacete y Cádiz–Sporting de la J30 figuraban como `segunda_division`.
`competicion_resuelta` no se toca (es lo que lee el motor); se añade `torneo` cuando hay prueba
de que se jugaba otra cosa: el partido de liga con ese mismo local ya se había jugado más de
cuatro días antes, o son uno de Primera y otro de Segunda. El revisor y la evaluación de
decisiones usan el torneo. Repaso de toda la 26/27: solo salen los dos de la J30 y
Granada–Athletic (J30). Dos falsos positivos evitados en el camino: Levante–Athletic (J7), que
el calendario fecha un mes después por estar aplazado, y Málaga–Barcelona (J29), que casaba con
el Málaga–Espanyol «de Barcelona». Las fotos pre-cierre no se modifican. Los partidos de Copa
contra equipos de fuera de Primera y Segunda siguen como `liga_extranjera`, igual que antes.

**6. Una ausencia desmentida deja de contar (`contexto_partidos.py`, `decisiones_boleto.py`).**
Josh Campbell (St. Johnstone) no jugó en Hibernian porque está cedido por ese club; estaba
anotado, pero el contexto seguía tratándolo como posible baja. `observar` acepta
`--disponible "Nombre"` (con `--equipo`). Si esa observación es anterior al cierre y posterior al
partido en el que faltó, la ausencia sale de la cuenta (titulares equivalentes, líneas) y el
partido lleva `contradicciones` con las dos evidencias, su fuente y su hora; la portada lo
enseña en la ficha. Cambia qué cuenta como ausencia, así que las hipótesis pasan a la versión
`2026-12-23.1` (ninguna jornada evaluada todavía).

**Portada.** La ventana del pronóstico enseña el boleto conjunto de cada método y las
selecciones descartadas; la ficha del partido, la ausencia desmentida.

**Sin resolver.** La cuenta de pruebas de Codex (1.766 con 4 omitidas) y la de este equipo no
coinciden por el entorno (aquí no hay Node y se omiten 6); no se ha investigado más.

**Añadido el mismo día: el convocado que no sale del banquillo no es una ausencia.** Al repasar
las novedades de la J32 salió que ocho de los veintiocho habituales que el contexto daba por
ausentes (Gray y Bentancur en el Tottenham, Emersonn y Lukic en el Ipswich, Osula, Maswanhise,
Odutayo y Calafiori) habían estado en el banquillo de ese partido sin llegar a jugar: estaban
convocados, no eran baja. ESPN lo da en el mismo resumen. Se guarda por partido (`banq`, versión 4
del registro) y `ausencias` los aparta en `en_el_banquillo`; solo cuentan como ausencia los que
no jugaron ni estaban convocados, y si la fuente no lista el banquillo no se afirma nada.
Hipótesis en la versión `2026-12-23.2`. Las 87 crónicas de goles pedidas de nuevo (Inglaterra,
Escocia, copas y Conference) cuadran con su marcador.

## 2026-12-23 (tarde) — Primera y Segunda: crónica de todos los partidos (`cronicas_espana.py`)

**Qué pidió Marc:** priorizar Primera y Segunda sobre las británicas; recoger todos sus partidos,
salgan o no en La Quiniela, con minutos de gol, expulsiones y evolución del marcador; estadísticas
por equipo en casa y fuera; todo en observación y sin tocar el motor; y un informe de
disponibilidad por competición y temporada antes de ninguna descarga histórica masiva.

**Disponibilidad comprobada (muestreo de 183 peticiones, sin un solo 429 ni 5xx).** El marcador
de ESPN trae en `details` el minuto y el equipo de cada gol y de cada roja de TODOS los partidos:
no hace falta un resumen por partido. Goles que cuadran con el marcador oficial, sobre todos los
partidos terminados: Primera 380/380 en 2023/24, 2024/25 y 2025/26 y 172/172 en la actual;
Segunda 468/468, 467/468, 468/468 y 209/209 (incluye los seis de promoción de cada año); Liga F
239/240, 240/240, 240/240 y 112/112; Copa del Rey 117/126, 114/126, 119/137 y 97/120 (la ronda
previa solo trae el resultado). Las cifras de Primera y Segunda se repitieron después con el validador de
`cronicas_espana.py` sobre los mismos marcadores (la única que no cuadra es Racing de Ferrol 1-5
Oviedo, 2024/25: la fuente trae cuatro de los cinco goles); las de Liga F y Copa son solo del
muestreo. Los rangos de fechas `AAAAMMDD-AAAAMMDD` devuelven 400; funcionan
el día, el mes y el año con `limit`. Alineaciones y sustituciones sí piden un resumen por partido:
unas 2.925 peticiones para tres temporadas y media de Primera y Segunda, 70 minutos. Eso NO se ha
descargado.

**Qué se ha construido.** `cronicas_espana.py` pide el marcador por meses (un mes cerrado no se
vuelve a pedir; el mes en curso, cada seis horas como mucho) y guarda en
`data/memoria_ia/cronicas/<temporada>/esp.1.json` y `esp.2.json` resultado, descanso, goles
(minuto, descuento, parte, equipo, penalti, propia puerta) y rojas de cada partido, validados
contra el marcador con la misma `cronica_de` de las alineaciones. Primera carga de la 2026/27:
diez peticiones, 172 y 209 partidos, los 381 con crónica válida y los 381 resultados iguales a
los de `calendario_primera.json` y `calendario_segunda.json`. `guiones_espana.json` resume cada
equipo en total, en casa y fuera: marcó o encajó primero, remontadas, empates rescatados,
ventajas desperdiciadas, descanso, goles por cuartos de hora y desde el 80, empates por marcador
(0-0, 1-1, 2-2) y resultados contra rivales que iban por encima o por debajo en puntos por
partido justo antes de jugar. `resumen_de_equipos(..., hasta=fecha)` solo usa lo anterior a esa
fecha: es la que hay que usar para estudiar un partido.

**Lo que no está.** Rendimiento con titulares y con suplentes (hacen falta las alineaciones);
las temporadas anteriores (los marcadores anuales de 2023 a 2026 están descargados en una carpeta
temporal del muestreo, sin importar al repositorio); y el estudio de si algo de esto detecta
empates y sorpresas mejor que las cuotas, que se hará fuera de muestra y con hipótesis escritas
antes de mirar resultados. Nada de esto entra en el motor.

## 2026-12-23 (mediodía) — Las cuotas de Losilla saltan entre dos series: qué se ha comprobado

**Aviso de Codex (revisión del commit `32c95a8966`):** las 14 ternas de cuotas del 23/12 a las
11:28 UTC son idénticas a las del 22/12 a las 17:33, y las de las 11:17 a las del 22/12 a las
21:11, con los porcentajes de LAE distintos. Reproducido con
`data/memoria_ia/capturas_mercado/2026_2027/jornada_32.json` (97 capturas).

**Qué es y qué no es, con lo que se ha podido comprobar:**

- Hay DOS series. En nueve de las 97 capturas (21/12 14:17; 22/12 04:49, 14:49, 15:44, 17:33,
  18:30 y 22:06; 23/12 10:49 y 11:28) los nueve partidos ingleses cambian a la vez y los cinco
  escoceses no se mueven. La serie rara queda casi igual a la columna de «técnicos», que no ha
  cambiado en toda la semana (Villa 41/28/31, Everton 51/27/22, Hull 15/22/63 y Coventry
  22/25/53 son idénticos).
- No es la repetición de una respuesta antigua entera: en la captura de las 11:28 la columna de
  quinielistas era la más nueva de todas. Tampoco es una lectura nuestra repetida: ninguna de
  las cuatro variantes de la serie rara había salido antes en la serie normal desde el 21/12.
- La coincidencia exacta con una captura del día anterior dentro de la serie normal (11:17 con
  el 22/12 a las 21:11) sí es natural: Losilla publica enteros y el mercado estaba quieto.
- La página pasa por una caché de Cloudflare (`s-maxage=600`, `stale-while-revalidate=300`,
  `stale-if-error=86400`). Diez peticiones seguidas saltando la caché (las diez `MISS`) dieron
  la misma columna, fechada por Losilla a las 11:57:17 UTC: el origen, en ese momento, era
  estable. El bloque trae una hora propia para la columna (`fechaModificacion.betfair`) y los
  porcentajes con decimales; hasta hoy no se guardaban.
- Contraste con otra casa: las cuotas de DraftKings que publica ESPN para siete de esos
  partidos, sin margen, dan Ipswich–Brentford 21/23/56, Villa–Leeds 44/27/29 y Newcastle–City
  25/24/52. Coinciden con la serie normal, no con la rara (23/25/52, 41/28/31, 23/25/52).
- **Causa en el lado de Losilla: sin determinar.** Lo que encaja con los datos es que su
  columna de cuotas, para los partidos ingleses, se construya a ratos con otro dato más viejo
  o de respaldo; no se ha podido ver en directo. No se afirma más que eso.
- No es solo de esta jornada: hay saltos de 20 puntos o más entre capturas seguidas en la J29
  (18), la J30 (8) y la J31 (3). No se han estudiado uno a uno.

**El orden de los boletos no cambia.** Los cinco boletos guardados de la J32 valorados con cada
una de las 97 capturas, siempre todos con la misma: un solo orden en las 97 (matemático,
alternativa de Codex, lecturas, X fija del United). La alternativa de Codex vale entre el 93 %
y el 97 % del 14 del matemático según la captura. Con la de las 11:17 da 0,11532 % de 14 y
1,1868 % de 13 o más, las cifras de Codex.

**Qué cambia en el código (solo información; ninguna probabilidad se toca sola):**

- `actualizar_fuente_losilla.py` guarda con cada lectura la hora en que Losilla modificó cada
  columna, las cuotas con decimales y las cabeceras de caché de la respuesta.
  `capturas_mercado.py` lo archiva en la captura (`origen`) sin que cuente como cambio.
- `capturas_mercado.py estabilidad --jornada N` valora cada boleto guardado con cada captura y
  dice cuántos órdenes distintos salen. `aviso_de_estabilidad` avisa si la última captura
  salta 20 puntos o más respecto a la anterior o si su columna de cuotas es más antigua que la
  de una captura previa. El revisor imprime ese aviso debajo de la vara. Todas las capturas
  originales se conservan.
- La alternativa de Codex queda guardada (`A-3f3f3df8`, autor `codex`, sin marcar como
  recomendada): `1X 1 2 2 1 2 2 2 1 1 12 12 1X2 2`, pleno 0-M.

## 2026-12-23 (mediodía) — Crónicas de 2023/24 a 2025/26 importadas y validadas

**Qué se ha importado, sin una sola petición nueva a ESPN** (de los marcadores anuales ya
descargados en el muestreo): Primera 380 partidos por temporada; Segunda 462 de liga y 6 de
promoción de ascenso por temporada. En total 2.544 partidos en
`data/memoria_ia/cronicas/<temporada>/esp.1.json` y `esp.2.json`. Las promociones se guardan
con su fase (`promotion-semifinals`, `promotion-finals`) y no entran ni en la tabla ni en el
resumen de liga de ningún equipo.

**Contraste con una fuente independiente** (`validar_cronicas_espana.py`, CSV de
football-data.co.uk; informe completo en `data/memoria_ia/cronicas/validacion_historica.json`).
Los equipos se emparejan sin lista de alias, por el nombre que más veces juega el mismo día
con el mismo resultado: 2.526 de 2.526 partidos de liga emparejados.

| Qué se compara | Resultado |
|---|---|
| Marcador final | 2.526 iguales de 2.526 |
| Fecha | 2.526 el mismo día |
| Descanso (goles de la crónica hasta el 45 contra HTHG/HTAG) | 2.525 iguales de 2.525 con crónica completa |
| Expulsiones de jugadores por equipo (contra HR/AR) | 2.499 iguales. 26 distintas. 1 sin dato |

- El descanso es la comprobación indirecta de minuto y equipo goleador: un gol con la parte o
  el equipo cambiados descuadra el descanso o el final. Lo que NO se puede comprobar así es el
  minuto exacto dentro de cada parte ni quién marcó.
- Única crónica incompleta: Racing de Ferrol 1-5 Oviedo (08/12/2024, evento 709476): la
  fuente trae cuatro de los cinco goles del Oviedo. Cuenta para la tabla con su marcador
  oficial y no tiene guion.
- Expulsiones: ESPN incluye las de entrenadores y banquillo, que no traen jugador en el suceso
  (32 de 657; Getafe–Barcelona del 13/08/2023 trae la de Xavi). Ahora se marcan `sin_jugador`
  y no cuentan como jugador menos. De las 26 diferencias que quedan, en 22 ESPN tiene una roja
  más que football-data; no se han revisado una a una.
- Promociones: 18 partidos, todos con crónica válida; la final Oviedo–Mirandés del 21/06/2025
  consta con prórroga. No están en los CSV, así que no tienen contraste externo.

## 2026-12-23 (mediodía) — Estudio de comportamientos: ocho hipótesis, ninguna mejora a las cuotas

**Orden seguido.** Las ocho hipótesis de Codex se escribieron con su definición exacta,
dirección esperada y criterio de éxito en
`data/memoria_ia/estudios/comportamientos_prerregistro.json` y se subieron en el commit
`3197bbd566` (12:35 UTC) ANTES de ejecutar el estudio. Hasta entonces el código solo se había
probado con datos inventados. `estudio_comportamientos.py ejecutar` se niega a correr si el
prerregistro guardado no coincide con las definiciones del código.

**Método (el registrado).** Partidos de liga de Primera y Segunda de 2023/24 a hoy (2.907 con
cuotas: media del mercado de football-data, sin margen). Cada rasgo de un equipo sale solo de
sus partidos de esa temporada con fecha anterior, en la misma sede en la que juega; quién es
superior lo dice la tabla de antes de cada partido. Regresión logística sobre el logit del
mercado más el rasgo, comparada con el mercado recalibrado con el mismo entrenamiento; cada
temporada (2024/25, 2025/26 y 2026/27) se predice entrenando solo con las anteriores.
Significación por permutación sobre la diferencia de log-loss partido a partido y Holm sobre
las 28 pruebas previstas (hipótesis × sede × competición).

**Resultado: ninguna cumple el criterio.** De 28 pruebas, 24 se pudieron evaluar. Con el rasgo
el log-loss mejora en 11 y empeora en 13, que es lo que daría el azar; la p más baja sin
corregir es 0,146 y todas las p de Holm valen 1.

| Hipótesis | Primera | Segunda |
|---|---|---|
| H1 Favoritos que desperdician ventajas (en casa) | no mejora | mejora, pero con el signo contrario al esperado |
| H1 (fuera) | no evaluable: 135 partidos | no evaluable: 44 |
| H2 Visitantes que rescatan puntos | +0,0006, p 0,27 | +0,0005, p 0,39 |
| H3 Encajan primero (casa / fuera) | nada / empeora | nada / empeora |
| H4 Capacidad de remontada (casa / fuera) | empeora / +0,0007 | +0,0008 / empeora |
| H5 Encajan desde el 80 (casa / fuera) | empeora / +0,0021, p 0,15 | nada / empeora |
| H6 Especialistas en 0-0 | empeora | empeora |
| H7 Bien contra superiores (casa / fuera) | empeora / +0,0055, p 0,15 | +0,0059, p 0,30 / empeora |
| H8 Favoritos que tropiezan con inferiores (casa) | +0,0067, p 0,17 | empeora |
| H8 (fuera) | no evaluable: 129 partidos | no evaluable: 39 |

(Las cifras son la mejora de log-loss fuera de muestra frente al mercado recalibrado.)

- La que más se acerca es H5 fuera en Primera (visitantes que encajan desde el 80): signo
  esperado en los tres pliegues y mejora en dos, pero la diferencia es de 0,002 y no se
  distingue del azar. No se convierte en nada.
- Recalibrar las cuotas con temporadas anteriores solo mejora a las cuotas tal cual en 8 de
  las 24 pruebas: las cuotas ya están bien calibradas en estos subconjuntos.
- Límite del estudio: con rasgos de la misma temporada y mínimos de partidos, varias pruebas
  se quedan con un solo pliegue evaluable (86 a 155 partidos). Un efecto pequeño no se vería.
  Eso no lo convierte en un efecto que exista: es lo que no se ha podido medir.
- Efecto en el 14 de la estructura de 18 €: no se calcula, como estaba registrado, porque
  ninguna hipótesis deja una probabilidad ajustada que colocar.
- Qué se hace: nada entra en el motor ni en las reglas. Estas ocho definiciones no se
  vuelven a proponer con otra forma sin registrarla antes. Resultados completos, positivos y
  negativos, en `data/memoria_ia/estudios/comportamientos_resultados.json`.

## 2026-12-23 (tarde) — Estudio de empates: cuatro hipótesis nuevas, ninguna mejora a las cuotas; qué se sabe del doble y de la X fija

Revisión de Codex del commit `02c059838c` (reprodujo el estudio de comportamientos con los
mismos resultados). Cinco puntos.

**1. Recuento de primeras posiciones (commit `a1ee62a0d8`).** `capturas_mercado.estabilidad_del_orden`
daba el primer puesto solo al primero por orden alfabético cuando dos boletos tenían el mismo
14. Ahora cada captura guarda `puestos` (grupos de boletos empatados) y el resumen separa
`primero_en_solitario`, `primero_compartido` y `boletos_identicos`. En la J32, la referencia de
Claude y el matemático de la web son el mismo boleto: primeros compartidos en las 98 capturas,
en solitario en ninguna. Prueba de regresión en `tests/test_capturas_mercado.py`.

**2. Inventario de lo ya investigado sobre empates** (entero en `inventario_previo` de
`data/memoria_ia/estudios/empates_prerregistro.json`).

- Predicen directamente la X: `calibracion_x.py` (por franja del favorito; en sombra),
  `estudio_recalibracion.py` (NO_DESPLEGAR), `estudio_x_pocos_goles.py` (NO CONFIRMADA),
  `estudio_x_abajo_contra_arriba.py` (NO CONFIRMADA), `estudio_colocacion_dobles.py` (la X en
  partidos sin dueño: RUIDO), H6 del estudio de comportamientos (0-0: no demostrada), las dos
  señales prospectivas «empata mucho» y las tres de la segunda familia que apuntan a la X, el
  pronóstico prospectivo `x` y `x_fija`, las X fijas de nuestros boletos y la X de Copa.
  `estudio_equipos_x_y_fiabilidad.py` y `estudio_distribucion_signos.py` solo describen.
- Solo predicen que el favorito no gana (u otro signo que no es la X): `estudio_ver_sorpresas.py`,
  `estudio_terceros_espana.py`, `estudio_sobrerreaccion_rachas.py`, `estudio_fijos_y_reducida.py`,
  H1, H3, H5 y H8 (no gana), H2 y H7 (no pierde) y H4 (gana) del estudio de comportamientos, y
  doce de las dieciocho señales de la primera familia prospectiva (otras cuatro no apuntan a
  ningún signo) más las cinco de la segunda familia que apuntan a la victoria del rival.
- Nadie había comparado los empates de un equipo con los que le daban SUS cuotas, ni había
  mirado en qué acaba una ventaja perdida o una desventaja (empate o derrota). Eso es lo nuevo.

**3. Predicción en dos etapas: qué había.** La primera etapa (que falle el favorito) está en
observación en `contexto_partidos.py` desde la J32, comparada con 1 menos la probabilidad del
favorito. La segunda (empate o victoria del rival, si falla) estaba a medias: la segunda familia
apunta a un signo y cuenta cómo caen los favoritos, pero compara con la X de las cuotas sin
condicionar. Faltaba el reparto implícito, X / (1 − favorito). Medido ahora con todos los
partidos (descripción, no prueba; favorito = 45 % o más):

| | Partidos | Falla (previsto) | De los que fallan, en empate | Reparto implícito de las cuotas |
|---|---|---|---|---|
| Primera, favorito en casa | 600 | 215 (242,9) | 125 de 215 = 58,1 % | 56,8 % |
| Primera, favorito fuera | 194 | 74 (82,5) | 49 de 74 = 66,2 % | 55,0 % |
| Segunda, favorito en casa | 711 | 310 (334,9) | 177 de 310 = 57,1 % | 56,2 % |
| Segunda, favorito fuera | 54 | 24 (26,7) | 12 de 24 = 50,0 % | 52,5 % |

Los favoritos fallan menos de lo que dicen las cuotas (en la línea de lo que vio la auditoría del
11/12 con los favoritos claros de Primera) y, cuando fallan, el reparto entre empate y derrota es el de las cuotas. La única celda que se
aparta es el favorito visitante de Primera (z 1,94 en 74 fallos, una mirada de cuatro y sin
corregir): se apunta, no se usa.

**4. Estudio de las cuatro hipótesis nuevas.** Registradas en el commit `224da2826b` ANTES de
ejecutar (`estudio_empates.py registrar`; `ejecutar` se niega si el prerregistro no coincide).
Mismos 2.907 partidos, cuotas y método que el estudio de comportamientos; el objetivo de las
doce pruebas es el empate y la referencia la X de las cuotas sin margen; Holm sobre las doce.

| Hipótesis | Primera | Segunda |
|---|---|---|
| E1 Empatan más de lo que dicen sus cuotas (casa) | −0,0005, p 0,66 | −0,0002, p 0,60 |
| E1 (fuera) | −0,0038, p 0,95 | +0,0000, p 0,48 |
| E2 Favoritos cuyas ventajas acaban en empate | −0,0011, p 0,71 | +0,0026, p 0,31, signo contrario |
| E3 Empiezan perdiendo y acaban empatando (casa) | +0,0024, p 0,33, signo contrario | +0,0016, p 0,10 |
| E3 (fuera) | −0,0013, p 0,72 | +0,0016, p 0,07, signo contrario |
| E4 Desperdicia ventajas contra rescata empates | +0,0002, p 0,44 | −0,0001, p 0,52 |

(Mejora de log-loss fuera de muestra frente a la X de las cuotas recalibrada.)

- **Ninguna cumple el criterio.** El log-loss mejora en 6 y empeora en 6; la p más baja sin
  corregir es 0,068 y la de Holm más baja 0,815.
- La única con el signo esperado y mejora en los tres pliegues es E3 en casa en Segunda, con
  una mejora de 0,0016 que no se distingue del azar; y donde ese modelo ponía la X como signo
  más probable salieron 3 X en 20 partidos.
- En E1 el coeficiente sale negativo en 11 de 12 pliegues: el equipo que viene empatando más de
  lo que decían sus cuotas NO sigue empatando más. Las dos señales prospectivas «empata mucho»
  de `contexto_partidos.py` apuntan al lado contrario; se dejan como están, en observación.
- Estas temporadas ya se habían usado en al menos cuatro estudios: aunque algo hubiera pasado, habría
  necesitado confirmación con partidos por jugar.

**5. Elegir entre 1X, X2 y 12, y la X fija.**

- *El doble.* En ninguna de las doce pruebas el doble del modelo acierta más que el de las
  cuotas de forma distinguible del azar (p más baja sin corregir, 0,063). Comprobación añadida
  DESPUÉS de ver los resultados, marcada como no registrada en el fichero: frente al doble de
  las cuotas recalibradas sin el rasgo, el rasgo gana 138 partidos y pierde 139 (sumando las
  doce pruebas, con partidos repetidos). El rasgo no pone nada.
- *El doble de las cuotas, mirado con todos los partidos.* Donde las cuotas eligen 1X, 1X es el
  que más acierta de los tres; lo mismo con X2 y con 12, en Primera y en Segunda. Jugando
  siempre los dos signos más probables: 1.057 de 1.312 en Primera y 1.234 de 1.595 en Segunda.
- *Indicio sin registrar.* Recalibrar la X con las temporadas anteriores cambia el doble en uno
  de cada seis partidos de Primera y acierta algo más (34 a 22 en el conjunto mayor, p 0,07 sin
  corregir, mirado después); en Segunda no (30 a 25, 31 a 29, y peor log-loss). Para estudiarlo
  habría que registrarlo antes; `estudio_recalibracion.py` ya dio NO_DESPLEGAR con la 26/27.
- *La X fija.* La X es el signo más probable de las cuotas en 3 de 1.312 partidos de Primera
  (salió 1) y en 8 de 1.595 de Segunda (salieron 3); la X más alta de las cuotas es 35,9 %. En
  el quinto de partidos con la X más alta, la X salió el 33,5 % en Primera y el 25,7 % en
  Segunda, y el signo más probable el 41,4 % y el 46,1 %. Cuando alguno de los doce modelos
  ponía la X como signo más probable, salieron las X que decían las cuotas, no las del modelo:
  124, con 127 previstas por las cuotas y 149 por el modelo (partidos repetidos entre pruebas).
  Con estos datos una X fija no se defiende por probabilidad: siempre cuesta acierto frente
  al signo más probable, y lo único que puede pagarla es el precio (lo poco que la juegue la
  masa). Ningún comportamiento medido señala en qué partido ponerla.

**Decisión.** Nada cambia en el motor ni en el boleto. No se fijan porcentajes ni cuotas mínimas
de empate. Sigue todo en observación con lo que ya se guarda antes de cada cierre. Resultados
completos, también los negativos: `data/memoria_ia/estudios/empates_resultados.json`.

## 2026-12-23 (13:30 UTC) — Tras el estudio de empates: X fija sin penalización, seguimiento prospectivo, veda y fallos por tipo

Codex reprodujo el estudio de empates (`8fdf2fa7b4`) con los mismos resultados y pidió siete cosas.

**1. La X fija, matizada.** La entrada anterior decía que una X fija «siempre cuesta acierto
frente al signo más probable». Es inexacto: en 11 de 2.907 partidos la X ERA el signo individual
más probable de las cuotas (salió en 4), y ahí la X fija es el fijo natural. Lo que cuesta
acierto es fijar un signo que no es el más probable, sea un 1, una X o un 2. **No hay ninguna
penalización por tratarse de una X** ni ninguna cuota mínima de empates. Comprobado en el
código: el revisor avisa igual de cualquier fijo poco probable (`R13_fijo_poco_probable`, antes
`R13_x_fija`, generalizada esta mañana) y ni en el revisor ni en los intercambios he encontrado
otra regla que penalice a la X fija.
Dos cosas que SÍ existen y empujan hacia la X, anteriores a hoy, que no se han tocado: el aviso
`R09_x_cubiertas` del revisor (solo informa) y la «X de autor» del motor (19/10/2026: fija la X
si está a 3 puntos del máximo y hay un «equipo empatador»). La premisa de esta última no la
respalda el estudio de hoy (E1). No actúa en la J32. Queda a decisión de Marc y Codex; el motor
no se modifica.

**2 y 3. Qué queda en observación.** `data/memoria_ia/estudios/seguimiento_prospectivo.json`
(`estudio_empates.py congelar`, que se niega a escribirlo dos veces):

- Locales y visitantes de Segunda que encajan primero y acaban empatando (E3). Modelo
  congelado con los partidos hasta el 23/12/2026 (916 y 1.028); se medirá solo con partidos de
  liga posteriores y **una sola vez**, cuando estén jugados los 462 de la liga regular. Hasta
  entonces `estudio_empates.py seguimiento` solo cuenta partidos (hoy: 0 nuevos, faltan 253).
  Criterio: mejora de log-loss frente a la X de las cuotas recalibrada con Holm sobre las dos
  pruebas, y mejora de Brier. Al visitante no se le fija dirección: en el retrospectivo salió
  al revés de lo registrado.
- La recalibración de la X en Primera (34 decisiones ganadas, 22 perdidas) queda como
  **exploratoria**: salió de una comprobación hecha después de ver los resultados. Si se
  estudia, primero se registra el método y solo con partidos posteriores al 23/12/2026.
- Nada de esto cambia probabilidades.

**4. Veda.** No se hacen más investigaciones retrospectivas sobre los partidos de liga de
Primera y Segunda de 2023/24 al 23/12/2026. Ya se han usado en al menos cinco estudios; cada
prueba más sobre ellos aumenta la probabilidad de encontrar un patrón por casualidad. Sí se
puede medir con partidos nuevos lo registrado antes, y describir sin veredicto lo archivado.

**5. Qué se archiva antes del cierre (comprobado con la J32).** Ya se guardaban: cada
observación con su fuente, su hora, los signos que sugiere y las cuotas de ese momento (69 en
la J32, 55 con signo, ninguna sin cuotas); el contexto de los 15 partidos; las alternativas de
cada autor; y, al registrar el boleto, las cuotas usadas, lo dejado fuera, el boleto de solo
cuotas y todos los intercambios al mismo precio. **Faltaban dos cosas**, añadidas en
`decisiones_boleto.py`:

- `lecturas`: cada signo sugerido por una observación, una nota o la sorpresa de la web, con su
  cuota, si va contra el signo más probable de las cuotas, si el boleto lo cubre y qué habría que
  quitar para cubrirlo. Con un boleto de prueba de la J32 salen 31 lecturas, 18 contra las cuotas.
- El motivo por el que una lectura queda fuera: `registrar --fuera 'partido:signo:presupuesto'`
  o `'…:criterio:explicación'`. El registro lista las que faltan por declarar.

Pendiente que no depende del código: mis selecciones del pronóstico (0 guardadas) y el registro
del boleto final, que se hace cuando Marc lo elija, antes del cierre.

**6. Cada fallo, en un tipo.** Definiciones escritas hoy, antes del cierre de la J32
(`CRITERIO_DE_FALLOS`); ninguna jornada se ha clasificado aún con ellas y los registros
anteriores no se reclasifican. Cada partido fallado cae en uno, en este orden:

| Tipo | Cuándo |
|---|---|
| Colocación de coberturas | El boleto de solo cuotas, con la misma estructura y precio, cubría el signo y el nuestro tenía menos signos en ese partido |
| Error de predicción | Con la misma cobertura elegimos otros signos; o había una lectura guardada a favor del signo y se dejó fuera por criterio o sin declarar motivo; o solo lo apuntaba una señal automática que nadie leyó |
| Condicionada por el presupuesto | Había una lectura guardada, el de solo cuotas tampoco lo cubría y al registrar se declaró fuera por dinero |
| Sin evidencia previa | Ni el de solo cuotas lo cubría ni había nada guardado que apuntara a ese signo |

No hay umbral de «improbable»: de cada fallo se guarda la cuota del signo y su puesto entre los
tres. `marcador_decisiones.json` lleva los `fallos` de cada jornada y el recuento por tipo.

**7. La pregunta que debe poder contestarse.** «¿Qué sabíamos antes del cierre que permitía
anticipar un resultado mejor de lo que indicaban las cuotas, y qué habríamos tenido que
sacrificar para cubrirlo?» Cada fallo lleva `sabiamos` (las evidencias con fuente y hora),
la cuota del signo y `sacrificio` (qué signo salía, de qué partido, cómo movía el 14 y si ese
signo salió). Cada lectura, salga o no, se compara al cierre con su cuota, separando las que
iban contra las cuotas y lo que se hizo con ellas. Es descripción: las únicas preguntas con
decisión siguen siendo las dos escritas el 11 y el 12 de diciembre.

**Decisión.** El motor no se toca. No se fuerza ningún empate ni ninguna sorpresa por jornada.

### 2026-12-23 (15:30 UTC) — Auditoría funcional de Codex sobre la web pública: Simular no aplica, coste al cargar, máximo, textos enteros, balance y comparación con las cuotas

Codex recorrió la web pública con los datos de la J32 y encontró cuatro fallos funcionales y cuatro
mejoras. Todo lo de esta entrada es de la página y de un fichero de recuentos: **no se toca el motor,
ninguna probabilidad, ninguna regla, ningún boleto registrado ni ningún estudio.**

**Reproducido antes de corregir** (boleto de 19,50 €, 14 al 0,119 %): «Simular» en la lista de 129
intercambios aplicaba el cambio (19,00 € y 0,116 %); la comparación con la propuesta de Codex decía
que costaba lo mismo y al cargarla bajaba 0,50 € por el Elige 8; con máximo de 20 € se cargaba el
boleto del motor de 108,50 €; y las observaciones se cortaban en el primer punto
(`split(/[.;]/)[0]`), de ahí «(sancionado», «(20.» y «St.».

**Decidido y por qué:**

- **Simular, Aplicar, Cancelar, Deshacer.** «Simular» (antes también «Preparar» y «Probar») solo
  prepara: lleva los dos partidos al simulador y cierra la ventana. El único botón que cambia el boleto
  es «Aplicar cambio». La lista ya no tiene manejador que aplique (`data-aplicar` eliminado).
- **El coste de una propuesta es el que tendría al cargarla.** `diferenciasDe` mide la otra con
  `estadoDeVariante(otra, actual)`: una propuesta que solo trae signos se queda con nuestro Elige 8, y
  su precio cambia si mueve una cobertura dentro de los ocho partidos. Se enseñan Quiniela, Elige 8 y
  total de las dos.
- **Una sola puerta para cargar un boleto entero** (`cargarBoleto`): estructura, referencia, motor,
  variante y restaurar. Si supera el máximo escrito, avisa y no carga hasta que se confirma. Se avisa
  en vez de prohibir porque el máximo es de quien juega y puede querer mirar un boleto caro.
- **Textos.** `resumenDe` acorta solo en un final de frase que no esté dentro de un paréntesis ni sea
  el punto de una abreviatura o de un número; si no lo hay, en palabra entera y con puntos suspensivos.
  Lo acortado se puede abrir entero.
- **Escritorio.** Por debajo de 1600 px de ancho o 900 de alto la columna izquierda pasa a ser una
  franja de resumen y la derecha enseña un panel cada vez. Comprobado a 1920×1080, 1536×864, 1366×768
  y 1180×757 sin desplazamiento horizontal.
- **Balance por temporada** (`resumen_web.py` → `data/memoria_ia/resumen_web.json`, pestaña
  Resultados → Balance). Invertido, recuperado, neto y porcentaje **solo con las jornadas que tienen
  coste y premio**; lo que falta se dice. Un premio lleva su origen: declarado por Marc, calculado con
  la tabla oficial (sin confirmar), cero seguro por aciertos, o desconocido. **Un desconocido nunca se
  pinta como 0,00 €.**
- **La J22 de la 26/27 no falta: no se jugó** (parón de selecciones, ya anotado en
  `jornada_objetivo_quiniela.py`). `historial_premios.json` tiene una fila suya con el boleto del motor
  (13 aciertos, 12,28 €) que no es un boleto jugado: no entra en ninguna cuenta. Lo mismo las filas
  J66 y J67 de la 25/26, que son del boleto del motor y no del jugado: su premio queda como
  desconocido (el historial clásico sí suma 3,86 € de la J67; por eso su total es 3,86 € mayor).
- **Motor frente a cuotas, en los mismos partidos.** La tarjeta clásica ponía «Mercado (referencia)
  ≈0.207», un número escrito a mano que no era de nuestros partidos, junto al RPS del motor (0,1832,
  ventana móvil de 250 revisiones): parecía que el motor ganaba. Se quita. La comparación válida usa
  la misma foto pre-cierre y el mismo resultado (`estudio_recalibracion.cargar()`, sin J9, J15 ni
  J21): en 378 partidos, cuotas RPS 0,1736 y 222 aciertos; motor 0,1871 y 218. **Van por delante las
  cuotas**, y se dice así. Es un recuento, no un estudio: sin hipótesis ni veredicto, y no rompe la
  veda del 23/12.
- **Resumen en claro** (Aprendizaje → Resumen): siete preguntas con las cifras de los marcadores que
  ya existían, cada una con su fichero. Donde no hay datos se dice («¿Quién predice mejor?»: todavía
  nadie tiene una propuesta guardada antes del cierre y ya medida).

**Cifras del balance 26/27 a día de hoy:** 26 jornadas con coste y premio, 1.642,25 € jugados,
417,70 € recuperados (229,86 € declarados por Marc y 187,84 € calculados), 25,4 %. Sin coste anotado:
J1 a J4.

**Pruebas:** `tests/test_resumen_web.py` (21) y pruebas nuevas en `tests/test_portada.py` de cada
incidencia (texto y, con Node, las cuentas). Batería completa: 1.883 OK, 6 omitidas (las de Node no
se ejecutan en este PC; las mismas cuentas se comprobaron en el navegador).

### 2026-12-23 (16:20 UTC) — Revisión de Codex del commit 9481daaf4a: el consenso no son las cuotas reales, la J67 y el balance estimado

**Corrección de la entrada anterior.** Donde dice «cuotas RPS 0,1736 y 222 aciertos… van por delante
las cuotas» debe leerse **consenso de Losilla**. `mercado_losilla` de la foto pre-cierre es la media
de las cuatro columnas de Losilla (cuotas reales, apostantes LAE, quinielista y técnicos), no la
columna de cuotas reales. El error era mío en `resumen_web.py`; `estudio_recalibracion.py` siempre lo
llamó consenso. Ejemplo reproducido (Espanyol F–Sevilla F, J29, resultado 1): consenso 43,25/28,75/28
y cuotas reales 34/29/37.

**Tres referencias, cada una con su nombre** (`motor_frente_al_mercado` en `resumen_web.json`):

| Mismos 378 partidos (27 jornadas) | Aciertos | RPS |
|---|---|---|
| Motor | 218 | 0,1871 |
| Consenso de Losilla | 222 | 0,1736 |
| Serie mixta (consenso hasta J27, cuotas reales desde J28) | 221 | 0,1744 |

| Solo con cuotas reales archivadas: J28–J31, 56 partidos | Aciertos | RPS |
|---|---|---|
| Motor | 35 | 0,1536 |
| Consenso de Losilla | 34 | 0,1516 |
| Cuotas reales | 33 | 0,1569 |

Las cifras coinciden con las de Codex. **Con cuatro jornadas no se declara ganador**: la página dice
«muestra pequeña» mientras haya menos de 150 partidos con cuotas reales (listón orientativo, el mismo
del marcador de las X sin dueño; no es una prueba estadística). Las cuotas reales solo existen
archivadas desde la J28 (`capturas_mercado`), así que no hay forma de alargar hacia atrás esa serie.

**Sincronización.** La captura usada es la última anterior al corte (cierre de ventas o primer
partido, lo que llegue antes). En las cuatro jornadas es además **anterior a la predicción del
motor**: 9,1 minutos en la J28, 0,6 en la J29 y la J30, 23,4 en la J31. El motor no tenía menos
información que las cuotas con las que se compara. Queda guardado por jornada y una prueba avisa si
alguna captura pasa a ser posterior.

**J67 de la 25/26.** El 27/06/2026 (commit `bea4486b1d`) se anotaron a mano 3,86 € como
`confirmado_usuario`, pero sobre la fila del boleto **del motor** (11 aciertos,
`data/predicciones/jornada_67.json`). El boleto registrado como jugado (importado el 13/06/2026, sin
Elige 8) tiene 7 aciertos contra los signos oficiales. Desde el repositorio no se puede saber qué se
cobró: **pendiente de confirmar en las dos páginas**, sin sumar ni como cero ni como 3,86 €. La J66
(misma situación, 0,00 € anotado y 8 aciertos del boleto jugado, Elige 8 fallado) es cero seguro.
No se ha tocado `historial_premios.json` ni `quinielas_jugadas.json`: se resuelve cuando Marc declare
`premio_eur` en la jugada.

**Criterio único del historial clásico y del balance nuevo.** La clásica lee de `resumen_web.json`
los aciertos y el premio de cada jornada jugada: son los del boleto jugado. Su total baja de
519,68 € a 515,82 € (los 3,86 € pendientes) y las J66 y J67 enseñan 8 y 7 aciertos en vez de los 11
del boleto del motor.

**Balance.** El dinero confirmado (declarado por Marc, o cero seguro por aciertos) y el calculado
con la tabla oficial se enseñan por separado, con barra y sello por fila. Mientras haya dinero sin
verificar la cifra se llama **pérdida estimada** y va con «≈»; al lado, la cifra solo con lo
confirmado. Hoy, 26/27: 229,86 € confirmados y 187,84 € calculados sin confirmar (J5, J6, J12 y J14);
pérdida estimada 1.224,55 €, y 1.412,39 € si solo se cuenta lo confirmado.

No se toca el motor, las probabilidades, las reglas ni los boletos históricos. Batería: 1.899 OK,
6 omitidas.

### 2026-12-23 — Versión 1.0 cerrada y desarrollo congelado de la J32 a la J41

Decisión de Marc, tras la auditoría final de aceptación de Codex sobre el commit `2208dc29f4`
(según Codex: 1.920 pruebas pasadas, actualización automática y despliegue público verificados).

**Se da por cerrada la versión 1.0 de QuiniHub.**

**Congelado durante diez jornadas, de la J32 a la J41:** funcionalidades nuevas y algoritmos nuevos.
El motor y las reglas no se modifican en ese periodo salvo error crítico demostrado.

**Sigue en marcha:** las actualizaciones automáticas, el ojeo de cada jornada, el registro de
decisiones (observaciones, `registrar` antes del cierre, lecturas dejadas fuera), el aprendizaje
(marcadores y seguimiento prospectivo, que solo miden) y el mantenimiento correctivo imprescindible.

**Al terminar la J41** se evalúan los resultados con los criterios ya escritos antes de tener los
datos (los de los marcadores y del seguimiento prospectivo). No se escriben criterios nuevos a la
vista de los resultados.

Cómo se aplica: lo que surja en estas jornadas y parezca una regla, una señal o una mejora se anota
(cuaderno, observaciones, memoria) y se lleva a esa evaluación; no se implanta antes. Un arreglo solo
entra si es un fallo que impide actualizar, ojear, registrar o medir, o un error crítico demostrado.

### 2026-12-23 (17:00 UTC) — Sancionados de Primera y Segunda: por qué no se leían y qué queda marcado

Mantenimiento imprescindible autorizado por Marc dentro de la congelación de la versión 1.0
(«Comprueba que corresponden a la jornada vigente y que, si falla la fuente, se indique claramente
que los datos están desactualizados»). No toca el motor, las probabilidades ni las reglas.

**Diagnóstico (medido desde el servidor, no supuesto).** La lectura no se «paró» el 12/12: desde las
máquinas de GitHub no ha funcionado nunca. Los dos únicos «ok» (11/12 18:51 y 12/12 09:40 UTC) eran
lecturas hechas desde el PC y subidas a mano. Con el aviso nuevo, el servidor dice qué recibe:
`HTTP 502 Bad Gateway`, y el sondeo añadido muestra que la misma web responde 502 a nuestro cliente
identificado (`quiniela-ia-pipeline/1.0 (python-requests)`) en **todas** sus direcciones, incluido
`robots.txt`. Desde el PC el mismo cliente lee bien (primera, jornada 18: 9 equipos; segunda,
jornada 20: 9 equipos). El guion de lesionados sí lee esa web desde el servidor porque, desde julio,
se presenta como un navegador Chrome. Otras dos webs probadas con el cliente identificado
(jornadaperfecta y BeSoccer) lo rechazan con 403.

**Lo que NO se ha hecho.** No se ha cambiado la identificación del cliente ni se ha falseado un
navegador: es una regla de Marc y la decisión es suya. La lectura automática desde el servidor sigue
sin funcionar; lo que funciona es la lectura desde el PC (`python actualizar_fuente_sanciones_laliga.py`),
que el servidor conserva y marca.

**Lo que cambia.**
- `actualizar_fuente_sanciones_laliga.py` (v1.1): el aviso de un fallo dice el código HTTP y el
  tamaño de lo recibido; un reintento; un sondeo a `robots.txt` solo cuando falla. Cada división
  lleva `desactualizado`, `motivo_desactualizado`, `de_otra_jornada` y `jornada_que_toca`. Hay dos
  maneras de estar desactualizado: la fuente ha fallado en esta lectura (se dice de cuándo es la
  última lectura buena, sin umbral de horas) o lo guardado no es de la jornada de liga que toca ni de
  una que siga en juego. Un partido aplazado ya no mantiene «en juego» la jornada guardada para
  siempre (solo cuentan los partidos pendientes con fecha entre ayer y cinco días vista).
- `publicar_disponibilidad.py`: comprueba **partido a partido**, con el calendario de liga, que los
  sancionados guardados son de la jornada de liga de ese partido. Si son de otra jornada o no se puede
  comprobar, no se listan ni se cuentan en las bajas seguras (`sanciones: "desactualizado"`: es
  desconocido, no «sin sancionados»). Si son de la jornada correcta pero la fuente ya no responde, se
  publican con `sanciones: "sin_confirmar"` y el aviso. El bloque lista los partidos de cada caso.
- Portada y contexto: la línea de bajas de cada partido dice «sancionados sin dato: …» o «sancionados
  sin actualizar: …» con el motivo a la vista, y «qué falta por mirar» lo recoge.

**Comprobado con datos reales.** Las 222 casillas de liga de las fotos pre-cierre de la temporada
encuentran su jornada de liga en el calendario. Con los sancionados de hoy (jornadas 18 y 20) contra
la J31 ya jugada (jornadas 17 y 19), los 15 partidos quedan sin publicar, que es lo correcto.

**Dos hallazgos de paso, sin tocar:**
- `cronologia_jornadas.mismo_equipo` da por iguales «FC Barcelona» y «RCD Espanyol de Barcelona»
  (Valencia–Espanyol casaba con el Valencia–Barcelona de la jornada 4). El emparejamiento nuevo con el
  calendario va primero por nombre idéntico y no adivina si hay dos candidatos. No se ha revisado si
  esa holgura afecta a otros usos.
- En la J30 hubo dos partidos de Segunda aplazados (jornadas 4 y 9 de liga). Para un aplazado no se
  puede asegurar que la lista de la jornada en curso le corresponda: queda como dato desconocido.

Batería: 1.912 OK, 6 omitidas.

### 2026-12-23 (18:00 UTC) — Confusión de nombres en `mismo_equipo`: comprobado, sin asignación incorrecta vigente. Fin del mantenimiento

Encargo de Marc: comprobar únicamente si la confusión entre «FC Barcelona» y «RCD Espanyol de
Barcelona» afecta hoy a predicciones, clasificaciones, resultados, bajas o sanciones; corregir solo
si se reproduce una asignación incorrecta real; si no, pendiente hasta la J41. **Resultado: no se ha
reproducido ninguna asignación incorrecta vigente. No se ha cambiado código.**

**La holgura es más amplia que ese par.** `cronologia_jornadas.mismo_equipo` da por iguales, entre
los nombres reales de las jornadas 26/27: Barcelona y Espanyol de Barcelona; Real Sociedad y Real
Sociedad B; Celta y Celta Fortuna (en la fuente de lesionados); Deportivo (F) y Deportivo Alavés;
Aston Villa y Villarreal; Dundee y Dundee United (los dos están en la J32); y cada equipo femenino
con su masculino («(F)» se descarta al comparar).

**Comprobado con datos reales, uso por uso:**
- *Predicciones.* Los 14 partidos de la J32 llevan el mercado del partido de Losilla de su mismo
  número, y sus nombres son los mismos equipos; igual en las fotos pre-cierre J28–J31 frente a la
  captura archivada. El efecto revulsivo del motor compara por nombre idéntico, no con esta función.
- *Clasificaciones y fichas.* Dundee (9.º, 20 puntos) y Dundee United (5.º, 26) coinciden con la
  tabla de ESPN pedida hoy. Los 45 nombres con que han salido equipos de Primera y Segunda van cada
  uno a su fila (Barcelona, Espanyol, Real Sociedad y su filial, Celta y Celta Fortuna incluidos).
  La clasificación que usa el motor: ningún equipo recibe la fila de otro; femeninos y extranjeros,
  ninguna.
- *Resultados.* 212 partidos de liga de las jornadas, localizados por nombre idéntico en el
  calendario: ninguna diferencia atribuible a nombres (ver «hallazgos aparte»).
- *Bajas y sanciones.* Usan otro emparejador (el del motor). Los 42 equipos van cada uno a su clave;
  el Espanyol no recibe sancionados del Barcelona ni la Real Sociedad los de su filial; femeninos y
  británicos no casan con nadie.

**Riesgo latente, pendiente hasta la J41 (no vigente).** `contexto_partidos.entrenador_de` busca el
cambio de banquillo con esta función: habría atribuido al FC Barcelona el relevo del Espanyol del
27/10 (jornadas 18–24) y al Valencia femenino el del Valencia (jornadas 6–14). El módulo de contexto
existe desde el 22/12 y solo ha generado la J32, sin ningún banquillo señalado, así que no hay dato
publicado erróneo. Vigilar a mano en el ojeo si un club de estos pares cambia de entrenador.

**Hallazgos aparte, que NO vienen de la confusión de nombres (sin tocar):**
- *Pleno al 15 de la J8.* `jornada_8.json` guarda «1-0» para Atlético de Madrid–Real Madrid; el
  partido acabó 2-1 (ESPN, y nuestro propio calendario de liga). Se escribió por el número de
  casilla desde la página de resultados el 20/09 a las 17:39 UTC, no por nombres. El boleto jugado
  llevaba 2-2: no cambia aciertos ni premios. Pendiente de que Marc diga si se corrige.
- *Copa entre dos equipos de la misma división.* En la J30, Castellón–Albacete y Cádiz–Sporting
  eran de Copa (3-1 y 2-4 en la prórroga, según ESPN) y constan como «segunda_division». Los signos
  son correctos; la etiqueta de competición, no. Pendiente hasta la J41; en una jornada con Copa,
  mirar a mano qué partidos son de Copa.
- Tres casillas con resultado distinto al del partido que se jugó después: J7 Levante–Athletic
  (aplazado, documentado), J12 Rayo–Athletic (suspendido, documentado) y J1 Celta–Osasuna (0-0 el
  16/08; ESPN da el partido de liga el 27/08, 1-2; no se ha verificado cómo se resolvió la casilla).

Con esto se da por terminado el mantenimiento. Versión 1.0 congelada; siguiente, la J32.


## 2026-12-25 — Excepción de interfaz a la congelación: generador integrado en «Mi boleto»

**Qué autorizó Marc (25/12/2026).** Una excepción puntual a la congelación de la versión 1.0
(J32–J41), «exclusivamente para mejorar la interfaz, la accesibilidad de las funciones existentes y
la experiencia de usuario»: misma inteligencia predictiva, mejor interfaz. Terminada esta
intervención la congelación sigue hasta acabar la J41, y **no reinicia ni invalida el seguimiento
prospectivo de las jornadas J32 a J41**.

**Qué se ha tocado.** Solo `index.html` (la portada) y `tests/test_portada.py`. Nada de Python del
motor, ni reglas, ni datos, ni `clasica.html`.

**Qué hay nuevo en la portada.**
- Una banda «Genera tu quiniela» encima de las tres columnas, siempre a la vista: por presupuesto o
  por dobles y triples (con − y +), interruptor del Elige 8, máximo total, método, modalidad
  (Automática IA / Mixta / Manual), el resumen de lo que saldría y el botón verde «Generar quiniela».
- El resumen «Tu quiniela» de la columna izquierda, completo y al momento: total, Quiniela directa,
  Elige 8, columnas, fijos, dobles, triples, empates cubiertos, 14, 13 o más, máximo y disponible.
- Una etiqueta junto a «Mi quiniela» que dice de dónde sale el boleto de la pantalla.

**Por qué no cambia ninguna decisión predictiva.** El generador no calcula nada: elige entre boletos
que el pipeline YA publica.
- *Optimizador de cuotas*: la tabla `optimizador_boleto.meta_14.por_estructura` de la predicción
  (82 estructuras en la J32 y en la J31). Por presupuesto devuelve la primera de
  `estructurasQueCaben`, que es lo que ya hacía el menú «Generar»; por estructura, la fila con esos
  triples y dobles, que es lo que hace `boletoPor14` en la clásica.
- *Motor predictivo*: su único boleto publicado (`signo_final` de cada partido). No tiene otras
  estructuras; si se le pide otra, lo dice y no pone nada.
- Los métodos no se mezclan. Una estructura que no está en la tabla **no se sustituye por otra**.
- La modalidad mixta conserva los partidos marcados a mano y completa con el boleto generado, **sin
  recolocar** el resto (recolocar sería un algoritmo nuevo). Si la estructura que queda no es la
  pedida o pasa del presupuesto, se pregunta antes de cargarla.
- Elige 8: se usa el que ya tenía la portada (los ocho `en_elige8` que publica el motor). Apagado:
  ningún partido y ningún coste. Generar conserva el Elige 8 de la pantalla. La preferencia se
  recuerda en el navegador (`quinihub:generador`); una variante guardada se recupera con SU Elige 8.
- «Generar» no toca el Pleno al 15. Todo boleto entero sigue pasando por `cargarBoleto`, así que el
  máximo total no se supera sin consentimiento.

**Comprobado antes de subir (25/12, navegador local, mismas cuotas en las dos versiones).**
- Frente a la portada anterior, J32: 152 casos por presupuesto (19 presupuestos × Elige 8 apagado o
  encendido × máximo vacío/20/40/1) y las 82 estructuras: 0 diferencias en signos, columnas,
  costes, Elige 8, total, 14, 13 o más, avisos y fijos expuestos. J31 histórica: 126 casos y 82
  estructuras, 0 diferencias.
- Frente a `planAssignments()` de la clásica: las 82 estructuras de la J32 y las 82 de la J31 dan
  los mismos signos. El boleto del motor y su Elige 8, iguales en las tres.
- La tabla de precios de Marc (de 1 columna a 4D+3T, 432 columnas y 324 €): las 13 filas coinciden.
- Sin desplazamiento vertical ni horizontal, con los 14 partidos y el Pleno visibles, a 1920×1080,
  1536×864 y 1366×768.
- Batería completa: 1.916 pruebas, 0 fallos (6 omitidas: en este PC no hay Node; las cuentas en
  JavaScript de `tests/test_portada.py` se ejecutaron a mano en el navegador con el mismo guion y
  dan los valores esperados; en la integración continua corren con Node).

**Diferencias conocidas con la clásica (no son errores; no se han tocado).**
- Una sola columna: la portada la cuenta a 0,75 €; la clásica aplica un mínimo de 1,50 €.
- El Elige 8 de la clásica es su propio orden por probabilidad; el de la portada es el publicado por
  el motor. No se mezclan.
- El optimizador «a por 13 o más», las reducidas y las estructuras fuera de la tabla siguen solo en
  el generador clásico («Otras estructuras» → «Generador clásico, con todos sus controles»).

**Vuelta atrás.** Etiqueta `portada-antes-del-generador-2512` (commit `70b5166144`):
`git checkout portada-antes-del-generador-2512 -- index.html tests/test_portada.py`.

## 2026-12-28 — Arreglo imprescindible: Losilla dejó de incrustar los datos en su página

**Qué pasaba.** Captura de Marc (28/12, 17:54 canaria): la portada de la J33 con 0 % en todos los
signos, «14 aciertos 0,000 %» y «13 o más NaN %». Losilla ya publicaba los porcentajes de la J33.

**Causa (comprobada el 28/12 a las 18:00 UTC).** La página `/quiniela/boletos` sigue trayendo el
bloque `<script id="eduardo-losilla-state">`, pero vacío (`{}`), también en un navegador normal;
el navegador pide los datos a `api.eduardolosilla.es` (`datosGeneralesJornada`, `jornada`,
`probabilidades`). El lector solo miraba el bloque incrustado: desde el 27/12 por la tarde
`fuente_losilla.json` decía «Sin datos nuevos para probabilidades; se conserva el dato previo»
(seguía en la J32), no había captura de mercado de la J33 y la predicción salía con
`mercado_losilla` a cero.

**Qué se ha cambiado.** `actualizar_fuente_losilla.py`: si el bloque incrustado llega sin jornada,
`estado_de_la_pagina()` pide esas tres respuestas a la API y las devuelve con las mismas claves que
tenía el bloque (`estado_desde_api()`), una vez por ejecución. El resto del lector, el motor, las
reglas y la portada no se tocan. Lo leído así lleva `origen.lectura = "api"`. Si la API falla, todo
queda como antes. Mismas cabeceras de cliente que ya usaba este lector.

**Comprobado.** Con Losilla de verdad: jornada 33, 14 partidos con las cuatro tablas, pleno, horas
de los 15 partidos y cierre del sábado 2/01 a las 12:00 UTC. Pruebas: tres nuevas en
`tests/test_actualizar_fuente_losilla.py` (bloque vacío lee la API, con bloque no se llama, API
caída no rompe); 126 pruebas de los módulos de fuentes en verde y sin salir a la red.

**No tocado, anotado para la J41.** (1) Del 26/12 23:18 al 27/12 14:07 UTC el fallo fue otro:
`ValueError: could not convert string to float: '-'` (alguna tabla de Losilla traía guiones al
abrir la jornada y `_promediar` no los salta). (2) La portada, sin captura de cuotas, pinta 0 % y
NaN y deja generar un boleto sobre ceros en vez de decir «sin cuotas todavía».

## 2027-01-01 — EXCEPCIÓN FUNCIONAL A LA CONGELACIÓN: el «Motor predictivo» del generador, con las mismas opciones que el «Optimizador de cuotas»

**Quién lo autoriza y hasta dónde.** Marc, 1/01/2027, con texto de Codex: excepción a la congelación
J32-J41 «exclusivamente para resolver la personalización del generador». Siguen prohibidos: algoritmos
predictivos, probabilidades, aprendizaje, reglas del revisor, hipótesis, históricos, boletos
registrados, evaluación prospectiva y los criterios de empates y sorpresas del motor. Intervención
cerrada con esta entrada: no abre líneas nuevas. Vuelta atrás: etiqueta
`generador-antes-del-motor-a-medida-0101`.

**Qué pasaba.** En la portada, el método «Motor predictivo» solo podía cargar el boleto precalculado
del motor (en la J33, 2T+4D, 108 €). Con 48 € o con seis dobles no generaba nada, así que no se podía
comparar el motor con las cuotas a igualdad de recursos.

**Qué se ha hecho.**
- `motor_prediccion_quiniela.py`: `predecir()` publica además `boletos_motor_por_estructura`, el boleto
  del motor para cada número de triples (0-7) y dobles (0-10). Es el MISMO reparto que ya hacía
  `predecir(dobles=…, triples=…)`: triples por `prioridad_triple`, dobles por `prioridad_doble` entre
  el resto, doble con `doble_top` y `cobertura_de_autor`, fijo con `signo_base` o `x_de_autor`. Solo
  lee; no cambia probabilidades, prioridades ni el boleto original. La fila de la estructura que el
  motor ha jugado tiene que ser idéntica a su boleto; si no lo fuera, la tabla no se publica.
  Cada fila lleva `P14_motor`: el 14 según las probabilidades del propio motor.
- `index.html`: con esa tabla, el método motor admite presupuesto, dobles y triples, Elige 8, máximo
  total, automática, mixta y manual, igual que el optimizador. Por presupuesto elige, entre sus
  estructuras que caben, la de mayor `P14_motor`. La etiqueta dice procedencia, estructura y si es
  «a medida» u «original». Ventana nueva «Comparar métodos»: misma estructura y mismo coste para
  pantalla, optimizador, motor a medida y variantes guardadas, con signos, columnas y coste, empates
  cubiertos, fijos expuestos, 14 y 13 o más, todo con la misma captura de cuotas; el 14 según el
  propio motor va en una fila aparte y se dice que no es comparable con las de cuotas. Los contadores
  de dobles y triples ya no se apagan en «Por presupuesto» (pulsarlos pasa a «Por dobles y triples»).
  Si una estructura no existe, se dice y se ofrecen las que sí hay; nunca se sustituye el método.
  Ajuste de anchura para que la fila del generador no se corte a 1280 px.

**Por qué no se alimentó el optimizador con las probabilidades del motor.** Era la vía que se pedía
estudiar. Dejaría fuera decisiones propias del motor: sus prioridades de cobertura (índice de
sorpresa, motivación, calibración de cobertura), la cobertura de autor (doble forzado a la X) y la X
de autor en los fijos. Un boleto así sería «Optimización con probabilidades del motor», no el boleto
del motor. Como el motor ya sabía repartir cualquier estructura, se publica ese reparto y no hace
falta el procedimiento híbrido. No se ha implantado.

**Lo que NO cambia (comprobado).** Salida del motor en la J33 antes y después: idéntica salvo la clave
nueva y las marcas de tiempo. `generarDe` con el optimizador, portada anterior frente a la nueva, en
4.380 combinaciones (presupuestos de 0 a 240 €, 0-8 triples, 0-12 dobles, con y sin Elige 8, varios
máximos): 0 diferencias. Boleto original del motor: idéntico. Las predicciones anteriores al cambio
(J32 y previas) no traen tabla: la portada lo dice y solo ofrece el boleto original.

**Pruebas.** `tests/test_boletos_motor_por_estructura.py` (9) y pruebas nuevas en
`tests/test_portada.py`; batería completa en verde (1.934 pruebas; las de Node se ejecutan en CI, en
local se comprobó el mismo guion aislado en el navegador). En pantalla: 18, 27, 36, 48 y 54 €; 6D+0T,
3D+2T, 3D+1T, 2D+2T y 4D+2T; con y sin Elige 8; límites; mixta y manual; comparar, simular, deshacer
y restaurar; J32 y J33; 1280, 1366, 1536 y 1920 px de ancho.

**Lectura honesta para quien compare.** Con la misma estructura, el boleto del motor sale por debajo
del optimizador en la vara de cuotas por construcción (el optimizador maximiza justo esa vara). La
comparación que vale es la prospectiva: aciertos reales de cada método, jornada a jornada.
