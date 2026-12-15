from datetime import date, datetime, timezone

from fastapi import APIRouter, Depends, File, HTTPException, Query, UploadFile
from pydantic import BaseModel, Field

from ..auth import Contexto, contexto, evaluacion_de_org, jugador_de_org
from ..db import get_db
from ..importador import importar_csv
from ..logica import consolidar_evaluacion, metricas_secundarias

router = APIRouter(prefix="/api", tags=["evaluaciones"])


class NuevaEvaluacion(BaseModel):
    tipo: str = Field(pattern="^(inicial|intermedia|final|libre)$")
    fecha: date
    superficie: str | None = Field(None, pattern="^(natural|artificial|pista|interior)$")
    condiciones: str | None = None
    plan_id: str | None = None
    semana_plan: int | None = Field(None, ge=0, le=8)


@router.post("/jugadores/{jugador_id}/evaluaciones")
def crear(jugador_id: str, d: NuevaEvaluacion, ctx: Contexto = Depends(contexto), db=Depends(get_db)):
    ctx.exigir_escritura()
    jugador_de_org(db, jugador_id, ctx)
    return db.execute(
        "INSERT INTO evaluacion (jugador_id, plan_id, tipo, semana_plan, fecha, superficie, condiciones, evaluador_id) "
        "VALUES (%s,%s,%s,%s,%s,%s,%s,%s) RETURNING *",
        (jugador_id, d.plan_id, d.tipo, d.semana_plan, d.fecha, d.superficie, d.condiciones, ctx.usuario_id)).fetchone()


@router.get("/evaluaciones/{evaluacion_id}")
def detalle(evaluacion_id: str, ctx: Contexto = Depends(contexto), db=Depends(get_db)):
    ev = evaluacion_de_org(db, evaluacion_id, ctx)
    resultados = db.execute(
        """SELECT r.*, p.codigo, p.nombre AS prueba_nombre, p.mayor_es_mejor, p.orden, c.area, c.nombre AS capacidad
           FROM resultado r JOIN prueba p ON p.id = r.prueba_id JOIN capacidad c ON c.id = p.capacidad_id
           WHERE r.evaluacion_id = %s ORDER BY p.orden""", (evaluacion_id,)).fetchall()
    for r in resultados:
        if r["tipo_dato"] != "observacion":
            r["metricas"] = metricas_secundarias(db, evaluacion_id, {"id": r["prueba_id"], "codigo": r["codigo"]})
    ev["resultados"] = resultados
    ev["mediciones"] = db.execute(
        """SELECT m.*, p.codigo, d.identificador AS dispositivo FROM medicion m JOIN prueba p ON p.id = m.prueba_id
           LEFT JOIN dispositivo d ON d.id = m.dispositivo_id WHERE m.evaluacion_id = %s
           ORDER BY p.orden, m.metrica, m.intento""", (evaluacion_id,)).fetchall()
    ev["observaciones"] = db.execute(
        """SELECT o.*, p.codigo, u.nombre AS evaluador FROM observacion o JOIN prueba p ON p.id = o.prueba_id
           JOIN usuario u ON u.id = o.evaluador_id WHERE o.evaluacion_id = %s ORDER BY p.orden, o.fecha""",
        (evaluacion_id,)).fetchall()
    return ev


class Intentos(BaseModel):
    prueba_id: int
    valores: list[float | None] = Field(description="Un valor por intento, en orden. None = intento nulo.")
    metrica: str | None = None
    lado: str | None = Field(None, pattern="^(izq|der)$")
    notas: str | None = None


@router.post("/evaluaciones/{evaluacion_id}/mediciones")
def registrar_intentos(evaluacion_id: str, d: Intentos, ctx: Contexto = Depends(contexto), db=Depends(get_db)):
    """Registro manual de intentos (cronómetro, cinta métrica, valores leídos del sensor)."""
    ctx.exigir_escritura()
    ev = evaluacion_de_org(db, evaluacion_id, ctx)
    p = db.execute("SELECT * FROM prueba WHERE id = %s", (d.prueba_id,)).fetchone()
    if not p or p["tipo_dato"] == "observacion":
        raise HTTPException(400, "Prueba no válida para mediciones.")
    metrica = d.metrica or p["metrica_principal"]
    db.execute("DELETE FROM medicion WHERE evaluacion_id = %s AND prueba_id = %s AND metrica = %s AND origen = 'manual'",
               (evaluacion_id, p["id"], metrica))
    ahora = datetime.now(timezone.utc)
    for i, v in enumerate(d.valores, start=1):
        db.execute(
            """INSERT INTO medicion (evaluacion_id, jugador_id, prueba_id, fecha_hora, intento, metrica, valor, unidad,
                   lado, valido, origen, notas) VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,'manual',%s)""",
            (evaluacion_id, ev["jugador_id"], p["id"], ahora, i, metrica, v if v is not None else 0, p["unidad"],
             d.lado or p["lado_csv"], v is not None, d.notas))
    consolidar_evaluacion(db, evaluacion_id)
    return detalle(evaluacion_id, ctx, db)


@router.patch("/mediciones/{medicion_id}")
def cambiar_validez(medicion_id: str, valido: bool, ctx: Contexto = Depends(contexto), db=Depends(get_db)):
    ctx.exigir_escritura()
    m = db.execute("SELECT evaluacion_id FROM medicion WHERE id = %s", (medicion_id,)).fetchone()
    if not m:
        raise HTTPException(404, "Medición no encontrada.")
    evaluacion_de_org(db, m["evaluacion_id"], ctx)
    db.execute("UPDATE medicion SET valido = %s WHERE id = %s", (valido, medicion_id))
    consolidar_evaluacion(db, m["evaluacion_id"])
    return {"ok": True}


class Conteo(BaseModel):
    prueba_id: int
    aciertos: int = Field(ge=0)
    intentos: int = Field(gt=0)
    observaciones: str | None = Field(None, description="Ej.: quién defendió, quién sirvió el balón")
    evidencia_url: str | None = None


@router.post("/evaluaciones/{evaluacion_id}/conteos")
def registrar_conteo(evaluacion_id: str, d: Conteo, ctx: Contexto = Depends(contexto), db=Depends(get_db)):
    ctx.exigir_escritura()
    evaluacion_de_org(db, evaluacion_id, ctx)
    p = db.execute("SELECT * FROM prueba WHERE id = %s", (d.prueba_id,)).fetchone()
    if not p or p["tipo_dato"] != "conteo" or p["metrica_principal"] != "aciertos":
        raise HTTPException(400, "La prueba no es un conteo de aciertos.")
    if d.aciertos > d.intentos:
        raise HTTPException(400, "Los aciertos no pueden superar los intentos.")
    if p["intentos"] and d.intentos != p["intentos"]:
        raise HTTPException(400, f"El protocolo fija {p['intentos']} intentos.")
    return db.execute(
        """INSERT INTO resultado (evaluacion_id, prueba_id, valor, unidad, aciertos, intentos, tipo_dato, observaciones,
               evidencia_url) VALUES (%s,%s,%s,'%%',%s,%s,'conteo',%s,%s)
           ON CONFLICT (evaluacion_id, prueba_id) DO UPDATE SET valor = EXCLUDED.valor, aciertos = EXCLUDED.aciertos,
             intentos = EXCLUDED.intentos, observaciones = EXCLUDED.observaciones, evidencia_url = EXCLUDED.evidencia_url
           RETURNING *""",
        (evaluacion_id, p["id"], round(100 * d.aciertos / d.intentos, 1), d.aciertos, d.intentos,
         f"Contado por {ctx.nombre}" + (f". {d.observaciones}" if d.observaciones else ""), d.evidencia_url)).fetchone()


class Observacion(BaseModel):
    prueba_id: int
    fecha: date
    contexto: str = Field(min_length=1, description="partido, 7v7, entrenamiento…")
    situaciones: int | None = Field(None, ge=0)
    correctas: int | None = Field(None, ge=0)
    nivel_rubrica: int | None = Field(None, ge=1, le=4)
    evidencia_url: str | None = None
    comentario: str | None = None


@router.post("/evaluaciones/{evaluacion_id}/observaciones")
def registrar_observacion(evaluacion_id: str, d: Observacion, ctx: Contexto = Depends(contexto), db=Depends(get_db)):
    ctx.exigir_escritura()
    ev = evaluacion_de_org(db, evaluacion_id, ctx)
    p = db.execute("SELECT * FROM prueba WHERE id = %s", (d.prueba_id,)).fetchone()
    if not p or p["tipo_dato"] != "observacion":
        raise HTTPException(400, "La prueba no es de observación.")
    if d.situaciones is not None and d.correctas is not None and d.correctas > d.situaciones:
        raise HTTPException(400, "Las correctas no pueden superar las situaciones.")
    if d.nivel_rubrica is None and d.situaciones is None:
        raise HTTPException(400, "Indica un nivel de rúbrica o un conteo de situaciones.")
    db.execute(
        """INSERT INTO observacion (evaluacion_id, jugador_id, prueba_id, fecha, contexto, situaciones, correctas,
               nivel_rubrica, evaluador_id, evidencia_url, comentario) VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)""",
        (evaluacion_id, ev["jugador_id"], p["id"], d.fecha, d.contexto, d.situaciones, d.correctas, d.nivel_rubrica,
         ctx.usuario_id, d.evidencia_url, d.comentario))
    consolidar_evaluacion(db, evaluacion_id)
    return detalle(evaluacion_id, ctx, db)


@router.delete("/evaluaciones/{evaluacion_id}/resultados/{prueba_id}")
def borrar_resultado(evaluacion_id: str, prueba_id: int, ctx: Contexto = Depends(contexto), db=Depends(get_db)):
    ctx.exigir_escritura()
    evaluacion_de_org(db, evaluacion_id, ctx)
    db.execute("DELETE FROM medicion WHERE evaluacion_id = %s AND prueba_id = %s", (evaluacion_id, prueba_id))
    db.execute("DELETE FROM observacion WHERE evaluacion_id = %s AND prueba_id = %s", (evaluacion_id, prueba_id))
    db.execute("DELETE FROM resultado WHERE evaluacion_id = %s AND prueba_id = %s", (evaluacion_id, prueba_id))
    return {"ok": True}


@router.post("/evaluaciones/{evaluacion_id}/importar")
async def importar_en_evaluacion(evaluacion_id: str, archivo: UploadFile = File(...),
                                 solo_validar: bool = Query(False), ctx: Contexto = Depends(contexto),
                                 db=Depends(get_db)):
    ctx.exigir_escritura()
    evaluacion_de_org(db, evaluacion_id, ctx)
    return importar_csv(db, await archivo.read(), archivo.filename or "archivo.csv", ctx.organizacion_id,
                        ctx.usuario_id, evaluacion_id, solo_validar)


@router.post("/importaciones")
async def importar(archivo: UploadFile = File(...), solo_validar: bool = Query(False),
                   ctx: Contexto = Depends(contexto), db=Depends(get_db)):
    """Importa un CSV con uno o varios jugadores; agrupa por jugador y día."""
    ctx.exigir_escritura()
    return importar_csv(db, await archivo.read(), archivo.filename or "archivo.csv", ctx.organizacion_id,
                        ctx.usuario_id, None, solo_validar)


@router.get("/importaciones")
def importaciones(ctx: Contexto = Depends(contexto), db=Depends(get_db)):
    return db.execute("SELECT i.*, u.nombre AS usuario FROM importacion i LEFT JOIN usuario u ON u.id = i.importado_por "
                      "WHERE organizacion_id = %s ORDER BY importado_en DESC LIMIT 50", (ctx.organizacion_id,)).fetchall()
