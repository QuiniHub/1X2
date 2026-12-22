"""Quien falta en cada equipo antes del cierre: bloque "disponibilidad" de la prediccion.

Por que existe (Marc, 11/12/2026: "todo lo que ayude a predecir mas y mejor"). La
auditoria externa de mejora predictiva del 11/12/2026 probo 15 hipotesis y ninguna gano
a las cuotas; su unica propuesta fue ARCHIVAR, antes del cierre y con fuente y hora,
quien falta en cada equipo, para poder medir dentro de unas 20 jornadas si esas
novedades explican los errores de las cuotas. La foto pre-cierre guarda la prediccion
entera, asi que basta con publicar este bloque dentro de ella: se congela con la foto.

Que junta, por partido (1 a 14 y el pleno):
  - lesionados y dudas de LaLiga 1a/2a (los que ya trae el partido en la prediccion);
  - sancionados de LaLiga 1a/2a (actualizar_fuente_sanciones_laliga.py);
  - titulares de ultima hora (actualizar_ultima_hora.py; femenino incluido).
Para Liga F y Europa no hay fuente gratuita de bajas: se marca "sin_fuente", que
significa DESCONOCIDO, no "sin bajas".

SOLO ARCHIVA. No pesa en ninguna probabilidad ni mueve ningun signo.

PREGUNTA ESCRITA ANTES DE TENER DATOS (11/12/2026), para cuando haya 20 jornadas con
este bloque en la foto: en los partidos de 1a y 2a, el equipo favorito de las cuotas
con 3 o mas bajas seguras (lesionado + sancionado), ¿gana menos de lo que dicen las
cuotas? Se mide ganado frente a previsto (z de una cola). Con z <= -1,64 pasa a
candidata y se prueba si mover una cobertura por ese motivo sube el 14; con cualquier
otro resultado se cierra como ruido. Es UNA pregunta; lo que se mire ademas es
descripcion.
"""
import json
import sys
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent
PREDICCIONES_DIR = ROOT / "data" / "predicciones"
PREDICCION = PREDICCIONES_DIR / "ultima_prediccion.json"
MEMORIA = ROOT / "data" / "memoria_ia"
JORNADAS = ROOT / "data" / "jornadas"
CON_FUENTE_DE_BAJAS = ("primera_division", "segunda_division")
PREGUNTA = {
    "escrita_el": "2026-12-11",
    "pregunta": ("En 1a y 2a, el favorito de las cuotas con 3 o mas bajas seguras (lesionado + sancionado), "
                 "¿gana menos de lo que dicen las cuotas?"),
    "cuando": "con 20 jornadas que lleven este bloque en la foto pre-cierre",
    "decision": {"candidata": "z <= -1,64 (ganado frente a previsto, una cola)", "cerrar_como_ruido": "cualquier otro resultado"},
}


def cargar_json(ruta, defecto=None):
    try:
        return json.loads(Path(ruta).read_text(encoding="utf-8"))
    except Exception:
        return defecto


def guardar_json(ruta, datos):
    Path(ruta).write_text(json.dumps(datos, ensure_ascii=False, indent=2), encoding="utf-8")


def _buscar(equipos, nombre):
    """Lista del equipo en una fuente de futbolfantasy, con el emparejador del motor (el
    mismo que usa para las lesiones: no confunde Alaves con Deportivo ni casa los '(F)')."""
    if not equipos or not nombre:
        return []
    from motor_prediccion_quiniela import mejor_coincidencia_nombre
    mejor, _ = mejor_coincidencia_nombre(list(equipos.items()), nombre)
    return mejor or []


def _lesion(x):
    return {k: x.get(k) for k in ("jugador", "categoria", "lesion", "estado_texto", "probabilidad_disponibilidad")
            if x.get(k) not in (None, "")}


def ficha_equipo(nombre, competicion, lesiones, sanciones_equipos, en_fuente):
    """Las lesiones son del EQUIPO (valen juegue lo que juegue); las sanciones son de la
    LIGA: solo se anotan si el partido es de 1a o 2a. Un equipo que la fuente no lleva
    (Liga F, rivales europeos) queda 'sin_fuente'."""
    if not en_fuente:
        return {"equipo": nombre, "fuente_bajas": "sin_fuente"}
    filas = [_lesion(x) for x in lesiones or []]
    lesionados = [x for x in filas if x.get("categoria") == "lesionado"]
    dudas = [x for x in filas if x.get("categoria") == "duda"]
    ficha = {"equipo": nombre, "fuente_bajas": "futbolfantasy", "dudas_n": len(dudas), "lesionados": lesionados, "dudas": dudas}
    if competicion in CON_FUENTE_DE_BAJAS:
        ficha["sancionados"] = [{"jugador": s.get("jugador"), "motivo": s.get("motivo")} for s in _buscar(sanciones_equipos, nombre)]
        ficha["bajas_seguras"] = len(lesionados) + len(ficha["sancionados"])
    else:
        ficha["sanciones"] = "sin_fuente"       # partido que no es de liga: las sanciones de liga no aplican
        ficha["bajas_seguras"] = len(lesionados)
    return ficha


def competiciones_de(jornada, partidos):
    """{num: competicion} del fichero de la jornada, solo si es la MISMA jornada (los dos
    equipos de cada casilla coinciden): el fichero puede ser del mismo numero de otra temporada."""
    import cronologia_jornadas as cj
    salida = {}
    por_num = {p.get("num"): p for p in (jornada or {}).get("partidos") or []}
    if isinstance((jornada or {}).get("pleno15"), dict):
        por_num[15] = jornada["pleno15"]
    for p in partidos:
        j = por_num.get(p.get("num"))
        if j and cj.mismo_equipo(j.get("local"), p.get("local")) and cj.mismo_equipo(j.get("visitante"), p.get("visitante")):
            salida[p["num"]] = j.get("competicion_resuelta")
    return salida


def construir_bloque(prediccion, sanciones=None, ultima_hora=None, lesiones=None, jornada=None, ahora=None):
    ahora = ahora or datetime.now(timezone.utc)
    sanciones, ultima_hora, lesiones = sanciones or {}, ultima_hora or {}, lesiones or {}
    partidos = [p for p in prediccion.get("partidos") or [] if isinstance(p.get("num"), int) and 1 <= p["num"] <= 14]
    pleno = prediccion.get("pleno15") or prediccion.get("pleno_al_15")
    if isinstance(pleno, dict) and pleno.get("local"):
        partidos = partidos + [{**pleno, "num": 15}]
    comp = competiciones_de(jornada, partidos)
    titulares = ultima_hora.get("partidos") or {} if ultima_hora.get("jornada") == prediccion.get("jornada") else {}
    filas = {}
    for p in partidos:
        c = comp.get(p["num"])
        les_local = p.get("lesiones_laliga_local") if "lesiones_laliga_local" in p else _buscar(lesiones.get("equipos"), p.get("local"))
        les_visit = p.get("lesiones_laliga_visitante") if "lesiones_laliga_visitante" in p else _buscar(lesiones.get("equipos"), p.get("visitante"))
        # Equipo que la fuente lleva: esta en la lista de lesionados (trae a los 42 de 1a y 2a)
        # o en la de sancionados. Los '(F)' y los rivales europeos no casan con ninguno.
        def en_fuente(nombre, propias):
            return bool(propias) or bool(_buscar(lesiones.get("equipos"), nombre)) or bool(_buscar(sanciones.get("equipos"), nombre))
        filas[str(p["num"])] = {
            "local": ficha_equipo(p.get("local"), c, les_local, sanciones.get("equipos"), en_fuente(p.get("local"), les_local)),
            "visitante": ficha_equipo(p.get("visitante"), c, les_visit, sanciones.get("equipos"), en_fuente(p.get("visitante"), les_visit)),
            "competicion": c,
            "titulares": [{**{k: t.get(k) for k in ("titulo", "url", "fuente", "fecha", "equipos", "temas")},
                           **{k: t[k] for k in ("ambito", "otros") if k in t}}
                          for t in titulares.get(str(p["num"])) or []],
        }
    con_fuente = sum(1 for f in filas.values() if f["local"]["fuente_bajas"] != "sin_fuente" and f["visitante"]["fuente_bajas"] != "sin_fuente")
    return {
        "generado_en": ahora.replace(microsecond=0).isoformat(),
        "jornada": prediccion.get("jornada"),
        "nota": ("Quien falta en cada equipo y que se publico en las ultimas horas, guardado antes del cierre. "
                 "SOLO ARCHIVO: no pesa en ninguna probabilidad. 'sin_fuente' significa desconocido, no 'sin bajas'."),
        "fuentes": {
            "lesiones": {"fuente": lesiones.get("fuente"), "actualizado_en": lesiones.get("actualizado_en")},
            "sanciones": {"fuente": sanciones.get("fuente"), "actualizado_en": sanciones.get("actualizado_en"),
                          "jornada_liga": {d: v.get("jornada_liga") for d, v in (sanciones.get("divisiones") or {}).items()},
                          "estado": {d: v.get("estado") for d, v in (sanciones.get("divisiones") or {}).items()}},
            "titulares": {"generado_en": ultima_hora.get("generado_en"),
                          "canales_ok": sum(1 for c in ultima_hora.get("canales") or [] if c.get("estado") == "ok"),
                          "canales": len(ultima_hora.get("canales") or [])},
        },
        "partidos_con_fuente_de_bajas": con_fuente,  # los dos equipos
        "partidos_sin_fuente_de_bajas": len(filas) - con_fuente,
        "pregunta_prerregistrada": PREGUNTA,
        "partidos": filas,
    }


def main():
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    prediccion = cargar_json(PREDICCION, {})
    if not prediccion or not prediccion.get("partidos"):
        print("Sin ultima_prediccion.json; nada que publicar.")
        return
    if not prediccion.get("prediccion_disponible") or not prediccion.get("prediccion_permitida"):
        if prediccion.pop("disponibilidad", None) is not None:
            guardar_json(PREDICCION, prediccion)
        print("Prediccion bloqueada o no disponible; bloque disponibilidad retirado.")
        return
    numero = prediccion.get("jornada")
    bloque = construir_bloque(
        prediccion,
        sanciones=cargar_json(MEMORIA / "fuente_sanciones_laliga.json", {}),
        ultima_hora=cargar_json(MEMORIA / "ultima_hora.json", {}),
        lesiones=cargar_json(MEMORIA / "fuente_lesiones_laliga.json", {}),
        jornada=cargar_json(JORNADAS / f"jornada_{numero}.json", {}),
    )
    prediccion["disponibilidad"] = bloque
    guardar_json(PREDICCION, prediccion)
    espejo = PREDICCIONES_DIR / f"jornada_{numero}.json"
    if isinstance(numero, int) and espejo.exists():
        datos = cargar_json(espejo, {})
        if datos.get("jornada") == numero:
            datos["disponibilidad"] = bloque
            guardar_json(espejo, datos)
    bajas = sum(f[lado].get("bajas_seguras", 0) for f in bloque["partidos"].values() for lado in ("local", "visitante"))
    sanc = sum(len(f[lado].get("sancionados") or []) for f in bloque["partidos"].values() for lado in ("local", "visitante"))
    print(f"Disponibilidad J{numero}: {bloque['partidos_con_fuente_de_bajas']} partidos con fuente de bajas "
          f"({bajas} bajas seguras, {sanc} por sancion), {bloque['partidos_sin_fuente_de_bajas']} sin fuente; "
          f"{sum(len(f['titulares']) for f in bloque['partidos'].values())} titulares.")


if __name__ == "__main__":
    main()
