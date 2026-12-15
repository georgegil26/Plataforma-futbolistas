import os
from contextlib import asynccontextmanager
from datetime import date
from decimal import Decimal

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from .db import conectar, migrar
from .routers import catalogo, cuentas, diagnosticos, evaluaciones, jugadores, planes, progreso, demo



@asynccontextmanager
async def ciclo(_app):
    with conectar() as conn:
        migrar(conn)
    yield


app = FastAPI(title="Plataforma de evaluación y desarrollo de futbolistas", version="0.1.0", lifespan=ciclo)

app.add_middleware(CORSMiddleware, allow_origins=os.environ.get("CORS_ORIGINS", "http://localhost:5173").split(","),
                   allow_credentials=True, allow_methods=["*"], allow_headers=["*"])

for r in (cuentas, jugadores, catalogo, evaluaciones, diagnosticos, planes, progreso, demo):
    app.include_router(r.router)


@app.get("/api/salud")
def salud():
    return {"ok": True}


# Los numeric de PostgreSQL llegan como Decimal: se envían como número
from fastapi.encoders import ENCODERS_BY_TYPE  # noqa: E402

ENCODERS_BY_TYPE[Decimal] = float
ENCODERS_BY_TYPE[date] = lambda d: d.isoformat()
