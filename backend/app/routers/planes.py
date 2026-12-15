from datetime import date

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field

from ..auth import Contexto, contexto
from ..db import get_db
from ..planificador import fechas_sesiones

router = APIRouter(prefix="/api", tags=["planes"])


def _plan_org(db, plan_id, ctx):
    p = db.execute("SELECT p.* FROM plan p JOIN jugador j ON j.id = p.jugador_id WHERE p.id = %s "
                   "AND j.organizacion_id = %s", (plan_id, ctx.organizacion_id)).fetchone()
    if not p:
        raise HTTPException(404, "Plan no encontrado.")
    return p


class ObjetivoIn(BaseModel):
    prueba: str
    valor_objetivo: float
    justificacion: str | None = None


class CrearPlan(BaseModel):
    fecha_inicio: date
    objetivos: list[ObjetivoIn] | None = Field(None, description="Si se omite, se usan los de la propuesta")
    nombre: str | None = None
    objetivo_general: str | None = None


@router.post("/diagnosticos/{diagnostico_id}/plan")
def crear_desde_diagnostico(diagnostico_id: str, d: CrearPlan, ctx: Contexto = Depends(contexto), db=Depends(get_db)):
    ctx.exigir_decision()
    diag = db.execute("SELECT d.* FROM diagnostico d JOIN jugador j ON j.id = d.jugador_id WHERE d.id = %s "
                      "AND j.organizacion_id = %s", (diagnostico_id, ctx.organizacion_id)).fetchone()
    if not diag:
        raise HTTPException(404, "Diagnóstico no encontrado.")
    if diag["estado"] != "confirmado":
        raise HTTPException(409, "El entrenador debe confirmar el diagnóstico antes de crear el plan.")
    prop = diag["propuesta"] or {}
    pp = prop.get("plan")
    if not pp:
        raise HTTPException(409, "El diagnóstico no tiene propuesta de plan.")
    plan = db.execute(
        "INSERT INTO plan (jugador_id, diagnostico_id, nombre, objetivo_general, fecha_inicio, semanas, sesiones_semana, "
        "estado, creado_por, generado_por) VALUES (%s,%s,%s,%s,%s,8,%s,'borrador',%s,%s) RETURNING *",
        (diag["jugador_id"], diagnostico_id, d.nombre or pp["nombre"], d.objetivo_general or pp["objetivo_general"],
         d.fecha_inicio, pp.get("sesiones_semana", 3), ctx.usuario_id, prop.get("generado_por", "reglas"))).fetchone()

    objetivos = d.objetivos if d.objetivos is not None else [ObjetivoIn(**o) for o in prop.get("objetivos", [])]
    for o in objetivos:
        r = db.execute("SELECT r.id FROM resultado r JOIN prueba p ON p.id = r.prueba_id WHERE r.evaluacion_id = %s "
                       "AND p.codigo = %s", (diag["evaluacion_id"], o.prueba)).fetchone()
        if not r:
            raise HTTPException(400, f"{o.prueba} no tiene resultado inicial: no se puede fijar un objetivo.")
        db.execute("INSERT INTO objetivo (plan_id, prueba_id, resultado_inicial_id, valor_objetivo, descripcion) "
                   "SELECT %s, prueba_id, id, %s, %s FROM resultado WHERE id = %s",
                   (plan["id"], o.valor_objetivo, o.justificacion, r["id"]))

    for s in pp["semanas"]:
        sem = db.execute("INSERT INTO semana (plan_id, numero, enfoque) VALUES (%s,%s,%s) RETURNING id",
                         (plan["id"], s["numero"], s.get("enfoque"))).fetchone()
        for n, ses in enumerate(s["sesiones"], start=1):
            sid = db.execute(
                "INSERT INTO sesion (semana_id, numero, nombre, fecha_prevista, objetivo, duracion_min) "
                "VALUES (%s,%s,%s,%s,%s,%s) RETURNING id",
                (sem["id"], n, ses["nombre"], fechas_sesiones(d.fecha_inicio, s["numero"], n, len(s["sesiones"])),
                 ses.get("objetivo"), ses.get("duracion_min"))).fetchone()
            for k, e in enumerate(ses["ejercicios"], start=1):
                db.execute(
                    "INSERT INTO sesion_ejercicio (sesion_id, ejercicio_id, bloque, orden, series, repeticiones, "
                    "duracion_min, recuperacion_s, indicador) VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s)",
                    (sid["id"], e["ejercicio_id"], e["bloque"], k, e.get("series"), e.get("repeticiones"),
                     e.get("duracion_min") or None, e.get("recuperacion_s"), e.get("indicador") or None))
    # la evaluación del diagnóstico pasa a ser la inicial del plan
    db.execute("UPDATE evaluacion SET plan_id = %s, semana_plan = 0 WHERE id = %s AND plan_id IS NULL",
               (plan["id"], diag["evaluacion_id"]))
    return ver(plan["id"], ctx, db)


@router.get("/planes/{plan_id}")
def ver(plan_id: str, ctx: Contexto = Depends(contexto), db=Depends(get_db)):
    p = _plan_org(db, plan_id, ctx)
    p["objetivos"] = db.execute(
        """SELECT o.*, pr.codigo, pr.nombre AS prueba, pr.unidad, pr.mayor_es_mejor, pr.tipo_dato, r.valor AS valor_inicial,
                  r.aciertos AS aciertos_iniciales, r.intentos AS intentos_iniciales
           FROM objetivo o JOIN prueba pr ON pr.id = o.prueba_id JOIN resultado r ON r.id = o.resultado_inicial_id
           WHERE o.plan_id = %s ORDER BY pr.orden""", (plan_id,)).fetchall()
    semanas = db.execute("SELECT * FROM semana WHERE plan_id = %s ORDER BY numero", (plan_id,)).fetchall()
    for s in semanas:
        s["sesiones"] = db.execute("SELECT * FROM sesion WHERE semana_id = %s ORDER BY numero", (s["id"],)).fetchall()
        for ses in s["sesiones"]:
            ses["ejercicios"] = db.execute(
                """SELECT se.*, e.nombre, e.descripcion, e.criterios, e.material FROM sesion_ejercicio se
                   JOIN ejercicio e ON e.id = se.ejercicio_id WHERE se.sesion_id = %s ORDER BY se.orden""",
                (ses["id"],)).fetchall()
    p["semanas"] = semanas
    hechas = [x for s in semanas for x in s["sesiones"]]
    p["cumplimiento"] = {"total": len(hechas), "realizadas": sum(x["estado"] == "realizada" for x in hechas),
                         "incompletas": sum(x["estado"] == "incompleta" for x in hechas),
                         "canceladas": sum(x["estado"] == "cancelada" for x in hechas)}
    p["evaluaciones"] = db.execute("SELECT * FROM evaluacion WHERE plan_id = %s ORDER BY fecha", (plan_id,)).fetchall()
    return p


class CambioPlan(BaseModel):
    estado: str | None = Field(None, pattern="^(borrador|activo|terminado|cancelado)$")
    nombre: str | None = None
    objetivo_general: str | None = None


@router.patch("/planes/{plan_id}")
def editar(plan_id: str, d: CambioPlan, ctx: Contexto = Depends(contexto), db=Depends(get_db)):
    ctx.exigir_decision()
    _plan_org(db, plan_id, ctx)
    db.execute("UPDATE plan SET estado = coalesce(%s, estado), nombre = coalesce(%s, nombre), "
               "objetivo_general = coalesce(%s, objetivo_general) WHERE id = %s",
               (d.estado, d.nombre, d.objetivo_general, plan_id))
    return ver(plan_id, ctx, db)


class CambioObjetivo(BaseModel):
    valor_objetivo: float
    descripcion: str | None = None


@router.put("/objetivos/{objetivo_id}")
def editar_objetivo(objetivo_id: str, d: CambioObjetivo, ctx: Contexto = Depends(contexto), db=Depends(get_db)):
    ctx.exigir_decision()
    o = db.execute("SELECT plan_id FROM objetivo WHERE id = %s", (objetivo_id,)).fetchone()
    if not o:
        raise HTTPException(404, "Objetivo no encontrado.")
    _plan_org(db, o["plan_id"], ctx)
    db.execute("UPDATE objetivo SET valor_objetivo = %s, descripcion = coalesce(%s, descripcion) WHERE id = %s",
               (d.valor_objetivo, d.descripcion, objetivo_id))
    return ver(o["plan_id"], ctx, db)


class EjercicioRegistro(BaseModel):
    id: str
    estado: str = Field(pattern="^(pendiente|realizado|incompleto)$")
    resultado_valor: float | None = None
    resultado_unidad: str | None = None
    notas: str | None = None


class RegistroSesion(BaseModel):
    estado: str = Field(pattern="^(pendiente|realizada|incompleta|cancelada)$")
    rpe: int | None = Field(None, ge=0, le=10)
    duracion_min: int | None = None
    notas: str | None = None
    ejercicios: list[EjercicioRegistro] = []


def _sesion_org(db, sesion_id, ctx):
    s = db.execute("SELECT s.*, se.plan_id FROM sesion s JOIN semana se ON se.id = s.semana_id WHERE s.id = %s",
                   (sesion_id,)).fetchone()
    if not s:
        raise HTTPException(404, "Sesión no encontrada.")
    _plan_org(db, s["plan_id"], ctx)
    return s


@router.put("/sesiones/{sesion_id}")
def registrar_sesion(sesion_id: str, d: RegistroSesion, ctx: Contexto = Depends(contexto), db=Depends(get_db)):
    ctx.exigir_escritura()
    s = _sesion_org(db, sesion_id, ctx)
    db.execute("UPDATE sesion SET estado = %s, rpe = %s, duracion_min = coalesce(%s, duracion_min), notas = %s "
               "WHERE id = %s", (d.estado, d.rpe, d.duracion_min, d.notas, sesion_id))
    for e in d.ejercicios:
        db.execute("UPDATE sesion_ejercicio SET estado = %s, resultado_valor = %s, resultado_unidad = %s, notas = %s "
                   "WHERE id = %s AND sesion_id = %s",
                   (e.estado, e.resultado_valor, e.resultado_unidad, e.notas, e.id, sesion_id))
    return ver(s["plan_id"], ctx, db)


class NuevoEjercicioSesion(BaseModel):
    ejercicio_id: str
    bloque: str = Field(pattern="^(calentamiento|principal|complementario|vuelta_calma)$")
    series: int | None = None
    repeticiones: int | None = None
    duracion_min: int | None = None
    recuperacion_s: int | None = None
    indicador: str | None = None


@router.post("/sesiones/{sesion_id}/ejercicios")
def anadir_ejercicio(sesion_id: str, d: NuevoEjercicioSesion, ctx: Contexto = Depends(contexto), db=Depends(get_db)):
    ctx.exigir_decision()
    s = _sesion_org(db, sesion_id, ctx)
    orden = db.execute("SELECT coalesce(max(orden), 0) + 1 AS n FROM sesion_ejercicio WHERE sesion_id = %s",
                       (sesion_id,)).fetchone()["n"]
    db.execute("INSERT INTO sesion_ejercicio (sesion_id, ejercicio_id, bloque, orden, series, repeticiones, duracion_min, "
               "recuperacion_s, indicador) VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s)",
               (sesion_id, d.ejercicio_id, d.bloque, orden, d.series, d.repeticiones, d.duracion_min, d.recuperacion_s,
                d.indicador))
    return ver(s["plan_id"], ctx, db)


@router.delete("/sesion-ejercicios/{se_id}")
def quitar_ejercicio(se_id: str, ctx: Contexto = Depends(contexto), db=Depends(get_db)):
    ctx.exigir_decision()
    se = db.execute("SELECT sesion_id FROM sesion_ejercicio WHERE id = %s", (se_id,)).fetchone()
    if not se:
        raise HTTPException(404, "Ejercicio no encontrado.")
    s = _sesion_org(db, se["sesion_id"], ctx)
    db.execute("DELETE FROM sesion_ejercicio WHERE id = %s", (se_id,))
    return ver(s["plan_id"], ctx, db)
