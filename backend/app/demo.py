"""Datos de EJEMPLO, ficticios, para probar el flujo. No son datos de ningún jugador real."""
import random
from datetime import date, timedelta

DISPOSITIVO = "SENSOR-EJEMPLO-0001"
AVISO = "DATOS DE EJEMPLO (ficticios)"


def _fila(jug, fecha, prueba, intento, metrica, valor, unidad, lado="", superficie="artificial"):
    return (f"{jug},{fecha.isoformat()}T10:{intento:02d}:00-05:00,{prueba},1.0,{intento},{metrica},{valor},{unidad},"
            f"{lado},{DISPOSITIVO},1.0,{superficie},{AVISO},1,")


def csv_ejemplo(codigo_jugador: str, fecha: date, progreso: float, semilla: int = 1) -> str:
    """CSV largo con sprint, CMJ, reacción, 505 y salto horizontal. progreso 0 = inicial, 1 = final."""
    rnd = random.Random(semilla)
    filas = ["jugador_id,fecha_hora,prueba,protocolo_version,intento,metrica,valor,unidad,lado,dispositivo,firmware,"
             "superficie,condiciones,valido,notas"]
    for i in range(1, 4):
        t10 = 1.92 - 0.06 * progreso + rnd.uniform(-0.02, 0.03)
        filas += [_fila(codigo_jugador, fecha, "SPRINT_30", i, "tiempo_0_5", round(t10 * 0.56, 3), "s"),
                  _fila(codigo_jugador, fecha, "SPRINT_30", i, "tiempo_0_10", round(t10, 3), "s"),
                  _fila(codigo_jugador, fecha, "SPRINT_30", i, "acel_max", round(6.1 + 0.3 * progreso + rnd.uniform(-.2, .2), 2), "m/s2"),
                  _fila(codigo_jugador, fecha, "SPRINT_30", i, "vel_max",
                        round(27.0 + 1.1 * progreso + rnd.uniform(-0.3, 0.3), 1), "km/h"),
                  _fila(codigo_jugador, fecha, "SPRINT_30", i, "tiempo_20_30", round(1.36 - 0.05 * progreso + rnd.uniform(-.02, .02), 3), "s")]
    for i in range(1, 6):
        filas.append(_fila(codigo_jugador, fecha, "CMJ", i, "altura", round(33 + 2 * progreso + rnd.uniform(-1.5, 1.5), 1), "cm"))
    for i in range(1, 11):
        filas.append(_fila(codigo_jugador, fecha, "REACCION_SIMPLE", i, "tiempo_reaccion",
                           round(265 - 12 * progreso + rnd.uniform(-20, 25)), "ms"))
    for lado, base in (("izq", 2.62), ("der", 2.48)):
        for i in range(1, 3):
            filas.append(_fila(codigo_jugador, fecha, "T505", i, "tiempo",
                               round(base - 0.07 * progreso + rnd.uniform(-0.03, 0.03), 3), "s", lado))
        for i in range(1, 4):
            dist = (158 if lado == "izq" else 181) + (12 if lado == "izq" else 4) * progreso
            filas.append(_fila(codigo_jugador, fecha, "SALTO_H", i, "distancia", round(dist + rnd.uniform(-4, 4)), "cm", lado))
    return "\n".join(filas) + "\n"


CONTEOS = {  # prueba: (aciertos inicial, aciertos final)
    "CONTROL_ORIENTADO": (5, 8), "CONTROL_PRESION": (4, 6), "PASE_CORTO_IZQ": (4, 6), "PASE_CORTO_DER": (8, 8),
    "DEFINICION_IZQ": (3, 4), "DEFINICION_DER": (6, 7), "CONTROL_AEREO": (6, 7),
}
OBSERVACIONES = {"DESMARQUES": (2, 3), "PERFILAMIENTO": (2, 3), "DECISIONES": (3, 3), "CONFIANZA": (3, 4)}


def crear_demo(db, organizacion_id, usuario_id):
    from .importador import importar_csv
    from .logica import consolidar_evaluacion

    codigo = "DEMO-01"
    existente = db.execute("SELECT id FROM jugador WHERE organizacion_id = %s AND codigo = %s",
                           (organizacion_id, codigo)).fetchone()
    if existente:
        return existente["id"]
    hoy = date.today()
    j = db.execute(
        """INSERT INTO jugador (organizacion_id, codigo, nombre, fecha_nacimiento, pierna_dominante, posicion_principal,
               posiciones_secundarias, club, categoria, anios_experiencia, sesiones_semana, objetivos, es_demo)
           VALUES (%s,%s,%s,%s,'der','delantero','{extremo}','Club de ejemplo','Sub-16',6,3,%s,true) RETURNING id""",
        (organizacion_id, codigo, "Jugador de ejemplo (ficticio)", hoy.replace(year=hoy.year - 15),
         "Ejemplo: mejorar velocidad máxima y control orientado.")).fetchone()
    inicio = hoy - timedelta(weeks=9)
    for tipo, semana, prog, sem in (("inicial", 0, 0.0, 1), ("intermedia", 4, 0.5, 2), ("final", 8, 1.0, 3)):
        fecha = inicio + timedelta(weeks=semana)
        ev = db.execute("INSERT INTO evaluacion (jugador_id, tipo, semana_plan, fecha, superficie, condiciones, "
                        "evaluador_id) VALUES (%s,%s,%s,%s,'artificial',%s,%s) RETURNING id",
                        (j["id"], tipo, semana, fecha, AVISO, usuario_id)).fetchone()
        importar_csv(db, csv_ejemplo(codigo, fecha, prog, sem).encode(), f"ejemplo_{tipo}.csv", organizacion_id,
                     usuario_id, ev["id"])
        for prueba, (a, b) in CONTEOS.items():
            aciertos = round(a + (b - a) * prog)
            db.execute("INSERT INTO resultado (evaluacion_id, prueba_id, valor, unidad, aciertos, intentos, tipo_dato, "
                       "observaciones) SELECT %s, id, %s, '%%', %s, 10, 'conteo', %s FROM prueba WHERE codigo = %s",
                       (ev["id"], aciertos * 10, aciertos, AVISO, prueba))
        if tipo != "intermedia":
            for cap, (a, b) in OBSERVACIONES.items():
                nivel = a if prog == 0 else b
                for k in range(3):
                    db.execute("INSERT INTO observacion (evaluacion_id, jugador_id, prueba_id, fecha, contexto, "
                               "situaciones, correctas, nivel_rubrica, evaluador_id, comentario) "
                               "SELECT %s,%s,id,%s,%s,%s,%s,%s,%s,%s FROM prueba WHERE codigo = %s",
                               (ev["id"], j["id"], fecha - timedelta(days=k), "7v7", 10, 3 + nivel + k % 2, nivel,
                                usuario_id, AVISO, f"OBS_{cap}"))
        consolidar_evaluacion(db, ev["id"])
    return j["id"]
