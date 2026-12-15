from datetime import date

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field

from ..auth import Contexto, contexto, jugador_de_org
from ..db import get_db

router = APIRouter(prefix="/api/jugadores", tags=["jugadores"])

CAMPOS = ["codigo", "nombre", "foto_url", "fecha_nacimiento", "pierna_dominante", "posicion_principal",
          "posiciones_secundarias", "club", "categoria", "anios_experiencia", "sesiones_semana", "objetivos"]


class Jugador(BaseModel):
    codigo: str = Field(min_length=1, description="Código que usarán los CSV de sensores (jugador_id)")
    nombre: str = Field(min_length=1)
    foto_url: str | None = None
    fecha_nacimiento: date
    pierna_dominante: str | None = Field(None, pattern="^(izq|der|ambas)$")
    posicion_principal: str
    posiciones_secundarias: list[str] = []
    club: str | None = None
    categoria: str | None = None
    anios_experiencia: int | None = None
    sesiones_semana: int | None = Field(None, ge=1, le=7)
    objetivos: str | None = None
    estatura_cm: float | None = None
    peso_kg: float | None = None


@router.get("")
def listar(ctx: Contexto = Depends(contexto), db=Depends(get_db)):
    return db.execute(
        """SELECT j.*, (SELECT max(fecha) FROM evaluacion e WHERE e.jugador_id = j.id) AS ultima_evaluacion,
                  (SELECT estado FROM plan p WHERE p.jugador_id = j.id ORDER BY p.fecha_inicio DESC LIMIT 1) AS estado_plan
           FROM jugador j WHERE j.organizacion_id = %s ORDER BY j.es_demo, j.nombre""",
        (ctx.organizacion_id,)).fetchall()


@router.post("")
def crear(d: Jugador, ctx: Contexto = Depends(contexto), db=Depends(get_db)):
    ctx.exigir_escritura()
    if db.execute("SELECT 1 FROM jugador WHERE organizacion_id = %s AND codigo = %s",
                  (ctx.organizacion_id, d.codigo)).fetchone():
        raise HTTPException(409, "Ya hay un jugador con ese código.")
    valores = [getattr(d, c) for c in CAMPOS]
    j = db.execute(f"INSERT INTO jugador (organizacion_id, {', '.join(CAMPOS)}) VALUES (%s, "
                   f"{', '.join(['%s'] * len(CAMPOS))}) RETURNING *", [ctx.organizacion_id, *valores]).fetchone()
    if d.estatura_cm or d.peso_kg:
        db.execute("INSERT INTO antropometria (jugador_id, fecha, estatura_cm, peso_kg) VALUES (%s, %s, %s, %s)",
                   (j["id"], date.today(), d.estatura_cm, d.peso_kg))
    return j


@router.get("/{jugador_id}")
def detalle(jugador_id: str, ctx: Contexto = Depends(contexto), db=Depends(get_db)):
    j = jugador_de_org(db, jugador_id, ctx)
    j["antropometria"] = db.execute("SELECT * FROM antropometria WHERE jugador_id = %s ORDER BY fecha",
                                    (jugador_id,)).fetchall()
    j["evaluaciones"] = db.execute(
        """SELECT e.*, (SELECT count(*) FROM resultado r WHERE r.evaluacion_id = e.id) AS n_resultados
           FROM evaluacion e WHERE e.jugador_id = %s ORDER BY e.fecha, e.creado_en""", (jugador_id,)).fetchall()
    j["diagnosticos"] = db.execute("SELECT id, evaluacion_id, estado, generado_por, creado_en FROM diagnostico "
                                   "WHERE jugador_id = %s ORDER BY creado_en DESC", (jugador_id,)).fetchall()
    j["planes"] = db.execute("SELECT id, nombre, estado, fecha_inicio, generado_por FROM plan WHERE jugador_id = %s "
                             "ORDER BY fecha_inicio DESC", (jugador_id,)).fetchall()
    return j


@router.put("/{jugador_id}")
def editar(jugador_id: str, d: Jugador, ctx: Contexto = Depends(contexto), db=Depends(get_db)):
    ctx.exigir_escritura()
    jugador_de_org(db, jugador_id, ctx)
    sets = ", ".join(f"{c} = %s" for c in CAMPOS)
    return db.execute(f"UPDATE jugador SET {sets} WHERE id = %s RETURNING *",
                      [*[getattr(d, c) for c in CAMPOS], jugador_id]).fetchone()


class Antropometria(BaseModel):
    fecha: date
    estatura_cm: float | None = None
    peso_kg: float | None = None


@router.post("/{jugador_id}/antropometria")
def antropometria(jugador_id: str, d: Antropometria, ctx: Contexto = Depends(contexto), db=Depends(get_db)):
    ctx.exigir_escritura()
    jugador_de_org(db, jugador_id, ctx)
    return db.execute("INSERT INTO antropometria (jugador_id, fecha, estatura_cm, peso_kg) VALUES (%s,%s,%s,%s) "
                      "RETURNING *", (jugador_id, d.fecha, d.estatura_cm, d.peso_kg)).fetchone()
