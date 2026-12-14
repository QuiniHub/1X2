# Estudio de la prórroga en Copa del Rey (14/12/2026)

Material de trabajo de la sesión del 14/12/2026. NO es código del pipeline ni tiene pruebas.

- `copa_espn_2023_2027.json`: 418 partidos de Copa del Rey (2023/24 a 2026/27) bajados del marcador público de ESPN,
  día a día. Cada fila: temporada, fecha, local, visitante, goles local, goles visitante, estado
  (`STATUS_FULL_TIME`, `STATUS_FINAL_AET` = decidido en la prórroga, `STATUS_FINAL_PEN` = penaltis), ronda.
- `j30_calculo_sesion.py`: corrige las cuotas a 90 minutos de Losilla (X × 0,39 en Copa, el resto repartido entre 1 y 2)
  y calcula el 14 de un boleto directo. Lleva rutas fijas al PC de Marc; hay que adaptarlas.
- `reducida_super13_calculo_sesion.py`: estima una reducida al 13 de 5 triples (27 columnas) con un código de
  recubrimiento genérico, porque no conocemos las columnas exactas de Losilla.

Resultado y decisión: `DECISION_LOG.md`, entrada del 2026-12-14.
