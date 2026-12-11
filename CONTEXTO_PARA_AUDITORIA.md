# Contexto para una auditoría externa

Escrito el 09/12/2026. Recoge lo que **no** se deduce leyendo el código: para qué
existe el proyecto, las reglas de quien decide el boleto, lo que ya se probó y se
descartó, y los límites que hemos medido. Quien audite debería leer esto antes de
proponer cambios, para no repetir lo ya hecho ni romper una decisión tomada a propósito.

Cada punto indica de dónde sale. Lo marcado **(sin respaldo)** es criterio de la casa,
no un resultado medido: es justo lo que más interesa que se cuestione.

## 1. Qué es y qué no es el proyecto

- Predice La Quiniela (14 partidos 1X2 + pleno al 15) y propone un boleto. El dinero
  lo juega siempre una persona; ningún código sella apuestas.
- **Objetivo acordado (28/11/2026), tres pilares:** (1) no regalar aciertos por errores
  tontos, (2) colocar bien dobles y triples, (3) estar preparados para el bote.
  No se promete adivinar la sorpresa concreta.
- **Listón de diseño: 13 o más aciertos.** Los premios de 10 y 11 pagan céntimos;
  la probabilidad de "entrar en premio" no se usa como argumento.
- Sin servicios de pago: todas las fuentes son gratuitas.
- Un solo boleto por jornada. No se juegan carteras de varios boletos.

## 2. Lo que la investigación propia ya estableció

Documentos completos en el repo: `INVESTIGACION_METODOS_MUNDIALES.md`,
`INVESTIGACION_SORPRESAS.md`, `reports/Algoritmos contra nuestros fallos 1X2.md`,
`reports/estudio_sobrerreaccion_rachas.json`, `reports/estudio_fijos_y_reducida.json`.

- Techo de acierto 1X2 publicado: 50-55 %. Las cuotas de cierre son el mejor
  predictor conocido; ningún rating puro las bate de forma sostenida.
- La sorpresa concreta no se predice. Tras una jornada loca no se toca nada
  (comprobado en casa: sin agrupación de sorpresas, permutación p=0,29).
- El único valor esperado positivo documentado en quinielas de reparto viene de los
  botes y de jugar signos que la masa desprecia.
- La masa de apostantes es peor predictor que las casas; entra como precio de un
  acierto, nunca como probabilidad.
- En Champions el empate sale mucho menos que en liga (12-17 % en fase liga).
- Detectar una mejora de 0,002 de RPS exige miles de partidos; una temporada solo
  detecta diferencias de 0,005 o más.

## 3. Lo ya probado y su veredicto

| Idea | Veredicto | Dónde |
|---|---|---|
| Dixon-Coles | Implantado; mejoró al motor antiguo. Frente a cuotas, sin demostrar | `backtest_dixon_coles.json`, DECISION_LOG 02/10 |
| Corrección de Shin | Implantada como utilidad. La bibliografía dice que recorta la X; en nuestras 2.525 cuotas no la recortó | DECISION_LOG 26/11 |
| Pi-ratings | Descartado (mejora por debajo del umbral fijado antes) | DECISION_LOG 03/10 |
| Prior europeo | Sin mejora frente a Losilla | DECISION_LOG |
| Mezcla Benter | NO_DESPLEGAR | `mezcla_benter.py` |
| Peso del mercado al 85 % | Implantado. Elegido en la misma muestra en que se midió | DECISION_LOG ~L1982 |
| Rachas y sobrerreacción | Familia prerregistrada de 7 contrastes con Holm (5 sobre cuotas, 2 sobre masa); ver el JSON para el detalle | `estudio_sobrerreaccion_rachas.py` |
| Racha en casa del favorito local | Asociación medida: 75,5 % real frente a 66,3 % de cuotas (216 partidos) | regla R04 |
| "El equipo necesitado reacciona" | Falso en 2.526 partidos: la mala racha predice peor rendimiento | `aprender_patrones_competitivos.py` |
| Fatiga, viajes, congestión | Descartado por bibliografía | informe de fallos |
| Bono por hora del partido en el motor | Probado y rechazado | DECISION_LOG |
| Sorpresa Nombrada, Radar, ranker de favoritos, Tercero de Valor, Columna Valiente | En sombra: se miden, no cambian boletos | `data/memoria_ia/marcador_*.json` |
| EV del premio (estilo peña Q84) | Implantado como lectura; no pasó su prueba de sanidad | DECISION_LOG 13/10 |
| Elige 8 | Solo calculadora; la recomendación no se despliega | `elige8_ev.py` |
| Reducida 238 col frente a directa 216 col | Un solo par medido: más 10-12, igual 13, menos 14 | `estudio_fijos_y_reducida.py` |

## 4. Las reglas de quien decide el boleto

Están aplicadas en `data/memoria_ia/reglas_boleto.json` + `revisar_boleto.py`.
Aquí va el porqué, que el fichero no cuenta.

- **"Se anota y no se aplica" (27/11).** Una lección que solo es texto no obliga.
  Regla nueva = entrada en el fichero de reglas con su comprobación en código.
- **Lo que se nombra con señal, se cubre (25/11).** Si antes del cierre se nombra una
  sorpresa y no cabe por dinero, se dice al sellar. Queda prohibido explicar un fallo
  a posteriori con "ningún dato lo daba".
- **La sorpresa se nombra en la franja del 20-30 %**, no en la de postal al 8 %.
- **Las corazonadas de quien decide cuentan como evidencia** y no se rebaten con un
  porcentaje **(sin respaldo estadístico; es una decisión de método)**.
- **Fútbol primero.** La lectura se cuenta en fútbol; los porcentajes son cuaderno interno.
- **Racha en casa del local y fuera del visitante.** La primera añade sobre las cuotas;
  la segunda no (R04 y R05).
- **Sábado (R06, R11, R12).** En 15 boletos de la 26/27, los fijos de Primera fallaron
  más el sábado (12/39) que el domingo (4/38). Muestra pequeña y varios cortes mirados:
  es señal, no ley.
- **Fallar pronto un fijo baja el techo de toda la jornada.** Es aritmética, pero su
  uso para mover cobertura no está medido **(sin respaldo)**.
- **Protocolo de bote.** Base semanal 27-40 €; con bote de 2 M o 4 M se cita una
  referencia de 108 € o 180 €. El dinero extra compra señales, no favoritos. Es
  referencia para decidir, no regla automática.
- **Reducidas.** Losilla las hace a medida al 13; no limitarse a las seis oficiales.

## 5. Errores propios ya reconocidos

- Usar un dato de memoria sin comprobarlo. En la J27 se dio por de Segunda un partido
  que era de Primera, se movió un triple y eso costó un acierto. Desde el 28/11 ningún
  hecho de un equipo se usa sin mirarlo en el repo o buscarlo en el momento.
- Ordenar jornadas por número. La numeración se reinicia cada temporada y
  `data/jornadas/` mezcla la 26/27 (1-28) con la 25/26 (29-76). Siempre por fecha
  (`cronologia_jornadas.py`).
- Mezclar la Liga F en estudios por día u hora: se juega a ciegas y distorsiona.
- Presentar como "mercado" lo que no son cuotas puras: `mercado_losilla` es la media
  de cuatro columnas de Losilla (técnicos, quinielista, LAE y real). Los porcentajes
  `porc1/X/2` de `historico_quinielas_lae.json` tampoco son la masa de apostantes.

## 6. Hallazgos de la auditoría del 09/12/2026 y su estado

- Confirmados con datos: el motor da a la X un 29,5 % de media y sale el 21,7 %;
  cuando da 55-65 % al favorito, este gana cerca del 79 % (67 partidos, casi todos de
  versiones anteriores al peso del 85 %); J26 sin foto pre-cierre; la J17 de Copa
  etiquetada como liga extranjera.
- Arreglado: coste real del Elige 8 en el revisor, apuestas negativas, y el texto de
  R13 y R14 (exageraban).
- Hecho después (09/12): capturas fechadas y sin mezclar de cuotas, masa LAE y
  quinielista (`capturas_mercado.py`); R09 corregida (empates esperados que quedan
  fuera del boleto).
- Recalibración (`estudio_recalibracion.py`, walk-forward, solo jornadas cerradas de
  la 26/27: 252 partidos fuera de muestra): NO_DESPLEGAR. El consenso de Losilla sin
  tocar (log-loss 0,9380) queda por delante de la probabilidad publicada (0,9516) y de
  las tres recalibraciones. La primera ejecución incluía por error la J76 de la 25/26 y
  cinco partidos de la J28 abierta; corregido, mismo veredicto. Desde el peso del 85 %
  la media de X publicada coincide con la del consenso, pero son solo dos jornadas
  cerradas (J25 y J27): no demuestra que esté calibrada.
- **Hallazgo del 09/12: las fotos pre-cierre de J9, J15 y J21 llevan el mercado de la
  jornada ANTERIOR** (se tomaron cuando Losilla aún no había cambiado de jornada y se
  cruzó por número de casilla; coinciden al 0,0 con la jornada previa). Contaminaban
  todo estudio hecho con fotos, incluidos los de las dos revisiones externas. Sin ellas
  (322 partidos): consenso Losilla 58,4 % de acierto frente a 56,8 % del motor; fuera de
  muestra (210 partidos) log-loss 0,8662 frente a 0,9177, y el consenso con exponente
  mejora a la probabilidad publicada con IC95 que no cruza cero. Ninguna recalibración
  mejora al consenso: sigue NO_DESPLEGAR. Desde la J25 el cruce comprueba equipo.
- Revisor: `prob_13_o_mas` y `cambio_mismo_precio()` (opción `--cubrir 7:X`) dicen qué
  signo sale y cómo cambia el 13 o más al cubrir una sorpresa sin gastar más.
- Segunda revisión externa (09/12, sobre f4ec62e), confirmada y corregida: las capturas
  se registran antes de fusionar con el ciclo anterior (podían fechar datos viejos como
  nuevos); `ternas_al_corte()` por fuente; ternas validadas; R09 no estima sin datos.
- De esa revisión, SIN reproducir aquí: su prueba de intercambios a 24 columnas
  (R11 −1 en 14 cambios, R09 −3 en 23, R06 −1 en 8, R12 −1 en 9) y las 24 columnas
  sueltas frente al boleto producto (P(13+) 2,86 % → 3,26 %, 257 frente a 253 aciertos,
  mismas dos jornadas de 13+).
- Verificado: el backtest de `modelo_metricas_1x2.py` entrena con partidos de la propia
  jornada (631 de 968), pero rehecho sin fuga da lo mismo (1,0676 frente a 1,0692) y
  nadie lee ese informe. El cruce por casilla no comprueba equipos: 6 casillas de 532
  eran marcadores de posición ("Ganador Octavos..."), ninguna un equipo distinto.
  El 0,85 frente a mercado solo es indistinguible (diferencia fuera de muestra −0,0004).
- Sin hacer: etiqueta de competición (Copa y Europa salen como `liga_extranjera`). No
  hay en el repo una fuente que diga la competición de cada casilla; la etiqueta solo
  alimenta una variable de un modelo que pesa como mucho un 3,6 % de la probabilidad.

## 7. Lo que más interesa que se cuestione

1. ¿Alguna regla del apartado 4 hace perder aciertos frente a repartir la cobertura
   solo con cuotas, a igual presupuesto?
2. ¿Las capas del motor posteriores a la mezcla con el mercado (calibración heredada,
   ajuste por posición, revulsivo, lesiones, motivación) suman o restan?
3. ¿Qué mediciones de este documento se apoyan en muestras demasiado pequeñas o en
   cortes elegidos después de mirar los datos?
4. ¿Hay alguna forma de comprar cobertura (columnas concretas, signos poco jugados)
   que mejore el 13 o más a igual precio?

## 8. Cambios del 10/12/2026 y la auditoría que se pide ahora

Añadido el 10/12/2026, todo informativo (no toca ninguna probabilidad):

- `actualizar_europa.py` → `data/memoria_ia/europa/<temporada>.json`: resultados completos de la fase liga de Champions, Europa League y Conference (marcador público de ESPN, un día por consulta) y clasificación.
- `ficha_europea.py`: puesto, puntos y balance casa/fuera de cada equipo antes del primer partido de la jornada. Regla `R15_fijo_europeo` del revisor (aviso medio; umbrales puestos a mano, sin medir, y diseñados mirando la J28).
- `actualizar_ultima_hora.py` → `data/memoria_ia/ultima_hora.json`: titulares de 72 horas de los RSS de AS y Mundo Deportivo emparejados por nombre de equipo.
- `publicar_optimizador_boleto.py`: bloque `meta_14` (boleto directo de 24 columnas que maximiza P(14)) con `fijos` (señales y cambio al mismo precio) y `fichas` (Europa y última hora por partido).
- `marcador_meta_14.py`: compara la referencia con el boleto sellado y, desde hoy, cuenta qué pasó con los fijos avisados (`resumen.fijos_avisados`). Solo cuentan las jornadas "prospectivas": las que tienen `meta_14` congelado en `data/backtesting/pre_cierre/jornada_N.json`. Hoy hay cero; la primera será la J29.

**Lo que se pide auditar (no se piden funciones nuevas):**

1. **La vara de medir, antes de que empiece a contar.** ¿Puede algún dato posterior al cierre colarse en lo que el marcador llama "prospectivo"? Revisar `congelar_bloques_sombra.py` (cuándo se congela `optimizador_boleto` y si puede reescribirse), la fecha de corte de `ficha_europea.py` y de `probabilidades_de_referencia`, y si `ultima_hora.json` o el fichero de Europa pueden modificar la foto ya congelada.
2. **Reproducción independiente de tres cifras, desde los datos crudos y sin reutilizar nuestras funciones:** consenso Losilla 188 aciertos frente a motor 183 en 322 partidos; P(14) media del 0,37 % con el mejor boleto de 24 columnas en 23 jornadas; cambios del sellado frente a la referencia, 29 ganaron acierto y 22 lo perdieron. Jornadas válidas: cerradas, con primer partido desde el 10/08/2026, sin las fotos J9, J15 y J21.
3. **Un criterio escrito ahora para decidir más adelante.** Cuántas jornadas prospectivas hacen falta y qué resultado de `fijos_avisados` justificaría subir R15, dejarla como está o retirarla. Con su cálculo de tamaño de muestra.
4. **Falsos positivos del emparejado por nombre** en `ficha_europea.py` (quiniela → fuente europea) y en `actualizar_ultima_hora.py` (titular → equipo), con ejemplos reales del repo.

Cada hallazgo, con fichero y línea, la cifra reproducida y cómo se obtuvo. Si algo no se ha podido comprobar, que lo diga.

## 9. Resultado de la auditoría del apartado 8 (10/12/2026) y su estado

Hallazgos contrastados uno a uno en el código antes de tocar nada. Todos los que siguen se reprodujeron.

| Hallazgo | Estado |
|---|---|
| El marcador llamaba «prospectiva» a cualquier foto con `meta_14` de 14 signos | Corregido: además exige que la foto se rehiciera antes del primer partido (el más temprano entre el que guardó la foto y el del calendario actual) y que no se haya rehecho a mano tras congelarse. Cada fila guarda los minutos de margen |
| Una foto ya inmutable se reescribía si el calendario movía el primer partido | Corregido en `guardar_snapshot_prediccion.py`: una foto inmutable no se reabre sola |
| `sobrescribir=True` reemplaza la foto | Sin llamadas en el repo (solo a mano). Ahora deja la marca `sobrescrito_tras_congelar` y el marcador no la cuenta |
| Las cuotas de referencia se cortaban a la hora de ejecución | Corregido: el corte es el mínimo entre la hora de ejecución y el primer partido |
| Bastaba con que coincidiera uno de los dos equipos por casilla | Corregido a medias, a propósito: un equipo como mínimo en cada casilla y los dos en 10 de 14. Exigir los dos en todas tiraba cuotas buenas por nombres escritos distinto (probado en la J28) |
| Titular con fecha futura aceptado | Corregido |
| 11 identidades europeas falsas (Espanyol → Barcelona, Sporting → Sporting CP, Real Sociedad B → Real Sociedad, ocho femeninos «W») y dos R15 falsos en la J22 | Corregido: clave igual o alias, nunca palabras contenidas; femeninos y filiales no se buscan; solo hay ficha si los dos equipos están en la misma competición. En la J22 ya no sale ninguna R15 |
| «Real Madrid Televisión» asociado al Real Madrid; femeninos «W» en los titulares | Corregido |
| El recuento de fijos avisados cuenta cada aviso por separado | Se mantiene como dato, pero la vara de medir es un solo cambio por jornada (`un_cambio_por_jornada` y `un_cambio_por_jornada_r15`) |
| Criterio previo para R15 | Adoptado y escrito en `reglas_boleto.json` y en el marcador: con 100 jornadas que ganen o pierdan, 61 o más la suben, 40 a 60 la dejan, 39 o menos la retiran. Binomial recalculada: p = 0,035 y 0,057; potencia 83 % |

Reproducción independiente de las tres cifras: coinciden (188 frente a 183 de 322; 0,37 %; 29 frente a 22). Matices que quedan anotados: en la J18 P14 el motor empata dos signos al 34,6 % y según el desempate son 183 o 182; el +7 del sellado no es a igual presupuesto (ningún sellado era un directo de 24 columnas).

**Sin resolver:**

- ~~La hora oficial de cierre de ventas no está en el repo.~~ Resuelto el 10/12/2026: `cierre_ventas.py` la lee del estado embebido de la página de boletos de Losilla (`cierreParticulares`, `cierreDnp`) y la guarda por jornada en `data/memoria_ia/cierres_ventas.json`. J29: particulares 12/12 a las 12:00 UTC (13:00 peninsular), una hora antes del primer partido. La foto pre-cierre se congela a esa hora, las cuotas de referencia se cortan ahí y el marcador mide el margen contra ese corte. Para jornadas anteriores a la J29 no hay dato: el corte sigue siendo el primer partido.
- El fichero europeo guarda la fecha del partido, no cuándo estuvo disponible el resultado. El corte por día es conservador (no cuenta lo jugado el mismo día).
- Con unas pocas jornadas europeas por temporada, las 100 del criterio de R15 tardarán años. En la práctica R15 se queda como aviso medio.

## 10. Segunda revisión de Codex (10/12/2026, sobre el commit 27c8a38) y su estado

Cada hallazgo se reprodujo antes de tocar nada. Lo que cambió:

| Hallazgo | Estado |
|---|---|
| La regla «los dos equipos en 10 de 14» dejaba pasar hasta cuatro rivales distintos, y una lectura parcial posterior con otro rival pisaba la terna buena (P(14) inflada de 0,39 % a 0,63 % en su prueba) | Corregido. Las cuotas de referencia exigen los DOS equipos en las 14 casillas. `capturas_mercado.ternas_al_corte` recibe un validador y, por casilla, se queda con la última terna que sea de ese partido: una lectura con otro rival ya no cuenta. Para no perder cuotas buenas por el nombre se prueba también el nombre del calendario (J28 P12: «Olympique» en la predicción, «Marseille» en el calendario, «OL. MARSELLA» en Losilla). Comprobado con datos reales: J28 y J29 dan 14 de 14. Si falta alguna casilla se cae al consenso y la fuente dice cuáles (`Sin cuotas validas en P…`) |
| Una captura fechada en el instante exacto del cierre se aceptaba | Corregido: el corte es un segundo antes del cierre |
| La foto se congelaba al cierre de ventas y lo publicado en la web al primer partido: durante esa hora la tarjeta podía enseñar un boleto rehecho | Corregido: `congelar_bloques_sombra.jornada_empezada` usa lo más temprano entre `cierre_ventas_utc` y `primer_partido_utc` de la foto |
| Una foto válida pero aún sin marcar se podía rehacer si el primer partido se aplazaba (o Losilla cambiaba el cierre) después de su corte | Corregido: la foto recuerda su propio corte (`corte_guardado_vencido`); pasado ese momento la llamada normal no la sustituye y la marca inmutable |
| Una foto rehecha a mano (`sobrescrito_tras_congelar`) se excluía como prospectiva pero seguía entrando en el histórico retroactivo | Corregido: `referencia_de_foto` la descarta del todo |
| P12 de la J28 se quedaba sin ficha europea por el nombre «Olympique» | Corregido: `ficha_con_alternativa` prueba el nombre del calendario. La J28 vuelve a 14 fichas de 14 |
| El veto de «Real Madrid Televisión» ocultaba un titular cuyo sujeto sí era el Real Madrid | Corregido: solo se tacha la expresión que choca y se mira si el equipo sigue nombrado en el resto del titular |

**Sigue sin resolver (y por qué):**

- El fichero europeo no guarda la hora en que cada resultado estuvo disponible; el corte por día sigue siendo la protección.
- La ejecución real del cierre de la J29 (sábado 12/12, 12:00 UTC) aún no ha ocurrido: todo lo anterior está probado con reloj simulado.
- Marcador real: 0 jornadas prospectivas y 0 cambios R15. La J29 será la primera.

## 11. Auditoría de Codex previa al cierre de la J29 (11/12/2026, sobre f6e9bcb) y su estado

Cada hallazgo se contrastó antes de tocar nada (ESPN, estado embebido de Losilla, web del club, Mundo Deportivo).

| Hallazgo | Estado |
|---|---|
| Mallorca–Burgos (P10) a las 16:30 en `jornada_29.json`; se juega a las 18:30 | Corregido. `horarios_losilla.py` guarda las horas del estado embebido de Losilla (`data/memoria_ia/horarios_losilla.json`) y corrige el fichero de la jornada en cada ciclo, también después de que Losilla pase a la jornada siguiente. Solo toca una casilla si coinciden los dos equipos. En producción desde el ciclo de las 10:11 UTC |
| Si fallan las dos pasadas del congelador entre el cierre de ventas y el primer partido, el validador dejaba publicar una predicción distinta de la foto | Corregido: `validar_publicacion_autonoma.estado_congelacion` usa el mismo corte que la foto y el congelador (lo más temprano entre `cierre_ventas_utc` y `primer_partido_utc`) |
| Los diez fijos de la J29 salían con `forma: null` | Error introducido el 10/12 al reutilizar la variable `calendario`. Corregido y con prueba. Publicado: 7 de 10 con racha (los 3 de Liga F no tienen calendario) |
| Salida de Funes del Málaga sin registrar | Añadida a `ceses_actuales.json` (web oficial del club: interino Francis Bravo). El motor ya activa el ajuste en P3 |
| El marcador seguía contando un sellado editado después del corte | Cada fila prospectiva lleva `sellado_antes_del_corte` (según `validado_en`, la hora del resguardo) y el resumen cuenta aparte los cambios de las que lo acreditan |
| Tocar el histórico de mercado hacía desaparecer la fila prospectiva | Una referencia prospectiva hecha con cuotas fechadas ya no pasa por el filtro de foto contaminada, que compara un mercado que esa referencia no usa |

**Sin resolver (y por qué):**

- 42 fechas del calendario de Liga difieren un día de la real: los partidos llevan la fecha de referencia de su jornada. No cambia el orden de los últimos cinco de casa o fuera; sí puede errar en un día los días de descanso.
- Bajas: Gerenabarrena (Athletic, sancionado; Mundo Deportivo 09/12) no está en las listas de lesiones, que no recogen sanciones recientes. Las de Liga F están vacías. Las del Mallorca son las del miércoles (partido aplazado de la jornada 13). Son límites de la fuente; se cubren a mano en el ojeo.
- La referencia cambia con cada captura de cuotas (0,38 % a las 07:11 UTC, 0,33 % a las 07:50, 0,39 % a las 10:11) y con empate entre dos repartos el triple salta de casilla. La que cuenta es la de la foto congelada al cierre.
- `latido.yml`: verificadas las vueltas del 11/12; no se ha observado todavía un rearme por el cron de respaldo.

