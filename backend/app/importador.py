"""Importación del CSV largo de sensores (una fila por intento y métrica).

Columnas: jugador_id, fecha_hora, prueba, protocolo_version, intento, metrica, valor, unidad,
lado, dispositivo, firmware, superficie, condiciones, valido, notas.
"""
import csv
import io
from datetime import datetime

from psycopg import Rollback

from .db import Jsonb
from .logica import consolidar_evaluacion

OBLIGATORIAS = ["jugador_id", "fecha_hora", "prueba", "protocolo_version", "intento", "metrica", "valor",
                "unidad", "dispositivo"]
UNIDADES = {"s", "ms", "m", "cm", "km/h", "m/s2", "kg", "%", "rep", "nivel"}


class ErrorFila(Exception):
    pass


def _buscar_prueba(pruebas, codigo, version, lado, metrica):
    candidatas = [p for p in pruebas if p["codigo_csv"] == codigo and p["version"] == version
                  and (p["lado_csv"] is None or p["lado_csv"] == lado)]
    # 1) código del CSV + lado + métrica asignada (SPRINT_30 + vel_max -> SPRINT_30_VMAX)
    for p in candidatas:
        if metrica in (p["metricas"] or []):
            return p
    # 2) código exacto del catálogo (p. ej. SALTO_H_IZQ)
    for p in pruebas:
        if p["codigo"] == codigo and p["version"] == version:
            return p
    if any(p["lado_csv"] for p in candidatas) and not lado:
        raise ErrorFila(f"La prueba {codigo} necesita la columna lado (izq o der).")
    # 3) prueba del código que acepta cualquier métrica, o la primera (métrica secundaria no listada)
    resto = [p for p in candidatas if not p["metricas"]]
    if resto:
        return resto[0]
    if candidatas:
        return candidatas[0]
    raise ErrorFila(f"Prueba desconocida: {codigo} versión {version}.")


def _num(texto, campo):
    t = (texto or "").strip()
    if "," in t:
        raise ErrorFila(f"{campo} usa coma decimal ('{t}'); usa punto: {t.replace(',', '.')}.")
    try:
        return float(t)
    except ValueError:
        raise ErrorFila(f"{campo} no es un número: '{t}'.")


def importar_csv(db, contenido: bytes, archivo: str, organizacion_id, usuario_id, evaluacion_id=None,
                 solo_validar=False):
    texto = contenido.decode("utf-8-sig")
    lector = csv.DictReader(io.StringIO(texto))
    faltan = [c for c in OBLIGATORIAS if c not in (lector.fieldnames or [])]
    if faltan:
        return {"ok": False, "filas_ok": 0, "filas_error": 0,
                "errores": [{"fila": 1, "error": f"Faltan columnas obligatorias: {', '.join(faltan)}"}]}

    pruebas = db.execute("SELECT * FROM prueba WHERE activa").fetchall()
    jugadores = {j["codigo"]: j for j in db.execute(
        "SELECT * FROM jugador WHERE organizacion_id = %s", (organizacion_id,)).fetchall()}
    ev_fija = None
    if evaluacion_id:
        ev_fija = db.execute("SELECT * FROM evaluacion WHERE id = %s", (evaluacion_id,)).fetchone()

    with db.transaction() as tx:
        imp = db.execute("INSERT INTO importacion (organizacion_id, archivo, importado_por) VALUES (%s,%s,%s) "
                         "RETURNING id", (organizacion_id, archivo, usuario_id)).fetchone()
        errores, avisos, ok = [], [], 0
        evaluaciones_tocadas = {}
        for n, fila in enumerate(lector, start=2):
            try:
                f = {k: (v or "").strip() for k, v in fila.items() if k}
                for c in OBLIGATORIAS:
                    if not f.get(c):
                        raise ErrorFila(f"Columna obligatoria vacía: {c}.")
                j = jugadores.get(f["jugador_id"])
                if not j:
                    raise ErrorFila(f"No hay jugador con código '{f['jugador_id']}' en tu organización.")
                try:
                    momento = datetime.fromisoformat(f["fecha_hora"])
                except ValueError:
                    raise ErrorFila(f"fecha_hora no está en ISO 8601: '{f['fecha_hora']}'.")
                if momento.tzinfo is None:
                    raise ErrorFila("fecha_hora sin zona horaria (ej.: 2026-12-16T10:30:00-05:00).")
                lado = f.get("lado") or None
                if lado not in (None, "izq", "der"):
                    raise ErrorFila(f"lado debe ser izq, der o vacío: '{lado}'.")
                if f["unidad"] not in UNIDADES:
                    raise ErrorFila(f"Unidad desconocida: '{f['unidad']}'.")
                p = _buscar_prueba(pruebas, f["prueba"], f["protocolo_version"], lado, f["metrica"])
                if f["metrica"] == p["metrica_principal"] and f["unidad"] != p["unidad"]:
                    raise ErrorFila(f"{p['codigo']}: la métrica {f['metrica']} se espera en {p['unidad']}, "
                                    f"no en {f['unidad']}.")
                valor = _num(f["valor"], "valor")
                intento = int(_num(f["intento"], "intento"))
                valido = f.get("valido", "1") in ("", "1", "true", "si", "sí")

                if ev_fija:
                    if str(ev_fija["jugador_id"]) != str(j["id"]):
                        raise ErrorFila("La fila es de otro jugador distinto al de esta evaluación.")
                    ev = ev_fija
                else:
                    clave = (j["id"], momento.date())
                    ev = evaluaciones_tocadas.get(clave)
                    if not ev:
                        evs = db.execute("SELECT * FROM evaluacion WHERE jugador_id = %s AND fecha = %s",
                                         clave).fetchall()
                        if len(evs) > 1:
                            raise ErrorFila("Hay varias evaluaciones ese día: importa desde la evaluación concreta.")
                        ev = evs[0] if evs else db.execute(
                            "INSERT INTO evaluacion (jugador_id, tipo, fecha, superficie, evaluador_id) "
                            "VALUES (%s,'libre',%s,%s,%s) RETURNING *",
                            (j["id"], momento.date(), f.get("superficie") or None, usuario_id)).fetchone()
                evaluaciones_tocadas[(ev["jugador_id"], ev["fecha"])] = ev
                if f.get("superficie"):
                    if not ev["superficie"]:
                        db.execute("UPDATE evaluacion SET superficie = %s WHERE id = %s", (f["superficie"], ev["id"]))
                        ev = {**ev, "superficie": f["superficie"]}
                        evaluaciones_tocadas[(ev["jugador_id"], ev["fecha"])] = ev
                        if ev_fija:
                            ev_fija = ev
                    elif ev["superficie"] != f["superficie"]:
                        avisos.append(f"Fila {n}: superficie '{f['superficie']}' distinta de la evaluación "
                                      f"('{ev['superficie']}').")
                if f.get("condiciones") and not ev.get("condiciones"):
                    db.execute("UPDATE evaluacion SET condiciones = %s WHERE id = %s", (f["condiciones"], ev["id"]))
                    ev = {**ev, "condiciones": f["condiciones"]}
                    evaluaciones_tocadas[(ev["jugador_id"], ev["fecha"])] = ev

                if db.execute("SELECT 1 FROM medicion WHERE evaluacion_id = %s AND prueba_id = %s AND intento = %s "
                              "AND metrica = %s AND lado IS NOT DISTINCT FROM %s",
                              (ev["id"], p["id"], intento, f["metrica"], lado)).fetchone():
                    raise ErrorFila("Fila duplicada: ese intento y métrica ya están registrados.")
                disp = db.execute(
                    "INSERT INTO dispositivo (organizacion_id, identificador, tipo) VALUES (%s,%s,'sensor') "
                    "ON CONFLICT (organizacion_id, identificador) DO UPDATE SET tipo = dispositivo.tipo RETURNING id",
                    (organizacion_id, f["dispositivo"])).fetchone()
                db.execute(
                    """INSERT INTO medicion (evaluacion_id, jugador_id, prueba_id, fecha_hora, intento, metrica, valor,
                           unidad, lado, dispositivo_id, firmware, valido, origen, importacion_id, notas)
                       VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,'sensor_csv',%s,%s)""",
                    (ev["id"], j["id"], p["id"], momento, intento, f["metrica"], valor, f["unidad"], lado, disp["id"],
                     f.get("firmware") or None, valido, imp["id"], f.get("notas") or None))
                ok += 1
            except ErrorFila as e:
                errores.append({"fila": n, "error": str(e)})

        for ev in {e["id"]: e for e in evaluaciones_tocadas.values()}.values():
            consolidar_evaluacion(db, ev["id"])
        db.execute("UPDATE importacion SET filas_ok = %s, filas_error = %s, errores = %s WHERE id = %s",
                   (ok, len(errores), Jsonb(errores), imp["id"]))
        resumen = {"ok": not errores, "importacion_id": str(imp["id"]), "filas_ok": ok, "filas_error": len(errores),
                   "errores": errores[:200], "avisos": avisos[:50], "solo_validacion": solo_validar,
                   "evaluaciones": sorted({str(e["id"]) for e in evaluaciones_tocadas.values()})}
        if solo_validar:
            raise Rollback(tx)  # validación: no se guarda nada
    return resumen
