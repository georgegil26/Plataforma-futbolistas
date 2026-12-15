from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field

from .. import ia
from ..auth import Contexto, contexto, evaluacion_de_org
from ..db import Jsonb, get_db
from ..planificador import contexto_diagnostico, propuesta_por_reglas
from ..reglas import diagnosticar

router = APIRouter(prefix="/api", tags=["diagnóstico"])

CATEGORIAS = "^(fortaleza|mejora|potencial|limitante|sin_evaluar|sin_referencia)$"


def _diagnostico_org(db, diagnostico_id, ctx):
    d = db.execute("SELECT d.* FROM diagnostico d JOIN jugador j ON j.id = d.jugador_id "
                   "WHERE d.id = %s AND j.organizacion_id = %s", (diagnostico_id, ctx.organizacion_id)).fetchone()
    if not d:
        raise HTTPException(404, "Diagnóstico no encontrado.")
    return d


def generar_propuesta(db, diagnostico_id, ctx, usar_ia=True, sesiones_semana=None):
    """Propuesta de explicación, objetivos y plan. IA si está disponible; si no, reglas."""
    c = contexto_diagnostico(db, diagnostico_id, ctx.organizacion_id)
    sesiones = sesiones_semana or c["jugador"]["sesiones_semana"] or 3
    error, avisos = None, []
    if usar_ia and ia.disponible():
        try:
            propuesta, avisos = ia.proponer(c, sesiones)
        except Exception as e:  # cualquier fallo de la IA cae al plan por reglas
            error = f"IA no disponible: {e}"
            propuesta = propuesta_por_reglas(c, sesiones)
    else:
        if usar_ia:
            error = "IA no configurada (falta ANTHROPIC_API_KEY): propuesta generada por reglas."
        propuesta = propuesta_por_reglas(c, sesiones)
    propuesta["avisos"] = avisos
    for it in propuesta.get("items", []):
        db.execute("UPDATE diagnostico_item SET explicacion = %s, hipotesis_ia = %s WHERE diagnostico_id = %s "
                   "AND capacidad_id = (SELECT id FROM capacidad WHERE codigo = %s)",
                   (it["explicacion"], it.get("hipotesis") or None, diagnostico_id, it["capacidad"]))
    db.execute("UPDATE diagnostico SET propuesta = %s, resumen_ia = %s, error_ia = %s, modelo_ia = %s WHERE id = %s",
               (Jsonb(propuesta), propuesta.get("resumen"), error, propuesta.get("modelo"), diagnostico_id))


class NuevoDiagnostico(BaseModel):
    usar_ia: bool = True


@router.post("/evaluaciones/{evaluacion_id}/diagnostico")
def crear(evaluacion_id: str, d: NuevoDiagnostico, ctx: Contexto = Depends(contexto), db=Depends(get_db)):
    ctx.exigir_decision()
    ev = evaluacion_de_org(db, evaluacion_id, ctx)
    j = db.execute("SELECT * FROM jugador WHERE id = %s", (ev["jugador_id"],)).fetchone()
    items = diagnosticar(db, j, ev, ctx.organizacion_id)
    diag = db.execute("INSERT INTO diagnostico (jugador_id, evaluacion_id, estado, generado_por) "
                      "VALUES (%s,%s,'borrador','reglas') RETURNING *", (j["id"], ev["id"])).fetchone()
    for i in items:
        db.execute("INSERT INTO diagnostico_item (diagnostico_id, capacidad_id, categoria, prioridad, base, regla, "
                   "resultado_ids) VALUES (%s,%s,%s,%s,%s,%s,%s)",
                   (diag["id"], i["capacidad_id"], i["categoria"], i.get("prioridad"), i["base"], i["regla"],
                    i["resultado_ids"]))
    generar_propuesta(db, diag["id"], ctx, d.usar_ia)
    return ver(diag["id"], ctx, db)


@router.get("/diagnosticos/{diagnostico_id}")
def ver(diagnostico_id: str, ctx: Contexto = Depends(contexto), db=Depends(get_db)):
    d = _diagnostico_org(db, diagnostico_id, ctx)
    d["items"] = db.execute(
        """SELECT di.*, c.codigo AS capacidad, c.nombre, c.area,
                  (SELECT json_agg(json_build_object('prueba', p.nombre, 'valor', r.valor, 'unidad', r.unidad,
                      'aciertos', r.aciertos, 'intentos', r.intentos, 'nivel', r.nivel, 'tipo_dato', r.tipo_dato))
                   FROM resultado r JOIN prueba p ON p.id = r.prueba_id WHERE r.id = ANY(di.resultado_ids)) AS datos
           FROM diagnostico_item di JOIN capacidad c ON c.id = di.capacidad_id
           WHERE di.diagnostico_id = %s ORDER BY di.prioridad NULLS LAST, c.id""", (diagnostico_id,)).fetchall()
    d["revisor"] = None
    if d["revisado_por"]:
        d["revisor"] = db.execute("SELECT nombre FROM usuario WHERE id = %s", (d["revisado_por"],)).fetchone()["nombre"]
    d["ia_disponible"] = ia.disponible()
    return d


class DecisionItem(BaseModel):
    decision: str = Field(pattern="^(confirmado|modificado|rechazado)$")
    categoria: str | None = Field(None, pattern=CATEGORIAS)
    prioridad: int | None = Field(None, ge=1)
    comentario: str | None = None


@router.put("/diagnosticos/{diagnostico_id}/items/{item_id}")
def decidir_item(diagnostico_id: str, item_id: str, d: DecisionItem, ctx: Contexto = Depends(contexto),
                 db=Depends(get_db)):
    ctx.exigir_decision()
    diag = _diagnostico_org(db, diagnostico_id, ctx)
    if diag["estado"] != "borrador":
        raise HTTPException(409, "El diagnóstico ya está cerrado.")
    if d.decision == "modificado" and not (d.categoria or d.prioridad):
        raise HTTPException(400, "Indica la nueva categoría o prioridad.")
    db.execute("UPDATE diagnostico_item SET decision_entrenador = %s, categoria_entrenador = %s, "
               "prioridad = coalesce(%s, prioridad), comentario_entrenador = %s WHERE id = %s AND diagnostico_id = %s",
               (d.decision, d.categoria if d.decision == "modificado" else None, d.prioridad, d.comentario, item_id,
                diagnostico_id))
    return ver(diagnostico_id, ctx, db)


class Cierre(BaseModel):
    estado: str = Field(pattern="^(confirmado|rechazado)$")
    comentario: str | None = None


@router.post("/diagnosticos/{diagnostico_id}/cerrar")
def cerrar(diagnostico_id: str, d: Cierre, ctx: Contexto = Depends(contexto), db=Depends(get_db)):
    ctx.exigir_decision()
    diag = _diagnostico_org(db, diagnostico_id, ctx)
    if diag["estado"] != "borrador":
        raise HTTPException(409, "El diagnóstico ya está cerrado.")
    if d.estado == "confirmado":
        # los ítems relevantes sin decisión se confirman tal como están; queda registrado quién lo hizo
        db.execute("UPDATE diagnostico_item SET decision_entrenador = 'confirmado' WHERE diagnostico_id = %s "
                   "AND decision_entrenador IS NULL", (diagnostico_id,))
    db.execute("UPDATE diagnostico SET estado = %s, comentario = %s, revisado_por = %s, revisado_en = now() "
               "WHERE id = %s", (d.estado, d.comentario, ctx.usuario_id, diagnostico_id))
    return ver(diagnostico_id, ctx, db)


class Regenerar(BaseModel):
    usar_ia: bool = True
    sesiones_semana: int | None = Field(None, ge=1, le=6)


@router.post("/diagnosticos/{diagnostico_id}/propuesta")
def regenerar(diagnostico_id: str, d: Regenerar, ctx: Contexto = Depends(contexto), db=Depends(get_db)):
    """Vuelve a generar la propuesta teniendo en cuenta las decisiones del entrenador."""
    ctx.exigir_decision()
    _diagnostico_org(db, diagnostico_id, ctx)
    generar_propuesta(db, diagnostico_id, ctx, d.usar_ia, d.sesiones_semana)
    return ver(diagnostico_id, ctx, db)
