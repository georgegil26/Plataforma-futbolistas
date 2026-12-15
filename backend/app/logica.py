"""Reglas de cálculo: agregación de intentos, consolidación y comparación.

Todo lo que aquí se calcula sale de datos registrados; nada se estima ni se rellena.
"""
from statistics import mean, median

NIVELES = {1: "Inicial", 2: "En desarrollo", 3: "Competente", 4: "Avanzado"}
MIN_SITUACIONES = 8          # para mostrar % en observación táctica
MIN_SESIONES_RUBRICA = 3     # sesiones observadas recomendadas para un nivel
DIF_CONTEO_CLARA = 2         # aciertos de diferencia para "mejora clara" en conteos de 10


def agregar(valores: list[float], regla: str | None, mayor_es_mejor: bool) -> float | None:
    """Aplica la regla de la prueba a los intentos válidos."""
    v = [float(x) for x in valores if x is not None]
    if not v:
        return None
    mejor = max if mayor_es_mejor else min
    ordenados = sorted(v, reverse=mayor_es_mejor)  # del mejor al peor
    if regla in (None, "mejor"):
        return mejor(v)
    if regla == "unico":
        return v[-1]
    if regla == "media":
        return mean(v)
    if regla == "suma":
        return sum(v)
    if regla == "media_3_mejores":
        return mean(ordenados[:3])
    if regla == "media_sin_peor":
        return mean(ordenados[:-1]) if len(v) > 1 else v[0]
    raise ValueError(f"Regla desconocida: {regla}")


def consolidar_evaluacion(db, evaluacion_id):
    """Recalcula los resultados instrumentales y de observación de una evaluación."""
    pruebas = db.execute(
        """SELECT DISTINCT p.* FROM medicion m JOIN prueba p ON p.id = m.prueba_id
           WHERE m.evaluacion_id = %s""", (evaluacion_id,)).fetchall()
    for p in pruebas:
        filas = db.execute(
            """SELECT intento, valor FROM medicion WHERE evaluacion_id = %s AND prueba_id = %s
               AND metrica = %s AND valido ORDER BY intento""",
            (evaluacion_id, p["id"], p["metrica_principal"])).fetchall()
        valor = agregar([f["valor"] for f in filas], p["regla_agregacion"], p["mayor_es_mejor"])
        if valor is None:
            db.execute("DELETE FROM resultado WHERE evaluacion_id = %s AND prueba_id = %s AND tipo_dato <> 'conteo'",
                       (evaluacion_id, p["id"]))
            continue
        db.execute(
            """INSERT INTO resultado (evaluacion_id, prueba_id, valor, unidad, intentos, tipo_dato, observaciones)
               VALUES (%s,%s,%s,%s,%s,%s,%s)
               ON CONFLICT (evaluacion_id, prueba_id) DO UPDATE SET valor = EXCLUDED.valor,
                 unidad = EXCLUDED.unidad, intentos = EXCLUDED.intentos, tipo_dato = EXCLUDED.tipo_dato,
                 observaciones = EXCLUDED.observaciones""",
            (evaluacion_id, p["id"], round(valor, 3), p["unidad"], len(filas), p["tipo_dato"],
             f"Regla: {p['regla_agregacion']} sobre {len(filas)} intentos válidos"))

    obs = db.execute(
        """SELECT o.prueba_id, array_agg(o.nivel_rubrica) FILTER (WHERE o.nivel_rubrica IS NOT NULL) AS niveles,
                  sum(o.situaciones) AS situaciones, sum(o.correctas) AS correctas,
                  count(DISTINCT (o.fecha, o.contexto)) AS sesiones,
                  string_agg(DISTINCT u.nombre, ', ') AS evaluadores
           FROM observacion o JOIN usuario u ON u.id = o.evaluador_id
           WHERE o.evaluacion_id = %s GROUP BY o.prueba_id""", (evaluacion_id,)).fetchall()
    for o in obs:
        niveles = o["niveles"] or []
        nivel = round(median(niveles)) if niveles else None
        situaciones = o["situaciones"]
        pct = None
        if situaciones and situaciones >= MIN_SITUACIONES and o["correctas"] is not None:
            pct = round(100 * o["correctas"] / situaciones, 1)
        nota = f"{o['sesiones']} sesión(es) observada(s) por {o['evaluadores']}"
        if o["sesiones"] < MIN_SESIONES_RUBRICA:
            nota += f"; el nivel se recomienda con al menos {MIN_SESIONES_RUBRICA} sesiones"
        if situaciones and situaciones < MIN_SITUACIONES:
            nota += f"; muestra insuficiente para % ({situaciones} situaciones)"
        db.execute(
            """INSERT INTO resultado (evaluacion_id, prueba_id, valor, unidad, aciertos, intentos, nivel,
                   tipo_dato, observaciones)
               VALUES (%s,%s,%s,%s,%s,%s,%s,'observacion',%s)
               ON CONFLICT (evaluacion_id, prueba_id) DO UPDATE SET valor = EXCLUDED.valor,
                 unidad = EXCLUDED.unidad, aciertos = EXCLUDED.aciertos, intentos = EXCLUDED.intentos,
                 nivel = EXCLUDED.nivel, observaciones = EXCLUDED.observaciones""",
            (evaluacion_id, o["prueba_id"], nivel, "nivel", o["correctas"], situaciones,
             f"{nivel} · {NIVELES[nivel]}" if nivel else None, nota + (f"; acierto {pct} %" if pct else "")))


def metricas_secundarias(db, evaluacion_id, prueba):
    """Resumen de todas las métricas de una prueba (mejor y media por métrica) y derivadas."""
    filas = db.execute(
        """SELECT metrica, unidad, array_agg(valor ORDER BY intento) AS valores FROM medicion
           WHERE evaluacion_id = %s AND prueba_id = %s AND valido GROUP BY metrica, unidad""",
        (evaluacion_id, prueba["id"])).fetchall()
    salida = {f["metrica"]: {"unidad": f["unidad"], "valores": [float(v) for v in f["valores"]]} for f in filas}
    if prueba["codigo"] == "RSA_6x30" and "tiempo" in salida:
        t = salida["tiempo"]["valores"]
        if t:
            salida["derivadas"] = {"mejor_s": min(t), "media_s": round(mean(t), 3),
                                   "caida_pct": round((mean(t) / min(t) - 1) * 100, 1)}
    return salida


def clasificar_cambio(prueba, ini, fin, error_tipico):
    """Compara dos resultados de la misma prueba y versión. Devuelve dict con diferencia y veredicto."""
    tipo = prueba["tipo_dato"]
    if tipo == "observacion":
        if ini["valor"] is None or fin["valor"] is None:
            return {"veredicto": "sin_datos"}
        d = float(fin["valor"]) - float(ini["valor"])
        return {"diferencia": d, "veredicto": "cambio_observado" if d != 0 else "sin_cambio",
                "nota": "Observación del entrenador, no medición instrumental."}
    if tipo == "conteo" and ini["aciertos"] is not None and fin["aciertos"] is not None:
        if ini["intentos"] != fin["intentos"]:
            return {"veredicto": "no_comparable", "nota": "Distinto número de intentos."}
        d = fin["aciertos"] - ini["aciertos"]
        pct = None if not ini["aciertos"] else round(100 * d / ini["aciertos"], 1)
        if abs(d) >= DIF_CONTEO_CLARA:
            v = "mejora" if d > 0 else "empeora"
        else:
            v = "sin_cambio_claro"
        return {"diferencia": d, "porcentaje": pct, "veredicto": v,
                "nota": f"Cambio claro solo con {DIF_CONTEO_CLARA} o más aciertos de diferencia."}
    a, b = float(ini["valor"]), float(fin["valor"])
    d = b - a
    mejora_signo = d if prueba["mayor_es_mejor"] else -d
    pct = round(100 * mejora_signo / abs(a), 2) if a else None
    if error_tipico is None:
        v = "mejora_sin_umbral" if mejora_signo > 0 else ("empeora_sin_umbral" if mejora_signo < 0 else "sin_cambio")
        nota = "Sin error típico registrado: no se puede decir si el cambio supera el ruido de la prueba."
    elif abs(d) <= float(error_tipico):
        v, nota = "sin_cambio_claro", f"El cambio no supera el error típico ({error_tipico} {prueba['unidad']})."
    else:
        v = "mejora" if mejora_signo > 0 else "empeora"
        nota = f"Supera el error típico ({error_tipico} {prueba['unidad']})."
    return {"diferencia": round(d, 3), "porcentaje_mejora": pct, "veredicto": v, "nota": nota}


def condiciones_comparables(ev_a, ev_b):
    avisos = []
    if (ev_a.get("superficie") or "") != (ev_b.get("superficie") or ""):
        avisos.append(f"Superficie distinta ({ev_a.get('superficie') or 'sin anotar'} vs "
                      f"{ev_b.get('superficie') or 'sin anotar'}).")
    return avisos
