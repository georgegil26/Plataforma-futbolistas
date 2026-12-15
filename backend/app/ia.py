"""Explicación del diagnóstico y propuesta de plan con Claude.

Reglas que la IA no puede romper (y que se validan aquí después de la respuesta):
- No cambia categorías: las fija el diagnóstico por reglas o el entrenador.
- Solo usa pruebas con resultado inicial y ejercicios de la biblioteca.
- Toda interpretación que no salga de un dato se marca como hipótesis.
Si no hay ANTHROPIC_API_KEY o la llamada falla, la app usa el plan por reglas.
"""
import json
import os

from .planificador import categoria_efectiva

MODELO = os.environ.get("IA_MODELO", "claude-opus-5-5")

SISTEMA = """Eres el asistente de un entrenador de fútbol. Trabajas sobre datos ya medidos u observados.
Reglas estrictas:
1. No inventes datos, valores ni resultados. Usa solo los números que aparecen en DATOS.
2. No cambies las categorías del diagnóstico: explícalas.
3. Separa siempre medición instrumental (sensor, cronómetro), conteo de aciertos y observación del entrenador.
4. Cualquier causa o interpretación que no se deduzca directamente de un dato va en el campo "hipotesis",
   redactada como hipótesis a comprobar.
5. Las capacidades "sin_evaluar" o "sin_referencia" no son debilidades: dilo así si las mencionas.
6. Objetivos: solo para pruebas con resultado inicial en DATOS, en la misma unidad, realistas para 8 semanas
   y en la dirección de mejora de la prueba.
7. Plan: exactamente 8 semanas con el número de sesiones por semana indicado; usa solo ejercicio_id de la
   BIBLIOTECA; controles en S2, S4 y S6 y evaluación final en S8; progresión de carga y semana 8 de descarga.
Escribe en español, claro y breve, para un entrenador."""

_EJ = {"type": "object", "additionalProperties": False,
       "required": ["ejercicio_id", "bloque", "series", "repeticiones", "duracion_min", "recuperacion_s", "indicador"],
       "properties": {"ejercicio_id": {"type": "string"},
                      "bloque": {"type": "string", "enum": ["calentamiento", "principal", "complementario", "vuelta_calma"]},
                      "series": {"type": "integer"}, "repeticiones": {"type": "integer"},
                      "duracion_min": {"type": "integer"}, "recuperacion_s": {"type": "integer"},
                      "indicador": {"type": "string"}}}
ESQUEMA = {
    "type": "object", "additionalProperties": False, "required": ["resumen", "items", "objetivos", "plan"],
    "properties": {
        "resumen": {"type": "string"},
        "items": {"type": "array", "items": {
            "type": "object", "additionalProperties": False, "required": ["capacidad", "explicacion", "hipotesis"],
            "properties": {"capacidad": {"type": "string"}, "explicacion": {"type": "string"},
                           "hipotesis": {"type": "string"}}}},
        "objetivos": {"type": "array", "items": {
            "type": "object", "additionalProperties": False,
            "required": ["prueba", "valor_objetivo", "justificacion"],
            "properties": {"prueba": {"type": "string"}, "valor_objetivo": {"type": "number"},
                           "justificacion": {"type": "string"}}}},
        "plan": {"type": "object", "additionalProperties": False,
                 "required": ["nombre", "objetivo_general", "semanas"],
                 "properties": {
                     "nombre": {"type": "string"}, "objetivo_general": {"type": "string"},
                     "semanas": {"type": "array", "items": {
                         "type": "object", "additionalProperties": False, "required": ["numero", "enfoque", "sesiones"],
                         "properties": {"numero": {"type": "integer"}, "enfoque": {"type": "string"},
                                        "sesiones": {"type": "array", "items": {
                                            "type": "object", "additionalProperties": False,
                                            "required": ["nombre", "objetivo", "duracion_min", "ejercicios"],
                                            "properties": {"nombre": {"type": "string"}, "objetivo": {"type": "string"},
                                                           "duracion_min": {"type": "integer"},
                                                           "ejercicios": {"type": "array", "items": _EJ}}}}}}}}},
    },
}


def disponible() -> bool:
    return bool(os.environ.get("ANTHROPIC_API_KEY") or os.environ.get("ANTHROPIC_AUTH_TOKEN"))


def _datos(ctx, sesiones_semana):
    j = ctx["jugador"]
    return {
        "jugador": {"posicion_principal": j["posicion_principal"], "posiciones_secundarias": j["posiciones_secundarias"],
                    "edad": ctx["edad"], "pierna_dominante": j["pierna_dominante"], "categoria": j["categoria"],
                    "anios_experiencia": j["anios_experiencia"], "objetivos_declarados": j["objetivos"]},
        "sesiones_por_semana": sesiones_semana,
        "resultados_iniciales": [
            {"prueba": r["codigo"], "nombre": r["nombre"], "tipo_dato": r["tipo_dato"],
             "valor": None if r["valor"] is None else float(r["valor"]), "unidad": r["unidad"],
             "aciertos": r["aciertos"], "intentos": r["intentos"], "mayor_es_mejor": r["mayor_es_mejor"],
             "error_tipico": None if r["error_tipico"] is None else float(r["error_tipico"])}
            for r in ctx["resultados"]],
        "diagnostico": [
            {"capacidad": i["capacidad"], "nombre": i["nombre"], "area": i["area"],
             "categoria": categoria_efectiva(i), "base": i["base"], "prioridad": i["prioridad"], "regla": i["regla"],
             "comentario_entrenador": i["comentario_entrenador"]}
            for i in ctx["items"] if categoria_efectiva(i) is not None],
    }


def proponer(ctx, sesiones_semana):
    """Llama a Claude y devuelve (propuesta_validada, avisos). Lanza excepción si falla."""
    import anthropic

    biblioteca = [{"ejercicio_id": str(e["id"]), "nombre": e["nombre"], "capacidades": e["capacidades"],
                   "dificultad": e["dificultad"]} for e in ctx["ejercicios"]]
    contenido = ("DATOS:\n" + json.dumps(_datos(ctx, sesiones_semana), ensure_ascii=False, default=str) +
                 "\n\nBIBLIOTECA:\n" + json.dumps(biblioteca, ensure_ascii=False) +
                 "\n\nExplica cada capacidad con categoría mejora, limitante, potencial o fortaleza (por qué importa "
                 "en su posición), propone objetivos cuantificables y el plan de 8 semanas.")
    client = anthropic.Anthropic()
    with client.beta.messages.stream(
        model=MODELO, max_tokens=64000, system=SISTEMA,
        messages=[{"role": "user", "content": contenido}],
        output_config={"effort": "medium", "format": {"type": "json_schema", "schema": ESQUEMA}},
        betas=["server-side-fallback-2026-07-01"], fallbacks="default",
    ) as stream:
        resp = stream.get_final_message()
    if resp.stop_reason == "refusal":
        raise RuntimeError("La IA declinó la petición.")
    if resp.stop_reason == "max_tokens":
        raise RuntimeError("La respuesta de la IA quedó cortada.")
    texto = "".join(b.text for b in resp.content if b.type == "text")
    return validar(json.loads(texto), ctx, sesiones_semana)


def validar(p, ctx, sesiones_semana):
    """Descarta todo lo que no se apoye en datos o en la biblioteca."""
    avisos = []
    caps = {i["capacidad"] for i in ctx["items"]}
    items = [i for i in p.get("items", []) if i["capacidad"] in caps]
    if len(items) != len(p.get("items", [])):
        avisos.append("Se descartaron explicaciones de capacidades que no están en el diagnóstico.")
    res = {r["codigo"]: r for r in ctx["resultados"]}
    objetivos = []
    for o in p.get("objetivos", []):
        r = res.get(o["prueba"])
        if r is None or r["valor"] is None:
            avisos.append(f"Objetivo descartado: {o['prueba']} no tiene resultado inicial.")
            continue
        ini, obj = float(r["valor"]), float(o["valor_objetivo"])
        if (obj <= ini) if r["mayor_es_mejor"] else (obj >= ini):
            avisos.append(f"Objetivo descartado: {o['prueba']} no va en la dirección de mejora.")
            continue
        objetivos.append(o)
    ids = {str(e["id"]) for e in ctx["ejercicios"]}
    semanas = []
    for s in sorted(p["plan"]["semanas"], key=lambda s: s["numero"]):
        if not 1 <= s["numero"] <= 8:
            continue
        for ses in s["sesiones"]:
            antes = len(ses["ejercicios"])
            ses["ejercicios"] = [e for e in ses["ejercicios"] if e["ejercicio_id"] in ids]
            if len(ses["ejercicios"]) < antes:
                avisos.append(f"Semana {s['numero']}: se quitaron ejercicios que no están en la biblioteca.")
        semanas.append(s)
    if [s["numero"] for s in semanas] != list(range(1, 9)):
        raise RuntimeError("El plan propuesto no tiene exactamente las semanas 1 a 8.")
    plan = {**p["plan"], "semanas": semanas, "sesiones_semana": sesiones_semana}
    return {"generado_por": "ia", "modelo": MODELO, "resumen": p.get("resumen"), "items": items,
            "objetivos": objetivos, "plan": plan}, avisos
