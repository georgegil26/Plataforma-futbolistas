"""Construye el contexto del diagnóstico y propone objetivos y plan de 8 semanas por reglas."""
from datetime import timedelta

from .reglas import edad

FASES = {
    1: ("Adaptación y técnica", 2), 2: ("Adaptación · control S2", 3), 3: ("Desarrollo", 3),
    4: ("Desarrollo · control S4", 4), 5: ("Intensificación", 4), 6: ("Intensificación · control S6", 4),
    7: ("Transferencia al juego", 3), 8: ("Descarga y evaluación final", 2),
}
VELOCIDAD = {"ACELERACION", "VEL_MAX", "REACCION", "POTENCIA", "POTENCIA_H", "AGILIDAD", "RES_ANAEROBICA"}


def contexto_diagnostico(db, diagnostico_id, organizacion_id):
    d = db.execute("SELECT * FROM diagnostico WHERE id = %s", (diagnostico_id,)).fetchone()
    j = db.execute("SELECT * FROM jugador WHERE id = %s", (d["jugador_id"],)).fetchone()
    ev = db.execute("SELECT * FROM evaluacion WHERE id = %s", (d["evaluacion_id"],)).fetchone()
    resultados = db.execute(
        """SELECT r.id, r.valor, r.unidad, r.aciertos, r.intentos, r.nivel, r.tipo_dato, p.codigo, p.nombre,
                  p.mayor_es_mejor, c.codigo AS capacidad, et.valor AS error_tipico
           FROM resultado r JOIN prueba p ON p.id = r.prueba_id JOIN capacidad c ON c.id = p.capacidad_id
           LEFT JOIN error_tipico et ON et.prueba_id = p.id AND et.organizacion_id = %s
           WHERE r.evaluacion_id = %s ORDER BY p.orden""", (organizacion_id, ev["id"])).fetchall()
    items = db.execute(
        """SELECT di.*, c.codigo AS capacidad, c.nombre, c.area FROM diagnostico_item di
           JOIN capacidad c ON c.id = di.capacidad_id WHERE di.diagnostico_id = %s
           ORDER BY di.prioridad NULLS LAST, c.id""", (diagnostico_id,)).fetchall()
    e = edad(j["fecha_nacimiento"], ev["fecha"])
    ejercicios = db.execute(
        """SELECT e.id, e.nombre, e.descripcion, e.edad_minima, e.dificultad,
                  array(SELECT c.codigo FROM capacidad c WHERE c.id = ANY(e.capacidad_ids)) AS capacidades
           FROM ejercicio e WHERE (e.organizacion_id IS NULL OR e.organizacion_id = %s)
             AND (e.edad_minima IS NULL OR e.edad_minima <= %s) ORDER BY e.nombre""",
        (organizacion_id, e)).fetchall()
    return {"diagnostico": d, "jugador": j, "evaluacion": ev, "edad": e, "resultados": resultados,
            "items": items, "ejercicios": ejercicios}


def categoria_efectiva(item):
    if item["decision_entrenador"] == "rechazado":
        return None
    return item["categoria_entrenador"] or item["categoria"]


def objetivo_por_reglas(r):
    """Valor objetivo prudente a partir del resultado inicial. Devuelve (valor, justificación) o None."""
    if r["valor"] is None:
        return None
    v = float(r["valor"])
    if r["tipo_dato"] == "observacion":
        if v >= 4:
            return None
        return v + 1, "Subir un nivel de la rúbrica en 8 semanas."
    if r["tipo_dato"] == "conteo" and r["aciertos"] is not None and r["intentos"]:
        objetivo = min(r["aciertos"] + 2, r["intentos"])
        if objetivo == r["aciertos"]:
            return None
        return round(100 * objetivo / r["intentos"], 1), (
            f"Pasar de {r['aciertos']}/{r['intentos']} a {objetivo}/{r['intentos']} aciertos "
            "(2 más: el mínimo para considerar la mejora clara).")
    signo = 1 if r["mayor_es_mejor"] else -1
    if r["error_tipico"] is not None:
        delta = 2 * float(r["error_tipico"])
        txt = f"Mejorar el doble del error típico ({float(r['error_tipico']):g} {r['unidad']})."
    else:
        delta = 0.03 * abs(v)
        txt = "Mejorar un 3 % (provisional: falta el error típico de la prueba para fijar un umbral real)."
    return round(v + signo * delta, 3), txt


def propuesta_por_reglas(ctx, sesiones_semana=None):
    j, items, resultados = ctx["jugador"], ctx["items"], ctx["resultados"]
    sesiones_semana = sesiones_semana or j["sesiones_semana"] or 3
    sesiones_semana = max(1, min(int(sesiones_semana), 6))
    foco = [i for i in items if categoria_efectiva(i) in ("mejora", "limitante")]
    foco.sort(key=lambda i: (i["prioridad"] is None, i["prioridad"] or 0))
    if not foco:
        foco = [i for i in items if categoria_efectiva(i) == "potencial"]
    foco = foco[:3]
    caps_foco = [i["capacidad"] for i in foco]

    objetivos = []
    for cap in caps_foco:
        for r in resultados:
            if r["capacidad"] == cap:
                o = objetivo_por_reglas(r)
                if o:
                    objetivos.append({"prueba": r["codigo"], "valor_objetivo": o[0], "justificacion": o[1]})

    ej = ctx["ejercicios"]
    calentamiento = next((e for e in ej if e["nombre"].startswith("Calentamiento")), None)
    calma = next((e for e in ej if e["nombre"].startswith("Vuelta a la calma")), None)
    por_cap = {c: [e for e in ej if c in e["capacidades"] and e not in (calentamiento, calma)] for c in caps_foco}
    complementarios = [e for e in ej if set(e["capacidades"]) & {"FUERZA", "MOVILIDAD", "APRENDIZAJE"}
                       and e not in (calentamiento, calma)]

    semanas = []
    contador = 0
    for n in range(1, 9):
        enfoque, series = FASES[n]
        sesiones = []
        for s in range(1, sesiones_semana + 1):
            ejercicios = []
            if calentamiento:
                ejercicios.append(dict(ejercicio_id=str(calentamiento["id"]), bloque="calentamiento",
                                       series=1, repeticiones=1, duracion_min=15, recuperacion_s=0,
                                       indicador="Completo / incompleto"))
            for k in range(2):
                if not caps_foco:
                    break
                cap = caps_foco[(contador + k) % len(caps_foco)]
                opciones = por_cap.get(cap) or []
                if not opciones:
                    continue
                e = opciones[(contador // len(caps_foco) + k) % len(opciones)]
                rapida = cap in VELOCIDAD
                ejercicios.append(dict(ejercicio_id=str(e["id"]), bloque="principal", series=series,
                                       repeticiones=4 if rapida else 8, duracion_min=None,
                                       recuperacion_s=120 if rapida else 60,
                                       indicador=f"Calidad de ejecución · foco {cap}"))
            if complementarios:
                e = complementarios[contador % len(complementarios)]
                ejercicios.append(dict(ejercicio_id=str(e["id"]), bloque="complementario", series=2,
                                       repeticiones=8, duracion_min=None, recuperacion_s=60,
                                       indicador="Completo / incompleto"))
            if calma:
                ejercicios.append(dict(ejercicio_id=str(calma["id"]), bloque="vuelta_calma", series=1,
                                       repeticiones=1, duracion_min=5, recuperacion_s=0, indicador=None))
            contador += 1
            sesiones.append(dict(nombre=f"S{n}·{s} {enfoque.split(' ·')[0]}",
                                 objetivo="Trabajo de: " + ", ".join(i["nombre"] for i in foco) if foco else
                                 "Mantenimiento general", duracion_min=75, ejercicios=ejercicios))
        semanas.append(dict(numero=n, enfoque=enfoque, sesiones=sesiones))

    nombres = ", ".join(i["nombre"].lower() for i in foco) or "mantenimiento general"
    return {
        "generado_por": "reglas",
        "objetivos": objetivos,
        "plan": {"nombre": f"Plan 8 semanas · {j['nombre']}",
                 "objetivo_general": f"Mejorar {nombres} con controles en S2, S4, S6 y evaluación final en S8.",
                 "sesiones_semana": sesiones_semana, "semanas": semanas},
    }


def fechas_sesiones(fecha_inicio, numero_semana, n_sesion, sesiones_semana):
    """Reparte las sesiones en la semana (lunes de inicio)."""
    paso = max(1, 7 // sesiones_semana)
    return fecha_inicio + timedelta(days=7 * (numero_semana - 1) + paso * (n_sesion - 1))
