from fastapi import APIRouter, Depends

from ..auth import Contexto, contexto
from ..db import get_db
from ..demo import crear_demo

router = APIRouter(prefix="/api", tags=["demo"])


@router.post("/demo")
def demo(ctx: Contexto = Depends(contexto), db=Depends(get_db)):
    """Crea un jugador ficticio marcado como ejemplo, con evaluaciones S0, S4 y S8."""
    ctx.exigir_escritura()
    return {"jugador_id": crear_demo(db, ctx.organizacion_id, ctx.usuario_id)}
